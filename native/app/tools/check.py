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
import struct
import urllib.error
import urllib.request
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ctl import Connection  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "target", "release", "axibridge-native")
USER_PORT = 2942
# The two layers the check builds; their names are what it looks for on screen.
CURVE = "Check curve"
POLYGON = "Check polygon"
SECOND = "Second project layer"
DEPTH = "Check depth"
DOTS = "Check dots"
PEN = "Check pen"
# Three tiny images: two uploaded in setup, the third is what the upload button's file dialog answers.
IMAGES = ("check-a.png", "check-b.png", "check-c.png")


def png(width, height, shade):
    """A grey PNG of `width` x `height`, plain Python."""
    raw = b"".join(b"\x00" + bytes([shade]) * width for _ in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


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

    def effect_param(self, layer_id, key, step=0):
        return self.layer(layer_id)["effects"][step]["params"].get(key)

    def upload(self, path):
        """POST /api/assets with one file, as the web's upload does."""
        boundary = "check-boundary-7f3a"
        with open(path, "rb") as handle:
            data = handle.read()
        name = os.path.basename(path)
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                f"Content-Type: image/png\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
        headers = {"content-type": f"multipart/form-data; boundary={boundary}"}
        request = urllib.request.Request(self.base + "/api/assets", data=body, method="POST", headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())

    def rev(self):
        return self.project()["edit_rev"]

    def paths_of(self, layer_id):
        resolved = self.get("/api/compose/resolved?stats=false")
        return next((layer["paths"] for layer in resolved["layers"] if layer["id"] == layer_id), None)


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
        self.images = os.path.join(self.home, "images")
        os.makedirs(self.images)
        for at, name in enumerate(IMAGES):
            # Not square, so a portrait viewSize field has an aspect to apply.
            with open(os.path.join(self.images, name), "wb") as handle:
                handle.write(png(8 + 4 * at, 4, 60 + 80 * at))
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
        # The upload button's file dialog answers with this file instead of showing a native panel.
        env = dict(os.environ, AXIBRIDGE_CONFIG_DIR=self.config, AXIBRIDGE_OPEN_FILE_ANSWER=os.path.join(self.images, IMAGES[2]))
        for name in ("AXIBRIDGE_CONTROL_PORT", "AXIBRIDGE_CONTROL_TOKEN", "AXIBRIDGE_CONTROL_TOKEN_FILE"):
            env.pop(name, None)
        self.log = open(os.path.join(self.home, "app.log"), "w", encoding="utf-8")
        args = [APP, "--port", str(self.engine_port), "--control-port", str(self.control_port), "--control-token-file", self.token_file]
        # Its own session, so a Ctrl-C reaches the check, which then stops the app its own way.
        self.app = subprocess.Popen(args, env=env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        wait("the engine's /api/state", lambda: self.engine.get("/api/state"), timeout=90, every=0.25)
        wait("the control port", lambda: os.path.exists(self.token_file) and self.connect(), timeout=30, every=0.25)
        # A covered window is not drawn: bring it forward (a picture with focus) before reading it.
        self.try_call("ui.screenshot", {"path": os.path.join(self.home, "start.png"), "focus": True})
        # A command fired while the window still says "Starting the engine" is dropped: wait for the panels.
        wait("the window's panels", lambda: any(t["text"] == "Layers" for t in self.inspect()["texts"]), timeout=60, every=0.25)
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

        nudged = [time.monotonic()]

        def ready():
            state = self.inspect()
            if state["pending"] == 0 and probe(state):
                return state
            # A window another one covers runs no pass, so what inspect reports goes stale: every few
            # seconds of waiting, bring it forward with a picture (which focuses it).
            if time.monotonic() - nudged[0] > 4:
                nudged[0] = time.monotonic()
                self.try_call("ui.screenshot", {"path": os.path.join(self.home, "nudge.png"), "focus": True})
            return None

        return wait(what, ready, timeout)

    def shot(self, name):
        self.shot_number += 1
        path = os.path.join(self.shots, f"{self.shot_number:02d}-{name}.png")
        self.call("ui.screenshot", {"path": path, "focus": True})
        return path

    def click(self, x, y, **more):  # more: button="right", count, hold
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


def inspector_area(state):
    """The inspector's scrolling body: below its header (the layer's name), above the status bar."""
    top = heading(state, "Inspector")["y"] + 50
    return top, state["window"]["h"] - 28


def in_inspector(state, words, exact=True):
    """The inspector texts that are `words` (or start with it), wholly inside its scrolling body."""
    top, bottom = inspector_area(state)
    match = (lambda t: t["text"] == words) if exact else (lambda t: t["text"].startswith(words))
    # The panel's own texts: an open list or menu over it paints on another layer.
    return [t for t in panel_texts(state, "Inspector") if match(t) and t["layer"] == "Background" and t["y"] >= top and t["y"] + t["h"] <= bottom]


def drop_focus(run, state=None):
    """A click on empty canvas, away from the drawing: no control keeps key focus. The framework
    may answer it "cancelled" because the focus moved, which is what it is for."""
    state = state or run.inspect()
    run.try_call("ui.click", {"x": heading(state, "Layers")["x"] - 60, "y": state["window"]["h"] - 60})


def reveal(run, words, exact=True, below=None, picture=True):
    """Scrolls the inspector until `words` shows wholly inside it; returns (inspect, text). The wheel
    turns over the label column, never over a control (a wheel over a select or a field edits it).
    `below`, a text, picks the first match under it (a row of one effect step among several)."""

    def pick(state):
        found = in_inspector(state, words, exact)
        if below is not None:
            found = [t for t in found if t["y"] > below_y(state)]
        return min(found, key=lambda t: t["y"]) if found else None

    def below_y(state):
        anchor = [t for t in panel_texts(state, "Inspector") if t["text"] == below]
        return anchor[0]["y"] if anchor else float("inf")

    state = run.settled(lambda s: True, "the app to settle before scrolling")
    text = pick(state)
    if text:
        return state, text
    # The wheel steps the focused number field or select wherever the pointer is (the framework's
    # routing): a click on empty canvas, away from the drawing, drops focus first.
    drop_focus(run, state)
    x = heading(state, "Inspector")["x"] - 2
    top, bottom = inspector_area(state)
    middle = (top + bottom) / 2
    # To the top first: the Layer section's `name` row is the first row of every layer.
    for _ in range(12):
        run.call("ui.wheel", {"x": x, "y": middle, "dx": 0, "dy": 2000})
        time.sleep(0.15)
        if in_inspector(run.inspect(), "name"):
            break
    last, still = None, 0
    for _ in range(80):
        state = run.inspect()
        # The answer is the pass before the request: give a wheel a moment to show.
        deadline = time.monotonic() + 1.0
        while [t["text"] for t in panel_texts(state, "Inspector")] == last and time.monotonic() < deadline:
            time.sleep(0.05)
            state = run.inspect()
        text = pick(state)
        if text:
            # Not hard against an edge: one more small turn brings it inside.
            if text["y"] > bottom - 60:
                run.call("ui.wheel", {"x": x, "y": middle, "dx": 0, "dy": -80})
                deadline = time.monotonic() + 1.0
                moved = None
                while time.monotonic() < deadline:
                    state = run.inspect()
                    moved = pick(state)
                    if moved and moved["y"] != text["y"]:
                        break
                    time.sleep(0.05)
                text = moved or text
            return state, text
        seen = [t["text"] for t in panel_texts(state, "Inspector")]
        still = still + 1 if seen == last else 0
        if still >= 6:
            break
        last = seen
        run.call("ui.wheel", {"x": x, "y": middle, "dx": 0, "dy": -120})
    path = os.path.join(run.shots, f"reveal-failed-{''.join(ch if ch.isalnum() else '-' for ch in words)}.png")
    if picture:
        run.try_call("ui.screenshot", {"path": path, "focus": True})
    raise Failed(f"`{words}` never showed in the Inspector (last seen: {last[-12:] if last else None}; picture {os.path.basename(path)})")


def popup_text(state, words, avoid=()):
    """`words` in an open popup (a select's list, a menu): a text outside the side panels' own layer."""
    found = [t for t in state["texts"] if t["text"] == words and t["layer"] not in ("Background", "Middle") and t not in avoid]
    if not found:
        found = [t for t in state["texts"] if t["text"] == words and t not in avoid]
    return found[-1] if found else None


def pick_from_select(run, face, words):
    """Opens the select whose face is `face` and picks `words` from its list."""
    run.click(*centre(face))
    state = run.settled(lambda s: popup_text(s, words, avoid=[face]) is not None, f"`{words}` in the open list")
    run.click(*centre(popup_text(state, words, avoid=[face])))


def type_into(run, field, text):
    """One click enters a field's edit with its text selected; select all, type, Enter commits."""
    run.click(*centre(field))
    run.key("A", command=True)
    run.call("ui.type", {"text": text})
    run.key("Enter")


def select_layer(run, name):
    run.click(*centre(row_of(run.inspect(), "Layers", name)))
    target = run.ids[name]
    return run.settled(lambda s: s["selected"] == [target] and find(s, "Inspector", name), f"`{name}` selected and in the Inspector")


def one_step(run, rev, what):
    run.settled(lambda s: True, "the app to settle")
    steps = run.engine.rev() - rev
    check(steps == 1, f"{what} stored {steps} checkpoints, not one")


def same_line(state, anchor, words):
    """The inspector text `words` on `anchor`'s line, right of it (a step header's `on`)."""
    found = [t for t in panel_texts(state, "Inspector") if t["text"] == words and abs(centre(t)[1] - centre(anchor)[1]) < 6 and t["x"] > anchor["x"]]
    check(found, f"no `{words}` on the line of `{anchor['text']}`")
    return found[0]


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
    for name in IMAGES[:2]:
        run.engine.upload(os.path.join(run.images, name))
    # depth_displace has an asset row, view-tagged fields (viewAxis x/y, viewRotate, viewAngle,
    # viewSize), enums and a closed group; smoothen a group of its own.
    depth = run.engine.request("POST", "/api/layers/generate", {"module": "rectangle", "params": {"width": 80, "height": 50, "filled": False}})
    depth_effects = [
        {"effect": "depth_displace", "enabled": True, "params": {"image": IMAGES[0], "x": 5.0, "y": 10.0, "width": 100.0, "amplitude": 2.0}},
        {"effect": "smoothen", "enabled": True, "params": {}},
    ]
    run.engine.request("PATCH", f"/api/layers/{depth['id']}", {"name": DEPTH, "effects": depth_effects})
    # A generator with a long grouped schema, for the pictures.
    dots = run.engine.request("POST", "/api/layers/generate", {"module": "dots", "params": {"image": IMAGES[0], "width": 60}})
    run.engine.request("PATCH", f"/api/layers/{dots['id']}", {"name": DOTS, "visible": False})
    pen = run.engine.request("POST", "/api/pens", {"name": PEN, "color": "#c03030"})
    run.ids = {POLYGON: polygon["id"], CURVE: curve["id"], DEPTH: depth["id"], DOTS: dots["id"], PEN: pen["id"]}
    run.call("app.command", {"id": "axibridge.reload"})


def scenario_layers_listed(run):
    state = run.settled(lambda s: find(s, "Layers", CURVE) and find(s, "Layers", POLYGON), "both layers in the Layers panel")
    resolved = run.engine.get("/api/compose/resolved?stats=false")
    paths = {layer["id"]: len(layer["paths"]) for layer in resolved["layers"]}
    check(all(paths.get(run.ids[name], 0) > 0 for name in (CURVE, POLYGON, DEPTH)), f"resolved paths per layer: {paths}")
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
    run.settled(lambda s: s["selected"] == [target] and find(s, "Inspector", CURVE), "the curve in the Inspector")
    state, label = reveal(run, "Amplitude (mm)")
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
    state, label = reveal(run, "Seed")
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


def effect_label(run, module):
    return next(m["label"] for m in run.engine.get("/api/state")["modules"]["effects"] if m["id"] == module)


def scenario_rename(run):
    target = run.ids[CURVE]
    select_layer(run, CURVE)
    state, label = reveal(run, "name")
    value, below = value_beside(state, label)
    check(not below and value["text"] == CURVE, f"the name field shows `{value['text']}`")
    rev = run.engine.rev()
    renamed = "Renamed curve"
    type_into(run, value, renamed)
    wait("the engine to store the new name", lambda: run.engine.layer(target)["name"] == renamed)
    one_step(run, rev, "the rename")
    run.settled(lambda s: find(s, "Layers", renamed), "the new name in the Layers panel")
    run.shot("renamed")
    # Back to the name the other scenarios look for, through the field again.
    state, label = reveal(run, "name")
    type_into(run, value_beside(state, label)[0], CURVE)
    wait("the engine to store the old name", lambda: run.engine.layer(target)["name"] == CURVE)
    run.settled(lambda s: find(s, "Layers", CURVE), "the old name in the Layers panel")
    return f"typed `{renamed}` -> engine name, Layers row; one stored change; renamed back"


def scenario_pen(run):
    target = run.ids[CURVE]
    check(run.engine.layer(target).get("pen_id") is None, "the curve starts with a pen")
    state, label = reveal(run, "pen")
    face, _ = value_beside(state, label)
    check(face["text"] == "none", f"the pen select shows `{face['text']}`, not `none`")
    rev = run.engine.rev()
    pick_from_select(run, face, PEN)
    wait("the engine to store the pen", lambda: run.engine.layer(target).get("pen_id") == run.ids[PEN])
    one_step(run, rev, "the pen pick")
    state = run.settled(lambda s: in_inspector(s, PEN), "the pen's name on the select")
    run.shot("pen-picked")
    return f"pen select -> `{PEN}` -> pen_id {run.ids[PEN]}, one stored change"


def scenario_transform(run):
    target = run.ids[CURVE]
    state, label = reveal(run, "x")
    value, below = value_beside(state, label)
    check(not below, "x is not a number field on its label's line")
    before = run.engine.layer(target)["transform"]
    rev = run.engine.rev()
    type_into(run, value, "12.5")
    wait("the engine to store x 12.5", lambda: abs(run.engine.layer(target)["transform"]["e"] - 12.5) < 1e-9)
    one_step(run, rev, "the typed x")
    after = run.engine.layer(target)["transform"]
    check(all(abs(after[k] - before[k]) < 1e-9 for k in "abcdf"), f"typing x changed more than e: {before} -> {after}")
    run.shot("x-typed")
    return "x typed 12.5 -> transform.e 12.5, a..d and f unchanged, one stored change"


def scenario_effect_enable(run):
    target = run.ids[CURVE]
    title = effect_label(run, "coherent_jitter")
    state, header = reveal(run, title)
    box = same_line(state, header, "on")
    for want in (False, True):
        rev = run.engine.rev()
        run.click(*centre(box))
        wait(f"the engine to store enabled={want}", lambda: run.engine.layer(target)["effects"][0]["enabled"] is want)
        one_step(run, rev, f"enabled={want}")
        words = title if want else f"{title} (off)"
        state, header = reveal(run, words)
        if not want:
            run.shot("effect-off")
        box = same_line(state, header, "on")
    return "step `on` off -> enabled false, on -> true; one stored change each"


def scenario_add_reorder_remove(run):
    target = run.ids[DEPTH]
    select_layer(run, DEPTH)
    jitter, smooth = effect_label(run, "coherent_jitter"), effect_label(run, "smoothen")
    stack = lambda: [step["effect"] for step in run.engine.layer(target)["effects"]]  # noqa: E731
    check(stack() == ["depth_displace", "smoothen"], f"the depth layer starts with {stack()}")
    # Add.
    state, face = reveal(run, "Add effect")
    rev = run.engine.rev()
    pick_from_select(run, face, jitter)
    wait("the engine to add the step", lambda: stack() == ["depth_displace", "smoothen", "coherent_jitter"])
    one_step(run, rev, "the add")
    state, _ = reveal(run, jitter)
    run.shot("three-effects")
    # Reorder, from the header's menu (a synthetic drag of the header does not start the stack's
    # reorder drag; see the report): the new step moves up, above Smoothen.
    state, head = reveal(run, jitter)
    rev = run.engine.rev()
    run.click(*centre(head), button="right")
    state = run.settled(lambda s: popup_text(s, "Move up") is not None, "the step's menu")
    run.click(*centre(popup_text(state, "Move up")))
    wait("the engine to store the new order", lambda: stack() == ["depth_displace", "coherent_jitter", "smoothen"], timeout=10)
    one_step(run, rev, "the reorder")
    run.shot("reordered")
    # Remove, from the header's menu.
    state, head = reveal(run, jitter)
    rev = run.engine.rev()
    run.click(*centre(head), button="right")
    state = run.settled(lambda s: popup_text(s, "Remove effect") is not None, "the step's menu")
    run.click(*centre(popup_text(state, "Remove effect")))
    wait("the engine to remove the step", lambda: stack() == ["depth_displace", "smoothen"])
    one_step(run, rev, "the remove")
    return "Add -> 3 steps; menu Move up -> jitter before smoothen; menu Remove -> 2 steps; one stored change each"


def scenario_regenerate(run):
    target = run.ids[CURVE]
    select_layer(run, CURVE)
    before = run.engine.paths_of(target)
    params = run.engine.layer(target)["source"]["params"]
    freq = params.get("freq_x", 3)
    state, label = reveal(run, "X frequency")
    value, below = value_beside(state, label)
    check(below, "X frequency is not a slider row")
    rev = run.engine.rev()
    type_into(run, value, "5")
    wait("the engine to regenerate with freq_x 5", lambda: run.engine.layer(target)["source"]["params"].get("freq_x") == 5)
    one_step(run, rev, "the regenerate")
    after = run.engine.paths_of(target)
    check(after != before, "the regenerated geometry is the same as before")
    run.shot("regenerated")
    # A focused text field takes Edit > Undo for its own text (the framework's routing): click empty
    # canvas first, as a person would before reaching for the project's undo. See the report.
    drop_focus(run)
    run.settled(lambda s: True, "the app to settle after the focus moved")
    check(run.engine.rev() - rev == 1, "leaving the field stored another change")
    run.call("app.command", {"id": "edit.undo"})
    wait("one undo to restore the geometry", lambda: run.engine.paths_of(target) == before)
    check(run.engine.layer(target)["source"]["params"] == params, f"undo left the params at {run.engine.layer(target)['source']['params']}")
    run.settled(lambda s: True, "the app to settle after undo")
    return f"freq_x {freq} -> 5: geometry changed, one stored change; one undo restored it"


def scenario_enum(run):
    target = run.ids[DEPTH]
    select_layer(run, DEPTH)
    state, label = reveal(run, "Anchor")
    face, _ = value_beside(state, label)
    check(face["text"] == "layer", f"Anchor shows `{face['text']}`")
    rev = run.engine.rev()
    pick_from_select(run, face, "paper")
    wait("the engine to store anchor paper", lambda: run.engine.effect_param(target, "anchor") == "paper")
    one_step(run, rev, "the enum pick")
    return "Anchor select -> paper, one stored change"


def absent(run, words):
    """Whether `words` shows nowhere in the Inspector, scrolled from top to bottom."""
    try:
        reveal(run, words, picture=False)
    except Failed:
        return True
    return False


def scenario_group(run):
    check(absent(run, "Brightness"), "`Brightness` shows before its group is opened")
    state, header = reveal(run, "Image processing")
    run.click(*centre(header))
    time.sleep(0.6)  # the section opens with an animation
    state, row = reveal(run, "Brightness")
    run.shot("group-open")
    return "`Image processing` closed at first; a click opens it and `Brightness` shows"


def scenario_asset(run):
    target = run.ids[DEPTH]
    state, label = reveal(run, "Depth map (asset)")
    face, _ = value_beside(state, label)
    check(face["text"] == IMAGES[0], f"the asset select shows `{face['text']}`")
    rev = run.engine.rev()
    pick_from_select(run, face, IMAGES[1])
    wait("the engine to store the picked asset", lambda: run.engine.effect_param(target, "image") == IMAGES[1])
    one_step(run, rev, "the asset pick")
    # The upload button: at the row's end, after the select. Its file dialog answers with IMAGES[2].
    state, label = reveal(run, "Depth map (asset)")
    face, _ = value_beside(state, label)
    kind = [t for t in panel_texts(state, "Inspector") if t["y"] < inspector_area(state)[0] and t["x"] > heading(state, "Inspector")["x"] + 80]
    check(kind, "no kind text in the Inspector header to find the panel's edge by")
    right = max(t["x"] + t["w"] for t in kind)
    run.click(right - 12, centre(face)[1])
    wait("the upload to land in the step", lambda: run.engine.effect_param(target, "image") == IMAGES[2], timeout=20)
    names = [a["name"] for a in run.engine.get("/api/state")["assets"]]
    check(IMAGES[2] in names, f"the uploaded image is not an asset: {names}")
    state = run.settled(lambda s: in_inspector(s, IMAGES[2]), "the uploaded name on the select")
    run.shot("asset-uploaded")
    return f"select -> {IMAGES[1]} (one stored change); upload button -> {IMAGES[2]} stored and picked"


def scenario_pictures(run):
    """Pictures only: a generator with a long grouped schema, its section header and its groups."""
    select_layer(run, DOTS)
    state, head = reveal(run, "Generator:", exact=False)
    run.shot("generator-header")
    state, group = reveal(run, "Image processing")
    run.click(*centre(group))
    time.sleep(0.6)  # the section opens with an animation
    reveal(run, "Brightness")
    run.shot("generator-group-open")
    state, button = reveal(run, "Regenerate")
    run.shot("generator-end")
    return f"`{head['text']}` and its rows pictured"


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


def scenario_portrait(run):
    """In a portrait project a viewAxis pair swaps labels and the y field shows negated; what is
    stored stays in the machine frame."""
    target = run.ids[DEPTH]
    run.engine.request("PUT", "/api/project", {"view": "portrait"})
    run.call("app.command", {"id": "axibridge.reload"})
    run.settled(lambda s: True, "the app to read the portrait project")
    select_layer(run, DEPTH)
    x, y = run.engine.effect_param(target, "x"), run.engine.effect_param(target, "y")
    # The stored y shows as "Map x", negated; the stored x as "Map y".
    state, label = reveal(run, "Map x (mm)")
    shown_x = float(value_beside(state, label)[0]["text"])
    state, label = reveal(run, "Map y (mm)")
    shown_y = float(value_beside(state, label)[0]["text"])
    check(abs(shown_x + y) < 1e-6 and abs(shown_y - x) < 1e-6, f"stored x {x}, y {y}; shown Map x {shown_x}, Map y {shown_y}")
    state, label = reveal(run, "Map x (mm)")
    rev = run.engine.rev()
    type_into(run, value_beside(state, label)[0], "7")
    wait("the engine to store y -7", lambda: run.engine.effect_param(target, "y") == -7)
    one_step(run, rev, "the portrait edit")
    check(run.engine.effect_param(target, "x") == x, "the portrait edit changed the stored x")
    run.shot("portrait-axis")
    return f"stored (x {x}, y {y}) shows Map x {shown_x}, Map y {shown_y}; typed Map x 7 -> stored y -7, x kept"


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
    ("i rename", scenario_rename),
    ("j pen select", scenario_pen),
    ("k transform typed", scenario_transform),
    ("l effect enable", scenario_effect_enable),
    ("m add/reorder/remove effect", scenario_add_reorder_remove),
    ("n generator regenerate", scenario_regenerate),
    ("o enum select", scenario_enum),
    ("p group disclosure", scenario_group),
    ("q asset select and upload", scenario_asset),
    ("s pictures", scenario_pictures),
    ("g open project", scenario_open_project),
    ("r portrait view field", scenario_portrait),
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
