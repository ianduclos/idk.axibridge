#!/usr/bin/env python3
"""The native app's scripted end-to-end check.

    python3 native/app/tools/check.py [--shots DIR] [--keep]

Starts the release binary on two free ports with an isolated config (a fresh
AXIBRIDGE_CONFIG_DIR whose settings put the projects folder inside it, so nothing under
~/AxidrawProjects is read or written), builds a small project through the engine's HTTP API,
then drives the window through its control channel (see native/README.md, "Driving the app
from a script") and asserts against the engine. Each scenario saves DIR/NN-name.png. Screen
positions come from `ui.inspect` (the texts the window painted, with their rects), never from
fixed points. Prints one PASS/FAIL/SKIPPED line per scenario, exits 1 on any FAIL, and always
stops the app and the engine it started, also on failure or Ctrl-C. Plain Python 3, no
dependencies; build the app first (`cargo build --release` in native/app).
"""

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ctl import Connection  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "target", "release", "axibridge-native")
USER_PORT = 2942
# The two layers the check builds; their names are what it looks for on screen.
CURVE = "Check curve"
POLYGON = "Check polygon"
SECOND = "Second project layer"


class Failed(Exception):
    """A scenario's assertion did not hold."""


class Skipped(Exception):
    """A scenario that cannot run here, with the reason."""


def check(condition, message):
    if not condition:
        raise Failed(message)


def free_port():
    """A port nothing listens on now; never the user's."""
    while True:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        if port != USER_PORT:
            return port


def listeners(port):
    """The pids listening on `port`."""
    out = subprocess.run(["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
    return [int(pid) for pid in out.split()]


def command_line(pid):
    return subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout.strip()


def wait(what, probe, timeout=15.0, every=0.1):
    """Polls `probe` until it returns something truthy; fails naming `what` after `timeout` s."""
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = probe()
        except (OSError, ValueError) as error:
            last = error
        if last and not isinstance(last, Exception):
            return last
        time.sleep(every)
    raise Failed(f"timed out after {timeout:.0f} s waiting for {what} (last: {str(last)[:200]})")


class Engine:
    """The engine's HTTP API."""

    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}"

    def request(self, method, path, body=None, timeout=30):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, method=method, headers={"content-type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read() or b"null")

    def get(self, path):
        return self.request("GET", path)

    def project(self):
        return self.get("/api/project")

    def layer(self, layer_id):
        return next(layer for layer in self.project()["layers"] if layer["id"] == layer_id)

    def effect_param(self, layer_id, key):
        return self.layer(layer_id)["effects"][0]["params"].get(key)


class Run:
    """One run of the app on temporary ports, with everything the scenarios share."""

    def __init__(self, shots, keep):
        self.shots = shots
        self.keep = keep
        self.home = tempfile.mkdtemp(prefix="axibridge-native-check-")
        self.config = os.path.join(self.home, "config")
        self.projects = os.path.join(self.home, "projects")
        os.makedirs(self.config)
        os.makedirs(self.projects)
        # The projects folder is a machine setting; set it before the engine reads its settings.
        with open(os.path.join(self.config, "settings.json"), "w", encoding="utf-8") as handle:
            json.dump({"projects_root": self.projects}, handle)
        self.token_file = os.path.join(self.home, "token")
        self.engine_port = free_port()
        self.control_port = free_port()
        while self.control_port == self.engine_port:
            self.control_port = free_port()
        self.engine = Engine(self.engine_port)
        self.app = None
        self.connection = None
        self.log = None
        self.shot_number = 0
        self.ids = {}

    # -- the app ---------------------------------------------------------------------------

    def start(self):
        if not os.path.exists(APP):
            raise SystemExit(f"check.py: {os.path.abspath(APP)} is missing; build it first (cargo build --release in native/app)")
        env = dict(os.environ, AXIBRIDGE_CONFIG_DIR=self.config)
        for name in ("AXIBRIDGE_CONTROL_PORT", "AXIBRIDGE_CONTROL_TOKEN", "AXIBRIDGE_CONTROL_TOKEN_FILE"):
            env.pop(name, None)
        self.log = open(os.path.join(self.home, "app.log"), "w", encoding="utf-8")
        args = [APP, "--port", str(self.engine_port), "--control-port", str(self.control_port), "--control-token-file", self.token_file]
        # Its own session, so a Ctrl-C reaches the check, which then stops the app its own way.
        self.app = subprocess.Popen(args, env=env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        wait("the engine's /api/state", lambda: self.engine.get("/api/state"), timeout=90, every=0.25)
        wait("the control port", lambda: os.path.exists(self.token_file) and self.connect(), timeout=30, every=0.25)
        # Isolation is checked before anything is written.
        root = self.engine.get("/api/settings")["projects_root"]
        if os.path.realpath(os.path.expanduser(root)) != os.path.realpath(self.projects):
            raise SystemExit(f"check.py: the engine's projects folder is {root}, not the isolated {self.projects}; stopping")

    def connect(self):
        with open(self.token_file, encoding="utf-8") as handle:
            token = handle.read().strip()
        if not token:
            return False
        self.connection = Connection(self.control_port, token)
        return True

    def call(self, method, params=None):
        reply = self.connection.call(method, params or {})
        if not reply.get("ok"):
            raise Failed(f"{method} {json.dumps(params or {})}: {reply.get('error')}")
        return reply.get("result")

    def try_call(self, method, params=None):
        """The reply as is: for calls whose refusal is a finding, not a failure."""
        return self.connection.call(method, params or {})

    def inspect(self):
        return self.call("ui.inspect")

    def settled(self, probe, what, timeout=15.0):
        """Waits until `probe(inspect)` holds and the app has nothing in flight; returns the inspect."""

        def ready():
            state = self.inspect()
            return state if state["pending"] == 0 and probe(state) else None

        return wait(what, ready, timeout)

    def shot(self, name):
        self.shot_number += 1
        path = os.path.join(self.shots, f"{self.shot_number:02d}-{name}.png")
        self.call("ui.screenshot", {"path": path, "focus": True})
        return path

    def click(self, x, y, **more):
        self.call("ui.click", {"x": x, "y": y, **more})

    def key(self, key, **modifiers):
        self.call("ui.key", {"key": key, **modifiers})

    def drag(self, x0, y0, x1, y1, steps=10):
        self.call("ui.click", {"x": x0, "y": y0, "hold": True})
        for i in range(1, steps + 1):
            self.call("ui.move", {"x": x0 + (x1 - x0) * i / steps, "y": y0 + (y1 - y0) * i / steps})
        self.call("ui.release", {"x": x1, "y": y1})

    def stop(self):
        """Stops the app and the engine on our port, whatever state they are in."""
        if self.connection is not None:
            try:
                self.connection.socket.close()
            except OSError:
                pass
        if self.app is not None and self.app.poll() is None:
            self.app.send_signal(signal.SIGTERM)
            try:
                self.app.wait(5)
            except subprocess.TimeoutExpired:
                self.app.kill()
                self.app.wait(5)
        # A killed app leaves the engine it started; stop only one that is ours, by its port.
        for port in (self.engine_port, self.control_port):
            for pid in listeners(port):
                if f"--port {self.engine_port}" in command_line(pid) or pid == getattr(self.app, "pid", None):
                    os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and any(listeners(port) for port in (self.engine_port, self.control_port)):
            time.sleep(0.1)
        for port in (self.engine_port, self.control_port):
            for pid in listeners(port):
                if f"--port {self.engine_port}" in command_line(pid):
                    os.kill(pid, signal.SIGKILL)
        if self.log is not None:
            self.log.close()
        if not self.keep:
            shutil.rmtree(self.home, ignore_errors=True)


# -- reading the screen ---------------------------------------------------------------------


def centre(text):
    return text["x"] + text["w"] / 2, text["y"] + text["h"] / 2


def heading(state, name):
    found = [text for text in state["texts"] if text["text"] == name]
    check(found, f"no `{name}` heading on screen")
    return found[0]


def panel_texts(state, panel):
    """The texts inside the Layers or Inspector panel: in the side column, below its heading and
    above the next one."""
    layers, inspector = heading(state, "Layers"), heading(state, "Inspector")
    top, bottom = (layers["y"], inspector["y"]) if panel == "Layers" else (inspector["y"], state["window"]["h"] - 30)
    left = min(layers["x"], inspector["x"]) - 20
    return [text for text in state["texts"] if top < text["y"] < bottom and text["x"] >= left and text["text"] != panel]


def find(state, panel, words):
    found = [text for text in panel_texts(state, panel) if text["text"] == words]
    return found[0] if found else None


def row_of(state, panel, words):
    text = find(state, panel, words)
    check(text is not None, f"`{words}` is not in the {panel} panel")
    return text


def value_beside(state, label):
    """The value text of an inspector row: on the label's own line (a number field), else on the
    line under it (a slider and its field)."""
    texts = panel_texts(state, "Inspector")
    same = [t for t in texts if abs(centre(t)[1] - centre(label)[1]) < 4 and t["x"] > label["x"] + label["w"]]
    if same:
        return min(same, key=lambda t: t["x"]), False
    below = [t for t in texts if 0 < t["y"] - label["y"] < 2.5 * label["h"] and t is not label]
    check(below, f"no value next to `{label['text']}`")
    return min(below, key=lambda t: t["y"]), True


# -- the scenarios --------------------------------------------------------------------------


def build_project(run):
    """Two generator layers, one with an effect stack, made through the engine; then the app reads
    them with its Reload command."""
    sources = {module["id"] for module in run.engine.get("/api/state")["modules"]["sources"]}
    check({"polygon", "lissajous"} <= sources, "the polygon and lissajous generators are missing")
    polygon = run.engine.request("POST", "/api/layers/generate", {"module": "polygon", "params": {"radius": 30, "sides": 6}})
    curve = run.engine.request("POST", "/api/layers/generate", {"module": "lissajous", "params": {}})
    run.engine.request("PATCH", f"/api/layers/{polygon['id']}", {"name": POLYGON})
    # coherent_jitter: `amplitude` is a bounded float (a slider), `seed` an integer (a number field).
    effects = [{"effect": "coherent_jitter", "enabled": True, "params": {"amplitude": 1.0, "wavelength": 25.0, "detail": 2, "step": 1.0, "seed": 7}}]
    run.engine.request("PATCH", f"/api/layers/{curve['id']}", {"name": CURVE, "effects": effects})
    run.ids = {POLYGON: polygon["id"], CURVE: curve["id"]}
    run.call("app.command", {"id": "axibridge.reload"})


def scenario_layers_listed(run):
    state = run.settled(lambda s: find(s, "Layers", CURVE) and find(s, "Layers", POLYGON), "both layers in the Layers panel")
    resolved = run.engine.get("/api/compose/resolved?stats=false")
    paths = {layer["id"]: len(layer["paths"]) for layer in resolved["layers"]}
    check(all(paths.get(i, 0) > 0 for i in run.ids.values()), f"resolved paths per layer: {paths}")
    run.shot("layers-listed")
    return f"rows `{CURVE}`, `{POLYGON}`; resolved paths {paths}; status `{state['status']}`"


def scenario_select(run):
    state = run.inspect()
    run.click(*centre(row_of(state, "Layers", POLYGON)))
    target = run.ids[POLYGON]
    state = run.settled(lambda s: s["selected"] == [target] and find(s, "Inspector", POLYGON), f"selection {target} and its name in the Inspector")
    run.shot("polygon-selected")
    return f"selected {state['selected']}, Inspector header `{POLYGON}`"


def eye_of(row):
    # The eye sits in the column left of the name, half a row-height left of the text.
    return row["x"] - 21, centre(row)[1]


def scenario_eye(run):
    target = run.ids[POLYGON]
    check(run.engine.layer(target)["visible"] is True, "the polygon starts hidden")
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("the engine to store visible=false", lambda: run.engine.layer(target)["visible"] is False)
    run.settled(lambda s: True, "the app to settle")
    run.shot("polygon-hidden")
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("the engine to store visible=true", lambda: run.engine.layer(target)["visible"] is True)
    run.settled(lambda s: True, "the app to settle")
    return "eye off -> visible false, eye on -> visible true"


def scenario_slider(run):
    target = run.ids[CURVE]
    run.click(*centre(row_of(run.inspect(), "Layers", CURVE)))
    state = run.settled(lambda s: s["selected"] == [target] and find(s, "Inspector", "Amplitude (mm)"), "the curve's effect rows")
    label = row_of(state, "Inspector", "Amplitude (mm)")
    value, below = value_beside(state, label)
    check(below, "Amplitude is not a slider row (its value is on the label's line)")
    before = run.engine.effect_param(target, "amplitude")
    rev = run.engine.project()["edit_rev"]
    # The slider runs from the label's left edge to the value field; at 1 of 0..20 its knob sits
    # just right of that edge.
    y = centre(value)[1]
    x0 = label["x"] + 14
    run.drag(x0, y, x0 + 90, y)
    after = wait("the engine to store the dragged amplitude", lambda: (v := run.engine.effect_param(target, "amplitude")) != before and v)
    run.settled(lambda s: True, "the app to settle")
    steps = run.engine.project()["edit_rev"] - rev
    check(steps == 1, f"the drag stored {steps} checkpoints, not one")
    run.dragged = (before, after)
    run.shot("slider-dragged")
    return f"amplitude {before} -> {after:.3f}, one stored change (edit_rev +1)"


def scenario_undo_redo(run):
    """Undo and redo through the app: synthetic keys first, then the menu commands. The key path
    is reported; the command path decides the result together with the keys' finding."""
    target = run.ids[CURVE]
    before, after = run.dragged
    amplitude = lambda: run.engine.effect_param(target, "amplitude")  # noqa: E731

    def becomes(value, timeout):
        try:
            wait(f"amplitude {value}", lambda: amplitude() == value, timeout=timeout)
            return True
        except Failed:
            return False

    notes = []
    # The keys, with the slider that was just dragged still holding focus.
    run.key("Z", command=True)
    key_undo = becomes(before, 3)
    notes.append(f"Cmd+Z {'undid' if key_undo else 'did nothing'}")
    if not key_undo:
        # Again with nothing focused: a click on empty canvas, away from the drawing.
        canvas_x = heading(run.inspect(), "Layers")["x"] - 60
        run.click(canvas_x, run.inspect()["window"]["h"] - 60)
        run.key("Z", command=True)
        key_undo = becomes(before, 3)
        notes.append(f"Cmd+Z after a canvas click {'undid' if key_undo else 'did nothing'}")
    if key_undo:
        run.key("Z", command=True, shift=True)
        key_redo = becomes(after, 3)
        notes.append(f"Cmd+Shift+Z {'redid' if key_redo else 'did nothing'}")
    else:
        key_redo = False
    # Back to the dragged value whatever the keys did, then the menu commands.
    check(amplitude() in (before, after), f"amplitude is {amplitude()}, neither before nor after the drag")
    if amplitude() == before:
        run.call("app.command", {"id": "edit.redo"})
        check(becomes(after, 10), "edit.redo did not restore the dragged value")
    run.call("app.command", {"id": "edit.undo"})
    check(becomes(before, 10), f"edit.undo left amplitude at {amplitude()}, not {before}: the drag was not one undo step")
    run.settled(lambda s: True, "the app to settle after undo")
    run.shot("after-undo")
    run.call("app.command", {"id": "edit.redo"})
    check(becomes(after, 10), f"edit.redo left amplitude at {amplitude()}, not {after}")
    run.settled(lambda s: True, "the app to settle after redo")
    notes.append("edit.undo / edit.redo commands work")
    check(key_undo and key_redo, "; ".join(notes))
    return "; ".join(notes)


def scenario_number_field(run):
    target = run.ids[CURVE]
    state = run.inspect()
    label = row_of(state, "Inspector", "Seed")
    value, below = value_beside(state, label)
    check(not below, "Seed is not a number field on its label's line")
    check(run.engine.effect_param(target, "seed") == 7, "seed does not start at 7")
    rev = run.engine.project()["edit_rev"]
    # One click enters the field's edit (a drag would scrub it); select all, type, Enter commits.
    run.click(*centre(value))
    run.key("A", command=True)
    run.call("ui.type", {"text": "4242"})
    run.key("Enter")
    wait("the engine to store seed 4242", lambda: run.engine.effect_param(target, "seed") == 4242)
    state = run.settled(lambda s: find(s, "Inspector", "4242") is not None, "the field to show 4242")
    steps = run.engine.project()["edit_rev"] - rev
    check(steps == 1, f"typing stored {steps} checkpoints, not one")
    run.shot("seed-typed")
    return "click, Cmd+A, type 4242, Enter -> seed 4242, one stored change"


def scenario_open_project(run):
    # Everything here happens inside the run's own projects folder (checked at start).
    saved = run.engine.request("POST", "/api/project/save", {"name": "check-first"})["saved"]
    check(os.path.realpath(saved).startswith(os.path.realpath(run.projects)), f"saved outside the isolated folder: {saved}")
    run.engine.request("POST", "/api/project/new", {})
    second = run.engine.request("POST", "/api/layers/generate", {"module": "rectangle", "params": {"width": 60, "height": 40, "filled": False}})
    run.engine.request("PATCH", f"/api/layers/{second['id']}", {"name": SECOND})
    run.engine.request("POST", "/api/project/save", {"name": "check-second"})
    run.call("app.command", {"id": "axibridge.reload"})
    run.settled(lambda s: s["project"] == "check-second" and find(s, "Layers", SECOND), "the second project in the app")
    run.call("app.command", {"id": "axibridge.open", "params": {"name": "check-first"}})
    state = run.settled(
        lambda s: s["project"] == "check-first" and find(s, "Layers", CURVE) and not find(s, "Layers", SECOND),
        "the first project opened in the app",
    )
    check(run.engine.project()["name"] == "check-first", "the engine did not open check-first")
    check(run.engine.effect_param(run.ids[CURVE], "seed") == 4242, "the opened project lost the typed seed")
    run.shot("opened-first")
    return f"check-second -> Open check-first: title `{state['project']}`, its layers listed"


def scenario_quit(run):
    run.call("app.quit")
    try:
        run.app.wait(15)
    except subprocess.TimeoutExpired:
        raise Failed("the app did not exit within 15 s of app.quit") from None
    left = {port: listeners(port) for port in (run.engine_port, run.control_port)}
    deadline = time.monotonic() + 5
    while any(left.values()) and time.monotonic() < deadline:
        time.sleep(0.1)
        left = {port: listeners(port) for port in (run.engine_port, run.control_port)}
    check(not any(left.values()), f"still listening after quit: {left}")
    return f"exit status {run.app.returncode}; nothing on ports {run.engine_port}, {run.control_port}"


SCENARIOS = [
    ("a layers listed", scenario_layers_listed),
    ("b select a row", scenario_select),
    ("c eye toggle", scenario_eye),
    ("d slider drag", scenario_slider),
    ("e undo/redo", scenario_undo_redo),
    ("f number field", scenario_number_field),
    ("g open project", scenario_open_project),
    ("h quit", scenario_quit),
]


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--shots", default=None, help="where the screenshots go (default: a new temporary folder)")
    options.add_argument("--keep", action="store_true", help="keep the temporary config, projects and app log")
    args = options.parse_args()
    shots = os.path.abspath(args.shots) if args.shots else tempfile.mkdtemp(prefix="axibridge-native-shots-")
    os.makedirs(shots, exist_ok=True)
    run = Run(shots, args.keep)
    results = []
    # Ctrl-C and a plain kill end the run through the same teardown.
    def interrupted(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    try:
        run.start()
        build_project(run)
        for name, scenario in SCENARIOS:
            if run.app.poll() is not None and scenario is not scenario_quit:
                results.append(("FAIL", name, f"the app is gone (exit {run.app.returncode})"))
                continue
            try:
                results.append(("PASS", name, scenario(run)))
            except Skipped as reason:
                results.append(("SKIPPED", name, str(reason)))
            except Failed as error:
                results.append(("FAIL", name, str(error)))
            except Exception as error:  # a broken check is a failure too, with where it broke
                results.append(("FAIL", name, f"{type(error).__name__}: {error} at {traceback.extract_tb(error.__traceback__)[-1].lineno}"))
            print(f"{results[-1][0]:7} {results[-1][1]}: {results[-1][2]}", flush=True)
    except KeyboardInterrupt:
        print("interrupted", flush=True)
        results.append(("FAIL", "run", "interrupted"))
    except Failed as error:
        print(f"FAIL    setup: {error}", flush=True)
        results.append(("FAIL", "setup", str(error)))
    finally:
        run.stop()
    print(f"screenshots: {shots}" + (f"; run folder kept: {run.home}" if args.keep else ""))
    return 1 if any(status == "FAIL" for status, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
