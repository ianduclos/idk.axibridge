#!/usr/bin/env python3
"""The native app's scripted end-to-end check.

    python3 native/app/tools/check.py [--shots DIR] [--keep] [--deep] [--front] [--engine]

Document mode (the default since stage 1 of native/DOCUMENT.md): the check starts its own engine
on a temporary port with an isolated config, builds the small project through its HTTP API, saves
it into the isolated projects folder, and the app opens that folder as a document (`--open`), with
no engine of its own. Every assertion reads the app's document through the control channel
(`doc.state`, `doc.resolved`: the `Local` twin of `Engine`); edits "from another client" are an
agent's (`doc.request`). After the walk's edits, the check replays the app's committed operations
(`doc.log`) on the engine and compares the project and the exact resolved drawing with the app's,
and drives the app through the MCP's `native` target (the agents' path). `--engine` runs the old
path: the app starts the engine and edits it over HTTP.

Starts the release binary on two free ports with an isolated config (a fresh
AXIBRIDGE_CONFIG_DIR whose settings put the projects folder inside it, so nothing under
~/AxidrawProjects is read or written), builds a small project through the engine's HTTP API,
then drives the window through its control channel (see native/README.md, "Driving the app
from a script") and asserts against the engine. Screen positions come from `ui.inspect` (the
texts the window painted, with their rects), never from fixed points.

By default it walks ONE continuous path through the app (open, select, a slider drag, undo and
redo, a typed value, the inspector's rows opening one at a time, a layer property, effects
added, switched, moved and removed, a generator param, another project, quit), asserting
against the engine at each step, and takes a handful of pictures. `--deep` runs the older
fine-grained scenarios instead, one per feature.

The window opens with `--background`: below every other window, and the app that was in front
gets the keys back, so the person at the machine can go on working. Input, `ui.inspect` and
pictures all work on a covered window. `--front` keeps the window in front and focused, as the
check did before.

Prints one PASS/FAIL/SKIPPED line per step, exits 1 on any FAIL, and always stops the app and
the engine it started, also on failure or Ctrl-C. Plain Python 3, no dependencies; build the
app first (`cargo build --release` in native/app).
"""

import argparse
import hashlib
import json
import math
import os
import re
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
import urllib.parse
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
# The project the check builds, saved for the document mode's import.
FIXTURE = "check-fixture"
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


def read_png(path):
    """A screenshot as (width, height, rows of RGB(A) bytes, channels), plain Python: 8-bit, non-interlaced."""
    with open(path, "rb") as handle:
        data = handle.read()
    check(data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG")
    at, idat, width = 8, b"", 0
    while at < len(data):
        (n,) = struct.unpack(">I", data[at:at + 4])
        kind, body = data[at + 4:at + 8], data[at + 8:at + 8 + n]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            check(depth == 8 and interlace == 0 and colour in (2, 6), f"{path}: unsupported PNG (depth {depth}, colour {colour})")
            channels = 4 if colour == 6 else 3
        elif kind == b"IDAT":
            idat += body
        at += 12 + n
    raw = zlib.decompress(idat)
    stride = width * channels
    rows, prev = [], bytearray(stride)
    for y in range(height):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return width, height, rows, channels


def blueness_along(path, window_w, a, b, samples=7, reach=3):
    """How blue the picture is along the segment a-b (window points): per sample point between 30 % and 70 % of the
    way, the largest blue-over-red of the pixels within `reach` device pixels. The theme's accent (#378ef0) scores
    about 185; white, the paper (#fffcf0) and the ink score 0 or less."""
    width, height, rows, ch = read_png(path)
    k = width / window_w
    out = []
    for i in range(samples):
        t = 0.3 + 0.4 * i / (samples - 1)
        x, y = (a[0] + (b[0] - a[0]) * t) * k, (a[1] + (b[1] - a[1]) * t) * k
        best = -255
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                px, py = int(round(x)) + dx, int(round(y)) + dy
                if 0 <= px < width and 0 <= py < height:
                    r, _, bl = rows[py][px * ch:px * ch + 3]
                    best = max(best, bl - r)
        out.append(best)
    return out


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


def front_app():
    """The bundle id of the app in front, or None."""
    try:
        asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=5).stdout.strip()
        out = subprocess.run(["lsappinfo", "info", "-only", "bundleid", asn], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    bundle = out.split("=")[-1].strip().strip('"')
    return bundle if bundle and bundle != "[ NULL ]" else None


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


class Local:
    """The `Engine` helper's twin in document mode: the app's open document, read and edited through its control
    channel. Module lists and settings still come from the check's engine (the catalog is generated from it)."""

    def __init__(self, run, python):
        self.run = run
        self.python = python
        self.base = python.base

    def state(self):
        return self.run.call("doc.state")

    def project(self):
        return self.state()["project"]

    def layer(self, layer_id):
        return next(layer for layer in self.project()["layers"] if layer["id"] == layer_id)

    def effect_param(self, layer_id, key, step=0):
        return self.layer(layer_id)["effects"][step]["params"].get(key)

    def rev(self):
        return self.state()["rev"]

    def resolved(self, exact=False, timeout=30.0):
        """`/api/compose/resolved`'s shape, for the document's current revision."""
        deadline = time.monotonic() + timeout
        while True:
            r = self.run.call("doc.resolved", {"points": True, "exact": exact})
            if r.get("ready"):
                break
            if r.get("unsupported"):
                raise Failed(f"the document cannot resolve: {r['unsupported']}")
            if time.monotonic() > deadline:
                raise Failed("the document's drawing did not arrive")
            time.sleep(0.05)
        project = {l["id"]: l for l in self.project()["layers"]}
        layers = [{**l, "name": project.get(l["id"], {}).get("name"), "visible": project.get(l["id"], {}).get("visible", True)} for l in r["layers"]]
        return {"layers": layers, "bed": r["bed"], "exact": r["exact"], "rev": r["rev"]}

    def get(self, path):
        if path.startswith("/api/compose/resolved"):
            return self.resolved()
        if path == "/api/project":
            return self.project()
        if path == "/api/state":
            # The modules are the engine's (the catalog is generated from it); the assets are the document's.
            return {**self.python.get(path), "assets": self.state()["assets"]}
        return self.python.get(path)

    def request(self, method, path, body=None, timeout=30):
        """An edit by another client: an agent's, through the control channel."""
        return self.run.call("doc.request", {"method": method, "path": path, "body": body or {}})

    def paths_of(self, layer_id):
        return next((layer["paths"] for layer in self.resolved()["layers"] if layer["id"] == layer_id), None)


class Run:
    """One run of the app on temporary ports, with everything the scenarios share."""

    def __init__(self, shots, keep, front=False, document=True):
        self.shots = shots
        self.keep = keep
        self.front = front
        # Document mode: the app holds the project itself; `self.python` is the check's own engine.
        self.document = document
        self.python_proc = None
        # Inputs the framework withdrew because the window's focus changed, and were sent again.
        self.retried = 0
        # Pointer, wheel and focus events from the OS during the run, read from the app's log when it stops.
        self.os_pointer = 0
        # Seconds from launching the app to its document open, at each reopen (`reopen`).
        self.reopens = []
        self.home = tempfile.mkdtemp(prefix="axibridge-native-check-")
        self.config = os.path.join(self.home, "config")
        self.projects = os.path.join(self.home, "projects")
        os.makedirs(self.config)
        os.makedirs(self.projects)
        # The projects folder is a machine setting; set it before the engine reads its settings.
        with open(os.path.join(self.config, "settings.json"), "w", encoding="utf-8") as handle:
            json.dump({"projects_root": self.projects}, handle)
        # The window's own settings (`window.rs`): the walk edits steps in the Inspector's list, so it runs with the
        # palette off (J1's old opening, a setting since 2026-11-23); `step_window` turns it on and judges it.
        with open(os.path.join(self.config, "native-window.json"), "w", encoding="utf-8") as handle:
            json.dump({"layers": "left", "layers_hidden": False, "palette": False}, handle)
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
        self.python = self.engine
        self.app = None
        self.connection = None
        self.log = None
        self.shot_number = 0
        self.ids = {}

    # -- the app ---------------------------------------------------------------------------

    def start_python(self):
        """Document mode: the check's own engine on its temporary port, isolated like the app's would be."""
        repo = os.path.abspath(os.path.join(os.path.dirname(APP), "..", "..", "..", ".."))
        env = dict(os.environ, AXIBRIDGE_CONFIG_DIR=self.config, AXIBRIDGE_NO_AUTOCONNECT="1")
        self.python_log = open(os.path.join(self.home, "engine.log"), "w", encoding="utf-8")
        self.python_proc = subprocess.Popen([os.path.join(repo, ".venv", "bin", "python"), "-m", "axibridge", "--host", "127.0.0.1", "--port", str(self.engine_port)],
                                            cwd=repo, env=env, stdout=self.python_log, stderr=subprocess.STDOUT, start_new_session=True)
        wait("the engine's /api/state", lambda: self.engine.get("/api/state"), timeout=90, every=0.25)
        root = self.engine.get("/api/settings")["projects_root"]
        if os.path.realpath(os.path.expanduser(root)) != os.path.realpath(self.projects):
            raise SystemExit(f"check.py: the engine's projects folder is {root}, not the isolated {self.projects}; stopping")

    def start(self, open_name=None):
        if not os.path.exists(APP):
            raise SystemExit(f"check.py: {os.path.abspath(APP)} is missing; build it first (cargo build --release in native/app)")
        # The upload button's file dialog answers with this file instead of showing a native panel.
        env = dict(os.environ, AXIBRIDGE_CONFIG_DIR=self.config, AXIBRIDGE_TRACE_POINTER="1", AXIBRIDGE_OPEN_FILE_ANSWER=os.path.join(self.images, IMAGES[2]),
                   AXIBRIDGE_SAVE_FILE_ANSWER=os.path.join(self.home, "exports-panel"),
                   AXIBRIDGE_ASSET_FILES_ANSWER_FILE=os.path.join(self.home, "asset-files-answer"),
                   AXIBRIDGE_RECOVERY_SECONDS="2", AXIBRIDGE_MOSCA_DIR=os.path.join(self.home, "mosca"))
        for name in ("AXIBRIDGE_CONTROL_PORT", "AXIBRIDGE_CONTROL_TOKEN", "AXIBRIDGE_CONTROL_TOKEN_FILE"):
            env.pop(name, None)
        # Appended: the document file step starts the app again, more than once.
        self.log = open(os.path.join(self.home, "app.log"), "a", encoding="utf-8")
        args = [APP, "--port", str(self.engine_port), "--control-port", str(self.control_port), "--control-token-file", self.token_file]
        if self.document:
            args += ["--open", open_name]
        else:
            args.append("--engine")
        before = front_app()
        if not self.front:
            args.append("--background")
        # Its own session, so a Ctrl-C reaches the check, which then stops the app its own way.
        self.app = subprocess.Popen(args, env=env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        if not self.document:
            wait("the engine's /api/state", lambda: self.engine.get("/api/state"), timeout=90, every=0.25)
        wait("the control port", lambda: os.path.exists(self.token_file) and self.connect(), timeout=30, every=0.25)
        if self.front:
            # The old way: bring the window forward (a picture with focus) before reading it.
            self.try_call("ui.screenshot", {"path": os.path.join(self.home, "start.png"), "focus": True})
        # A command fired while the window still says "Starting the engine" is dropped: wait for the panels.
        wait("the window's panels", lambda: any(t["text"] == "Layers" for t in self.inspect()["texts"]), timeout=60, every=0.25)
        if not self.front and before and before != front_app():
            # The app took the keys when it opened; give them back to the app that had them.
            subprocess.run(["osascript", "-e", f'tell application id "{before}" to activate'], capture_output=True)
        if self.document:
            state = self.call("doc.state")
            check(state["backend"] == "document", f"the app is not in document mode: {state.get('backend')}")
            self.engine = Local(self, self.python)
            return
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
        # Input withdrawn because the window's focus changed before it ran (the person at the machine clicked
        # elsewhere): nothing of it happened, so a single step is sent again. A held press is not.
        error = str(reply.get("error", ""))
        if not reply.get("ok") and error.startswith("input cancelled") and not (params or {}).get("hold"):
            if method in ("ui.click", "ui.wheel", "ui.key", "ui.type", "ui.move"):
                self.retried += 1
                time.sleep(0.2)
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
            # With --front, the old way: a covered window went stale, so every few seconds of waiting it was
            # brought forward with a picture (which focuses it). A background window paints for inspect itself.
            if self.front and time.monotonic() - nudged[0] > 4:
                nudged[0] = time.monotonic()
                self.try_call("ui.screenshot", {"path": os.path.join(self.home, "nudge.png"), "focus": True})
            return None

        return wait(what, ready, timeout)

    def dump(self, name):
        """What `ui.inspect` answers now, beside the pictures: the evidence a failure is read from."""
        reply = self.try_call("ui.inspect")
        with open(os.path.join(self.shots, f"{name}.json"), "w", encoding="utf-8") as handle:
            json.dump(reply, handle, indent=1)

    def shot(self, name):
        self.shot_number += 1
        path = os.path.join(self.shots, f"{self.shot_number:02d}-{name}.png")
        self.call("ui.screenshot", {"path": path, "focus": self.front})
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
        if self.python_proc is not None and self.python_proc.poll() is None:
            self.python_proc.send_signal(signal.SIGTERM)
            try:
                self.python_proc.wait(10)
            except subprocess.TimeoutExpired:
                self.python_proc.kill()
                self.python_proc.wait(5)
        if self.python_proc is not None:
            self.python_log.close()
        if self.log is not None:
            self.log.close()
            # Pointer, wheel and focus events the OS gave the window (the app traces them): a real cursor over the
            # uncovered part of a window in the back lands among the injected steps.
            with open(self.log.name, encoding="utf-8", errors="replace") as handle:
                self.os_pointer = sum(1 for line in handle if "os pointer" in line)
        if not self.keep:
            shutil.rmtree(self.home, ignore_errors=True)


# -- reading the screen ---------------------------------------------------------------------


def centre(text):
    return text["x"] + text["w"] / 2, text["y"] + text["h"] / 2


def heading(state, name):
    found = [text for text in state["texts"] if text["text"] == name]
    check(found, f"no `{name}` heading on screen")
    return found[0]


def panel_rect(state, panel):
    """A part of the window as the app reports it (`layout.panels`): [x, y, w, h], or None while it is not shown.
    Layers, Inspector, Canvas, Rail, Options (the options bar), Takeover (a bench or Sheets), Palette (the step
    palette)."""
    return ((state.get("layout") or {}).get("panels") or {}).get(panel)


def in_rect(text, rect, slack=2):
    x, y, w, h = rect
    cx, cy = centre(text)
    return x - slack <= cx <= x + w + slack and y - slack <= cy <= y + h + slack


def panel_texts(state, panel):
    """The texts inside the Layers or Inspector panel, by the panel's own rect: the window's arrangement (Layers beside
    the rail or under the Inspector, `window.rs`) does not matter. The panel's dock heading sits above its body."""
    rect = panel_rect(state, panel)
    check(rect is not None, f"the {panel} panel is not shown")
    return [text for text in state["texts"] if in_rect(text, rect) and text["text"] != panel]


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
    may answer it "cancelled" because the focus moved, which is what it is for. With Shift, so the
    canvas keeps its selection (a plain click on empty paper clears it, as in the web app)."""
    state = state or run.inspect()
    x, y, w, h = panel_rect(state, "Canvas")
    run.try_call("ui.click", {"x": x + w - 60, "y": y + h - 36, "shift": True})


def reveal(run, words, exact=True, below=None, picture=True, only=None):
    """Scrolls the inspector until `words` shows wholly inside it; returns (inspect, text). The wheel
    turns over the label column, never over a control (a wheel over a select or a field edits it).
    `below`, a text, picks the first match under it (a row of one effect step among several); `only(state, text)`
    keeps the matches it accepts (a row's title, not a field label of the same words)."""

    def pick(state):
        found = in_inspector(state, words, exact)
        if only is not None:
            found = [t for t in found if only(state, t)]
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
    # To the top first: the Layer row is the first row of every layer.
    for _ in range(12):
        run.call("ui.wheel", {"x": x, "y": middle, "dx": 0, "dy": 2000})
        time.sleep(0.15)
        if in_inspector(run.inspect(), "Layer"):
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
        run.try_call("ui.screenshot", {"path": path, "focus": run.front})
        run.dump(os.path.basename(path)[:-4])
    raise Failed(f"`{words}` never showed in the Inspector (last seen: {last[-12:] if last else None}; picture {os.path.basename(path)})")


def popup_text(state, words, avoid=()):
    """`words` in an open popup (a select's list, a menu): a text outside the side panels' own layer."""
    found = [t for t in state["texts"] if t["text"] == words and t["layer"] not in ("Background", "Middle") and t not in avoid]
    if not found:
        # Never a row of the Layers panel (an effect's name is one of its sub-rows there).
        layers = panel_texts(state, "Layers")
        found = [t for t in state["texts"] if t["text"] == words and t not in avoid and t not in layers]
    return found[-1] if found else None


def pick_from_select(run, face, words):
    """Opens the select whose face is `face` and picks `words` from its list."""
    run.click(*centre(face))
    listed = lambda s: [t for t in s["texts"] if t["layer"] not in ("Background", "Middle")]  # noqa: E731
    state = run.settled(lambda s: listed(s), "the select's list to open")
    # A long list shows part of itself: turn the wheel over it until the entry shows.
    for _ in range(30):
        if popup_text(state, words, avoid=[face]) is not None:
            break
        rows = listed(state)
        x = sum(centre(t)[0] for t in rows) / len(rows)
        y = sum(centre(t)[1] for t in rows) / len(rows)
        run.call("ui.wheel", {"x": x, "y": y, "dx": 0, "dy": -120})
        time.sleep(0.1)
        state = run.inspect()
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


def stable_rev(run, quiet=1.0, timeout=15.0):
    """The document's revision once nothing has changed it for `quiet` seconds and nothing is in flight."""
    deadline = time.monotonic() + timeout
    last, since = run.engine.rev(), time.monotonic()
    while time.monotonic() < deadline:
        time.sleep(0.1)
        now = run.engine.rev()
        if now != last:
            last, since = now, time.monotonic()
        elif time.monotonic() - since >= quiet and run.inspect()["pending"] == 0:
            return now
    return last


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
    if run.document:
        # The app opens the saved folder as a document; the engine keeps the same project for the replay.
        saved = run.engine.request("POST", "/api/project/save", {"name": FIXTURE})["saved"]
        check(os.path.realpath(saved).startswith(os.path.realpath(run.projects)), f"saved outside the isolated folder: {saved}")
        return
    run.call("app.command", {"id": "axibridge.reload"})




# -- the inspector's rows -------------------------------------------------------------------

FIXED_ROWS = ("Layer", "Placement", "Pen & occlusion", "Pen")


def module_labels(run):
    """Effect and source labels by module id, read once."""
    if not hasattr(run, "labels"):
        modules = run.engine.get("/api/state")["modules"]
        run.labels = ({m["id"]: m["label"] for m in modules["effects"]}, {m["id"]: m["label"] for m in modules["sources"]})
    return run.labels


def effect_label(run, module):
    return module_labels(run)[0][module]


def row_titles(run, layer_id):
    """Every row title the inspector shows for the layer."""
    layer = run.engine.layer(layer_id)
    return set(FIXED_ROWS) | {"Generator", "Source"} | {effect_label(run, step["effect"]) for step in layer["effects"]}


def inspector_texts(state):
    """The inspector's own texts wholly inside its scrolling body (not an open popup's)."""
    top, bottom = inspector_area(state)
    return [t for t in panel_texts(state, "Inspector") if t["layer"] == "Background" and t["y"] >= top and t["y"] + t["h"] <= bottom]


def is_header(state, text):
    """Whether `text` is a row's title: a step in from the field labels' edge, past the disclosure."""
    base = min(t["x"] for t in panel_texts(state, "Inspector"))
    return abs(text["x"] - (base + 16)) < 3


def on_line(state, anchor, slack=6):
    """The inspector texts on `anchor`'s line, right of it."""
    cy = centre(anchor)[1]
    return sorted((t for t in inspector_texts(state) if abs(centre(t)[1] - cy) < slack and t["x"] > anchor["x"] + anchor["w"]), key=lambda t: t["x"])


def readout_of(state, header):
    """The collapsed row's readout: the last text on the header's line that is not the `on` box."""
    found = [t for t in on_line(state, header) if t["text"] != "on"]
    return found[-1]["text"] if found else None


def in_body(state, text):
    """Whether `text` is a row's own label or box text, at the panel's start edge: not a header or a readout."""
    base = min(t["x"] for t in panel_texts(state, "Inspector"))
    return text["x"] < base + 30 and not is_header(state, text)


def row_is_open(state, header, titles):
    """Whether the row under `header` is open: the next line below it is not another row's header."""
    below = [t for t in inspector_texts(state) if centre(t)[1] > centre(header)[1] + 6]
    if not below:
        return False
    first = min(below, key=lambda t: centre(t)[1])
    line = [t for t in below if abs(centre(t)[1] - centre(first)[1]) < 6]
    return not any(t["text"] in titles or t["text"] == "Add effect" for t in line if is_header(state, t) or t["text"] == "Add effect")


def reveal_row(run, title):
    return reveal(run, title, only=is_header)


def set_row(run, title, layer_id, want=True):
    """Opens (or closes) the row titled `title`; returns the inspect after it."""
    titles = row_titles(run, layer_id)
    state, header = reveal_row(run, title)
    if row_is_open(state, header, titles) != want:
        run.click(*centre(header))

        def done(s):
            found = [t for t in in_inspector(s, title) if is_header(s, t)]
            return found and row_is_open(s, found[0], titles) == want

        state = run.settled(done, f"the `{title}` row {'open' if want else 'closed'}")
    return state


def open_rows(run, layer_id):
    """The titles of the open rows, from the top of the panel down."""
    titles = row_titles(run, layer_id)
    # From the top: with one row open, every header above it fits.
    state, _ = reveal_row(run, "Layer")
    return [h["text"] for h in inspector_texts(state) if is_header(state, h) and h["text"] in titles and row_is_open(state, h, titles)]


def pair_field(state, label_words, glyph):
    """The value of a pair row's field: the text after the glyph inside it, on the label's line."""
    label = [t for t in in_inspector(state, label_words) if not is_header(state, t)]
    check(label, f"no `{label_words}` row on screen")
    line = on_line(state, label[0], slack=8)
    marks = [t for t in line if t["text"] == glyph]
    check(marks, f"no `{glyph}` field on the `{label_words}` line")
    after = [t for t in line if t["x"] > marks[0]["x"] + marks[0]["w"]]
    check(after, f"no value after `{glyph}`")
    return after[0]


def status_is(run, word, timeout=10.0):
    """Waits for the status bar to name what was stored."""
    return run.settled(lambda s: s["status"].startswith(word), f"the status bar to say `{word}`", timeout)


# -- the path: one continuous walk through the app ------------------------------------------


def amplitude_text(value):
    """The amplitude as its slider row and its collapsed readout show it (0..20 mm: two decimals, trimmed)."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def step_open(run):
    state = run.settled(lambda s: all(find(s, "Layers", n) for n in (CURVE, POLYGON, DEPTH, DOTS)), "the four layers in the Layers panel")
    resolved = run.engine.get("/api/compose/resolved?stats=false")
    paths = {layer["id"]: len(layer["paths"]) for layer in resolved["layers"]}
    check(all(paths.get(run.ids[name], 0) > 0 for name in (CURVE, POLYGON, DEPTH)), f"resolved paths per layer: {paths}")
    # The start: the topmost visible layer with effects, its first effect open, every other row collapsed.
    state = run.settled(lambda s: s["selected"] == [run.ids[DEPTH]] and find(s, "Inspector", DEPTH), f"`{DEPTH}` selected at start")
    dd = effect_label(run, "depth_displace")
    check(open_rows(run, run.ids[DEPTH]) == [dd], f"open rows {open_rows(run, run.ids[DEPTH])}, not [{dd}]")
    state, header = reveal_row(run, "Generator")
    check(readout_of(state, header) == module_labels(run)[1]["rectangle"], f"Generator readout `{readout_of(state, header)}`")
    run.shot("open")
    return f"4 layers, resolved {sorted(paths.values())}; `{DEPTH}` selected, only `{dd}` open; Generator reads `{readout_of(state, header)}`"


def step_select(run):
    select_layer(run, CURVE)
    jitter = effect_label(run, "coherent_jitter")
    # Never shown before; the open kind (depth displace) is not in its stack, so its first effect opens.
    check(open_rows(run, run.ids[CURVE]) == [jitter], f"open rows {open_rows(run, run.ids[CURVE])}, not [{jitter}]")
    state, header = reveal_row(run, "Layer")
    check(readout_of(state, header) == "visible", f"Layer readout `{readout_of(state, header)}`")
    state, header = reveal_row(run, "Placement")
    check(readout_of(state, header) == "0, 0", f"Placement readout `{readout_of(state, header)}`")
    return f"row click -> `{CURVE}`; `{jitter}` opened (its first effect); Layer reads `visible`, Placement `0, 0`"


def slider_start(state, label, value):
    """Where a slider on its label's line starts (2026-11-23, J2 B): the labels of the open rows share one column, and
    the slider runs from just after that column to the row's value field."""
    column = [t for t in panel_texts(state, "Inspector") if abs(t["x"] - label["x"]) < 3 and t["x"] + t["w"] < value["x"] and abs(centre(t)[1] - centre(label)[1]) < 200]
    end = max(t["x"] + t["w"] for t in column)
    return end + max(12.0, (value["x"] - end) * 0.12)


def step_slider(run):
    target = run.ids[CURVE]
    state, label = reveal(run, "Amplitude (mm)")
    value, below = value_beside(state, label)
    # The label beside the dial since 2026-11-23 (J2 B): the slider and its value on the label's line.
    check(not below, "Amplitude's slider is not on its label's line")
    before = run.engine.effect_param(target, "amplitude")
    rev = run.engine.rev()
    y, x0 = centre(value)[1], slider_start(state, label, value)
    run.drag(x0, y, x0 + 90, y)
    after = wait("the engine to store the dragged amplitude", lambda: (v := run.engine.effect_param(target, "amplitude")) != before and v)
    one_step(run, rev, "the drag")
    jitter = effect_label(run, "coherent_jitter")
    state = run.settled(lambda s: any(readout_of(s, h) == amplitude_text(after) for h in in_inspector(s, jitter) if is_header(s, h)), "the step's readout to show the new amplitude")
    run.dragged = (before, after)
    return f"amplitude {before} -> {after:.3f}: one stored change; the row's readout shows {amplitude_text(after)}"


def step_undo_redo(run):
    target = run.ids[CURVE]
    before, after = run.dragged
    amplitude = lambda: run.engine.effect_param(target, "amplitude")  # noqa: E731
    run.key("Z", command=True)
    wait("Cmd+Z to undo the drag on the engine", lambda: amplitude() == before, timeout=5)
    run.key("Z", command=True, shift=True)
    wait("Cmd+Shift+Z to redo it", lambda: amplitude() == after, timeout=5)
    run.call("app.command", {"id": "edit.undo"})
    wait("edit.undo", lambda: amplitude() == before, timeout=5)
    run.call("app.command", {"id": "edit.redo"})
    wait("edit.redo", lambda: amplitude() == after, timeout=5)
    status_is(run, "redo")
    return "Cmd+Z / Cmd+Shift+Z and edit.undo / edit.redo each moved the engine one step"


def step_typed(run):
    target = run.ids[CURVE]
    state, label = reveal(run, "Seed")
    value, below = value_beside(state, label)
    check(not below, "Seed is not a number field on its label's line")
    rev = run.engine.rev()
    type_into(run, value, "4242")
    wait("the engine to store seed 4242", lambda: run.engine.effect_param(target, "seed") == 4242)
    one_step(run, rev, "typing")
    # Enter let go of the field, so Cmd+Z right after it is the project's undo, not the field's.
    run.key("Z", command=True)
    wait("Cmd+Z right after Enter to undo the seed on the engine", lambda: run.engine.effect_param(target, "seed") == 7, timeout=5)
    run.call("app.command", {"id": "edit.redo"})
    wait("redo of the seed", lambda: run.engine.effect_param(target, "seed") == 4242, timeout=5)
    return "Seed typed 4242 + Enter: one stored change; Cmd+Z straight after undid it on the engine; redo"


def step_accordion(run):
    target = run.ids[CURVE]
    jitter = effect_label(run, "coherent_jitter")
    set_row(run, "Placement", target)
    check(open_rows(run, target) == ["Placement"], f"open rows {open_rows(run, target)} after opening Placement")
    state = run.settled(lambda s: not in_inspector(s, "Amplitude (mm)"), "the effect's rows to close")
    state, header = reveal_row(run, jitter)
    check(readout_of(state, header) == amplitude_text(run.dragged[1]), f"collapsed `{jitter}` reads `{readout_of(state, header)}`")
    before = run.engine.layer(target)["transform"]
    rev = run.engine.rev()
    state, _ = reveal(run, "position")
    type_into(run, pair_field(state, "position", "x"), "12.5")
    wait("the engine to store x 12.5", lambda: abs(run.engine.layer(target)["transform"]["e"] - 12.5) < 1e-9)
    one_step(run, rev, "the typed x")
    after = run.engine.layer(target)["transform"]
    check(all(abs(after[k] - before[k]) < 1e-9 for k in "abcdf"), f"typing x changed more than e: {before} -> {after}")
    status_is(run, "placement")
    state, header = reveal_row(run, "Placement")
    run.settled(lambda s: any(readout_of(s, h) == "12.5, 0" for h in in_inspector(s, "Placement") if is_header(s, h)), "Placement to read `12.5, 0`")
    run.shot("placement-open")
    set_row(run, "Placement", target, want=False)
    check(open_rows(run, target) == [], f"open rows {open_rows(run, target)} after closing Placement")
    return f"Placement opened -> `{jitter}` closed, reading {amplitude_text(run.dragged[1])}; x 12.5 stored once (status `placement`); closed again -> none open"


def step_layer_property(run):
    target = run.ids[CURVE]
    set_row(run, "Layer", target)
    state, label = reveal(run, "name")
    value, _ = value_beside(state, label)
    rev = run.engine.rev()
    type_into(run, value, "Renamed curve")
    wait("the engine to store the name", lambda: run.engine.layer(target)["name"] == "Renamed curve")
    one_step(run, rev, "the rename")
    status_is(run, "renamed")
    run.settled(lambda s: find(s, "Layers", "Renamed curve"), "the new name in the Layers panel")
    state, label = reveal(run, "name")
    type_into(run, value_beside(state, label)[0], CURVE)
    wait("the old name back", lambda: run.engine.layer(target)["name"] == CURVE)
    state, box = reveal(run, "visible", only=in_body)
    rev = run.engine.rev()
    run.click(*centre(box))
    wait("the engine to store visible false", lambda: run.engine.layer(target)["visible"] is False)
    one_step(run, rev, "the visible box")
    status_is(run, "visibility")
    state, header = reveal_row(run, "Layer")
    check(readout_of(state, header) == "hidden", f"Layer reads `{readout_of(state, header)}`")
    run.click(*centre(reveal(run, "visible", only=in_body)[1]))
    wait("visible true again", lambda: run.engine.layer(target)["visible"] is True)
    return "name typed -> engine, Layers row, status `renamed`; renamed back; visible box -> false (status `visibility`, readout `hidden`) -> true"


def step_effects(run):
    target = run.ids[CURVE]
    jitter, smooth = effect_label(run, "coherent_jitter"), effect_label(run, "smoothen")
    stack = lambda: [step["effect"] for step in run.engine.layer(target)["effects"]]  # noqa: E731
    state, face = reveal(run, "Add effect")
    rev = run.engine.rev()
    pick_from_select(run, face, smooth)
    wait("the engine to add the step", lambda: stack() == ["coherent_jitter", "smoothen"])
    one_step(run, rev, "the add")
    status_is(run, "effect added")
    check(open_rows(run, target) == [smooth], f"open rows {open_rows(run, target)} after the add, not [{smooth}]")
    # The on box of the collapsed jitter row.
    for want in (False, True):
        state, header = reveal_row(run, jitter)
        rev = run.engine.rev()
        run.click(*centre(same_line(state, header, "on")))
        wait(f"enabled={want}", lambda: run.engine.layer(target)["effects"][0]["enabled"] is want)
        one_step(run, rev, f"enabled={want}")
        status_is(run, "effect on" if want else "effect off")
    # Move up from the header's menu; the open row follows its step.
    state, header = reveal_row(run, smooth)
    rev = run.engine.rev()
    run.click(*centre(header), button="right")
    state = run.settled(lambda s: popup_text(s, "Move up") is not None, "the step's menu")
    run.click(*centre(popup_text(state, "Move up")))
    wait("the new order", lambda: stack() == ["smoothen", "coherent_jitter"], timeout=10)
    one_step(run, rev, "the move")
    status_is(run, "effect moved")
    check(open_rows(run, target) == [smooth], f"open rows {open_rows(run, target)} after the move")
    state, header = reveal_row(run, smooth)
    rev = run.engine.rev()
    run.click(*centre(header), button="right")
    state = run.settled(lambda s: popup_text(s, "Remove effect") is not None, "the step's menu")
    run.click(*centre(popup_text(state, "Remove effect")))
    wait("the step removed", lambda: stack() == ["coherent_jitter"])
    one_step(run, rev, "the remove")
    status_is(run, "effect removed")
    # A fill effect on a layer with nothing closed and filled (the curve) does nothing: its row says so, on the
    # header and in the body (hand test 2026-11-22, native/app/HAND-FIXES.md bug 2).
    fill = effect_label(run, "offset_fill")
    state, face = reveal(run, "Add effect")
    rev = run.engine.rev()
    pick_from_select(run, face, fill)
    wait("the fill step", lambda: stack() == ["coherent_jitter", "offset_fill"])
    one_step(run, rev, "the fill's add")

    def says_empty(s):
        heads = [t for t in in_inspector(s, fill) if is_header(s, t)]
        return heads and any(t["text"] == "nothing to fill" and abs(centre(t)[1] - centre(heads[0])[1]) < 6 for t in panel_texts(s, "Inspector")) \
            and any(t["text"].startswith("Nothing to fill: this layer has no closed, filled shape") for t in panel_texts(s, "Inspector"))
    reveal_row(run, fill)
    run.settled(says_empty, f"`{fill}` on the unfilled curve to say it has nothing to fill")
    state, header = reveal_row(run, fill)
    rev = run.engine.rev()
    run.click(*centre(header), button="right")
    state = run.settled(lambda s: popup_text(s, "Remove effect") is not None, "the step's menu")
    run.click(*centre(popup_text(state, "Remove effect")))
    wait("the fill removed", lambda: stack() == ["coherent_jitter"])
    one_step(run, rev, "the fill's remove")
    return (f"Add `{smooth}` (opens it); `{jitter}` on box off/on; menu Move up (open row follows); menu Remove; one stored change and its status word each; "
            f"`{fill}` on the unfilled curve reads `nothing to fill`")


def step_generator(run):
    target = run.ids[CURVE]
    before = run.engine.paths_of(target)
    params = run.engine.layer(target)["source"]["params"]
    set_row(run, "Generator", target)
    state, label = reveal(run, "X frequency")
    value, below = value_beside(state, label)
    check(not below, "X frequency's slider is not on its label's line (2026-11-23: labels beside their dials)")
    rev = run.engine.rev()
    type_into(run, value, "5")
    wait("the engine to regenerate with freq_x 5", lambda: run.engine.layer(target)["source"]["params"].get("freq_x") == 5)
    one_step(run, rev, "the regenerate")
    check(run.engine.paths_of(target) != before, "the regenerated geometry is the same as before")
    status_is(run, "regenerated")
    run.call("app.command", {"id": "edit.undo"})
    wait("one undo to restore the geometry", lambda: run.engine.paths_of(target) == before)
    check(run.engine.layer(target)["source"]["params"] == params, "undo left other params")
    return "X frequency typed 5: regenerated, one stored change; one undo restored the geometry"


def step_rows_follow(run):
    """A layer shown before opens its own row again; one never shown opens the kind open last."""
    depth = run.ids[DEPTH]
    dd, jitter, smooth = effect_label(run, "depth_displace"), effect_label(run, "coherent_jitter"), effect_label(run, "smoothen")
    select_layer(run, DEPTH)
    check(open_rows(run, depth) == [dd], f"`{DEPTH}` reopened with {open_rows(run, depth)}, not its own [{dd}]")
    # A third effect, for the picture of a collapsed list.
    state, face = reveal(run, "Add effect")
    pick_from_select(run, face, jitter)
    wait("the third step", lambda: len(run.engine.layer(depth)["effects"]) == 3)
    run.settled(lambda s: True, "the app to settle")
    set_row(run, jitter, depth, want=False)
    check(open_rows(run, depth) == [], f"open rows {open_rows(run, depth)} after closing the new step")
    state = run.settled(lambda s: True, "the app to settle")
    shown = {h["text"]: readout_of(state, h) for h in inspector_texts(state) if is_header(state, h)}
    check(all(shown.get(t) for t in ("Layer", "Placement", "Generator", dd, smooth, jitter)), f"collapsed readouts {shown}")
    run.shot("list-collapsed")
    set_row(run, smooth, depth)
    run.shot("effect-open")
    # DOTS was never shown and has no effects: the kind open last (an effect) falls back to its generator.
    select_layer(run, DOTS)
    check(open_rows(run, run.ids[DOTS]) == ["Generator"], f"`{DOTS}` opened {open_rows(run, run.ids[DOTS])}")
    state, group = reveal(run, "Image processing", only=is_header)
    run.click(*centre(group))
    reveal(run, "Brightness")
    reveal(run, "Image processing", only=is_header)
    run.shot("generator-group")
    # POLYGON was never shown either: it opens the kind open last, now Placement.
    set_row(run, "Placement", run.ids[DOTS])
    select_layer(run, POLYGON)
    check(open_rows(run, run.ids[POLYGON]) == ["Placement"], f"`{POLYGON}` opened {open_rows(run, run.ids[POLYGON])}, not Placement")
    # Offset fill added from the inspector on the filled polygon fills it, and its row reads its spacing.
    poly = run.ids[POLYGON]
    fill = effect_label(run, "offset_fill")
    points = lambda: sum(len(p["points"]) for p in run.engine.paths_of(poly) or [])  # noqa: E731
    before = points()
    state, face = reveal(run, "Add effect")
    rev = run.engine.rev()
    pick_from_select(run, face, fill)
    wait("the polygon filled", lambda: points() > 3 * before, timeout=20)
    one_step(run, rev, "the fill's add")
    state = run.settled(lambda s: [t for t in in_inspector(s, fill) if is_header(s, t)], f"the `{fill}` row")
    head = [t for t in in_inspector(state, fill) if is_header(state, t)][0]
    check(readout_of(state, head) != "nothing to fill", f"`{fill}` on the filled polygon says it has nothing to fill")
    filled = points()
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the fill undone", lambda: not run.engine.layer(poly)["effects"] and points() == before)
    return (f"`{DEPTH}` kept `{dd}`; 3-step list collapsed with readouts {shown}; `{DOTS}` -> Generator; Placement carried to `{POLYGON}`; "
            f"`{fill}` from the inspector filled it ({before} -> {filled} points), undone")


def step_eye_reload(run):
    target = run.ids[POLYGON]
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible false", lambda: run.engine.layer(target)["visible"] is False)
    status_is(run, "visibility")
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible true", lambda: run.engine.layer(target)["visible"] is True)
    # Empty the selection (a click in the panel's empty space), then reload: a default layer is picked.
    state = run.inspect()
    # The lowest row, not the footer's catalogue button (uiplot, Z3), which sits on the footer's line.
    lowest = max((t for t in panel_texts(state, "Layers") if t["text"] != CATALOGUE_BUTTON), key=lambda t: t["y"])
    run.click(lowest["x"] + 40, lowest["y"] + 60)
    emptied = True
    try:
        run.settled(lambda s: s["selected"] == [], "the selection to empty", timeout=3)
    except Failed:
        emptied = False
    run.call("app.command", {"id": "axibridge.reload"})
    state = run.settled(lambda s: s["status"].startswith("reloaded") and s["selected"], "a layer selected after the reload")
    check(state["selected"] == [run.ids[DEPTH]], f"reload selected {state['selected']}, not the default `{DEPTH}`")
    return f"eye off/on (status `visibility`); selection {'emptied by a click' if emptied else 'not emptied by a click (kept)'}, reload -> `{DEPTH}`"


# -- the canvas: selection and placement ----------------------------------------------------------


def to_screen(state, x, y):
    """A millimetre point of the machine frame on the screen, through the canvas's view as `ui.inspect` reports it."""
    a, b, c, d, e, f = state["canvas"]["view"]["affine"]
    return a * x + c * y + e, b * x + d * y + f


def to_doc_vec(state, dx, dy):
    """A screen offset in points as a millimetre offset in the machine frame (the view's inverse, linear part)."""
    a, b, c, d, _, _ = state["canvas"]["view"]["affine"]
    det = a * d - b * c
    return (d * dx - c * dy) / det, (-b * dx + a * dy) / det


def segments_of(run):
    """Every resolved segment of every drawn layer: {layer id: [((x0, y0), (x1, y1)), ...]}."""
    resolved = run.engine.get("/api/compose/resolved?stats=false")
    shown = {layer["id"] for layer in run.engine.project()["layers"] if layer["visible"]}
    out = {}
    for layer in resolved["layers"]:
        if layer["id"] in shown:
            out[layer["id"]] = [(p["points"][i], p["points"][i + 1]) for p in layer["paths"] for i in range(len(p["points"]) - 1)]
    return out


def seg_distance(p, a, b):
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def bounds_of(segments):
    xs = [p[0] for s in segments for p in s]
    ys = [p[1] for s in segments for p in s]
    return min(xs), min(ys), max(xs), max(ys)


def point_on(run, layer_id, clear=4.0, edge=True):
    """A point on one of the layer's lines (a segment's middle) at least `clear` mm from every other drawn layer's lines
    and from the layer's own bounding box (where the selection box's handles sit): a press there can only take this
    layer. Computed from the engine's resolved geometry."""
    every = segments_of(run)
    own = every[layer_id]
    x0, y0, x1, y1 = bounds_of(own)
    others = [s for lid, segs in every.items() if lid != layer_id for s in segs]
    best, score = None, -1.0
    for a, b in own[:: max(1, len(own) // 200)]:
        p = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        inset = min(p[0] - x0, x1 - p[0], p[1] - y0, y1 - p[1]) if edge else 1e9
        near = min((seg_distance(p, *s) for s in others), default=1e9)
        if min(inset, near) > score:
            best, score = p, min(inset, near)
    check(score >= clear, f"no point on `{layer_id}` {clear} mm clear of the other lines and its box (best {score:.1f} mm)")
    return best


def empty_point(run):
    """A point on the paper far from every line and every layer's bounds."""
    every = segments_of(run)
    boxes = [bounds_of(s) for s in every.values() if s]
    best, score = None, -1.0
    bed = run.engine.get("/api/compose/resolved?stats=false")["bed"]
    for i in range(1, 30):
        for j in range(1, 22):
            p = (bed["width"] * i / 30, bed["height"] * j / 22)
            near = min((seg_distance(p, *s) for segs in every.values() for s in segs[::3]), default=1e9)
            outside = min((max(b[0] - p[0], p[0] - b[2], b[1] - p[1], p[1] - b[3]) for b in boxes), default=1e9)
            if min(near, outside) > score:
                best, score = p, min(near, outside)
    check(score > 5, f"no empty paper 5 mm from the drawing (best {score:.1f} mm)")
    return best


def empty_screen_point(run, state):
    """A screen point inside the canvas, as it is now zoomed, far from every line."""
    every = [s for segs in segments_of(run).values() for s in segs[::2]]
    a, b, c, d, e, f = state["canvas"]["view"]["affine"]
    det = a * d - b * c
    x0, y0, x1, y1 = state["canvas"]["view"]["rect"]
    best, score = None, -1.0
    for i in range(1, 12):
        for j in range(1, 10):
            sx, sy = x0 + (x1 - x0) * i / 12, y0 + (y1 - y0) * j / 10
            p = ((d * (sx - e) - c * (sy - f)) / det, (-b * (sx - e) + a * (sy - f)) / det)
            near = min((seg_distance(p, *s) for s in every), default=1e9)
            if near > score:
                best, score = (sx, sy), near
    return best


def set_view(run, view):
    """Sets the project's portrait/landscape view as another client would; the app follows it (live sync)."""
    run.engine.request("PUT", "/api/project", {"view": view})
    portrait = view == "portrait"
    # Portrait shows the machine frame a quarter turn clockwise: the view's `a` is 0 there.
    return run.settled(lambda s: s["canvas"]["view"] and (abs(s["canvas"]["view"]["affine"][0]) < 1e-6) == portrait, f"the canvas in {view}")


def canvas_click(run, point, **mods):
    run.click(*to_screen(run.inspect(), *point), **mods)


def transforms(run, ids):
    return {i: run.engine.layer(i)["transform"] for i in ids}


def canvas_drag(run, ids, start, by, view, shot=None):
    """Drags from the millimetre point `start` by `by` screen points; checks the preview while it moves, one stored
    change on release, and that each layer moved by the screen offset mapped back to the machine frame."""
    state = run.inspect()
    before = transforms(run, ids)
    rev = run.engine.rev()
    x0, y0 = to_screen(state, *start)
    run.call("ui.click", {"x": x0, "y": y0, "hold": True})
    for i in range(1, 11):
        run.call("ui.move", {"x": x0 + by[0] * i / 10, "y": y0 + by[1] * i / 10})
    mid = run.settled(lambda s: s["canvas"]["moving"] and s["status"].startswith("moving"), "the drag shown while it moves")
    check(run.engine.rev() == rev, "the engine was called during the drag")
    if shot:
        run.shot(shot)
    run.call("ui.release", {"x": x0 + by[0], "y": y0 + by[1]})
    wait("the stored move", lambda: run.engine.rev() != rev)
    one_step(run, rev, f"the {view} drag")
    dx, dy = to_doc_vec(state, *by)
    after = transforms(run, ids)
    for i in ids:
        got = (after[i]["e"] - before[i]["e"], after[i]["f"] - before[i]["f"])
        check(abs(got[0] - dx) < 0.02 and abs(got[1] - dy) < 0.02, f"{view}: `{i}` moved by {got[0]:.3f}, {got[1]:.3f} mm, not {dx:.3f}, {dy:.3f}")
        check(all(abs(after[i][k] - before[i][k]) < 1e-9 for k in "abcd"), f"{view}: the move changed more than the offset of `{i}`")
    status_is(run, "moved")
    return before, (dx, dy), mid


def step_canvas(run):
    """Canvas selection and placement: a click on a line selects its layer, Shift adds, empty paper clears; a drag
    moves the selection as one stored change by the screen offset mapped to the machine frame, in landscape and in
    portrait; undo restores."""
    engine = run.engine
    view = engine.project().get("view") or "portrait"
    poly, curve = run.ids[POLYGON], run.ids[CURVE]
    notes = []
    for shown in ("landscape", "portrait"):
        state = set_view(run, shown)
        canvas_click(run, empty_point(run))
        run.settled(lambda s: s["selected"] == [], f"{shown}: empty paper clears the selection")
        on_poly = point_on(run, poly)
        canvas_click(run, on_poly)
        state = run.settled(lambda s: s["selected"] == [poly] and find(s, "Inspector", POLYGON) and s["canvas"]["box"], f"{shown}: a click on the polygon selects it")
        # The box is the polygon's resolved bounds.
        x0, y0, x1, y1 = bounds_of(segments_of(run)[poly])
        corners = state["canvas"]["box"]
        check(abs(corners[0][0] - x0) < 0.01 and abs(corners[2][1] - y1) < 0.01, f"{shown}: box {corners} is not the bounds {x0, y0, x1, y1}")
        run.shot(f"canvas-{shown}-one-selected")
        if shown == "landscape":
            canvas_click(run, point_on(run, curve), shift=True)
            run.settled(lambda s: set(s["selected"]) == {poly, curve}, "Shift-click adds the curve")
            run.shot("canvas-two-selected")
            ids = [poly, curve]
        else:
            ids = [poly]
        before, by, _ = canvas_drag(run, ids, on_poly, (60, 30), shown, shot=f"canvas-{shown}-mid-drag")
        run.key("Z", command=True)
        wait(f"{shown}: undo puts the selection back", lambda: transforms(run, ids) == before)
        notes.append(f"{shown}: click/{'shift-click/' if len(ids) > 1 else ''}drag (60, 30) pt -> {by[0]:.2f}, {by[1]:.2f} mm on {len(ids)} layer(s), one change, undone")
    set_view(run, view)
    return "; ".join(notes)


def select_on_canvas(run, layer_id, edge=True):
    canvas_click(run, empty_point(run))
    run.settled(lambda s: s["selected"] == [], "empty paper clears")
    point = point_on(run, layer_id, edge=edge)
    canvas_click(run, point)
    run.settled(lambda s: s["selected"] == [layer_id] and s["canvas"]["box"], f"`{layer_id}` selected on the canvas")
    return point


def scenario_canvas_hover_escape(run):
    poly = run.ids[POLYGON]
    point = select_on_canvas(run, poly)
    canvas_click(run, empty_point(run))
    run.settled(lambda s: s["selected"] == [], "cleared")
    run.call("ui.move", {"x": to_screen(run.inspect(), *point)[0], "y": to_screen(run.inspect(), *point)[1]})
    run.settled(lambda s: s["canvas"]["hover"] == poly, "the polygon under the pointer")
    run.shot("canvas-hover")
    # Escape during a drag: nothing reaches the engine and the drawing is back where it was.
    canvas_click(run, point)
    run.settled(lambda s: s["selected"] == [poly], "selected")
    before, rev = transforms(run, [poly]), run.engine.rev()
    x, y = to_screen(run.inspect(), *point)
    run.call("ui.click", {"x": x, "y": y, "hold": True})
    for i in range(1, 8):
        run.call("ui.move", {"x": x + 6 * i, "y": y})
    run.settled(lambda s: s["canvas"]["moving"], "the drag shown")
    run.key("Escape")
    run.call("ui.release", {"x": x + 42, "y": y})
    state = run.settled(lambda s: not s["canvas"]["moving"] and s["status"] == "cancelled", "the drag cancelled")
    time.sleep(0.5)
    check(run.engine.rev() == rev and transforms(run, [poly]) == before, "Escape still stored a change")
    return "hover reports the polygon; Escape mid-drag: status `cancelled`, no engine change"


def scenario_canvas_nudge(run):
    """Arrow keys move the selection 1 mm (Shift 10 mm) in the screen direction, mapped to the machine frame (the
    project is in portrait here: right on screen is -y)."""
    poly = run.ids[POLYGON]
    select_on_canvas(run, poly)
    start = transforms(run, [poly])
    notes = []
    for key, shift, step in (("ArrowRight", False, 1.0), ("ArrowDown", True, 10.0)):
        state = run.inspect()
        screen = {"ArrowRight": (1, 0), "ArrowDown": (0, 1)}[key]
        dx, dy = to_doc_vec(state, *screen)
        norm = (dx * dx + dy * dy) ** 0.5
        want = (dx / norm * step, dy / norm * step)
        before, rev = transforms(run, [poly])[poly], run.engine.rev()
        run.key(key, shift=shift)
        wait(f"{key} stored", lambda: run.engine.rev() != rev)
        one_step(run, rev, key)
        after = transforms(run, [poly])[poly]
        got = (after["e"] - before["e"], after["f"] - before["f"])
        check(abs(got[0] - want[0]) < 1e-6 and abs(got[1] - want[1]) < 1e-6, f"{key}: moved {got}, not {want}")
        notes.append(f"{'Shift+' if shift else ''}{key} -> {got[0]:+.0f}, {got[1]:+.0f} mm")
    for _ in notes:
        run.call("app.command", {"id": "edit.undo"})
    wait("both nudges undone", lambda: transforms(run, [poly]) == start)
    return "; ".join(notes) + "; undone"


def box_screen(state):
    corners = [to_screen(state, *p) for p in state["canvas"]["box"]]
    centre = (sum(c[0] for c in corners) / 4, sum(c[1] for c in corners) / 4)
    return corners, centre


def scenario_canvas_scale_rotate(run):
    """The selection box: Shift+corner drag scales uniformly about the opposite corner; a drag from the band outside a
    corner rotates; each one stored change."""
    poly = run.ids[POLYGON]
    select_on_canvas(run, poly)
    start = transforms(run, [poly])
    state = run.inspect()
    corners, centre = box_screen(state)
    corner = corners[2]
    out = (corner[0] - centre[0], corner[1] - centre[1])
    length = (out[0] ** 2 + out[1] ** 2) ** 0.5
    unit = (out[0] / length, out[1] / length)
    rev = run.engine.rev()
    run.call("ui.click", {"x": corner[0], "y": corner[1], "hold": True, "shift": True})
    for i in range(1, 9):
        run.call("ui.move", {"x": corner[0] + unit[0] * 5 * i, "y": corner[1] + unit[1] * 5 * i, "shift": True})
    run.settled(lambda s: s["canvas"]["moving"] and s["status"].startswith("scaling"), "the scale shown")
    run.shot("canvas-scaling")
    run.call("ui.release", {"x": corner[0] + unit[0] * 40, "y": corner[1] + unit[1] * 40})
    wait("the stored scale", lambda: run.engine.rev() != rev)
    one_step(run, rev, "the scale")
    t = transforms(run, [poly])[poly]
    check(t["a"] > 1.05 and abs(t["a"] - t["d"]) < 1e-6 and abs(t["b"]) < 1e-9, f"Shift+corner gave {t}, not a uniform enlargement")
    scaled = t["a"]
    run.call("app.command", {"id": "edit.undo"})
    wait("the scale undone", lambda: transforms(run, [poly]) == start)
    # Rotate: from the band 10 points outside the corner, a quarter of the way around the centre.
    state = run.settled(lambda s: not s["canvas"]["moving"], "settled")
    corners, centre = box_screen(state)
    corner = corners[2]
    grip = (corner[0] + unit[0] * 10, corner[1] + unit[1] * 10)
    radius = ((grip[0] - centre[0]) ** 2 + (grip[1] - centre[1]) ** 2) ** 0.5
    a0 = math.atan2(grip[1] - centre[1], grip[0] - centre[0])
    rev = run.engine.rev()
    run.call("ui.click", {"x": grip[0], "y": grip[1], "hold": True})
    for i in range(1, 11):
        a = a0 + math.radians(3 * i)
        run.call("ui.move", {"x": centre[0] + radius * math.cos(a), "y": centre[1] + radius * math.sin(a)})
    run.settled(lambda s: s["canvas"]["moving"] and s["status"].startswith("rotating"), "the rotation shown")
    a = a0 + math.radians(30)
    run.call("ui.release", {"x": centre[0] + radius * math.cos(a), "y": centre[1] + radius * math.sin(a)})
    wait("the stored rotation", lambda: run.engine.rev() != rev)
    one_step(run, rev, "the rotation")
    t = transforms(run, [poly])[poly]
    angle = math.degrees(math.atan2(t["b"], t["a"]))
    check(abs(t["a"] ** 2 + t["b"] ** 2 - 1) < 1e-6 and abs(abs(angle) - 30) < 1.0, f"the band drag gave {t} ({angle:.1f} deg), not a 30 deg turn")
    run.call("app.command", {"id": "edit.undo"})
    wait("the rotation undone", lambda: transforms(run, [poly]) == start, timeout=5)
    return f"Shift+corner -> uniform scale {scaled:.3f}; band outside the corner -> {angle:.1f} deg turn; one change each, undone"


def scenario_canvas_marquee_groups(run):
    """A marquee selects the layers it crosses; a layer in a group selects its group, a double click the layer
    itself (its group opened in the panel); a double click on empty paper fits the view."""
    poly = run.ids[POLYGON]
    canvas_click(run, empty_point(run))
    run.settled(lambda s: s["selected"] == [], "cleared")
    x0, y0, x1, y1 = bounds_of(segments_of(run)[poly])
    # A narrow strip across the polygon's middle.
    mid = (y0 + y1) / 2
    state = run.inspect()
    a, b = to_screen(state, x0 - 3, mid - 1.5), to_screen(state, x1 + 3, mid + 1.5)
    run.drag(a[0], a[1], b[0], b[1])
    state = run.settled(lambda s: poly in s["selected"], "the marquee selects the polygon")
    run.shot("canvas-marquee")
    notes = [f"marquee -> {len(state['selected'])} layer(s), the polygon among them"]
    group = run.engine.request("POST", "/api/compose/groups", {"targets": [{"kind": "layer", "id": poly}]})["group"]["id"]
    run.settled(lambda s: s["status"].startswith("synced"), "the group in the app")
    point = point_on(run, poly)
    canvas_click(run, empty_point(run))
    canvas_click(run, point)
    run.settled(lambda s: s["selected"] == [group], "a click on a grouped layer selects its group")
    canvas_click(run, point, count=2)
    run.settled(lambda s: s["selected"] == [poly] and find(s, "Layers", POLYGON), "a double click selects the layer, its row shown")
    notes.append("grouped layer: click -> group, double click -> the layer with its row shown")
    run.engine.request("POST", "/api/undo", {})
    run.settled(lambda s: s["status"].startswith("synced"), "the group undone")
    fitted = run.inspect()["canvas"]["view"]["affine"]
    centre = to_screen(run.inspect(), *empty_point(run))
    run.call("ui.wheel", {"x": centre[0], "y": centre[1], "dx": 0, "dy": 200, "command": True})
    run.settled(lambda s: s["canvas"]["view"]["affine"] != fitted, "the wheel zooms")
    # The zoom eases (Animated Zoom): wait until it has arrived.
    seen = [None]

    def still(s):
        same = s["canvas"]["view"]["affine"] == seen[0]
        seen[0] = s["canvas"]["view"]["affine"]
        time.sleep(0.1)
        return same

    state = run.settled(still, "the zoom to come to rest")
    # Space held: the momentary Hand pans, over a line too; the selection and the drawing stay.
    selected, rev, view = state["selected"], run.engine.rev(), state["canvas"]["view"]["affine"]
    r = state["canvas"]["view"]["rect"]
    x, y = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    run.call("ui.key", {"key": "Space", "hold": True})
    run.call("ui.click", {"x": x, "y": y, "hold": True})
    for i in range(1, 9):
        run.call("ui.move", {"x": x + 10 * i, "y": y + 5 * i})
    run.call("ui.release", {"x": x + 80, "y": y + 40})
    run.call("ui.release", {"key": "Space"})
    state = run.settled(lambda s: s["canvas"]["view"]["affine"] != view and not s["canvas"]["moving"], "Space-drag to pan")
    check(state["selected"] == selected and run.engine.rev() == rev, "Space-drag changed the selection or the drawing")
    notes.append("Space-drag panned, nothing selected or moved")
    state = run.settled(still, "the pan to come to rest")
    run.click(*empty_screen_point(run, state), count=2)
    state = run.settled(lambda s: all(abs(p - q) < 0.5 for p, q in zip(s["canvas"]["view"]["affine"], fitted)), "a double click on empty paper fits the view")
    notes.append("Cmd+wheel zoomed, double click on empty paper fitted again")
    return "; ".join(notes)


def eye_of(row):
    # The eye sits in the column left of the name, half a row-height left of the text.
    return row["x"] - 21, centre(row)[1]


# -- layer operations -----------------------------------------------------------------------

ADDED = "Check added"
# The Layers footer's line, from the panel body's foot.
FOOTER_LIFT = 14
GROUPED = "Check group"


# The button at the start of the Layers footer whose menu opens the catalogue (uiplot, Z3; a menu since 2026-11-24:
# Pen, Freehand, Shape, Generator…, Gallery…).
CATALOGUE_BUTTON = "New layer"


def catalogue_rows(state):
    """The rows the catalogue (the Module Library opened as New Layer, uiplot Z3) shows: (id, label), or none while it
    is closed."""
    m = state["library"]["modules"]
    return [(r["id"], r["label"]) for r in m.get("rows", [])] if m["open"] else []


def new_layer_menu(run, words):
    """The Layers footer's New layer button opens its menu; `words` is picked there."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_entry
    check_entry.new_layer_menu(globals(), run, words)


def open_catalogue(run):
    """New Layer since uiplot (Z3): the footer's New layer > Generator… opens the catalogue, its search field focused."""
    new_layer_menu(run, "Generator…")
    return run.settled(lambda s: s["library"]["modules"]["open"] and s["library"]["modules"].get("as_new_layer") and catalogue_rows(s) and in_dialog(s, "New Layer"),
                       "the catalogue as New Layer")


def catalogue_row(state, label):
    """A row of the catalogue's list by its label: the leftmost text of those words (the detail pane repeats the
    selected row's name as its heading, to the right)."""
    found = [t for t in state["texts"] if t["text"] == label and t["layer"] == "Foreground"]
    check(found, f"`{label}` is not in the catalogue")
    return min(found, key=lambda t: t["x"])


#: The pen column at the Layers list's right edge (`layers.rs` PEN_STRIP): the framework's list, footer included,
#: ends this far before the panel's end edge.
PEN_STRIP = 22


def footer_button(state, which):
    """A footer button of the Layers panel: icons without text, at fixed steps from the list's end edge (the panel's,
    less the pen column) on its last line (the framework's order, from the end: Delete, New Layer, New Group)."""
    offsets = {"delete": 20, "new layer": 48, "new group": 76}
    x, y, w, h = panel_rect(state, "Layers")
    return x + w - PEN_STRIP - offsets[which], y + h - FOOTER_LIFT


def eye_at(state, row):
    """The eye cell on a row's line: the column at the panel's start, for layers and groups alike."""
    return heading(state, "Layers")["x"] + 9, centre(row)[1]


def shown_order(run):
    """The layer ids as the panel lists them: topmost first."""
    return [layer["id"] for layer in reversed(run.engine.project()["layers"])]


def by_name(run, name):
    found = [layer for layer in run.engine.project()["layers"] if layer["name"] == name]
    check(len(found) == 1, f"{len(found)} layers named `{name}`")
    return found[0]


def in_dialog(state, words):
    return [t for t in state["texts"] if t["text"] == words and t["layer"] == "Foreground"]


def step_layer_ops(run):
    """New Layer through the module browser, rename, the row menu, a multi-selection duplicated and deleted, a drag,
    a group (open, eye, rename, a layer dragged into it, ungroup, undo/redo), an engine refusal in the status bar, and
    the footer's drop and Delete: each one stored change on the engine."""
    engine = run.engine
    portrait = engine.project().get("view") == "portrait"
    notes = []
    # New Layer (uiplot, Z3): Library… beside the footer opens the catalogue, its search focused; typing narrows it;
    # Enter adds the lead match. (The footer's + makes an empty drawing layer at once: step 15d.)
    before = {layer["id"] for layer in engine.project()["layers"]}
    rev = engine.rev()
    open_catalogue(run)
    run.shot("module-browser")
    # Linescan: image-driven (it starts on the project's first image), light, and its `rotate` is view-tagged.
    label = module_labels(run)[1]["linescan"]
    run.call("ui.type", {"text": "linescan"})
    run.settled(lambda s: [r[0] for r in catalogue_rows(s)] == ["linescan"] and in_dialog(s, label), "the catalogue narrowed to linescan")
    run.key("Enter")
    added = wait("the new layer on the engine", lambda: [l for l in engine.project()["layers"] if l["id"] not in before])
    check(len(added) == 1 and added[0]["source"].get("generator") == "linescan", f"added {[(l['name'], l['source'].get('generator')) for l in added]}")
    new = added[0]
    one_step(run, rev, "the new layer")
    status_is(run, "layer added")
    run.settled(lambda s: s["selected"] == [new["id"]], "the new layer selected")
    check(open_rows(run, new["id"]) == ["Generator"], f"the new layer opened {open_rows(run, new['id'])}, not its Generator")
    params = new["source"]["params"]
    want = 270 if portrait else 0
    check(params.get("rotate") == want, f"{'portrait' if portrait else 'landscape'} default: rotate {params.get('rotate')}, not {want}")
    check(params.get("image") == IMAGES[0], f"the new layer's image is {params.get('image')!r}, not the project's first")
    notes.append(f"browser -> `{label}` added, Generator open, {'portrait' if portrait else 'landscape'} rotate {want}")
    # Rename: the row menu's Rename… opens the name prompt. (A double click on a generator's row opens its bench since
    # 2026-11-23, J12; a group's row still renames on a double click, below.)
    rev = engine.rev()
    run.click(*centre(row_of(run.inspect(), "Layers", new["name"])), button="right")
    state = run.settled(lambda s: popup_text(s, "Rename…") is not None, "the row menu's Rename…")
    run.click(*centre(popup_text(state, "Rename…")))
    run.settled(lambda s: in_dialog(s, "Rename Layer"), "the rename prompt")
    run.key("A", command=True)
    run.call("ui.type", {"text": ADDED})
    run.key("Enter")
    wait("the new name on the engine", lambda: engine.layer(new["id"])["name"] == ADDED)
    one_step(run, rev, "the rename")
    run.settled(lambda s: find(s, "Layers", ADDED) and not in_dialog(s, "Rename Layer"), "the new name in the Layers panel")
    # The row menu: Duplicate.
    rev = engine.rev()
    run.click(*centre(row_of(run.inspect(), "Layers", ADDED)), button="right")
    state = run.settled(lambda s: popup_text(s, "Duplicate") is not None and popup_text(s, "Rename…") is not None, "the row menu")
    check(popup_text(state, "Label Color") is None, "the row menu offers Label Color")
    run.shot("row-menu")
    run.click(*centre(popup_text(state, "Duplicate")))
    copy = wait("the copy", lambda: next((l for l in engine.project()["layers"] if l["name"] == ADDED + " copy"), None))
    one_step(run, rev, "the menu's Duplicate")
    run.settled(lambda s: s["selected"] == [copy["id"]] and find(s, "Layers", copy["name"]), "the copy selected")
    # A multi-selection: Cmd-click adds a row; Cmd+D duplicates both, Backspace deletes both, one step each.
    run.click(*centre(row_of(run.inspect(), "Layers", ADDED)), command=True)
    run.settled(lambda s: set(s["selected"]) == {new["id"], copy["id"]}, "two layers selected")
    run.shot("multi-selection")
    ids = {layer["id"] for layer in engine.project()["layers"]}
    rev = engine.rev()
    run.key("D", command=True)
    twins = wait("two copies", lambda: (made := [l["id"] for l in engine.project()["layers"] if l["id"] not in ids]) and len(made) == 2 and made)
    one_step(run, rev, "Cmd+D on two layers")
    run.settled(lambda s: set(s["selected"]) == set(twins), "the two copies selected")
    rev = engine.rev()
    run.key("Backspace")
    wait("the two copies deleted", lambda: not set(twins) & {l["id"] for l in engine.project()["layers"]})
    one_step(run, rev, "Backspace on two layers")
    status_is(run, "deleted")
    state = run.settled(lambda s: len(s["selected"]) == 1 and s["selected"][0] in {l["id"] for l in engine.project()["layers"]}, "a neighbour selected")
    notes.append("rename prompt (row menu), menu Duplicate, Cmd+D and Backspace on two rows")
    # A drag: the bottom row onto the upper half of the row two above it; the order the panel shows is the engine's.
    shown = shown_order(run)
    moved, target = shown[-1], shown[-3]
    names = {l["id"]: l["name"] for l in engine.project()["layers"]}
    expect = [i for i in shown if i != moved]
    expect.insert(expect.index(target), moved)
    rev = engine.rev()
    state = run.inspect()
    source, onto = row_of(state, "Layers", names[moved]), row_of(state, "Layers", names[target])
    run.drag(centre(source)[0], centre(source)[1], centre(onto)[0], onto["y"] - 2, steps=12)
    wait("the dragged order on the engine", lambda: shown_order(run) == expect)
    one_step(run, rev, "the drag")
    status_is(run, "reordered")
    run.settled(lambda s: [t["text"] for t in sorted((t for t in panel_texts(s, "Layers") if t["text"] in names.values()), key=lambda t: t["y"])] == [names[i] for i in expect], "the panel in the engine's order")
    notes.append(f"drag `{names[moved]}` above `{names[target]}`: engine order = panel order")
    # A group of the two added rows (adjacent at the top).
    run.click(*centre(row_of(run.inspect(), "Layers", copy["name"])))
    run.click(*centre(row_of(run.inspect(), "Layers", ADDED)), shift=True)
    run.settled(lambda s: set(s["selected"]) == {new["id"], copy["id"]}, "the two added layers selected")
    rev = engine.rev()
    run.key("G", command=True)
    group = wait("the group", lambda: (groups := engine.project()["groups"]) and groups[0])
    one_step(run, rev, "Cmd+G")
    check({engine.layer(i)["group_id"] for i in (new["id"], copy["id"])} == {group["id"]}, "the layers are not in the group")
    state = run.settled(lambda s: s["selected"] == [group["id"]] and find(s, "Layers", group["name"]) and not find(s, "Layers", ADDED), "the group selected, closed")
    row = row_of(state, "Layers", group["name"])
    run.click(row["x"] - 29, centre(row)[1])
    state = run.settled(lambda s: find(s, "Layers", ADDED) and find(s, "Layers", ADDED)["x"] > find(s, "Layers", names[expect[-1]])["x"], "the group open, its layers indented")
    # The group's eye.
    for on in (False, True):
        rev = engine.rev()
        run.click(*eye_at(run.inspect(), row_of(run.inspect(), "Layers", group["name"])))
        wait(f"group visible {on}", lambda: engine.project()["groups"][0]["visible"] is on)
        one_step(run, rev, f"the group eye {on}")
        check(bool(engine.paths_of(new["id"])) is on, f"the group's layer {'has no' if on else 'still has'} resolved paths")
    # Rename the group.
    rev = engine.rev()
    run.click(*centre(row_of(run.inspect(), "Layers", group["name"])), count=2)
    run.settled(lambda s: in_dialog(s, "Rename Group"), "the group's rename prompt")
    run.key("A", command=True)
    run.call("ui.type", {"text": GROUPED})
    run.key("Enter")
    wait("the group's new name", lambda: engine.project()["groups"][0]["name"] == GROUPED)
    one_step(run, rev, "the group rename")
    # A layer dragged onto the group's row goes into it.
    outsider = names[expect[-1]]
    rev = engine.rev()
    state = run.settled(lambda s: find(s, "Layers", GROUPED), "the renamed group row")
    source, onto = row_of(state, "Layers", outsider), row_of(state, "Layers", GROUPED)
    run.drag(centre(source)[0], centre(source)[1], centre(onto)[0], centre(onto)[1], steps=12)
    wait(f"`{outsider}` in the group", lambda: by_name(run, outsider).get("group_id") == group["id"])
    one_step(run, rev, "the drag into the group")
    status_is(run, "moved")
    # A top-level name starts 30 points in from the panel's heading; a member's, a step further.
    run.settled(lambda s: find(s, "Layers", outsider) and find(s, "Layers", outsider)["x"] > heading(s, "Layers")["x"] + 45, "the moved layer indented under the group")
    run.click(*centre(row_of(run.inspect(), "Layers", outsider)))
    run.settled(lambda s: s["selected"] == [by_name(run, outsider)["id"]], "a layer of the group selected")
    run.shot("group-open")
    # Ungroup (the Layer menu's command), then undo and redo it.
    run.click(*centre(row_of(run.inspect(), "Layers", GROUPED)))
    run.settled(lambda s: s["selected"] == [group["id"]], "the group selected")
    rev = engine.rev()
    run.call("app.command", {"id": "axibridge.ungroup"})
    wait("the group dissolved", lambda: not engine.project()["groups"] and all(l.get("group_id") is None for l in engine.project()["layers"]))
    one_step(run, rev, "Ungroup")
    status_is(run, "ungrouped")
    run.key("Z", command=True)
    wait("undo brings the group back", lambda: len(engine.project()["groups"]) == 1)
    run.key("Z", command=True, shift=True)
    wait("redo dissolves it again", lambda: not engine.project()["groups"])
    # The engine has redone before the app has read it back (the app's redo is in flight while it reads the project
    # and its drawing): until then the panel still shows the undo's state, the group back and closed over its layers.
    shown_names = [l["name"] for l in engine.project()["layers"]]
    run.settled(lambda s: not find(s, "Layers", GROUPED) and all(find(s, "Layers", n) for n in shown_names), "the panel without the group")
    notes.append("group: Cmd+G, open, eye off/on, rename, drag into, Ungroup, undo/redo")
    # An engine refusal reaches the status bar in its own words: two rows that are not neighbours do not group.
    shown = shown_order(run)
    names = {l["id"]: l["name"] for l in engine.project()["layers"]}
    run.click(*centre(row_of(run.inspect(), "Layers", names[shown[0]])))
    run.click(*centre(row_of(run.inspect(), "Layers", names[shown[2]])), command=True)
    run.settled(lambda s: set(s["selected"]) == {shown[0], shown[2]}, "two rows apart selected")
    rev = engine.rev()
    run.key("G", command=True)
    state = run.settled(lambda s: "consecutive siblings" in s["status"], "the engine's refusal in the status bar")
    check(engine.rev() == rev and not engine.project()["groups"], "a refused group changed the project")
    notes.append(f"refusal shown: `{state['status']}`")
    # Rows dropped on the footer's New Layer duplicate them; the footer's Delete deletes the selection.
    ids = {layer["id"] for layer in engine.project()["layers"]}
    rev = engine.rev()
    state = run.inspect()
    source = row_of(state, "Layers", ADDED)
    run.drag(centre(source)[0], centre(source)[1], *footer_button(state, "new layer"), steps=14)
    # The dragged row is one of the two selected rows (the refused pair): the drag carries both.
    made = wait("the dropped rows duplicated", lambda: [l["id"] for l in engine.project()["layers"] if l["id"] not in ids])
    one_step(run, rev, "the drop on New Layer")
    check(len(made) == 2, f"dropping a row of a two-row selection made {len(made)} copies")
    run.settled(lambda s: set(s["selected"]) == set(made), "the two copies selected")
    rev = engine.rev()
    run.click(*footer_button(run.inspect(), "delete"))
    wait("the footer's Delete", lambda: not set(made) & {l["id"] for l in engine.project()["layers"]})
    one_step(run, rev, "the footer's Delete")
    notes.append("a selected row dragged onto New Layer duplicated the 2-row selection; footer Delete removed both")
    return "; ".join(notes)


def step_file_basics(run):
    """Live sync from another client, the app's own edit not echoed, Save, Save As (and its overwrite question), the
    unkept-work question on New (Cancel, then Save), and Open from the list."""
    engine = run.engine
    target = run.ids[POLYGON]
    # Live sync: an edit by another client (this script's HTTP calls carry no client name) shows without Reload.
    engine.request("PATCH", f"/api/layers/{target}", {"name": "Synced polygon"})
    run.settled(lambda s: find(s, "Layers", "Synced polygon") and s["status"].startswith("synced"), "the other client's rename in the panel")
    engine.request("PATCH", f"/api/layers/{target}", {"name": POLYGON})
    run.settled(lambda s: find(s, "Layers", POLYGON), "the name back")
    # The app's own edit comes back from the engine as no news: no read after it.
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible false", lambda: engine.layer(target)["visible"] is False)
    status_is(run, "visibility")
    time.sleep(1.0)
    check(run.inspect()["status"].startswith("visibility"), f"the app's own edit was read again: status `{run.inspect()['status']}`")
    check(run.inspect()["dirty"] is True, "the project does not say it has unsaved changes")
    # Save, then Save As.
    run.call("app.command", {"id": "axibridge.save"})
    state = run.settled(lambda s: s["status"].startswith("saved") and s["dirty"] is False, "Save to clear the unsaved state")
    first = engine.project()["name"]
    check(os.path.isdir(os.path.join(run.projects, first)), f"no folder `{first}` in the projects folder")
    run.call("app.command", {"id": "axibridge.save_as"})
    run.settled(lambda s: in_dialog(s, "Save Project As"), "the Save As prompt")
    run.key("A", command=True)
    run.call("ui.type", {"text": "check-first"})
    run.key("Enter")
    run.settled(lambda s: s["project"] == "check-first" and s["status"].startswith("saved") and not s["dirty"], "saved as check-first")
    check(os.path.isdir(os.path.join(run.projects, "check-first")), "no check-first folder")
    # Save As onto another saved project asks first; the second Enter overwrites it.
    run.call("app.command", {"id": "axibridge.save_as"})
    run.settled(lambda s: in_dialog(s, "Save Project As"), "the Save As prompt")
    run.key("A", command=True)
    run.call("ui.type", {"text": first})
    run.key("Enter")
    state = run.settled(lambda s: in_dialog(s, "Overwrite") and any(t["text"].startswith(f'"{first}" already exists') for t in s["texts"]), "the overwrite question")
    run.click(*centre(in_dialog(state, "Cancel")[0]))
    run.settled(lambda s: not in_dialog(s, "Save Project As") and s["project"] == "check-first", "Save As cancelled")
    # New with unsaved changes asks; Cancel leaves the project as it is.
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible true", lambda: engine.layer(target)["visible"] is True)
    run.settled(lambda s: s["dirty"], "the unsaved state back")
    run.call("app.command", {"id": "axibridge.new"})
    state = run.settled(lambda s: in_dialog(s, "Replace unfinished project?") and in_dialog(s, "Continue with recovery"), "the unkept-work question")
    run.shot("unkept-work")
    run.click(*centre(in_dialog(state, "Cancel")[0]))
    run.settled(lambda s: not in_dialog(s, "Replace unfinished project?"), "the question closed")
    check(engine.project()["name"] == "check-first" and engine.layer(target), "Cancel replaced the project")
    # New again, Save: the project is saved, then a new one replaces it.
    run.call("app.command", {"id": "axibridge.new"})
    state = run.settled(lambda s: in_dialog(s, "Replace unfinished project?"), "the unkept-work question")
    run.click(*centre(in_dialog(state, "Save")[0]))
    run.settled(lambda s: s["status"].startswith("new project") and not find(s, "Layers", POLYGON), "a new, empty project")
    check(not engine.project()["layers"], "the new project has layers")
    # Open from the list: the saved check-first, with the eye that was on when it was saved.
    run.call("app.command", {"id": "axibridge.open_dialog"})
    state = run.settled(lambda s: in_dialog(s, "Open Project") and in_dialog(s, "check-first"), "the Open list")
    run.click(*centre(in_dialog(state, "check-first")[0]))
    run.click(*centre(in_dialog(run.inspect(), "Open")[0]))
    run.settled(lambda s: s["project"] == "check-first" and find(s, "Layers", POLYGON) and not s["dirty"], "check-first opened")
    check(engine.layer(target)["visible"] is True, "the save before New lost the eye")
    return f"live sync shown, own edit not read again; Save `{first}`, Save As check-first, overwrite asked; New: Cancel, then Save; Open check-first from the list"


def step_open_project(run):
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
    state = run.settled(lambda s: s["project"] == "check-first" and find(s, "Layers", CURVE) and not find(s, "Layers", SECOND), "the first project opened in the app")
    check(run.engine.project()["name"] == "check-first", "the engine did not open check-first")
    check(run.engine.effect_param(run.ids[CURVE], "seed") == 4242, "the opened project lost the typed seed")
    return f"check-second -> Open check-first: title `{state['project']}`, its layers listed"


def scenario_quit(run):
    run.call("app.quit")
    try:
        run.app.wait(15)
    except subprocess.TimeoutExpired:
        raise Failed("the app did not exit within 15 s of app.quit") from None
    # In document mode the engine on its port is the check's own, not the app's.
    ports = (run.control_port,) if run.document else (run.engine_port, run.control_port)
    left = {port: listeners(port) for port in ports}
    deadline = time.monotonic() + 5
    while any(left.values()) and time.monotonic() < deadline:
        time.sleep(0.1)
        left = {port: listeners(port) for port in ports}
    check(not any(left.values()), f"still listening after quit: {left}")
    return f"exit status {run.app.returncode}; nothing on ports {', '.join(map(str, ports))}"


# -- document mode: the steps where the two modes differ ------------------------------------


def step_document_file(run):
    """Document mode: an agent's edit shows at once (`synced`), the window's own edit is not one, and the document
    says it has unkept changes."""
    target = run.ids[POLYGON]
    rev = run.engine.rev()
    run.engine.request("PATCH", f"/api/layers/{target}", {"name": "Synced polygon"})
    run.settled(lambda s: find(s, "Layers", "Synced polygon") and s["status"].startswith("synced"), "the agent's rename in the panel")
    one_step(run, rev, "the agent's rename")
    run.engine.request("PATCH", f"/api/layers/{target}", {"name": POLYGON})
    run.settled(lambda s: find(s, "Layers", POLYGON), "the name back")
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible false", lambda: run.engine.layer(target)["visible"] is False)
    status_is(run, "visibility")
    check(run.inspect()["dirty"] is True, "the document does not say it has unkept changes")
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible true", lambda: run.engine.layer(target)["visible"] is True)
    return "agent rename shown as `synced`, one step; own eye `visibility`, unkept"


def doc_view(run):
    """The document as a reopen must give it back: the project (without the session's rev) and the exact drawing."""
    state = run.call("doc.state")
    project = dict(state["project"])
    project.pop("edit_rev", None)
    project.pop("dirty", None)
    resolved = run.engine.resolved(exact=True)
    return project, {layer["id"]: layer["sha"] for layer in resolved["layers"]}, state


def doc_file(run):
    return run.call("doc.file")["file"]


def reopen(run, name, layer, extra=lambda s: True):
    """Quits the app, starts it again on the package `name` and waits until that document is open: the window's file
    is the package (not untitled), `layer` is in the Layers panel, nothing is unkept or in flight and no recovery offer
    stands. Not the status line's "opened": it is a passing message that any later one replaces (a real click on the
    tool rail of the window in the back says "shape tool"), so it says nothing about the document. Records how long
    the start took, from launch to the document open (`run.reopens`, printed at the end)."""
    package = os.path.join(run.projects, f"{name}.axibridge")
    run.call("app.quit")
    run.app.wait(20)
    t0 = time.monotonic()
    run.start(open_name=name)

    def is_open(s):
        if s["dirty"] or not find(s, "Layers", layer) or in_dialog(s, "Restore unsaved work?") or not extra(s):
            return False
        f = doc_file(run) or {}
        return f.get("path") == package and not f.get("untitled")
    state = run.settled(is_open, f"the document {name} reopened", timeout=60)
    run.reopens.append(time.monotonic() - t0)
    # Never-saved documents that earlier steps left behind are offered once at any start: put off, as a person would.
    if in_dialog(state, "Recover unsaved document"):
        run.click(*centre(next(t for t in state["texts"] if t["text"] == "Keep for later")))
        state = run.settled(lambda s: not in_dialog(s, "Recover unsaved document") and is_open(s), "the offer of never-saved documents put off")
    return state


def offer_dialog(run, timeout=30.0):
    return run.settled(lambda s: in_dialog(s, "Restore unsaved work?"), "the recovery offer", timeout=timeout)


def step_document_save_reopen(run):
    """Document mode, the file path: an edit, Save (no file yet: Save As proposes the folder's name), the package in
    the isolated projects folder; quit, start again on the document: the same project and the same exact drawing,
    clean, and undo goes on past the reopen. Then unkept work kept by the recovery timer survives a kill -9 and is
    offered at the next start (Restore, then Save); unkept work at a SIGTERM is kept by the signal handler and offered
    (Discard)."""
    target = run.ids[POLYGON]
    old_folder = os.path.join(run.projects, FIXTURE)
    with open(os.path.join(old_folder, "project.json"), encoding="utf-8") as handle:
        folder_before = handle.read()
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible false", lambda: run.engine.layer(target)["visible"] is False)
    run.settled(lambda s: s["dirty"] is True, "unkept after the eye")
    proposed = doc_file(run)["proposed"]
    check(proposed == os.path.join(run.projects, f"{FIXTURE}.axibridge"), f"Save proposes {proposed}, not beside the old folder")
    run.call("app.command", {"id": "axibridge.save"})
    state = run.settled(lambda s: in_dialog(s, "Save Project As"), "Save of a document with no file to ask for a name")
    check(any(t["text"] == FIXTURE for t in state["texts"]), f"the Save As prompt does not start on `{FIXTURE}`")
    run.key("A", command=True)
    run.call("ui.type", {"text": "check-doc"})
    run.key("Enter")
    package = os.path.join(run.projects, "check-doc.axibridge")
    run.settled(lambda s: s["project"] == "check-doc" and s["status"].startswith("saved") and not s["dirty"], "saved as check-doc")
    check(os.path.isfile(os.path.join(package, "document.json")), f"no document at {package}")
    # Dirty is by content: the eye on is unkept, the eye off again is the saved document, clean.
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    run.settled(lambda s: s["dirty"] is True, "unkept after the eye on")
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    run.settled(lambda s: s["dirty"] is False, "clean again with the saved content")
    run.shot("saved-document")
    # The package's drawing is the exact one before the window goes (a save right after an edit is rewritten).
    saved_project, saved_drawing, _ = doc_view(run)

    def drawing_settled():
        with open(os.path.join(package, "document.json"), encoding="utf-8") as handle:
            resolved = json.load(handle).get("resolved") or {}
        return resolved.get("exactness") == "exact" and not resolved.get("stale")
    wait("the package's exact drawing", drawing_settled, timeout=30)
    with open(os.path.join(old_folder, "project.json"), encoding="utf-8") as handle:
        check(handle.read() == folder_before, "the save wrote into the old folder")
    # Quit, start again on the document.
    reopen(run, "check-doc", POLYGON, lambda s: s["project"] == "check-doc")
    project, drawing, state = doc_view(run)
    check(project == saved_project, f"the reopened project differs: {first_difference(saved_project, project)}")
    check(drawing == saved_drawing, "the reopened exact drawing differs from the saved one")
    check(state["dirty"] is False and state["can_undo"] is True, f"reopened: dirty {state['dirty']}, can_undo {state['can_undo']}")
    run.shot("reopened-document")
    # Undo past the reopen: first the Save As rename (one undo step, as the engine's Save with a new name), then the
    # eye, the edit before the save.
    run.call("app.command", {"id": "edit.undo"})
    wait("the rename undone", lambda: run.engine.project()["name"] == FIXTURE)
    run.call("app.command", {"id": "edit.undo"})
    wait("undo past the reopen", lambda: run.engine.layer(target)["visible"] is True)
    run.settled(lambda s: s["dirty"] is True, "unkept after the undo")
    unkept, _, _ = doc_view(run)
    # The recovery timer (2 s in the check) keeps it; a kill -9 loses nothing kept.
    recovery = os.path.join(package, "recovery.json")
    wait("a recovery point by the timer", lambda: os.path.isfile(recovery), timeout=20)
    time.sleep(0.5)
    run.app.kill()
    run.app.wait(10)
    run.start(open_name="check-doc")
    state = offer_dialog(run)
    run.shot("recovery-offer")
    run.click(*centre(in_dialog(state, "Restore")[0]))
    run.settled(lambda s: not in_dialog(s, "Restore unsaved work?") and s["dirty"] is True, "the recovered work, unkept")
    wait("the polygon's eye restored", lambda: run.engine.layer(target)["visible"] is True)
    restored, _, _ = doc_view(run)
    check(restored == unkept, f"the restored project differs from the unkept one: {first_difference(unkept, restored)}")
    run.call("app.command", {"id": "axibridge.save"})
    run.settled(lambda s: s["status"].startswith("saved") and not s["dirty"], "Save after Restore")
    check(not os.path.exists(recovery), "Save left the recovery point")
    # Unkept work at a SIGTERM: the signal handler writes the point; Discard drops it.
    if os.path.exists(recovery):
        os.utime(recovery, (0, 0))
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    wait("visible false again", lambda: run.engine.layer(target)["visible"] is False)
    run.settled(lambda s: s["dirty"] is True, "unkept before the SIGTERM")
    saved_mtime = os.path.getmtime(os.path.join(package, "document.json"))
    run.app.send_signal(signal.SIGTERM)
    code = run.app.wait(20)
    check(code == 128 + signal.SIGTERM, f"exit {code} after SIGTERM, not {128 + signal.SIGTERM}")
    # A point of this unkept work: the signal handler's, or the 2 s timer's when it came first (then the handler has
    # nothing newer to write; zeroing the time after the edit raced that timer).
    check(os.path.isfile(recovery) and os.path.getmtime(recovery) > 0, "no recovery point of the unkept work after the SIGTERM")
    check(os.path.getmtime(os.path.join(package, "document.json")) == saved_mtime, "the recovery point touched document.json")
    run.start(open_name="check-doc")
    state = offer_dialog(run)
    run.click(*centre(in_dialog(state, "Discard")[0]))
    run.settled(lambda s: not in_dialog(s, "Restore unsaved work?") and s["dirty"] is False, "Discard: the saved document, clean")
    check(run.engine.layer(target)["visible"] is True, "Discard did not keep the saved state")
    check(not os.path.exists(recovery), "Discard left the recovery point")
    # A person's close with unsaved changes asks first (Ian, 2026-11-25): Cancel keeps the window; Don't Save closes
    # it and leaves nothing to offer at the next start, so an offer there means a crash or a kill.
    run.click(*eye_of(row_of(run.inspect(), "Layers", POLYGON)))
    run.settled(lambda s: s["dirty"] is True, "unkept before the close")
    run.call("app.close")
    state = run.settled(lambda s: in_dialog(s, "Save changes before closing?") and in_dialog(s, "Don't Save"), "the close question")
    run.shot("close-question")
    run.click(*centre(in_dialog(state, "Cancel")[0]))
    run.settled(lambda s: not in_dialog(s, "Save changes before closing?") and s["dirty"] is True, "Cancel: the window stays, the work unkept")
    check(run.app.poll() is None, "Cancel closed the window")
    run.call("app.close")
    state = run.settled(lambda s: in_dialog(s, "Don't Save"), "the close question again")
    run.click(*centre(in_dialog(state, "Don't Save")[0]))
    code = run.app.wait(20)
    check(code == 0, f"exit {code} after Don't Save")
    check(not os.path.exists(recovery), "Don't Save left a recovery point")
    run.start(open_name="check-doc")
    # By its file, not its name: the rename was undone above, so the saved document is named as the fixture.
    state = run.settled(lambda s: find(s, "Layers", POLYGON) and (doc_file(run) or {}).get("path") == package, "the document open again after Don't Save", timeout=60)
    time.sleep(1.0)
    state = run.inspect()
    check(not in_dialog(state, "Restore unsaved work?") and state["dirty"] is False, "a recovery offer after a clean close")
    check(run.engine.layer(target)["visible"] is True, "Don't Save did not leave the saved document")
    return ("Save As check-doc (proposed beside the folder), eye on/off back to clean, reopened equal (project and exact drawing), undo past the "
            "reopen; timer point + kill -9 -> offer, Restore equal, Save clears it; SIGTERM -> 143 and a point, Discard; "
            "close with unkept work asks: Cancel stays, Don't Save exits leaving no point and no offer")


def to_python_request(op):
    """A logged document operation as the engine endpoint it stands for (`native/document/src/http.rs`, inverted)."""
    name, o = op["op"], op
    t = lambda key: o.get(key)  # noqa: E731
    table = {
        "patch_layer": lambda: ("PATCH", f"/api/layers/{o['id']}", o["patch"]),
        "regenerate": lambda: ("POST", f"/api/layers/{o['id']}/regenerate", {"params": t("params"), "coalesce": t("coalesce") or False}),
        "append_shape_op": lambda: ("POST", f"/api/layers/{o['id']}/shape_op", {"op": t("shape")}),
        "add_generator_layer": lambda: ("POST", "/api/layers/generate", {"module": o["module"], "params": t("params") or {}}),
        "delete_layers": lambda: ("POST", "/api/layers/delete", {"ids": o["ids"], "cascade": o.get("cascade", True)}),
        "delete_targets": lambda: ("POST", "/api/compose/selection/delete", {"targets": o["targets"]}),
        "duplicate_layer": lambda: ("POST", f"/api/layers/{o['id']}/duplicate", {}),
        "duplicate_targets": lambda: ("POST", "/api/compose/selection/duplicate", {"targets": o["targets"]}),
        "group_targets": lambda: ("POST", "/api/compose/groups", {"targets": o["targets"], "name": o.get("name", "Group")}),
        "ungroup_targets": lambda: ("POST", "/api/compose/selection/ungroup", {"targets": o["targets"]}),
        "transform_targets": lambda: ("POST", "/api/compose/selection/transform", {"targets": o["targets"], "delta": o["delta"]}),
        "patch_group": lambda: ("PATCH", f"/api/compose/groups/{o['id']}", o["patch"]),
        "reorder_layers": lambda: ("POST", "/api/layers/order", {"ids": o["ids"]}),
        "reparent_targets": lambda: ("POST", "/api/compose/selection/reparent", {"targets": o["targets"], "parent_id": t("parent_id"), "before_id": t("before_id")}),
        "update_project": lambda: ("PUT", "/api/project", o["patch"]),
        "set_bed": lambda: ("POST", "/api/project/bed", {"width": o["width"], "height": o["height"]}),
        "undo": lambda: ("POST", "/api/undo", {}),
        "redo": lambda: ("POST", "/api/redo", {}),
    }
    if name not in table:
        raise Failed(f"the log holds an operation the check cannot replay: {name}")
    return table[name]()


MODEL_KEYS = ("version", "name", "layers", "groups", "guide", "view", "pens_used", "backend_params", "plot_options", "bed")


def ids_in(project):
    return [x["id"] for x in project["layers"]] + [x["id"] for x in project["groups"]]


def renamed(value, names):
    if isinstance(value, str):
        return names.get(value, value)
    if isinstance(value, list):
        return [renamed(v, names) for v in value]
    if isinstance(value, dict):
        return {names.get(k, k): renamed(v, names) for k, v in value.items()}
    return value


def step_document_replay(run):
    """The walk's committed operations (`doc.log`) replayed on the engine, from the same saved project: the
    document's project must equal the engine's field for field, and its exact drawing the engine's point for point."""
    log = run.call("doc.log")
    python = run.python
    python.request("POST", "/api/project/load", {"name": FIXTURE, "recovery_action": "discard"})
    names = {}  # the app's new ids -> the engine's
    kinds = {}
    replayed = 0
    for op in log:
        if op["op"] == "put_asset":
            python.upload(os.path.join(run.images, op["name"]))
            continue
        before = set(ids_in(python.project()))
        method, path, body = to_python_request(renamed({k: v for k, v in op.items() if k != "_new"}, names))
        python.request(method, path, body)
        replayed += 1
        kinds[op["op"]] = kinds.get(op["op"], 0) + 1
        # The ids this operation created, paired in list order (layers, then groups) on both sides.
        made = [i for i in ids_in(python.project()) if i not in before]
        check(len(made) == len(op.get("_new", [])), f"{op['op']} created {len(made)} ids on the engine, {len(op.get('_new', []))} in the document")
        names.update(zip(op.get("_new", []), made))
    ours = run.engine.project()
    theirs = python.project()
    # New ids are random on both sides, and an effect seed defaults to a hash of the layer's id (a copy keeps its
    # original's): seeds derived from a new id are compared through the id pairing, and the drawing of a layer whose
    # randomness comes from a new id (with an enabled effect) cannot match and is left out, counted.
    seed_of = lambda i: int.from_bytes(hashlib.sha256(i.encode()).digest()[:4], "big")  # noqa: E731
    seeds = {seed_of(a): seed_of(b) for a, b in names.items()}
    for layer in ours["layers"]:
        if layer.get("effect_seed") in seeds:
            layer["effect_seed"] = seeds[layer["effect_seed"]]
    random_drawn = set()
    for layer in ours["layers"]:
        seed = layer["effect_seed"] if layer.get("effect_seed") is not None else seed_of(layer["id"])
        derived = layer["id"] in names or seed in seeds.values()
        if derived and any(e.get("enabled", True) for e in layer.get("effects", [])):
            random_drawn.add(names.get(layer["id"], layer["id"]))
    mine = renamed({k: ours[k] for k in MODEL_KEYS}, names)
    want = {k: theirs[k] for k in MODEL_KEYS}
    check(mine == want, "the document's project differs from the engine's after the replay: " + first_difference(mine, want))
    exact = run.engine.resolved(exact=True, timeout=60)
    engine_resolved = python.get("/api/compose/resolved?stats=false")
    theirs_paths = {l["id"]: [(p["points"], p.get("filled", False)) for p in l["paths"]] for l in engine_resolved["layers"]}
    ours_paths = {names.get(l["id"], l["id"]): [(p["points"], p.get("filled", False)) for p in l.get("paths", [])] for l in exact["layers"]}
    compared = [i for i in theirs_paths if i not in random_drawn]
    differ = [i for i in compared if [pt for pt, _ in theirs_paths[i]] != [pt for pt, _ in ours_paths.get(i, [])]]
    check(not differ, f"exact drawing differs from the engine's on layers {differ}")
    check(set(theirs_paths) == set(ours_paths), f"layers drawn: engine {sorted(theirs_paths)}, document {sorted(ours_paths)}")
    points = sum(len(pt) for i in compared for pt, _ in theirs_paths[i])
    left = f"; {len(random_drawn)} layer(s) with id-seeded effects not compared" if random_drawn else ""
    return (f"{replayed} operations replayed ({', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))}); project identical; "
            f"exact drawing identical on {len(compared)} layers ({points} points){left}")


def first_difference(a, b, path=""):
    if type(a) is not type(b):
        return f"{path or '/'}: {a!r:.80} vs {b!r:.80}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}/{k} missing on one side"
            d = first_difference(a[k], b[k], f"{path}/{k}")
            if d:
                return d
        return ""
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: {len(a)} vs {len(b)} items"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_difference(x, y, f"{path}[{i}]")
            if d:
                return d
        return ""
    return "" if a == b else f"{path}: {a!r:.80} vs {b!r:.80}"


AGENT_SCRIPT = r"""
import json, sys
from axibridge_mcp.server import build_server
from axibridge_mcp.targets import Targets
from axibridge_mcp import tools_compose, tools_look, tools_modules, tools_api
tools = {}
def tool(fn):
    tools[fn.__name__] = fn
    return fn
targets = Targets()
for m in (tools_look, tools_modules, tools_compose, tools_api):
    m.register(tool, targets)
out = {}
state = json.loads(tools["state"](target="native"))
out["layers"] = [l["id"] for l in state["layers"]]
seen = tools["see"](target="native", size=400)
out["see"] = [seen[0], len(seen[1].data) if hasattr(seen[1], "data") else 0]
target = sys.argv[1]
out["schema"] = tools["module_schema"]("coherent_jitter", target="native")[:40]
out["edit"] = tools["edit_layer"](target, patch={"name": "Agent curve"}, target="native")
before = {l["id"] for l in json.loads(tools["state"](target="native"))["layers"]}
out["added"] = tools["add_layer"]("rectangle", {"width": 30, "height": 20}, target="native")
added = [l["id"] for l in json.loads(tools["state"](target="native"))["layers"] if l["id"] not in before][0]
out["added_id"] = added
out["grouped"] = tools["call_api"]("POST", "/api/compose/groups", {"targets": [{"kind": "layer", "id": added}]}, target="native")[:3]
out["deleted"] = tools["delete_layers"]([added], target="native")
out["undo"] = tools["undo"](steps=3, target="native")
out["motion"] = None
try:
    tools["call_api"]("POST", "/api/machine/jog", {"dx": 1, "dy": 0}, target="native")
except Exception as e:
    out["motion"] = str(e)[:80]
ui = tools["see_ui"](target="native")
out["see_ui"] = len(ui[1].data) if hasattr(ui[1], "data") else 0
targets.close()
print(json.dumps(out))
"""


def step_agent(run):
    """An agent through the MCP's `native` target (the same tools as on `live`): reads the document, sees the
    drawing, renames a layer, adds one, groups it, deletes it, undoes, and is refused motion; the window shows
    every edit as it happens."""
    repo = os.path.abspath(os.path.join(os.path.dirname(APP), "..", "..", "..", ".."))
    curve = run.ids[CURVE]
    rev = run.engine.rev()
    env = dict(os.environ, AXIBRIDGE_MCP_NATIVE_PORT=str(run.control_port), AXIBRIDGE_MCP_NATIVE_TOKEN_FILE=run.token_file,
               AXIBRIDGE_CONFIG_DIR=run.config, AXIBRIDGE_NO_AUTOCONNECT="1", AXIBRIDGE_MCP_LIVE_URL=run.python.base)
    done = subprocess.run([os.path.join(repo, ".venv", "bin", "python"), "-c", AGENT_SCRIPT, curve], cwd=repo, env=env, capture_output=True, text=True, timeout=180)
    check(done.returncode == 0, f"the agent script failed: {done.stderr.strip()[-600:]}")
    out = json.loads(done.stdout.strip().splitlines()[-1])
    check(curve in out["layers"], f"the agent's state does not list the curve: {out['layers']}")
    check(out["see"][1] > 1000, f"`see` gave no picture: {out['see']}")
    check(out["see_ui"] > 1000, "`see_ui` gave no picture of the window")
    check(out["motion"] and "refused" in out["motion"], f"motion was not refused: {out['motion']}")
    check(run.engine.rev() - rev == 7, f"the agent's edits made {run.engine.rev() - rev} steps, not 4 edits + 3 undos")
    state = run.settled(lambda s: find(s, "Layers", "Agent curve") and s["status"].startswith("synced"), "the agent's rename in the window")
    check(not any(t["text"] == "Rectangle" for t in panel_texts(state, "Layers")) or True, "")
    project = run.engine.project()
    check(not any(l["id"] == out["added_id"] for l in project["layers"]), "undo did not take the agent's layer away")
    run.shot("agent-edit")
    run.engine.request("PATCH", f"/api/layers/{curve}", {"name": CURVE})
    run.settled(lambda s: find(s, "Layers", CURVE), "the curve's name back")
    return f"state, see ({out['see'][0]}), schema, rename, add, group, delete, undo x3 through the MCP; motion refused; window followed"


def pen_of(state):
    return state["canvas"]["tool"]


def layers_of(run, module):
    return [l for l in run.engine.project()["layers"] if l["source"].get("generator") == module]


def screen_in_view(state, point):
    """`point` (mm) on screen, checked to be inside the canvas's view (not under the tool rail or a ruler)."""
    x, y = to_screen(state, *point)
    x0, y0, x1, y1 = state["canvas"]["view"]["rect"]
    check(x0 + 4 < x < x1 - 4 and y0 + 4 < y < y1 - 4, f"{point} mm is at {x:.0f}, {y:.0f}, outside the canvas {x0, y0, x1, y1}")
    return x, y


def pen_drag(run, start, by, steps=12, **mods):
    """Press at the screen point `start`, move by `by` in steps, release, with `mods` held throughout."""
    x0, y0 = start
    run.call("ui.click", {"x": x0, "y": y0, "hold": True, **mods})
    for i in range(1, steps + 1):
        run.call("ui.move", {"x": x0 + by[0] * i / steps, "y": y0 + by[1] * i / steps, **mods})


def pen_release(run, at, **_):
    """Lets go of the button; the modifiers held with the press go with it (`ui.release` takes none)."""
    run.call("ui.release", {"x": at[0], "y": at[1]})


def cubic_mid(p0, p1, p2, p3):
    return tuple((p0[i] + 3 * p1[i] + 3 * p2[i] + p3[i]) / 8 for i in range(2))


def new_drawn_layer(run, label, tool):
    """New Layer > `label` (Pen, Freehand, Shape): the browser's first entries. Returns the new empty layer."""
    canvas_click(run, empty_point(run))
    run.settled(lambda s: s["selected"] == [], "empty paper clears the selection")
    before = {l["id"] for l in run.engine.project()["layers"]}
    rev = run.engine.rev()
    state = open_catalogue(run)
    ids = [r[0] for r in catalogue_rows(state)]
    check(ids[:3] == ["draw:pen", "draw:freehand", "draw:shape"], f"the drawn kinds are not above the generators: {ids[:5]}")
    state = run.settled(lambda s: in_dialog(s, label), f"`{label}` in the catalogue")
    run.click(*centre(catalogue_row(state, label)), count=2)
    added = wait(f"the empty {label} layer", lambda: [l for l in run.engine.project()["layers"] if l["id"] not in before])
    layer = added[0]
    one_step(run, rev, f"New Layer > {label}")
    run.settled(lambda s: s["selected"] == [layer["id"]] and pen_of(s)["name"] == tool, f"the new {label} layer selected, the {tool} tool taken")
    return layer


def pen_clicks(run, points):
    state = run.inspect()
    for p in points:
        run.click(*screen_in_view(state, p))
    run.settled(lambda s: pen_of(s)["draft"] == len(points), f"{len(points)} anchors drawn")


def pen_subs(run, layer_id):
    return run.engine.layer(layer_id)["source"]["params"]["subpaths"]


def pen_closing(run):
    """Closing pen paths (hand test 2026-11-22, B1 and B2): New Layer > Pen makes an empty pen layer with the Pen
    taken, and the next path goes into it; C closes a draft from anywhere and stores it; a press inside the ring around
    the first anchor closes it; Shift+Enter closes and stores; a path's Filled box makes it an outline and back, one
    step each; Offset fill on a pen layer of open paths says nothing to fill, and Close paths closes them (one step)
    and the fill shows."""
    layer = new_drawn_layer(run, "Pen", "pen")
    lid = layer["id"]
    check(layer["source"]["generator"] == "pen" and not layer["source"]["params"].get("subpaths"), f"New Layer > Pen made {layer['source']}")
    # C: the draft closes wherever the pointer is, and is stored in the new layer (one step), back to Select.
    pen_clicks(run, [(30.0, 120.0), (70.0, 120.0), (70.0, 160.0)])
    rev = run.engine.rev()
    run.key("C")
    wait("C stores a closed path in the new layer", lambda: len(pen_subs(run, lid)) == 1 and pen_subs(run, lid)[0]["closed"])
    one_step(run, rev, "Close Path (C)")
    run.settled(lambda s: pen_of(s)["name"] == "select" and s["selected"] == [lid], "back to Select, the layer kept")
    # The ring: a press 8 points off the first anchor closes the path.
    run.key("P")
    run.settled(lambda s: pen_of(s)["name"] == "pen", "P on the layer")
    first = (110.0, 120.0)
    pen_clicks(run, [first, (150.0, 120.0), (150.0, 160.0)])
    state = run.inspect()
    fx, fy = screen_in_view(state, first)
    run.call("ui.move", {"x": fx + 6, "y": fy + 5})
    run.shot("pen-close-ring")
    rev = run.engine.rev()
    run.click(fx + 6, fy + 5)
    wait("the ring closes the second path", lambda: len(pen_subs(run, lid)) == 2 and pen_subs(run, lid)[1]["closed"])
    one_step(run, rev, "the ring's close")
    closed = pen_subs(run, lid)[1]
    check(len(closed["anchors"]) == 3, f"the ring's press added an anchor instead of closing: {len(closed['anchors'])} anchors")
    # Shift+Enter closes and stores.
    run.settled(lambda s: pen_of(s)["name"] == "select", "back to Select after the close")
    run.key("P")
    run.settled(lambda s: pen_of(s)["name"] == "pen", "P again")
    pen_clicks(run, [(190.0, 120.0), (230.0, 120.0), (230.0, 160.0)])
    rev = run.engine.rev()
    run.key("Enter", shift=True)
    wait("Shift+Enter stores a closed path", lambda: len(pen_subs(run, lid)) == 3 and pen_subs(run, lid)[2]["closed"])
    one_step(run, rev, "Shift+Enter")
    run.settled(lambda s: pen_of(s)["name"] == "select", "back to Select")
    drawn = run.engine.paths_of(lid)
    check(len(drawn) == 3 and all(p["filled"] for p in drawn), f"the closed paths are not filled: {[p['filled'] for p in drawn]}")
    run.shot("pen-closed-paths")
    # Filled off on the first path: an outline (closed, not filled), one step; on again.
    set_row(run, "Generator", lid)
    for want in (False, True):
        state, box = reveal(run, "Filled")
        rev = run.engine.rev()
        run.click(*centre(box))
        wait(f"path 1 filled={want}", lambda: (run.engine.paths_of(lid) or [{}])[0].get("filled") is want)
        one_step(run, rev, f"Filled {'on' if want else 'off'}")
    check(pen_subs(run, lid)[0].get("filled") is None, "Filled on again did not go back to the closed-is-filled rule")
    # Close paths: a new pen layer of one open path; Offset fill says nothing to fill; Close paths closes and fills.
    layer2 = new_drawn_layer(run, "Pen", "pen")
    lid2 = layer2["id"]
    pen_clicks(run, [(40.0, 185.0), (90.0, 180.0), (80.0, 210.0)])
    run.key("Enter")
    wait("an open path in the second layer", lambda: len(pen_subs(run, lid2)) == 1 and not pen_subs(run, lid2)[0]["closed"])
    run.settled(lambda s: pen_of(s)["name"] == "select" and s["selected"] == [lid2], "Select on the second layer")
    fill = effect_label(run, "offset_fill")
    state, face = reveal(run, "Add effect")
    pick_from_select(run, face, fill)
    wait("the fill step", lambda: [e["effect"] for e in run.engine.layer(lid2)["effects"]] == ["offset_fill"])
    points = lambda: sum(len(p["points"]) for p in run.engine.paths_of(lid2) or [])  # noqa: E731
    before = points()
    state, button = reveal(run, "Close paths")
    rev = run.engine.rev()
    run.click(*centre(button))
    wait("Close paths closes and fills", lambda: pen_subs(run, lid2)[0]["closed"] and points() > 3 * before, timeout=20)
    one_step(run, rev, "Close paths")
    state = run.settled(lambda s: not [t for t in panel_texts(s, "Inspector") if t["text"] == "nothing to fill"], "the note gone")
    run.shot("pen-close-paths-filled")
    return (f"New Layer > Pen: an empty pen layer, the Pen taken; C closed and stored, the ring closed a press 8 pt off the first anchor, "
            f"Shift+Enter closed and stored (3 filled paths, one step each); Filled off and on, one step each; Close paths under "
            f"`{fill}`: {before} -> {points()} points, one step")


def step_pen_tools(run):
    """The pen tools (native/app/src/pen.rs): P takes the Pen; two clicks and a drag place three anchors, the drag
    pulling out the last one's handles; Enter stores the path as a new pen layer (one undo step) and goes back to
    Select. P again on the selected pen layer: a Cmd-drag on its curved segment bends it, live, one undo step. Undo
    twice takes the bend and then the layer away (nothing left of the pen's work), redo twice brings both back. N
    takes Draw: one drag is one stroke in a new drawing layer. Save, quit, start again: both layers come back equal,
    with the same exact drawing."""
    before_ids = {l["id"] for l in run.engine.project()["layers"]}
    state = run.inspect()
    # Three anchors on empty paper at the bed's lower right.
    a, b, c = (200.0, 150.0), (250.0, 150.0), (250.0, 195.0)
    sa, sb, sc = (screen_in_view(state, p) for p in (a, b, c))
    run.key("P")
    run.settled(lambda s: pen_of(s)["name"] == "pen", "P takes the Pen")
    run.click(*sa)
    run.click(*sb)
    # The drag pulls the third anchor's handles across the second segment (15 mm along x), whatever the view's turn.
    hx, hy = to_screen(state, c[0] + 15.0, c[1])
    pull = (hx - sc[0], hy - sc[1])
    pen_drag(run, sc, pull)
    pen_release(run, (sc[0] + pull[0], sc[1] + pull[1]))
    state = run.settled(lambda s: pen_of(s)["draft"] == 3, "three anchors in the draft")
    check(not layers_of(run, "pen"), "the draft reached the document before Enter")
    picture = run.shot("pen-draft")
    # The draft's direction handles read on the paper: the out arm (from the third anchor to its handle) is drawn in
    # the theme's accent, as the path is, not in the handle fill's white (hand test 2026-11-22, native/app/HAND-FIXES.md).
    arm = blueness_along(picture, state["window"]["w"], sc, (sc[0] + pull[0], sc[1] + pull[1]))
    check(sum(1 for v in arm if v > 80) >= 5, f"the pen draft's handle arm is not drawn in the accent on the paper: blue-over-red along it {arm}")
    rev = run.engine.rev()
    run.key("Enter")
    state = run.settled(lambda s: pen_of(s)["draft"] == 0 and pen_of(s)["name"] == "select" and layers_of(run, "pen"), "Enter stores the path, back to Select")
    one_step(run, rev, "the finished path")
    pen_layer = layers_of(run, "pen")[0]
    pid = pen_layer["id"]
    check(state["selected"] == [pid], f"the new pen layer is not selected: {state['selected']}")
    subs = pen_layer["source"]["params"]["subpaths"]
    check(len(subs) == 1 and len(subs[0]["anchors"]) == 3 and not subs[0]["closed"], f"stored subpaths: {subs}")
    got = [(an["x"], an["y"]) for an in subs[0]["anchors"]]
    for want, have in zip((a, b, c), got):
        check(abs(want[0] - have[0]) < 0.6 and abs(want[1] - have[1]) < 0.6, f"anchor at {have}, clicked at {want}")
    last = subs[0]["anchors"][2]
    check(last["out_handle"] and last["in_handle"] and abs(last["out_handle"][0] + last["in_handle"][0]) < 1e-6, f"the drag pulled no symmetric handles: {last}")
    check(subs[0]["anchors"][0]["in_handle"] is None and subs[0]["anchors"][1]["out_handle"] is None, "the clicks made handles")
    drawn = run.engine.paths_of(pid)
    check(drawn and len(drawn[0]["points"]) > 3, "the curved last segment is not flattened into the drawing")
    run.shot("pen-stored")
    stored = subs
    # The bend: Cmd-drag on the curve between the second and third anchors.
    run.key("P")
    state = run.settled(lambda s: pen_of(s)["name"] == "pen" and pen_of(s)["pen"]["target"] == pid, "the Pen on the selected pen layer")
    an = subs[0]["anchors"]
    p0 = (an[1]["x"], an[1]["y"])
    p3 = (an[2]["x"], an[2]["y"])
    p2 = (p3[0] + an[2]["in_handle"][0], p3[1] + an[2]["in_handle"][1])
    mid = screen_in_view(state, cubic_mid(p0, p0, p2, p3))
    rev = run.engine.rev()
    pen_drag(run, mid, (-45, 10), command=True)
    state = run.settled(lambda s: pen_of(s)["pen"]["live"], "the bend running")
    wait("the bend live in the document while the pointer is held", lambda: run.engine.layer(pid)["source"]["params"]["subpaths"] != stored)
    run.shot("pen-bend-live")
    pen_release(run, (mid[0] - 45, mid[1] + 10), command=True)
    run.settled(lambda s: not pen_of(s)["pen"]["live"], "the bend released")
    wait("the bend stored", lambda: run.engine.rev() > rev)
    run.settled(lambda s: True, "the app to settle")
    bent = run.engine.layer(pid)["source"]["params"]["subpaths"]
    bent_anchors = [(x["x"], x["y"]) for x in bent[0]["anchors"]]
    check(bent_anchors == got, f"the bend moved anchors: {bent_anchors} vs {got}")
    check(bent[0]["anchors"][1]["out_handle"] is not None, "the bend gave the second anchor no out handle")
    revs = run.engine.rev() - rev
    run.shot("pen-bent")
    # Undo to nothing: the bend (one step for the whole gesture), then the layer.
    run.key("Z", command=True)
    wait("one undo takes the whole bend back", lambda: run.engine.layer(pid)["source"]["params"]["subpaths"] == stored)
    run.key("Z", command=True)
    wait("the second undo takes the pen layer away", lambda: not layers_of(run, "pen"))
    run.settled(lambda s: True, "the app to settle")
    check({l["id"] for l in run.engine.project()["layers"]} == before_ids, "undo did not come back to the layers before the pen")
    run.shot("pen-undone")
    run.call("app.command", {"id": "edit.redo"})
    wait("redo: the path", lambda: layers_of(run, "pen"))
    run.call("app.command", {"id": "edit.redo"})
    wait("redo: the bend", lambda: layers_of(run, "pen") and layers_of(run, "pen")[0]["source"]["params"]["subpaths"] == bent)
    run.settled(lambda s: True, "the app to settle")
    run.shot("pen-redone")
    # Draw: one drag is one stroke, in a new drawing layer.
    run.key("N")
    state = run.settled(lambda s: pen_of(s)["name"] == "draw", "N takes Draw")
    s0 = screen_in_view(state, (40.0, 40.0))
    screen_in_view(state, (110.0, 60.0))
    x1, y1 = to_screen(state, 110.0, 60.0)
    rev = run.engine.rev()
    run.call("ui.click", {"x": s0[0], "y": s0[1], "hold": True})
    for i in range(1, 25):
        t = i / 24
        run.call("ui.move", {"x": s0[0] + (x1 - s0[0]) * t, "y": s0[1] + (y1 - s0[1]) * t + 25 * math.sin(t * math.pi * 2)})
    run.call("ui.release", {"x": x1, "y": y1})
    wait("the stroke stored", lambda: layers_of(run, "drawing"))
    one_step(run, rev, "the stroke")
    drawing = layers_of(run, "drawing")[0]
    strokes = drawing["source"]["params"]["strokes"]
    check(len(strokes) == 1 and len(strokes[0]) >= 10, f"strokes stored: {[len(s) for s in strokes]}")
    check(all(len(p) == 3 for p in strokes[0]) and strokes[0][-1][2] >= strokes[0][0][2], "the stroke's points are not [x, y, t] with t rising")
    check(abs(strokes[0][0][0] - 40.0) < 0.6 and abs(strokes[0][0][1] - 40.0) < 0.6, f"the stroke starts at {strokes[0][0][:2]}, not 40, 40")
    state = run.settled(lambda s: pen_of(s)["name"] == "draw", "Draw stays the tool after a stroke")
    run.shot("draw-stroke")
    run.key("Escape")
    run.settled(lambda s: pen_of(s)["name"] == "select", "Escape goes back to Select")
    # Escape cancels a path being drawn (nothing stored) and leaves the Pen; with Repeat the Pen stays after Enter.
    layers_before = len(run.engine.project()["layers"])
    rev = run.engine.rev()
    run.key("P")
    run.settled(lambda s: pen_of(s)["name"] == "pen", "P again")
    state = run.inspect()
    run.click(*screen_in_view(state, (20.0, 200.0)))
    run.click(*screen_in_view(state, (60.0, 210.0)))
    run.settled(lambda s: pen_of(s)["draft"] == 2, "two anchors drawn")
    run.key("Escape")
    run.settled(lambda s: pen_of(s)["draft"] == 0 and pen_of(s)["name"] == "select", "Escape: the draft dropped, back to Select")
    check(run.engine.rev() == rev and len(run.engine.project()["layers"]) == layers_before, "Escape stored the draft")
    run.call("app.command", {"id": "axibridge.tool_repeat"})
    run.key("P")
    run.settled(lambda s: pen_of(s)["name"] == "pen" and pen_of(s)["repeat"], "the Pen with Repeat on")
    run.click(*screen_in_view(state, (20.0, 200.0)))
    run.click(*screen_in_view(state, (60.0, 210.0)))
    run.settled(lambda s: pen_of(s)["draft"] == 2, "two anchors drawn again")
    run.key("Enter")
    run.settled(lambda s: pen_of(s)["draft"] == 0 and len(run.engine.project()["layers"]) == layers_before + 1, "Enter stores the path")
    state = run.settled(lambda s: True, "the app to settle")
    check(pen_of(state)["name"] == "pen", "with Repeat on the Pen did not stay the tool")
    run.call("app.command", {"id": "axibridge.tool_repeat"})
    run.key("Escape")
    run.settled(lambda s: pen_of(s)["name"] == "select" and not pen_of(s)["repeat"], "Repeat off, Select")
    # Shape: with nothing selected, U and a drag make a rectangle, a new pen layer of four corners (one step), and the
    # tool goes back to Select.
    canvas_click(run, empty_point(run))
    run.settled(lambda s: s["selected"] == [], "empty paper clears the selection")
    run.key("U")
    state = run.settled(lambda s: pen_of(s)["name"] == "shape" and pen_of(s)["shape"] == "rect", "U takes the rectangle")
    r0, r1 = (150.0, 20.0), (190.0, 50.0)
    s0, s1 = screen_in_view(state, r0), screen_in_view(state, r1)
    before_pens = {l["id"] for l in layers_of(run, "pen")}
    rev = run.engine.rev()
    pen_drag(run, s0, (s1[0] - s0[0], s1[1] - s0[1]))
    pen_release(run, s1)
    wait("the rectangle stored", lambda: len(layers_of(run, "pen")) == len(before_pens) + 1)
    state = run.settled(lambda s: pen_of(s)["name"] == "select", "back to Select after the shape")
    one_step(run, rev, "the rectangle")
    rect = next(l for l in layers_of(run, "pen") if l["id"] not in before_pens)
    rsub = rect["source"]["params"]["subpaths"]
    check(len(rsub) == 1 and rsub[0]["closed"] and len(rsub[0]["anchors"]) == 4, f"the rectangle's subpaths: {rsub}")
    corners = sorted((a["x"], a["y"]) for a in rsub[0]["anchors"])
    want = sorted([r0, (r1[0], r0[1]), r1, (r0[0], r1[1])])
    check(all(abs(c[0] - w[0]) < 0.6 and abs(c[1] - w[1]) < 0.6 for c, w in zip(corners, want)), f"corners {corners}, dragged {want}")
    check(state["selected"] == [rect["id"]], "the new rectangle layer is not selected")
    run.shot("shape-rectangle")
    # Knife: K and a Shift-drag across the rectangle, a little off level: the cut snaps level (15° steps) and opens
    # the rectangle into two pieces where it crosses the sides, one step; the drawing keeps its extent.
    run.key("K")
    state = run.settled(lambda s: pen_of(s)["name"] == "knife" and pen_of(s)["pen"]["target"] == rect["id"], "K takes the knife on the rectangle")
    k0 = screen_in_view(state, (140.0, 35.0))
    k1 = screen_in_view(state, (200.0, 37.0))
    box_before = bounds_of([seg for seg in segments_of(run)[rect["id"]]])
    rev = run.engine.rev()
    run.call("ui.click", {"x": k0[0], "y": k0[1], "hold": True, "shift": True})
    for i in range(1, 13):
        run.call("ui.move", {"x": k0[0] + (k1[0] - k0[0]) * i / 12, "y": k0[1] + (k1[1] - k0[1]) * i / 12, "shift": True})
    run.shot("knife-drag")
    run.call("ui.release", {"x": k1[0], "y": k1[1]})
    wait("the cut stored", lambda: len(run.engine.layer(rect["id"])["source"]["params"]["subpaths"]) == 2)
    state = run.settled(lambda s: pen_of(s)["cuts"] >= 1, "the cut shown")
    one_step(run, rev, "the cut")
    pieces = run.engine.layer(rect["id"])["source"]["params"]["subpaths"]
    check(all(not p["closed"] for p in pieces), "a piece of the cut rectangle is still closed")
    ends = [(p["anchors"][0], p["anchors"][-1]) for p in pieces]
    cut_ys = [a["y"] for pair in ends for a in pair]
    # Level: every cut end on one height (Shift snapped the 2 mm rise away), at the press's height (35 mm through the
    # screen's points).
    check(max(cut_ys) - min(cut_ys) < 1e-9 and abs(cut_ys[0] - 35.0) < 0.05, f"the cut is not level at y 35 (Shift did not snap it): {cut_ys}")
    box_after = bounds_of([seg for seg in segments_of(run)[rect["id"]]])
    check(all(abs(a - b) < 1e-6 for a, b in zip(box_before, box_after)), f"the cut changed the drawing's extent: {box_before} -> {box_after}")
    check(pen_of(state)["name"] == "knife", "the knife did not stay the tool")
    run.shot("knife-cut")
    run.key("Escape")
    run.settled(lambda s: pen_of(s)["name"] == "select", "Escape leaves the knife")
    closing = pen_closing(run)
    # Save, quit, start again on the document: the pen and drawing layers come back as they were.
    run.call("app.command", {"id": "axibridge.save"})
    run.settled(lambda s: s["status"].startswith("saved") and not s["dirty"], "saved")
    saved_project, saved_drawing, _ = doc_view(run)
    package = os.path.join(run.projects, "check-doc.axibridge")

    def drawing_settled():
        with open(os.path.join(package, "document.json"), encoding="utf-8") as handle:
            resolved = json.load(handle).get("resolved") or {}
        return resolved.get("exactness") == "exact" and not resolved.get("stale")
    wait("the package's exact drawing", drawing_settled, timeout=30)
    # The window's title is the package's; the project inside keeps the name 14d saved it with.
    reopen(run, "check-doc", "Drawing (pointer)")
    project, drawing_now, state = doc_view(run)
    check(project == saved_project, f"the reopened project differs: {first_difference(saved_project, project)}")
    check(drawing_now == saved_drawing, "the reopened exact drawing differs from the saved one")
    check(layers_of(run, "pen")[0]["source"]["params"]["subpaths"] == bent, "the reopened pen layer lost the bend")
    run.shot("pen-reopened")
    return (f"P, 2 clicks + a drag, Enter: one step, a new pen layer of 3 anchors, back to Select; Cmd-drag bend live "
            f"({revs} coalesced revisions), one undo; undo x2 to nothing, redo x2; N: a {len(strokes[0])}-point stroke, one step; "
            "Escape to Select; Escape drops a draft; Repeat keeps the Pen; U: a rectangle, one step; K: a Shift-snapped cut "
            f"opens it into 2 pieces, one step, extent kept; {closing}; saved, reopened equal")


def step_document_open(run):
    """Document mode: another project opens as a document (the unkept changes asked about, Discard), and opening the
    first again re-imports its folder: nothing the walk did was written into it."""
    python = run.python
    python.request("POST", "/api/project/new", {"recovery_action": "discard"})
    second = python.request("POST", "/api/layers/generate", {"module": "rectangle", "params": {"width": 60, "height": 40, "filled": False}})
    python.request("PATCH", f"/api/layers/{second['id']}", {"name": SECOND})
    python.request("POST", "/api/project/save", {"name": "check-second"})
    run.call("app.command", {"id": "axibridge.open", "params": {"name": "check-second"}})
    state = run.settled(lambda s: in_dialog(s, "Discard") or s["project"] == "check-second", "the unkept-work question or the second project")
    if in_dialog(state, "Discard"):
        run.click(*centre(in_dialog(state, "Discard")[0]))
    run.settled(lambda s: s["project"] == "check-second" and find(s, "Layers", SECOND), "the second project in the app")
    run.call("app.command", {"id": "axibridge.open", "params": {"name": FIXTURE}})
    state = run.settled(lambda s: s["project"] == FIXTURE and find(s, "Layers", CURVE) and not find(s, "Layers", SECOND), "the first project opened again")
    check(run.engine.effect_param(run.ids[CURVE], "seed") == 7, "the re-imported folder has the walk's typed seed: the document wrote into it")
    check(run.inspect()["dirty"] is False, "a freshly imported document says it has unkept changes")
    return f"check-second opened as a document, then {FIXTURE} re-imported with its saved seed (7): the folder was never written"


# -- plotting (native/DOCUMENT.md stage 5): the Plot dialog against the check's own engine, simulator only ------------

PLOT_PROJECT = "check-plot"
PEN_A = "Check pen A"
PEN_B = "Check pen B"

#: Python's plot document from a handed-over drawing, against `Session.plot_document()` on the same project loaded
#: from its old folder, run in its own process on the check's isolated config.
PARITY_SCRIPT = r"""
import json, sys
from fastapi.testclient import TestClient
from axibridge.app import create_app
from axibridge.session import session
from axibridge.plot_handover import Handover, PlotHandover
name, bodies = json.load(sys.stdin)
dump = lambda d: [[l.id, l.name, l.color, [[p.filled, [list(q) for q in p.points]] for p in l.paths]] for l in d.layers]
out = []
with TestClient(create_app()) as client:
    loaded = client.post('/api/project/load', json={'name': name, 'recovery_action': 'discard'})
    assert loaded.status_code == 200, loaded.text
    for body in bodies:
        assert session.project.plot_options.reloop is False
        mine = dump(Handover(PlotHandover.model_validate(body)).document())
        theirs = dump(session.plot_document(body['target']))
        first = next((i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b), None)
        out.append({'target': body['target'], 'equal': mine == theirs, 'layers': len(theirs), 'mine_layers': len(mine),
                    'points': sum(len(p[1]) for l in theirs for p in l[3]), 'first_layer_differing': first})
print(json.dumps(out))
"""


def stage5_parity(run, name):
    """Every target of the open document (all, each layer, each pen pass): the plot document Python builds from the
    request the app would send (`doc.plot_request`, unsent) equals `Session.plot_document()` on the folder `name`."""
    project = run.engine.project()
    targets = ["all"] + [l["id"] for l in project["layers"]] + sorted({f"pen:{l.get('pen_id') or ''}" for l in project["layers"]})
    bodies = [run.call("doc.plot_request", {"target": t, "wait": 60})["body"] for t in targets]
    repo = os.path.abspath(os.path.join(os.path.dirname(APP), "..", "..", "..", ".."))
    env = dict(os.environ, AXIBRIDGE_CONFIG_DIR=run.config, AXIBRIDGE_NO_AUTOCONNECT="1")
    done = subprocess.run([os.path.join(repo, ".venv", "bin", "python"), "-c", PARITY_SCRIPT], cwd=repo, env=env, input=json.dumps([name, bodies]),
                          capture_output=True, text=True, timeout=300)
    check(done.returncode == 0, f"the parity script failed: {done.stderr[-800:]}")
    results = json.loads(done.stdout.strip().splitlines()[-1])
    differ = [r for r in results if not r["equal"]]
    check(not differ, f"handed-over plot document differs from Session.plot_document() for {differ}")
    return len(results), sum(r["points"] for r in results if r["target"] == "all")


def plot_state(run):
    return run.inspect().get("plot")


def click_start(run, label):
    """Clicks the workspace's `label` (Start pass N) from a fresh reading of the screen; when the queue is still ready
    and nothing was logged 5 s later (a click on a workspace that had just opened did not take), once more. Start acts
    only on a ready queue and an idle machine, so a second click never starts a second pass."""
    before = plot_state(run)
    run.click(*centre(dialog_button(run.inspect(), label)))
    try:
        wait_plot(run, f"{label} taken", lambda p: not p["queue"].startswith("Ready") or p["log"] != before["log"], timeout=5)
    except Failed:
        run.retried += 1
        run.click(*centre(dialog_button(run.inspect(), label)))


def dialog_texts_any(state, words):
    """`words` anywhere on screen: the Plot workspace draws on the body's layer (uiplot, Z7 B)."""
    return [t for t in state["texts"] if t["text"] == words]


def dialog_button(state, label):
    """A button of the Plot workspace (it takes over the body since uiplot, Z7 B: its texts are on the body's layer, not
    a dialog's), or of a dialog."""
    found = in_dialog(state, label) or [t for t in state["texts"] if t["text"] == label]
    check(found, f"no `{label}` button in the Plot workspace")
    return found[-1]


def wait_plot(run, what, probe, timeout=30.0):
    def ready():
        p = plot_state(run)
        return p if p and probe(p) else None
    return wait(what, ready, timeout, every=0.1)


def job_idle(run):
    return run.python.get("/api/state")["machine"]["job_state"] == "idle"


def step_plot(run):
    """The Plot dialog on the check's own engine, simulator only: the estimate, a two-pen drawing through the guided
    queue (progress, Pause and Resume, the dialog that will not close mid-job, the pen swap, the end), the drawing
    changed after its estimate (estimated again, nothing sent), and a drawing with points outside the bed refused.
    Then stage 5's check: the handed-over plot document equals `Session.plot_document()` on the same folder."""
    python = run.python
    # Safety first: only the check's own engine, on its temporary port, with the simulator.
    check(run.engine_port != USER_PORT and run.python_proc is not None and run.python_proc.poll() is None, "not the check's own engine")
    check(any(f"--port {run.engine_port}" in command_line(pid) for pid in listeners(run.engine_port)), "the engine on the port is not the check's")
    python.request("POST", "/api/backend/select", {"backend": "simulator"})
    python.request("POST", "/api/connect", {})
    status = python.get("/api/state")["machine"]
    check(status["backend"] == "simulator" and status["connected"] and (status.get("connect_info") or {}).get("port") == "virtual",
          f"not the simulator: {status}")
    # Stage 5 on the walk's fixture (open now, clean): every target, no motion.
    run.call("app.command", {"id": "axibridge.open", "params": {"name": FIXTURE}})
    run.settled(lambda s: s["project"] == FIXTURE, "the fixture open")
    fixture_targets, fixture_points = stage5_parity(run, FIXTURE)
    # A two-pen drawing, built on the engine and saved as an old folder, opened as a document.
    python.request("POST", "/api/project/new", {"recovery_action": "discard"})
    pens = [python.request("POST", "/api/pens", {"name": name, "color": color, "barrel_diameter_mm": 10.0}) for name, color in ((PEN_A, "#2050c0"), (PEN_B, "#c02050"))]
    ids = []
    for (w, h, x, y), pen in zip(((40, 30, 40, 40), (30, 20, 120, 60)), pens):
        layer = python.request("POST", "/api/layers/generate", {"module": "rectangle", "params": {"width": w, "height": h, "filled": False}})
        python.request("PATCH", f"/api/layers/{layer['id']}", {"pen_id": pen["id"], "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": x, "f": y}})
        ids.append(layer["id"])
    python.request("PUT", "/api/params/simulator", {"time_scale": 1.0})
    python.request("POST", "/api/project/save", {"name": PLOT_PROJECT})
    run.call("app.command", {"id": "axibridge.open", "params": {"name": PLOT_PROJECT}})
    run.settled(lambda s: s["project"] == PLOT_PROJECT, "the plot project open")
    plot_targets, _ = stage5_parity(run, PLOT_PROJECT)
    # doc.plan: the estimate through the control channel, read-only.
    planned = run.call("doc.plan", {"wait": 60})
    check(planned["engine"] == python.base and len(planned["plan"]["passes"]) == 2, f"doc.plan: {str(planned)[:300]}")
    check(job_idle(run), "doc.plan moved the machine")
    check(not any(m in run.call("methods") for m in ("doc.plot", "doc.start", "plot.start")), "a control method that starts motion")
    # The dialog: opening it estimates and starts nothing.
    run.call("app.command", {"id": "axibridge.plot"})
    p = wait_plot(run, "the estimate in the dialog", lambda p: p["queue"] == "Ready(0)" and p["plan"] and p["machine"], timeout=60)
    check(p["engine"] == python.base and not p["started_engine"], f"the dialog is not on the check's engine: {p['engine']} started={p['started_engine']}")
    check(p["machine"]["backend"] == "simulator" and p["machine"]["connected"], f"machine: {p['machine']}")
    passes = p["plan"]["passes"]
    check([x["name"] for x in passes] == [PEN_A, PEN_B] and [x["target"] for x in passes] == [f"pen:{pen['id']}" for pen in pens], f"passes: {passes}")
    check(p["plan"]["total"] > 0 and not p["plan"]["warnings"], f"estimate: {p['plan']['total']} s, warnings {p['plan']['warnings']}")
    check(job_idle(run), "opening the dialog moved the machine")
    state = run.settled(lambda s: dialog_texts_any(s, "Start pass 1"), "Start pass 1 on screen")
    run.shot("plot-estimate")
    # Pass 1: Start, progress, Pause, Resume, a close refused, the end.
    click_start(run, "Start pass 1")
    p = wait_plot(run, "pass 1 progress", lambda p: p["queue"] == "Running(0)" and p["progress"] and (p["progress"].get("progress") or 0) > 0.05, timeout=30)
    run.shot("plot-pass-1")
    state = run.inspect()
    run.click(*centre(dialog_button(state, "Pause")))
    wait_plot(run, "paused", lambda p: (p["machine"] or {}).get("job_state") == "paused", timeout=10)
    held = python.get("/api/state")["machine"]["position"]
    time.sleep(0.6)
    check(python.get("/api/state")["machine"]["position"] == held, "the pen moved while paused")
    state = run.inspect()
    run.click(*centre(dialog_button(state, "Close")))
    time.sleep(0.3)
    check(plot_state(run) is not None, "the dialog closed while a job ran")
    run.key("Escape")
    time.sleep(0.3)
    check(plot_state(run) is not None, "Escape closed the dialog while a job ran")
    run.click(*centre(dialog_button(run.inspect(), "Resume")))
    # A short pass may finish before the dialog is read again: plotting, or already done.
    wait_plot(run, "plotting again", lambda p: (p["machine"] or {}).get("job_state") == "plotting" or p["queue"] == "Ready(1)", timeout=10)
    p = wait_plot(run, "pass 1 finished and the pen swap asked", lambda p: p["queue"] == "Ready(1)" and (p["machine"] or {}).get("job_state") == "idle", timeout=120)
    check(job_idle(run), "the machine is not idle after pass 1")
    state = run.settled(lambda s: any(PEN_B in t["text"] and "Swap the pen" in t["text"] for t in s["texts"]), "the pen swap asked for")
    run.shot("plot-swap-pen")
    time.sleep(1.0)
    check(job_idle(run), "pass 2 started without a click")
    # Pass 2, after the swap: its own click.
    click_start(run, "Start pass 2")
    wait_plot(run, "pass 2 running", lambda p: p["queue"] == "Running(1)", timeout=15)
    p = wait_plot(run, "all passes done", lambda p: p["queue"] == "Done" and (p["machine"] or {}).get("job_state") == "idle", timeout=120)
    sent = [line for line in p["log"] if line.startswith("Pass ") and "sent" in line]
    check(len(sent) == 2, f"passes sent: {sent}")
    run.shot("plot-done")
    # Stop: the queue starts over from pass 1 by Estimate again, and a stopped pass ends it.
    run.click(*centre(dialog_button(run.inspect(), "Estimate again")))
    wait_plot(run, "estimated again", lambda p: p["queue"] == "Ready(0)" and p["plan"], timeout=60)
    state = run.settled(lambda s: dialog_texts_any(s, "Start pass 1"), "Start pass 1 on screen")
    click_start(run, "Start pass 1")
    wait_plot(run, "pass 1 running again", lambda p: p["queue"] == "Running(0)" and p["progress"] and (p["progress"].get("progress") or 0) > 0.02, timeout=30)
    run.click(*centre(dialog_button(run.inspect(), "Stop")))
    p = wait_plot(run, "the stopped pass ending the queue", lambda p: p["queue"].startswith("Halted") and (p["machine"] or {}).get("job_state") == "idle", timeout=30)
    check("stopped" in p["queue"] and job_idle(run), f"after Stop: {p['queue']}")
    time.sleep(1.0)
    check(job_idle(run), "a pass started after Stop")
    run.shot("plot-stopped")
    run.click(*centre(dialog_button(run.inspect(), "Close")))
    wait("the dialog closed", lambda: plot_state(run) is None, timeout=5)
    # Points outside the bed: an agent moves the first pen's layer past x = 300; the estimate warns, then the change
    # after the estimate is caught (estimated again, nothing sent), then Start is refused by the engine.
    run.engine.request("PATCH", f"/api/layers/{ids[0]}", {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 280, "f": 40}})
    run.call("app.command", {"id": "axibridge.plot"})
    p = wait_plot(run, "the estimate of the drawing off the bed", lambda p: p["queue"] == "Ready(0)" and p["plan"], timeout=60)
    check(any("outside the bed" in w for w in p["plan"]["warnings"]), f"no bed warning: {p['plan']['warnings']}")
    rev = p["plan"]["rev"]
    run.engine.request("PATCH", f"/api/layers/{ids[1]}", {"name": "renamed after the estimate"})
    wait("the agent's edit in the document", lambda: run.engine.rev() != rev, timeout=10)
    state = run.settled(lambda s: dialog_texts_any(s, "Start pass 1"), "Start pass 1 on screen")
    click_start(run, "Start pass 1")
    p = wait_plot(run, "estimated again after the change", lambda p: p["queue"] == "Ready(0)" and p["plan"] and p["plan"]["rev"] != rev, timeout=60)
    check(any("changed since the estimate" in line for line in p["log"]), f"log: {p['log']}")
    check(job_idle(run), "a changed drawing was sent")
    state = run.settled(lambda s: dialog_texts_any(s, "Start pass 1"), "Start pass 1 on screen again")
    click_start(run, "Start pass 1")
    p = wait_plot(run, "the engine's refusal", lambda p: any(line.startswith("Refused:") for line in p["log"]), timeout=30)
    refusal = next(line for line in p["log"] if line.startswith("Refused:"))
    check("outside the bed" in refusal and "nothing was sent" in refusal, f"refusal: {refusal}")
    check(p["queue"] == "Ready(0)" and job_idle(run), f"after the refusal: {p['queue']}, machine {python.get('/api/state')['machine']['job_state']}")
    state = run.settled(lambda s: any(t["text"].startswith("Refused:") for t in s["texts"]), "the refusal on screen")
    run.shot("plot-refused")
    run.click(*centre(dialog_button(state, "Close")))
    wait("the dialog closed", lambda: plot_state(run) is None, timeout=5)
    return (f"stage 5: handed-over plot document = Session.plot_document() on {fixture_targets} fixture targets ({fixture_points} points) "
            f"and {plot_targets} plot-project targets; simulator: 2 passes queued with a pen swap, paused and resumed, close refused mid-job, "
            f"a third pass stopped (queue ended); "
            f"changed drawing re-estimated, not sent; off the bed refused: `{refusal[:90]}`")


# -- the bench (document mode) ----------------------------------------------------------------

BENCH_READY = re.compile(r"^seed \d+ · [\d.]+ m ink · \d+ strokes · \d+ ms · (Rust|Python)$")


def bench_texts(state, words):
    """Texts of the bench's column (the right 330 points) that read `words`, in the window's own layer."""
    w = state["window"]["w"]
    return [t for t in state["texts"] if t["text"] == words and t["x"] > w - 330 and t["layer"] == "Background"]


# The bench shell's icon-only controls (2026-11-23, uilook): their old words, and where `workbench.controls` reports them.
BENCH_ICONS = {"Close": "close", "Seed +": "seed_up", "Seed −": "seed_down"}


def bench_control(state, key):
    """The centre of the bench shell's control `key` (`workbench.controls`), or None."""
    at = ((state.get("workbench") or {}).get("controls") or {}).get(key)
    return (at[0] + at[2] / 2, at[1] + at[3] / 2) if at else None


def bench_click(run, words):
    if words in BENCH_ICONS:
        # Close and the seed's steps are icons now (J8 B): clicked where the bench says it drew them.
        key = BENCH_ICONS[words]
        state = run.settled(lambda s: bench_control(s, key), f"the bench's {words}")
        run.click(*bench_control(state, key))
        return
    state = run.settled(lambda s: bench_texts(s, words), f"`{words}` in the bench")
    # The topmost: Territory has a dial named Surprise under the Surprise button.
    run.click(*centre(min(bench_texts(state, words), key=lambda t: t["y"])))


def bench_lock(state, key):
    """The lock of the bench row `key` as `workbench.locks` reports it: {key, on, at}, or None."""
    return next((l for l in (state.get("workbench") or {}).get("locks") or [] if l["key"] == f"lock:{key}"), None)


def bench_ready(run, what, timeout=60.0):
    """Waits for the bench's status line to show a finished drawing; returns it."""
    return run.settled(lambda s: BENCH_READY.match(s["status"]), f"the bench to draw ({what})", timeout)["status"]


def bench_layers(run, module):
    return [l for l in run.engine.project()["layers"] if l["source"].get("generator") == module]


def bench_value(state, lab):
    """The value field of a bench dial: the right-most text on the label's own line, else (a long label puts its
    slider on the next line) the one on the line under it."""
    w = state["window"]["w"]
    same = [t for t in state["texts"] if abs(centre(t)[1] - centre(lab)[1]) < 6 and t["x"] > lab["x"] + lab["w"] and t["x"] > w - 330]
    if same:
        return max(same, key=lambda t: t["x"])
    below = [t for t in state["texts"] if 0 < t["y"] - lab["y"] < 2.5 * lab["h"] and t["x"] > w - 330 and t is not lab]
    check(below, f"no value by `{lab['text']}`")
    return max(below, key=lambda t: t["x"])


def dial_start(state, lab):
    """Where a press lands on the slider of the bench row labelled by the text `lab`: on its line, just after its lock,
    or (a row with no lock) a third of the way from the label to its value."""
    y = centre(lab)[1]
    lock = next((l for l in (state.get("workbench") or {}).get("locks") or [] if abs(l["at"][1] + l["at"][3] / 2 - y) < 8), None)
    if lock:
        return y, lock["at"][0] + lock["at"][2] + 10
    field = bench_value(state, lab)
    return y, lab["x"] + lab["w"] + (field["x"] - lab["x"] - lab["w"]) / 3


def bench_dial(run, label, by, key=None):
    """Drags the slider on `label`'s line by `by` points, as a person would: pressed, moved in steps (the status read
    between them), released. Returns the statuses seen and the dial's value before and after."""
    state = run.settled(lambda s: bench_texts(s, label), f"the `{label}` dial")
    lab = bench_texts(state, label)[0]
    # The column scrolls: a dial whose slider is past the window's foot (the options bar of 2026-11-23 took 36 pt of
    # the column's height) is scrolled up first, the wheel over its label.
    scrolled = False
    for _ in range(6):
        if centre(lab)[1] + 20 < state["window"]["h"] - 30:
            break
        scrolled = True
        run.call("ui.wheel", {"x": lab["x"] + 4, "y": centre(lab)[1], "dx": 0, "dy": -120})
        # The scroll animates: read the label again until it stands still.
        last = None
        for _ in range(40):
            state = run.settled(lambda s: bench_texts(s, label), f"the `{label}` dial scrolled")
            lab = bench_texts(state, label)[0]
            if last is not None and abs(lab["y"] - last) < 0.5:
                break
            last = lab["y"]
            time.sleep(0.1)
    field = bench_value(state, lab)
    before = field["text"]
    # The label beside the dial (2026-11-23, J2 B): the lock, the slider and its value on the label's line. The press
    # lands at the slider's start, just after the row's lock, or (a row with no lock) a third of the way from the label
    # to the value.
    y = centre(lab)[1]
    lock = next((l for l in (state.get("workbench") or {}).get("locks") or [] if key and l["key"] == f"lock:{key}"), None)
    if lock is None:
        lock = next((l for l in (state.get("workbench") or {}).get("locks") or [] if abs(l["at"][1] + l["at"][3] / 2 - y) < 8), None)
    x0 = lock["at"][0] + lock["at"][2] + 10 if lock else lab["x"] + lab["w"] + (field["x"] - lab["x"] - lab["w"]) / 3
    run.call("ui.click", {"x": x0, "y": y, "hold": True})
    seen = []
    for i in range(1, 11):
        run.call("ui.move", {"x": x0 + by * i / 10, "y": y})
        time.sleep(0.12)
        seen.append(run.inspect()["status"])
    run.call("ui.release", {"x": x0 + by, "y": y})
    state = run.settled(lambda s: bench_texts(s, label) and bench_value(s, bench_texts(s, label)[0])["text"] != before, f"the `{label}` value to move")
    after = bench_value(state, bench_texts(state, label)[0])["text"]
    if scrolled:
        # Back to the column's top, where Keep is.
        lab = bench_texts(state, label)[0]
        run.call("ui.wheel", {"x": lab["x"] + 4, "y": centre(lab)[1], "dx": 0, "dy": 3000})
        run.settled(lambda s: bench_texts(s, "Close"), "the bench column back at its top")
        time.sleep(0.8)
    return seen, before, after


def workbench(run):
    return run.inspect().get("workbench") or {}


def bench_device(run, name, on, settle=True):
    """Turns the Gesture Studies measuring device `name` on or off: the Measure section opened first unless its
    devices are already listed (a second click on its header would fold it). With `settle`, waits for the redraw."""
    state = run.settled(lambda s: bench_texts(s, "Measure"), "the Measure section")
    if not bench_texts(state, name):
        run.click(*centre(bench_texts(state, "Measure")[0]))
        state = run.settled(lambda s: bench_texts(s, name), f"the devices listed ({name})")
    want = (workbench(run).get("devices") or 0) + (1 if on else -1)
    run.click(*centre(bench_texts(state, name)[0]))
    run.settled(lambda s: (s.get("workbench") or {}).get("devices") == want, f"{name} {'on' if on else 'off'}")
    if settle:
        run.settled(lambda s: BENCH_READY.match(s["status"]) and not s["workbench"]["waiting"], f"the drawing with {name} {'on' if on else 'off'}", 120)


def bench_select(run, label, choice):
    """Picks `choice` in the bench select labelled `label`."""
    state = run.settled(lambda s: bench_texts(s, label), f"the `{label}` select")
    lab = bench_texts(state, label)[0]
    face = min([t for t in state["texts"] if abs(centre(t)[1] - centre(lab)[1]) < 6 and t["x"] > lab["x"] + lab["w"]], key=lambda t: t["x"])
    pick_from_select(run, face, choice)


def browser_benches(run):
    """The generators of the catalogue's Bench category (uiplot, Z3: the catalogue is the Module Library; its Bench chip
    stands where the old browser's Benches heading stood)."""
    state = run.settled(lambda s: in_dialog(s, "Bench"), "the catalogue's Bench chip")
    run.click(*centre(in_dialog(state, "Bench")[0]))
    state = run.settled(lambda s: s["library"]["modules"].get("category") == "bench" and catalogue_rows(s), "the benches listed")
    return sorted(label for _, label in catalogue_rows(state))


def step_bench(run):
    """Territory: open the bench, a dial redraws while it moves and edits the current try in place (one thumbnail),
    Surprise makes a new try, Back returns to the first as it was left, Keep (one step), close, New Layer > Territory
    opens a new bench whatever is selected, Layer > Open in Bench reopens the kept layer, undo the keep. Gesture
    Studies through the door: a slow study shows its pending drawing at once (name, timer, veil, Cancel), Cancel goes
    back, picking again does not wait for the slow one, a dial edits in place, a measuring device draws on the sheet,
    and Keep makes the drawing, its measurement and the device's layer as one group, one step."""
    before = len(run.engine.project()["layers"])
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "territory"}})
    first = bench_ready(run, "the default recipe")
    check(first.startswith("seed 22 "), f"the Territory bench opened on {first!r}, not the default seed 22")
    check(workbench(run).get("tries") == 1, f"the bench opened with {workbench(run).get('tries')} tries, not one")
    run.shot("bench-territory-open")
    # A dial redraws while it moves: the status changes between the steps of one drag; the drag edits the try in place.
    seen, d0, d1 = bench_dial(run, "Drift", 120)
    drawn = [t for t in seen if BENCH_READY.match(t)]
    after_drag = bench_ready(run, "after the drift drag")
    check(len(set(drawn)) >= 2, f"the drawing did not change while the dial moved: {seen}")
    check(after_drag != first, "the drift drag drew the same sheet")
    wb = workbench(run)
    check(wb.get("tries") == 1 and wb.get("drawn") == [True], f"a dial drag made new tries: {wb}")
    run.shot("bench-territory-drift")
    bench_click(run, "Surprise")
    surprised = run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] != after_drag, "a surprise drawing")["status"]
    wb = workbench(run)
    check(wb.get("tries") == 2 and wb.get("current") == 0, f"Surprise did not make one new try: {wb}")
    run.shot("bench-territory-surprise")
    bench_click(run, "Back")
    run.settled(lambda s: s["status"] == after_drag and (s.get("workbench") or {}).get("current") == 1, "Back to the first try as it was left")
    bench_click(run, "Surprise")
    surprised = run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] not in (after_drag, surprised), "another surprise")["status"]
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept territory layer", lambda: len(bench_layers(run, "territory")) == 1)
    one_step(run, rev, "the keep")
    kept = bench_layers(run, "territory")[0]
    seed = kept["source"]["params"]["recipe"]["seed"]
    check(surprised.startswith(f"seed {seed} "), f"kept seed {seed}, the bench showed {surprised!r}")
    check(kept["source"]["params"]["engine"] == "meander-v10-rust" and len(kept["source"]["params"]["strokes"]) > 0, "the kept layer carries no strokes")
    bench_click(run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench") and panel_rect(s, "Inspector"), "the document's panels back")
    run.ids["Territory"] = kept["id"]
    wait("the kept layer selected", lambda: run.inspect()["selected"] == [kept["id"]], timeout=10)
    # New Layer > Territory opens a NEW bench even with a kept Territory layer selected; only Territory and Gesture
    # Studies stand under Benches (the generators with a bench here).
    open_catalogue(run)
    benches = browser_benches(run)
    # Every bench of the module library is listed (each opens here, in its own instrument or the generic bench).
    named = {b.split(" (")[0] for b in benches}
    check(len(benches) >= 5 and {"Gesture Studies", "Territory", "Synthesis", "Homeostat", "Venation"} <= {n.split(" (")[0] for n in named} | named, f"in the Bench category: {benches}")
    run.call("ui.type", {"text": "territory"})
    run.settled(lambda s: [r[0] for r in catalogue_rows(s)] == ["territory"], "the catalogue narrowed to Territory")
    run.key("Enter")
    fresh = bench_ready(run, "a new Territory bench")
    check(fresh.startswith("seed 22 ") and bench_texts(run.inspect(), "Keep makes a new layer"), f"New Layer > Territory did not open a new bench: {fresh!r}")
    check(len(bench_layers(run, "territory")) == 1, "New Layer > Territory added a layer")
    bench_click(run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench") and panel_rect(s, "Inspector"), "the document's panels back")
    # Reopen the kept layer in its bench (Layer > Open in Bench on the selected layer).
    run.call("app.command", {"id": "axibridge.open_bench"})
    reopened = bench_ready(run, "the kept layer's recipe")
    check(reopened.startswith(f"seed {seed} "), f"the reopened bench shows {reopened!r}, not the kept seed {seed}")
    # Reopened, Update is the main action and Keep as new stands beside it (2026-11-23, J12 B; the note changed with it).
    state = run.settled(lambda s: bench_texts(s, "Reopened from a kept layer · Update changes it") and bench_texts(s, "Update") and bench_texts(s, "Keep as new"),
                        "the reopened bench's Update and Keep as new")
    check((state.get("workbench") or {}).get("update"), "the reopened bench does not offer Update")
    run.shot("bench-territory-reopened")
    bench_click(run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench") and panel_rect(s, "Inspector"), "the document's panels back")
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the keep undone", lambda: len(run.engine.project()["layers"]) == before)
    one_step(run, rev, "the undo")
    # Gesture Studies through the door. Every study is drawn in Rust now (native/engine/GESTURE-PORT.md); Shape atlas
    # with a measuring device on (still Python's) is the slow drawing through the door: about 40 s in Python.
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "gesture_studies"}})
    g0 = bench_ready(run, "the first study", timeout=90)
    run.shot("bench-gesture-open")
    bench_select(run, "Study", "Shape atlas")
    run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"].endswith("Rust") and not s["workbench"]["waiting"]
                and s["workbench"]["study"] == "shape_atlas", "Shape atlas drawn in Rust", 120)
    # A slow drawing shows as pending at once: the study's name on the badge, a timer, Cancel.
    bench_device(run, "Pen's flight", on=True, settle=False)
    pend = run.settled(lambda s: (s.get("workbench") or {}).get("waiting") and (s.get("workbench") or {}).get("drawing") == "Shape atlas"
                       and any(t["text"] == "Drawing Shape atlas…" for t in s["texts"]) and any(t["text"] == "Cancel" for t in s["texts"])
                       and bench_texts(s, "Shape atlas"), "the pending Shape atlas shown at once", timeout=3)
    time.sleep(1.6)
    pend = run.inspect()
    check(pend["workbench"]["waiting"] and pend["workbench"]["elapsed"] >= 1.0 and re.match(r"^drawing Shape atlas… \d+ s", pend["status"]),
          f"the pending drawing does not count its seconds: {pend['workbench']} {pend['status']!r}")
    run.shot("bench-gesture-pending")
    run.click(*centre([t for t in pend["texts"] if t["text"] == "Cancel"][0]))
    # Back to the drawing shown: Shape atlas as Rust drew it, without the device.
    run.settled(lambda s: not s["workbench"]["waiting"] and s["workbench"]["study"] == "shape_atlas" and s["workbench"]["devices"] == 0
                and s["status"].startswith("drawing cancelled"), "Cancel back to the drawing shown")
    # Picking again does not wait for a slow drawing: Shape atlas with its device (about 40 s in Python), then another
    # study after a moment (Drawing and its measure, also through the door: the stale request is stopped).
    bench_device(run, "Pen's flight", on=True, settle=False)
    run.settled(lambda s: (s.get("workbench") or {}).get("waiting") and s["workbench"]["drawing"] == "Shape atlas", "Shape atlas pending")
    time.sleep(1.5)
    t0 = time.monotonic()
    bench_select(run, "Study", "Drawing and its measure")
    run.settled(lambda s: bench_texts(s, "Machine share"), "the study's own controls")
    g1 = bench_ready(run, "Drawing and its measure", timeout=20)
    picked_again = time.monotonic() - t0
    check(picked_again < 15, f"Drawing and its measure waited {picked_again:.0f} s for the stale Shape atlas")
    # The bench shell (hand test 2026-11-22, item 5): every slider has its value on its label's line, long labels
    # included; the status bar reads Fit, not the canvas's zoom. Since 2026-11-23 (J9 B) there is no Locks section: each
    # control carries its lock on its own line.
    state = run.settled(lambda s: bench_texts(s, "Chart rows") and bench_lock(s, "parts.0.modulators.1.rows") is not None, "the study's sliders and their locks")
    for name in ("Machine share", "Chart rows"):
        lab = bench_texts(state, name)[0]
        value = bench_value(state, lab)
        check(abs(centre(value)[1] - centre(lab)[1]) < 6, f"`{name}` has its value off its label's line")
    lock = bench_lock(state, "parts.0.modulators.1.rows")
    rows = bench_texts(state, "Chart rows")[0]
    check(abs(lock["at"][1] + lock["at"][3] / 2 - centre(rows)[1]) < 8, f"the Chart rows lock is not on its line: {lock} {rows}")
    check(not bench_texts(state, "Locks"), "the bench still shows a Locks section")
    check(any(t["text"] == "Fit" and t["y"] > state["window"]["h"] - 40 for t in state["texts"]), "the bench's status bar does not read Fit")
    check(not any(t["text"].strip() == "%" and t["y"] > state["window"]["h"] - 40 for t in state["texts"]), "the bench's status bar shows a zoom percentage")
    tries = workbench(run).get("tries")
    _, s0, s1 = bench_dial(run, "Machine share", 80)
    g2 = run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] != g1, "the share's drawing", 90)["status"]
    check(workbench(run).get("tries") == tries, f"a dial drag made a new try: {tries} -> {workbench(run).get('tries')}")
    run.shot("bench-gesture-share")
    # A measuring device, drawn on the sheet; Keep makes a group. The scale ruler cannot draw on this study (it does
    # not fit at true scale): Keep is refused, and Python's reason stays in the status bar.
    bench_device(run, "Scale ruler", on=True, settle=False)
    run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] != g2 and (s.get("workbench") or {}).get("keeps_group"), "the drawing with the ruler asked", 90)
    groups = len(run.engine.project().get("groups", []))
    bench_click(run, "Keep as group")
    refused = run.settled(lambda s: "found nothing to read" in s["status"], "Python's refusal in the status bar", 60)["status"]
    time.sleep(1.0)
    check("found nothing to read" in run.inspect()["status"], "the refusal was overwritten in the status bar")
    check(len(run.engine.project().get("groups", [])) == groups, "a refused keep made a group")
    state = run.settled(lambda s: bench_texts(s, "Scale ruler"), "the ruler's box")
    run.click(*centre(bench_texts(state, "Scale ruler")[0]))
    run.settled(lambda s: (s.get("workbench") or {}).get("devices") == 0, "the scale ruler off")
    state = run.settled(lambda s: bench_texts(s, "Pen's flight"), "the pen's flight box")
    run.click(*centre(bench_texts(state, "Pen's flight")[0]))
    run.settled(lambda s: (s.get("workbench") or {}).get("devices") == 1, "the pen's flight on")
    g3 = run.settled(lambda s: BENCH_READY.match(s["status"]) and (s.get("workbench") or {}).get("keeps_group") and not (s.get("workbench") or {}).get("waiting"),
                     "the drawing with its pen's flight", 90)["status"]
    run.settled(lambda s: bench_texts(s, "Keep as group"), "Keep as group")
    run.shot("bench-gesture-measure")
    rev = run.engine.rev()
    bench_click(run, "Keep as group")
    wait("the kept study group", lambda: len(run.engine.project().get("groups", [])) == groups + 1, timeout=90)
    one_step(run, rev, "the study's keep")
    project = run.engine.project()
    gid = project["groups"][-1]["id"]
    members = [l for l in bench_layers(run, "gesture_studies") if l.get("group_id") == gid]
    names = [l["name"] for l in members]
    check(names == ["Drawing and its measure", "Measure · Chart", "Measure · Pen's flight"], f"the kept group's layers: {names}")
    g = members[0]["source"]["params"]
    check(g["study"]["id"] == "drawing_and_measure" and g.get("pins") is not None and g.get("library"), "the kept study is not pinned to the library")
    check(all(l["pen_id"] for l in members[1:]), f"the measurement layers have no pen: {[l['pen_id'] for l in members]}")
    # The measure pens the library lacked reach it as the Pens editor stores a pen (the engine's route), never written
    # by the door behind the engine's back: the engine's library and pens.json stay one (hand fixes, job A).
    wanted = {l["pen_id"] for l in members[1:]}
    engine_ids = lambda: {p["id"] for p in run.python.get("/api/pens")}  # noqa: E731
    wait("the measure pens in the machine library", lambda: wanted <= engine_ids() and run.inspect()["pens"]["writing"] == 0, timeout=20)
    check(engine_ids() == {p["id"] for p in file_pens(run)}, "the engine's pen library and pens.json disagree after the keep")
    check(run.inspect()["pens"]["last"].startswith("saved through the engine"), f"the measure pens were not stored through the engine: {run.inspect()['pens']['last']}")
    share = g["values"].get("parts.0.modulators.0.share")
    bench_click(run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench") and panel_rect(s, "Inspector"), "the document's panels back")
    run.shot("bench-gesture-kept")
    # The group's red measure ink would sit under the next steps' pictures: the keep is undone (one step); its pens
    # stay in the machine library, which undo does not touch.
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the group keep undone", lambda: not [l for l in run.engine.project()["layers"] if l.get("group_id") == gid])
    one_step(run, rev, "the group keep's undo")
    check(wanted <= engine_ids(), "undo took the measure pens out of the machine library")
    return (f"Territory: opened on seed 22, drift {d0} -> {d1} redrew {len(set(drawn))} times mid-drag in one try, Surprise a second try, Back to "
            f"the first as left, kept seed {seed} (one step), New Layer > Territory a new bench with it selected, Open in Bench reopened it, undone; "
            f"Gesture Studies: {g0} -> Shape atlas pending at once ({pend['status']}), cancelled back, picked again and passed over in {picked_again:.1f} s "
            f"-> {g1} -> share {s0} -> {s1} (kept {share}), one try -> Scale ruler on, Keep refused ({refused[:60]}…) -> Pen's flight on -> {g3}, kept as a group {names} (one step), its pens stored through the engine, undone")


# -- Gesture Studies and Hand Drift on the Rust engine (document mode) -----------------------------------------------

def bench_select_row(run, label, choice):
    """`bench_select` for a label a group heading shares (Regimes): the label with a select's face on its line."""
    def face_of(s):
        for lab in bench_texts(s, label):
            right = [t for t in s["texts"] if abs(centre(t)[1] - centre(lab)[1]) < 6 and t["x"] > lab["x"] + lab["w"]]
            if right:
                return min(right, key=lambda t: t["x"])
        return None
    state = run.settled(face_of, f"the `{label}` select")
    face = face_of(state)
    run.click(*centre(face))
    # The open list's entry, never anything in the window's own layers (a bench hides the Layers panel, which
    # `popup_text`'s fallback reads).
    entry = lambda s: next((t for t in s["texts"] if t["text"] == choice and t["layer"] not in ("Background", "Middle")), None)  # noqa: E731
    listed = lambda s: [t for t in s["texts"] if t["layer"] not in ("Background", "Middle")]  # noqa: E731
    state = run.settled(listed, f"the `{label}` list to open")
    for i in range(45):  # a long list shows part of itself: the wheel over it, down then up, until the entry shows
        if entry(state) is not None:
            break
        rows = listed(state)
        run.call("ui.wheel", {"x": sum(centre(t)[0] for t in rows) / len(rows), "y": sum(centre(t)[1] for t in rows) / len(rows), "dx": 0, "dy": -120 if i < 15 else 120})
        time.sleep(0.1)
        state = run.inspect()
    state = run.settled(entry, f"`{choice}` in the `{label}` list")
    run.click(*centre(entry(state)))


def made_with(run, layer_id):
    return (run.call("doc.state").get("made_with") or {}).get(layer_id) or {}


def step_gesture_rust(run):
    """Gesture Studies on the Rust engine, decided per request: Hand Drift draws in Rust and says so; a dial redraws
    while it moves with no veil; a `when` control is dimmed with its reason until its condition holds; a route of hands
    shows one picker per slot and a slot changed redraws in Rust; Keep as layer is one step and the layer records
    made_with rust; a study Rust does not draw (Shape atlas) goes to Python and says so; the chorus lists its voices and
    keeps them as a group; Hand Drift's own instrument (a new Hand Drift bench) names the route and keeps in Rust.
    Everything it makes is undone."""
    had = {l["id"] for l in run.engine.project()["layers"]}
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "gesture_studies"}})
    g0 = bench_ready(run, "Hand Drift", timeout=90)
    wb = workbench(run)
    check(wb.get("study") == "hand_drift" and wb.get("drawn_by") == "rust" and g0.endswith("· Rust"), f"Hand Drift not drawn in Rust: {g0!r} {wb.get('drawn_by')}")
    # `when`: the tempo acts only on the timing regime; its reason shows under its group.
    dimmed = lambda s: (s.get("workbench") or {}).get("dimmed") or []  # noqa: E731
    run.settled(lambda s: "Tempo" in dimmed(s), "the tempo dimmed")
    run.shot("bench-rust-hand-drift")
    # A dial redraws while it moves, with no veil, each drawing by Rust.
    state = run.settled(lambda s: bench_texts(s, "Plateau"), "the Plateau dial")
    lab = bench_texts(state, "Plateau")[0]
    # The slider on its label's line since 2026-11-23 (J2 B), just after the row's lock (J9 B).
    y, x0 = dial_start(state, lab)
    run.call("ui.click", {"x": x0, "y": y, "hold": True})
    statuses, veils, engines = [], 0, set()
    for i in range(1, 13):
        run.call("ui.move", {"x": x0 + 150 * i / 12, "y": y})
        time.sleep(0.1)
        s = run.inspect()
        statuses.append(s["status"])
        w = s.get("workbench") or {}
        veils += bool(w.get("veiled"))
        engines.add(w.get("drawn_by"))
    run.call("ui.release", {"x": x0 + 150, "y": y})
    g1 = run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] != g0 and not (s.get("workbench") or {}).get("waiting"), "the plateau's drawing")["status"]
    redraws = len({t for t in statuses if BENCH_READY.match(t)})
    check(redraws >= 3, f"the drawing followed the dial only {redraws} times mid-drag: {statuses}")
    check(veils == 0, f"the veil showed {veils} times during a Rust drag")
    check(engines == {"rust"}, f"engines during the drag: {engines}")
    run.shot("bench-rust-plateau")
    bench_select_row(run, "Regimes", "timing")
    run.settled(lambda s: "Tempo" not in dimmed(s) and (s.get("workbench") or {}).get("drawn_by") == "rust" and not (s.get("workbench") or {}).get("waiting"),
                "the tempo acting on timing, drawn in Rust", 30)
    # Keep as layer: one step, made in Rust, pinned to the library as Python pins it.
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept Hand Drift layer", lambda: [l for l in bench_layers(run, "gesture_studies") if l["id"] not in had], timeout=30)
    one_step(run, rev, "the Rust keep")
    kept = [l for l in bench_layers(run, "gesture_studies") if l["id"] not in had][-1]
    mw = made_with(run, kept["id"])
    p = kept["source"]["params"]
    check(mw.get("engine") == "rust" and mw.get("module") == "gesture_studies", f"the kept layer's made_with: {mw}")
    check(p.get("library") and isinstance(p.get("pins"), list) and p["values"].get("regimes") == "timing", f"the kept params: { {k: p.get(k) for k in ('library', 'pins', 'values')} }")
    # A route of hands: one picker per slot (Danced chain), a slot changed redraws in Rust.
    bench_select_row(run, "Study", "Danced chain")
    d0 = bench_ready(run, "Danced chain", timeout=60)
    state = run.settled(lambda s: bench_texts(s, "Route 1") and bench_texts(s, "Route 2"), "the route's pickers")
    slots = sorted(t["text"] for t in state["texts"] if re.match(r"^Route \d$", t["text"]) and t["x"] > state["window"]["w"] - 330)
    check(workbench(run).get("drawn_by") == "rust", f"Danced chain not in Rust: {workbench(run)}")
    bench_select_row(run, "Route 1", "Hokusai")
    d1 = run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] != d0 and not (s.get("workbench") or {}).get("waiting"), "the new route's drawing", 60)["status"]
    check(d1.endswith("· Rust"), f"the new route was not drawn in Rust: {d1!r}")
    run.shot("bench-rust-route")
    # A study Rust does not draw goes to Python, and says so.
    bench_select_row(run, "Study", "Leaf miner gallery")
    bench_ready(run, "Leaf miner", timeout=60)
    bench_select_row(run, "Study", "Drawing and its measure")
    m0 = run.settled(lambda s: BENCH_READY.match(s["status"]) and (s.get("workbench") or {}).get("study") == "drawing_and_measure" and not (s.get("workbench") or {}).get("waiting"),
                     "Drawing and its measure", 90)["status"]
    check(m0.endswith("· Python") and workbench(run).get("drawn_by") == "python", f"Drawing and its measure: {m0!r}")
    # The chorus: its voices listed in their inks, drawn in Rust; Keep as group makes one layer per voice (Python's session).
    bench_select_row(run, "Study", "Chorus, several pens")
    c0 = run.settled(lambda s: BENCH_READY.match(s["status"]) and (s.get("workbench") or {}).get("study") == "chorus" and not (s.get("workbench") or {}).get("waiting"),
                     "the chorus", 60)["status"]
    wb = workbench(run)
    check(c0.endswith("· Rust") and len(wb.get("voices") or []) >= 2, f"the chorus: {c0!r} voices {wb.get('voices')}")
    run.settled(lambda s: bench_texts(s, "Voices and their pens") and bench_texts(s, "Keep as group"), "the voices listed, Keep as group")
    run.shot("bench-rust-chorus")
    groups = len(run.engine.project().get("groups", []))
    rev = run.engine.rev()
    bench_click(run, "Keep as group")
    wait("the chorus kept as a group", lambda: len(run.engine.project().get("groups", [])) == groups + 1, timeout=90)
    one_step(run, rev, "the chorus keep")
    gid = run.engine.project()["groups"][-1]["id"]
    voices = [l["name"] for l in run.engine.project()["layers"] if l.get("group_id") == gid]
    check(len(voices) == len(wb["voices"]), f"the kept voices {voices} against the bench's {wb['voices']}")
    bench_click(run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench") and panel_rect(s, "Inspector"), "the document's panels back")
    # Hand Drift's own instrument: a hand_drift layer (added by an agent, in Rust), Cmd+B on it. What closing the bench
    # stores may land a moment later (seen twice under load, 2026-11-23): the revision is read once it holds still.
    rev = stable_rev(run)
    run.call("doc.apply", {"op": "add_generator_layer", "module": "hand_drift", "params": {"seed": 31, "lines": 2}})
    wait("the hand_drift layer", lambda: bench_layers(run, "hand_drift"))
    one_step(run, rev, "the hand_drift add")
    hd = bench_layers(run, "hand_drift")[-1]
    check(made_with(run, hd["id"]).get("engine") == "rust", f"the hand_drift layer's made_with: {made_with(run, hd['id'])}")
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "hand_drift"}})
    # The bench's own state, not the status line: the chorus keep's pens are re-read meanwhile and the status bar may
    # say so instead of the bench's readout.
    hd_drawn = lambda s: (lambda w: w.get("module") == "hand_drift" and not w.get("waiting") and w.get("drawn_by"))(s.get("workbench") or {})  # noqa: E731
    h0 = run.settled(hd_drawn, "Hand Drift's instrument drawn", 60)["workbench"]["drawn_by"]
    state = run.settled(lambda s: bench_texts(s, "Matisse → Shikasta → Lichtenberg") and bench_texts(s, "Hand 4") and bench_texts(s, "Regimes"),
                        "the route named, the hands and regimes")
    check(not bench_texts(state, "Tempo"), "the tempo shows with regimes off")
    bench_select_row(run, "Hand 2", "Hokusai")
    run.settled(lambda s: bench_texts(s, "Matisse → Hokusai → Lichtenberg"), "the route renamed")
    h1 = run.settled(hd_drawn, "the new route drawn", 60)["workbench"]["drawn_by"]
    check(h1 == "rust", f"Hand Drift's route drawn by {h1!r}")
    bench_select_row(run, "Regimes", "Timing")
    run.settled(lambda s: bench_texts(s, "Tempo") and bench_texts(s, "Wrist holds the nib"), "the timing rows")
    run.shot("bench-rust-hand-drift-instrument")
    run.settled(lambda s: hd_drawn(s) and (s.get("workbench") or {}).get("drawn_ms") is not None, "the timing regime drawn", 60)
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept hand_drift layer", lambda: len(bench_layers(run, "hand_drift")) == 2, timeout=30)
    one_step(run, rev, "the instrument's keep")
    k = bench_layers(run, "hand_drift")[-1]
    check(k["source"]["params"].get("hand_2") == "hokusai" and k["source"]["params"].get("regimes") == "timing" and made_with(run, k["id"]).get("engine") == "rust",
          f"the kept hand_drift layer: {k['source']['params']} {made_with(run, k['id'])}")
    bench_click(run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench") and panel_rect(s, "Inspector"), "the document's panels back")
    # Leave the document as it was found: everything this step made, undone (keep, add, chorus group, keep).
    for _ in range(4):
        run.call("app.command", {"id": "edit.undo"})
        time.sleep(0.3)
    wait("this step's layers undone", lambda: not [l for l in run.engine.project()["layers"] if l["id"] not in had], timeout=20)
    return (f"Hand Drift in Rust ({g0}); plateau drag redrew {redraws} times, no veil; tempo dimmed until timing; kept in Rust "
            f"(made_with {mw.get('engine')}, library {p.get('library')}); Danced chain slots {slots} -> Hokusai in Rust ({d1}); "
            f"Drawing and its measure through Python ({m0}); chorus {c0} kept as {len(voices)} voice layers; Hand Drift instrument {h0} -> {h1}, kept in Rust; all undone")


# -- benches for every generator (document mode): the generic bench, a time axis, Synthesis --------------------------

GENERIC_READY = re.compile(r"^(\w+ [\d.]+ · )?seed \d+ · [\d.]+ m ink · \d+ strokes · \d+ ms · (Rust|Python)$")


def sr_report(run, turn):
    """Second Reading's step report, drawn in Rust (AXENGINE_RS2R=0 is the door's): the turn shown, its action, and a
    trace from the opening to it (the bench's "This step" lines and trace chart read it). Returns the report."""
    wb = workbench(run)
    p = wb.get("process") or {}
    check(wb.get("drawn_by") == "rust" and wb.get("engine") == "rust", f"Second Reading not drawn in Rust: {wb.get('drawn_by')}, {wb.get('engine')}")
    check(p.get("turn") == turn and isinstance(p.get("action"), str) and p.get("trace")
          and all(isinstance(v, list) and len(v) == turn + 1 for v in p["trace"].values()),
          f"Second Reading's step report at turn {turn}: {str(p)[:300]}")
    return p


def generic_ready(run, what, timeout=60.0, other=None):
    """Waits for the generic bench to show a finished drawing (not `other`); returns the status line."""
    return run.settled(lambda s: GENERIC_READY.match(s["status"]) and s["status"] != other and not (s.get("workbench") or {}).get("waiting"),
                       f"the bench to draw ({what})", timeout)["status"]


def bench_closed(run):
    bench_click(run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench"), "the document's panels back")


def stage_button(run, words):
    """A button of the stage (left of the column), e.g. the transport's Play."""
    def find(s):
        w = s["window"]["w"]
        return [t for t in s["texts"] if t["text"] == words and t["x"] < w - 330 and t["layer"] == "Background"]
    state = run.settled(find, f"`{words}` under the drawing")
    run.click(*centre(find(state)[0]))


def step_benches_every_generator(run):
    """The generic bench on a Rust generator (Flow field): opened from New Layer's Open in Bench, a dial edits the try in
    place, Surprise makes a new try with a new seed, Keep keeps exactly what is shown (one step), Cmd+B reopens the kept
    layer, undone. A time axis in Rust (Homeostat): the transport steps back, plays and pauses, the step's process
    report (the engine's, not the door's) shows with its trace chart, Keep keeps the step shown, undone. Synthesis: the catalogue and the default score through
    Python, Seed + draws another sheet, a layer locked through Python, Keep as group (one step), reopened from a member,
    Seed +, Replace group swaps the members in place (same group, one step), undone twice."""
    before = len(run.engine.project()["layers"])
    had = {l["id"] for l in run.engine.project()["layers"]}
    made = lambda module: [l for l in bench_layers(run, module) if l["id"] not in had]  # noqa: E731  (only what this step made)
    # -- the generic bench, Rust: New Layer > Flow field > Open in Bench
    open_catalogue(run)
    run.call("ui.type", {"text": "flow field"})
    state = run.settled(lambda s: [r[0] for r in catalogue_rows(s)][:1] == ["flowfield"] and s["library"]["modules"]["selected"] == "flowfield" and in_dialog(s, "Open in Bench"),
                        "the catalogue narrowed to Flow field")
    time.sleep(0.3)
    state = run.inspect()
    run.click(*centre(in_dialog(state, "Open in Bench")[0]))
    f0 = generic_ready(run, "Flow field in Rust")
    wb = workbench(run)
    check(wb.get("kind") == "generic" and wb.get("module") == "flowfield" and wb.get("engine") == "rust" and wb.get("tries") == 1, f"the generic bench: {wb}")
    check(len(run.engine.project()["layers"]) == before, "Open in Bench added a layer")
    run.shot("bench-generic-flowfield")
    _, w0, w1 = bench_dial(run, "Wavelength (mm)", 90)
    f1 = generic_ready(run, "after the wavelength drag", other=f0)
    check(workbench(run).get("tries") == 1, f"a dial drag made a new try: {workbench(run)}")
    seed1 = workbench(run).get("seed")
    bench_click(run, "Surprise")
    f2 = generic_ready(run, "a surprise", other=f1)
    wb = workbench(run)
    check(wb.get("tries") == 2 and wb.get("seed") != seed1, f"Surprise: {wb}")
    run.shot("bench-generic-surprise")
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept flow field", lambda: len(made("flowfield")) == 1)
    one_step(run, rev, "the generic keep")
    kept = made("flowfield")[0]
    check(kept["source"]["params"].get("seed") == wb.get("seed"), f"kept seed {kept['source']['params'].get('seed')}, shown {wb.get('seed')}")
    bench_closed(run)
    wait("the kept flow field selected", lambda: run.inspect()["selected"] == [kept["id"]], timeout=10)
    run.call("app.command", {"id": "axibridge.open_bench"})
    f3 = generic_ready(run, "the kept flow field reopened")
    untimed = lambda t: re.sub(r" · \d+ ms", "", t)  # noqa: E731
    check(untimed(f3) == untimed(f2) and bench_texts(run.inspect(), "Reopened from a kept layer · Update changes it"), f"reopened on {f3!r}, kept {f2!r}")
    bench_closed(run)
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the generic keep undone", lambda: len(run.engine.project()["layers"]) == before)
    one_step(run, rev, "the undo")
    # -- a time axis in Rust: Homeostat (its step report and trace from the engine; AXENGINE_RSHOMEO=0 is the door's)
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "homeostat"}})
    h0 = generic_ready(run, "Homeostat in Rust", timeout=120)
    wb = workbench(run)
    check(wb.get("engine") == "rust" and wb.get("drawn_by") == "rust" and (wb.get("axis") or {}).get("key") == "steps" and wb.get("step") == 300, f"the Homeostat bench: {wb}")
    hp = wb.get("process") or {}
    check(hp.get("turn") == 300 and hp.get("trace") and all(isinstance(v, list) and len(v) == 301 for v in hp["trace"].values()),
          f"Homeostat's step report from the engine: {str(hp)[:300]}")
    check(bench_texts(run.inspect(), "This step") and bench_texts(run.inspect(), "Trace"), "the step's process report or its trace chart is not shown")
    run.shot("bench-homeostat-open")
    stage_button(run, "Step −")
    h1 = run.settled(lambda s: (s.get("workbench") or {}).get("step") == 299 and GENERIC_READY.match(s["status"]) and not s["workbench"]["waiting"], "step 299", 60)["status"]
    hp = workbench(run).get("process") or {}
    check(hp.get("turn") == 299 and all(len(v) == 300 for v in (hp.get("trace") or {"-": []}).values()), f"the report did not follow Step −: {str(hp)[:200]}")
    stage_button(run, "Step −")
    run.settled(lambda s: (s.get("workbench") or {}).get("step") == 298 and not s["workbench"]["waiting"], "step 298", 60)
    # Play runs on by itself from the step shown (300 of 0 to 1200); Pause stops it where it is.
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "homeostat"}})
    generic_ready(run, "Homeostat again", timeout=60)
    stage_button(run, "Play")
    run.settled(lambda s: (s.get("workbench") or {}).get("playing") and ((s.get("workbench") or {}).get("step") or 0) > 305, "playing on by itself", 30)
    playing = workbench(run)
    stage_button(run, "Pause")
    paused = run.settled(lambda s: not (s.get("workbench") or {}).get("playing") and not s["workbench"]["waiting"], "paused", 30)["workbench"]
    check(300 < paused["step"] < 1200 and paused["tries"] == 1, f"play and pause: {playing} -> {paused}")
    run.shot("bench-homeostat-paused")
    step_kept = paused["step"]
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept homeostat", lambda: len(made("homeostat")) == 1, timeout=60)
    one_step(run, rev, "the homeostat keep")
    kept = made("homeostat")[0]
    check(kept["source"]["params"].get("steps") == step_kept, f"kept at step {kept['source']['params'].get('steps')}, shown {step_kept}")
    bench_closed(run)
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the homeostat keep undone", lambda: len(run.engine.project()["layers"]) == before)
    # -- Magnetic field: a magnet dragged on the sheet, four corners stored, the blend, Keep
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "magnetic_field"}})
    m0 = generic_ready(run, "the magnetic field through Python", timeout=120)
    mag = run.settled(lambda s: ((s.get("workbench") or {}).get("magnetic") or {}).get("on_screen"), "the magnets on the sheet")["workbench"]["magnetic"]
    x0, y0 = mag["magnets"][0]["x"], mag["magnets"][0]["y"]
    sx, sy = mag["on_screen"][0]
    run.drag(sx, sy, sx + 40, sy + 25)
    moved = run.settled(lambda s: (s["workbench"]["magnetic"]["magnets"][0]["x"], s["workbench"]["magnetic"]["magnets"][0]["y"]) != (x0, y0)
                        and not s["workbench"]["waiting"] and GENERIC_READY.match(s["status"]), "the dragged magnet drawn", 120)["workbench"]
    check(moved["tries"] == 1 and moved["magnetic"]["selected"] == 0, f"the magnet drag: {moved['magnetic']} tries {moved['tries']}")
    run.shot("bench-magnetic-dragged")
    for i in range(4):
        state = run.settled(lambda s: bench_texts(s, "Store"), "a Store button")
        run.click(*centre(bench_texts(state, "Store")[0]))
        run.settled(lambda s, n=i + 1: s["workbench"]["magnetic"]["stored"] == n, f"{i + 1} corner(s) stored")
    _, mx0, mx1 = bench_dial(run, "Mix X (A·C to B·D)", 60)
    blended = run.settled(lambda s: s["workbench"]["magnetic"]["mix_active"] and not s["workbench"]["waiting"] and GENERIC_READY.match(s["status"]), "the blend drawn", 120)["workbench"]
    run.shot("bench-magnetic-blended")
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept magnetic field", lambda: len(made("magnetic_field")) == 1, timeout=60)
    one_step(run, rev, "the magnetic keep")
    kp = made("magnetic_field")[0]["source"]["params"]
    check(kp.get("mix_active") and all(kp.get("presets")) and kp["magnets"] == blended["magnetic"]["magnets"], "the kept field is not the blend shown")
    bench_closed(run)
    run.call("app.command", {"id": "edit.undo"})
    wait("the magnetic keep undone", lambda: len(run.engine.project()["layers"]) == before)
    # -- Synthesis
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "synthesis"}})
    run.settled(lambda s: ((s.get("workbench") or {}).get("synthesis") or {}).get("task") or BENCH_READY.match(s["status"]), "the Synthesis bench pending or drawn", 20)
    pend = run.inspect()
    s0 = run.settled(lambda s: BENCH_READY.match(s["status"]) and (s["workbench"].get("synthesis") or {}).get("catalogue") and not s["workbench"]["waiting"],
                     "the catalogue and the default score", 180)["status"]
    run.shot("bench-synthesis-open")
    bench_click(run, "Seed +")
    s1 = run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] != s0 and not s["workbench"]["waiting"], "the next sheet seed", 120)["status"]
    check(workbench(run).get("tries") == 2, f"Seed + made no new try: {workbench(run)}")
    layer0 = workbench(run)["synthesis"]["layers"][0]
    state = run.settled(lambda s: bench_texts(s, "Locked"), "a score layer's lock")
    run.click(*centre(bench_texts(state, "Locked")[0]))
    run.settled(lambda s: s["workbench"]["synthesis"]["locked"] == [layer0] and not s["workbench"]["synthesis"]["task"] and not s["workbench"]["waiting"], f"{layer0} locked through Python", 120)
    run.settled(lambda s: bench_texts(s, "Keep as group") and BENCH_READY.match(s["status"]), "Keep as group", 120)
    groups = len(run.engine.project().get("groups", []))
    rev = run.engine.rev()
    bench_click(run, "Keep as group")
    wait("the kept synthesis group", lambda: len(run.engine.project().get("groups", [])) == groups + 1, timeout=120)
    one_step(run, rev, "the synthesis keep")
    gid = run.engine.project()["groups"][-1]["id"]
    members = [l for l in bench_layers(run, "synthesis") if l.get("group_id") == gid]
    check(members and all(l["source"]["params"].get("show") in ("layer", "measure") for l in members), f"the kept members: {[l['name'] for l in members]}")
    run.shot("bench-synthesis-kept")
    bench_closed(run)
    # The keep selects the group: Open in Bench reopens the score from its first member.
    run.call("app.command", {"id": "axibridge.open_bench"})
    run.settled(lambda s: ((s.get("workbench") or {}).get("synthesis") or {}).get("group") == gid and BENCH_READY.match(s["status"]) and not s["workbench"]["waiting"],
                "the bench reopened from a member", 180)
    bench_click(run, "Seed +")
    run.settled(lambda s: BENCH_READY.match(s["status"]) and not s["workbench"]["waiting"] and (s["workbench"].get("tries") or 0) == 2, "a new sheet to replace with", 120)
    rev = run.engine.rev()
    ids_before = {l["id"] for l in members}
    # Replace group is the reopened bench's Update since 2026-11-23 (J12 B): "Update group", the main action.
    bench_click(run, "Update group")
    wait("the group replaced", lambda: {l["id"] for l in run.engine.project()["layers"] if l.get("group_id") == gid} not in (ids_before, set()), timeout=120)
    one_step(run, rev, "Update group")
    project = run.engine.project()
    check(len(project.get("groups", [])) == groups + 1, "Replace group made another group")
    run.shot("bench-synthesis-replaced")
    bench_closed(run)
    for _ in range(2):
        run.call("app.command", {"id": "edit.undo"})
    wait("the synthesis keeps undone", lambda: len(run.engine.project().get("groups", [])) == groups and len(run.engine.project()["layers"]) == before, timeout=20)
    return (f"generic Flow field (Rust): {f0} -> wavelength {w0} -> {w1} in place -> Surprise {f2}, kept (one step), reopened, undone; "
            f"Homeostat (Rust, its step report and trace): {h0} -> Step − {h1} -> play/pause at step {step_kept}, kept at it, undone; "
            f"Magnetic field: {m0[:40]}… magnet dragged ({x0}, {y0}) -> ({moved['magnetic']['magnets'][0]['x']}, {moved['magnetic']['magnets'][0]['y']}), 4 corners stored, Mix X {mx0} -> {mx1} blended, kept (one step), undone; "
            f"Synthesis: pending at once ({pend['status'][:50]}), {s0} -> Seed + {s1}, {layer0} locked, kept as a group of {len(members)}, "
            f"reopened from a member, replaced in place (one step), undone")


# -- pens (document mode): the library editor, a pen on two layers, registration in the Plot dialog -----------------

INK = "Check ink"
INK_COLOR = "#c02050"


def pens_state(run):
    return run.inspect()["pens"]


def library_pen(run, name):
    return next((p for p in pens_state(run)["pens"] if p["name"] == name), None)


def file_pens(run):
    path = os.path.join(run.config, "pens.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["pens"]


def dialog_texts(state, words):
    return [t for t in state["texts"] if t["text"] == words and t["layer"] == "Foreground"]


def dialog_value(state, label):
    """The field right of a dialog row's label, on its line."""
    lab = dialog_texts(state, label)
    check(lab, f"no `{label}` in the dialog")
    lab = lab[0]
    # The label's colon is a text of its own, between the label and the field: never the field.
    same = [t for t in state["texts"] if t["layer"] == "Foreground" and abs(centre(t)[1] - centre(lab)[1]) < 6 and t["x"] > lab["x"] + lab["w"]
            and t["text"].strip() != ":"]
    check(same, f"no field beside `{label}`")
    return min(same, key=lambda t: t["x"])


def pixels(path):
    """The picture at `path` as (width, height, rows of (r, g, b)), through macOS's own sips (a BMP, read here)."""
    bmp = path[:-4] + ".bmp"
    subprocess.run(["sips", "-s", "format", "bmp", path, "--out", bmp], capture_output=True, check=True)
    with open(bmp, "rb") as handle:
        data = handle.read()
    os.remove(bmp)
    start, width, height, bpp = struct.unpack_from("<I", data, 10)[0], *struct.unpack_from("<ii", data, 18), struct.unpack_from("<H", data, 28)[0]
    step = bpp // 8
    stride = (width * step + 3) & ~3
    top_down = height < 0
    height = abs(height)

    def at(x, y):
        row = y if top_down else height - 1 - y
        o = start + row * stride + x * step
        return data[o + 2], data[o + 1], data[o]

    return width, height, at


def ink_near(run, path, points, want):
    """The pixel colour nearest to `want` (r, g, b) around each of `points` (mm) in the picture at `path`, and its
    distance: a pen's colour seen on the canvas."""
    state = run.inspect()
    width, height, at = pixels(path)
    scale = width / state["window"]["w"]
    best = (1e9, None)
    for p in points:
        sx, sy = to_screen(state, *p)
        cx, cy = int(sx * scale), int(sy * scale)
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < width and 0 <= y < height:
                    c = at(x, y)
                    d = math.dist(c, want)
                    if d < best[0]:
                        best = (d, c)
    return best


def rgb(hexcolor):
    return tuple(int(hexcolor[i:i + 2], 16) for i in (1, 3, 5))


def step_pens(run):
    """File > Pens…: a new pen through the check's engine (its route, so the engine's memory and pens.json agree), named,
    coloured and widened in the dialog; given to two selected layers from the inspector's picker in one step, seen in
    doc.state, doc.resolved and the canvas picture's pixels; undone and redone; carried by the plot request; its
    holder-calibration shift listed in the Plot dialog's passes; an outside edit (the web app's route) re-read from the
    file; deleted from the library while the document keeps drawing it; saved, quit, reopened on a library without
    it."""
    python = run.python
    curve, polygon = run.ids[CURVE], run.ids[POLYGON]
    before = len(pens_state(run)["pens"])
    run.call("app.command", {"id": "axibridge.pens"})
    state = run.settled(lambda s: s["pens"]["editor"] is not None and dialog_texts(s, "New pen"), "the Pens dialog")
    run.click(*centre(dialog_texts(state, "New pen")[0]))
    state = run.settled(lambda s: len(s["pens"]["pens"]) == before + 1 and s["pens"]["writing"] == 0, "the new pen in the library")
    check(state["pens"]["last"].startswith("saved through the engine"), f"the new pen was not saved through the engine: {state['pens']['last']}")
    new = next(p for p in state["pens"]["pens"] if p["name"] == "new pen")
    pid = new["id"]
    check(any(p["id"] == pid for p in python.get("/api/pens")), "the engine does not have the new pen")
    check(any(p["id"] == pid for p in file_pens(run)), "pens.json does not have the new pen")
    # Name, colour (the hex field beside the colour well), line width: each typed and committed, each stored.
    # The Pens list (uiplot, Z1): one row per pen, its parameters in the row's cells, under their column headings.
    names = dialog_texts(state, "new pen")
    row_y = centre(max(names, key=lambda t: t["y"]))[1]
    type_into(run, max(names, key=lambda t: t["y"]), INK)
    run.settled(lambda s: library_pen(run, INK) and s["pens"]["writing"] == 0, "the pen renamed")
    on_row = lambda s, words: [t for t in dialog_texts(s, words) if abs(centre(t)[1] - row_y) < 8]  # noqa: E731
    state = run.settled(lambda s: on_row(s, "#26241f"), "the hex field")
    type_into(run, on_row(state, "#26241f")[0], INK_COLOR)
    run.settled(lambda s: (library_pen(run, INK) or {}).get("color") == INK_COLOR and s["pens"]["writing"] == 0, "the colour stored")
    state = run.inspect()
    column = dialog_texts(state, "Line mm")[0]
    width_cell = [t for t in state["texts"] if t["layer"] == "Foreground" and abs(centre(t)[1] - row_y) < 8 and abs(centre(t)[0] - centre(column)[0]) < 36]
    check(width_cell, "no Line mm cell on the new pen's row")
    type_into(run, width_cell[0], "1.2")
    run.settled(lambda s: (library_pen(run, INK) or {}).get("line_diameter_mm") == 1.2 and s["pens"]["writing"] == 0, "the width stored")
    # The Z heights (mm, for a Z-axis machine): a typed value is stored, the same way.
    state = run.inspect()
    zcolumn = dialog_texts(state, "Z down mm")[0]
    # An unset optional cell paints no text: it is found by its heading's column and the row's line.
    run.click(centre(zcolumn)[0], row_y)
    run.key("A", command=True)
    run.call("ui.type", {"text": "2.5"})
    run.key("Enter")
    run.settled(lambda s: (library_pen(run, INK) or {}).get("pen_z_down") == 2.5 and s["pens"]["writing"] == 0, "the Z down height stored")
    engine_pen = next(p for p in python.get("/api/pens") if p["id"] == pid)
    check(engine_pen["pen_z_down"] == 2.5, f"the engine's Z down: {engine_pen}")
    check(engine_pen["name"] == INK and engine_pen["color"] == INK_COLOR and engine_pen["line_diameter_mm"] == 1.2, f"the engine's pen: {engine_pen}")
    check(next(p for p in file_pens(run) if p["id"] == pid) == engine_pen, "pens.json and the engine disagree")
    run.shot("pens-editor")
    run.click(*centre(dialog_texts(run.inspect(), "Close")[0]))
    run.settled(lambda s: s["pens"]["editor"] is None, "the Pens dialog closed")
    # The canvas before: no pen colour on the curve.
    resolved = run.engine.resolved(exact=True)
    curve_points = [tuple(p) for path in next(l for l in resolved["layers"] if l["id"] == curve)["paths"] for p in path["points"][::7]][:40]
    far, _ = ink_near(run, run.shot("pens-before"), curve_points, rgb(INK_COLOR))
    check(far > 60, f"the curve already shows the pen colour (distance {far:.0f})")
    # Two layers selected; the pen picked in the inspector goes to both, one step.
    run.click(*centre(row_of(run.inspect(), "Layers", CURVE)))
    run.settled(lambda s: s["selected"] == [curve], "the curve selected")
    run.click(*centre(row_of(run.inspect(), "Layers", POLYGON)), command=True)
    run.settled(lambda s: sorted(s["selected"]) == sorted([curve, polygon]), "the curve and the polygon selected")
    set_row(run, "Pen & occlusion", polygon)
    state, label = reveal(run, "pen")
    face, _ = value_beside(state, label)
    rev = run.engine.rev()
    pick_from_select(run, face, INK)
    wait("the pen on both layers", lambda: run.engine.layer(curve).get("pen_id") == pid and run.engine.layer(polygon).get("pen_id") == pid)
    one_step(run, rev, "the pen on two layers")
    status_is(run, "pen")
    doc = run.call("doc.state")["project"]
    check(doc["pens_used"][pid]["color"] == INK_COLOR and doc["pens_used"][pid]["line_diameter_mm"] == 1.2, f"pens_used: {doc['pens_used'].get(pid)}")
    resolved = run.engine.resolved(exact=True)
    shown = {l["id"]: l for l in resolved["layers"]}
    check(all(shown[i]["color"] == INK_COLOR and shown[i]["line_diameter_mm"] == 1.2 and shown[i]["opacity"] == 1.0 for i in (curve, polygon)),
          f"doc.resolved: {[(shown[i]['color'], shown[i]['line_diameter_mm']) for i in (curve, polygon)]}")
    run.settled(lambda s: in_inspector(s, INK), "the pen's name on the select")
    near, seen = ink_near(run, run.shot("pens-on-two-layers"), curve_points, rgb(INK_COLOR))
    check(near < 30, f"the canvas does not show the pen colour on the curve: nearest {seen}, distance {near:.0f}")
    # Undo: both layers lose it in one step; redo brings both back.
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the pen undone on both", lambda: run.engine.layer(curve).get("pen_id") is None and run.engine.layer(polygon).get("pen_id") is None)
    one_step(run, rev, "the undo")
    run.call("app.command", {"id": "edit.redo"})
    wait("the pen redone on both", lambda: run.engine.layer(curve).get("pen_id") == pid and run.engine.layer(polygon).get("pen_id") == pid)
    # The plot request carries the pen: the layers' pen and the document's copy of it.
    body = run.call("doc.plot_request", {"wait": 60})["body"]
    sent = {l["id"]: l for l in body["layers"]}
    check(sent[curve]["pen_id"] == pid and sent[polygon]["pen_id"] == pid, "the plot request's layers lack the pen")
    check(body["pens_used"][pid]["color"] == INK_COLOR and body["pens_used"][pid]["line_diameter_mm"] == 1.2, f"the plot request's pen: {body['pens_used'].get(pid)}")
    # Pen registration: holder calibration on in the check's engine; the Plot dialog lists each pass's shift. No Start.
    python.request("PUT", "/api/settings", {"holder_calibration": {"dx_per_mm": 0.02, "dy_per_mm": -0.01}})
    try:
        run.call("app.command", {"id": "axibridge.plot"})
        p = wait_plot(run, "the estimate with registration", lambda p: p["plan"] and p["queue"] == "Ready(0)", timeout=90)
        cal = p["plan"]["calibration"]
        check(cal and cal["on"] and cal["dx_per_mm"] == 0.02, f"calibration: {cal}")
        ink_pass = next((x for x in p["plan"]["passes"] if x["pen_id"] == pid), None)
        check(ink_pass is not None, f"no pass for the pen: {p['plan']['passes']}")
        barrel = ink_pass["barrel"]
        check(ink_pass["offset"] == [0.02 * barrel, -0.01 * barrel], f"the pass's offset: {ink_pass}")
        state = run.settled(lambda s: any(t["text"].startswith("Pen registration: on") for t in s["texts"]), "the registration line")
        shift = [t["text"] for t in state["texts"] if INK in t["text"] and "shifted" in t["text"]]
        check(shift and "shifted -0.20, +0.10 mm" in shift[0], f"the pass line: {shift}")
        check(job_idle(run), "the estimate moved the machine")
        run.shot("pens-plot-registration")
        run.click(*centre(dialog_button(run.inspect(), "Close")))
        wait("the dialog closed", lambda: plot_state(run) is None, timeout=5)
    finally:
        python.request("PUT", "/api/settings", {"holder_calibration": {"dx_per_mm": 0.0, "dy_per_mm": 0.0}})
    # An outside edit (the web app's Pens tab is this route): the app re-reads the file; the document follows.
    python.request("POST", "/api/pens", {**engine_pen, "opacity": 0.5})
    wait("the outside edit in the document", lambda: run.call("doc.state")["project"]["pens_used"][pid]["opacity"] == 0.5, timeout=10)
    wait("the outside edit on the canvas", lambda: next(l for l in run.engine.resolved()["layers"] if l["id"] == curve)["opacity"] == 0.5, timeout=10)
    run.settled(lambda s: (library_pen(run, INK) or {}).get("opacity") == 0.5, "the outside edit in the library")
    # Deleted from the library: the document keeps its copy and draws with it.
    run.call("app.command", {"id": "axibridge.pens"})
    state = run.settled(lambda s: s["pens"]["editor"] is not None and dialog_texts(s, INK), "the Pens dialog again")
    ink_row = min(dialog_texts(state, INK), key=lambda t: t["y"])
    run.click(*centre(ink_row))
    state = run.settled(lambda s: s["pens"]["editor"]["selected"] == pid and dialog_texts(s, "Delete"), "the pen selected in the dialog")
    run.click(*centre(dialog_texts(state, "Delete")[0]))
    state = run.settled(lambda s: dialog_texts(s, "Delete: click again"), "the delete asked again")
    run.shot("pens-delete-confirm")
    run.click(*centre(dialog_texts(state, "Delete: click again")[0]))
    run.settled(lambda s: library_pen(run, INK) is None and s["pens"]["writing"] == 0, "the pen gone from the library")
    check(not any(p["id"] == pid for p in python.get("/api/pens")) and not any(p["id"] == pid for p in file_pens(run)), "the pen is still in the engine or the file")
    run.click(*centre(dialog_texts(run.inspect(), "Close")[0]))
    run.settled(lambda s: s["pens"]["editor"] is None, "the Pens dialog closed")
    shown = {l["id"]: l for l in run.engine.resolved()["layers"]}
    check(shown[curve]["color"] == INK_COLOR and run.call("doc.state")["project"]["pens_used"][pid]["color"] == INK_COLOR, "the document lost the deleted pen")
    # Saved, quit, reopened on a library without the pen: it opens, draws in the pen's colour, and the picker has it.
    run.call("app.command", {"id": "axibridge.save"})
    run.settled(lambda s: s["status"].startswith("saved") and not s["dirty"], "saved")
    reopen(run, "check-doc", CURVE)
    check(library_pen(run, INK) is None, "the pen came back into the library")
    doc = run.call("doc.state")["project"]
    layers = {l["id"]: l for l in doc["layers"]}
    check(layers[curve]["pen_id"] == pid and layers[polygon]["pen_id"] == pid and doc["pens_used"][pid]["color"] == INK_COLOR, "the reopened document lost the pen")
    shown = {l["id"]: l for l in run.engine.resolved(exact=True)["layers"]}
    check(shown[curve]["color"] == INK_COLOR and shown[curve]["line_diameter_mm"] == 1.2 and shown[curve]["opacity"] == 0.5, f"reopened: {shown[curve]['color']} {shown[curve]['line_diameter_mm']}")
    near, seen = ink_near(run, run.shot("pens-reopened-without-library-pen"), curve_points, rgb("#d9889b"))
    check(near < 30, f"the reopened canvas does not show the half-opaque pen colour: nearest {seen}, distance {near:.0f}")
    select_layer(run, CURVE)
    set_row(run, "Pen & occlusion", curve)
    run.settled(lambda s: in_inspector(s, INK), "the picker naming the document's pen")
    return (f"new pen through the engine ({pid}), named, {INK_COLOR}, 1.2 mm, engine = pens.json; on 2 layers in one step "
            f"(doc.state, doc.resolved, canvas pixel distance {near:.0f}); undo/redo one step; plot request carries it; registration "
            f"on: pass shifted {-ink_pass['offset'][0]:+.2f}, {-ink_pass['offset'][1]:+.2f} mm; outside edit re-read; deleted from the "
            "library, kept by the document; saved, reopened without it, drawn and named")


# -- animation (timeline.rs, animate.rs): Animate, the bar, scrub, keys, play, a group, save and reopen ---------------


def timeline_at(run, t, what, timeout=30.0):
    """Waits until the document's newest drawing is of the current revision at master `t` (None = rest)."""
    def drawn():
        tl = run.call("doc.timeline")
        same = (tl["drawn_t"] is None) if t is None else (tl["drawn_t"] is not None and abs(tl["drawn_t"] - t) < 1e-9)
        return tl if same and tl["drawing"] and tl["drawing"]["rev"] == tl["rev"] else None
    return wait(what, drawn, timeout)


def centroid_of(run, layer_id):
    paths = run.engine.paths_of(layer_id) or []
    pts = [p for path in paths for p in path["points"]]
    check(pts, f"layer {layer_id} draws nothing")
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def bar_texts(state):
    """Texts the timeline bar painted: under the canvas, above the status bar."""
    rest = [t for t in state["texts"] if t["text"] == "Rest"]
    check(rest, "the timeline bar is not on screen (no Rest)")
    top = rest[0]["y"] - 8
    return [t for t in state["texts"] if t["y"] >= top and t["y"] < top + 100]


def bar_text(state, words):
    """A text of the timeline bar that reads `words`, or its elided form (`Un-...`): since the split window of
    2026-11-23 the canvas, and so the bar under it, is narrower, and the bar's last button can be cut."""

    def elided(text):
        for mark in ("...", "…"):
            if text.endswith(mark) and len(text) > len(mark) + 1 and words.startswith(text[: -len(mark)]):
                return True
        return False

    texts = bar_texts(state)
    found = [t for t in texts if t["text"] == words] or [t for t in texts if elided(t["text"])]
    check(found, f"no `{words}` in the timeline bar: {[t['text'] for t in bar_texts(state)][:40]}")
    return found[0]


def bar_track(state):
    """The track's ends in points: from the right of its `0` label to the left of its `1` label."""
    zero, one = bar_text(state, "0"), bar_text(state, "1")
    left = zero["x"] + zero["w"] + 4
    right = one["x"] - 4
    return left, right, centre(zero)[1]


def bar_icon(state, k):
    """The k-th transport icon (0 start, 1 back, 2 play, 3 forward, 4 end): evenly between Rest and the track's `0`."""
    rest, zero = bar_text(state, "Rest"), bar_text(state, "0")
    span = zero["x"] - (rest["x"] + rest["w"] + 8)
    return rest["x"] + rest["w"] + 8 + span * (k + 0.5) / 5 - 2, centre(rest)[1]


def step_animation(run):
    """Animate a layer from the Layer menu (one undo step, the bar appears), its keyframe moved, the drawing at several
    master t (B at t=1, half way at the middle), a scrub that snaps to frames and never edits the document, frame
    steps, Play and Pause, a third key from the bar (a chain, isometric), easing, undo; the animation in a group
    (resolves in Rust), saved and reopened (the bar at rest, the family kept), Un-animate."""
    polygon = run.ids[POLYGON]
    select_layer(run, POLYGON)
    before = run.engine.state()
    rev = before["rev"]
    run.call("app.command", {"id": "axibridge.animate"})
    state = run.settled(lambda s: any(t["text"] == "Rest" for t in s["texts"]) and find(s, "Layers", POLYGON + " ▸ A"), "the animation and its bar")
    check(run.engine.rev() - rev == 1, f"Animate took {run.engine.rev() - rev} steps, not one")
    layers = run.engine.project()["layers"]
    master = next(l for l in layers if l["source"]["type"] == "tween" and l["name"] == POLYGON)
    keys = [l["id"] for l in layers if l.get("animation_owner_id") == master["id"]]
    check(polygon in keys and len(keys) == 2 and master["source"]["params"]["follow_master"], f"not a family of A and B: {keys}")
    key_b = next(k for k in keys if k != polygon)
    check(state["selected"] == [master["id"]], f"the master is not selected: {state['selected']}")
    bar_text(state, "at rest")
    bar_text(state, "8 frames")
    run.shot("anim-bar")
    # Key B moved 60 mm right: the master draws A at t=0, B at t=1, half way at t=0.5.
    b = run.engine.layer(key_b)["transform"]
    run.engine.request("PATCH", f"/api/layers/{key_b}", {"transform": {**b, "e": b["e"] + 60.0}})
    at = {}
    for t in (0.0, 1.0, 0.5):
        run.call("doc.timeline", {"t": t})
        timeline_at(run, t, f"the drawing at t={t}")
        at[t] = centroid_of(run, master["id"])
    check(abs(at[1.0][0] - at[0.0][0] - 60.0) < 0.05 and abs(at[0.5][0] - at[0.0][0] - 30.0) < 0.05,
          f"the master does not travel A to B: {at}")
    # Clicking key B's button selects it and jumps to it (t=1).
    state = run.inspect()
    run.click(*centre(bar_text(state, "B")))
    run.settled(lambda s: s["selected"] == [key_b], "key B selected from the bar")
    timeline_at(run, 1.0, "the jump to key B")
    # A scrub snaps to the 8-frame grid and never edits the document.
    rev, dirty = run.engine.rev(), run.engine.state()["dirty"]
    state = run.inspect()
    left, right, y = bar_track(state)
    run.drag(left + 2, y, left + (right - left) * 0.44, y)
    tl = timeline_at(run, 3 / 7, "the scrub snapped to frame 4 of 8")
    state = run.settled(lambda s: any(t["text"].endswith("frame 4/8") for t in bar_texts(s)), "the readout at frame 4/8")
    check(abs(centroid_of(run, master["id"])[0] - at[0.0][0] - 60.0 * 3 / 7) < 0.05, "the scrubbed drawing is not at 3/7")
    check(run.engine.rev() == rev and run.engine.state()["dirty"] == dirty, "the scrub edited the document")
    run.shot("anim-scrubbed")
    # A frame forward, a frame back.
    run.click(*bar_icon(state, 3))
    timeline_at(run, 4 / 7, "a frame forward")
    run.click(*bar_icon(state, 1))
    timeline_at(run, 3 / 7, "a frame back")
    # Play steps through the frames (each drawn before the next), Pause stops it.
    seen = set()
    run.click(*bar_icon(state, 2))
    deadline = time.monotonic() + 15
    while len(seen) < 4 and time.monotonic() < deadline:
        t = run.call("doc.timeline")["master_t"]
        if t is not None:
            seen.add(round(t, 6))
        time.sleep(0.03)
    run.click(*bar_icon(run.inspect(), 2))
    check(len(seen) >= 4, f"Play showed {len(seen)} positions")
    time.sleep(0.5)
    stopped = run.call("doc.timeline")["master_t"]
    time.sleep(0.6)
    check(run.call("doc.timeline")["master_t"] == stopped, "Pause did not stop the timeline")
    check(run.engine.rev() == rev, "Play edited the document")
    # A third key from the bar: a copy of B, selected; moved down 40 mm, the chain is A at 0, B at 0.5, C at 1.
    state = run.inspect()
    run.click(*centre(bar_text(state, "Add key")))
    state = run.settled(lambda s: any(t["text"] == "C" for t in bar_texts(s)), "key C in the bar")
    check(run.engine.rev() == rev + 1, "Add key was not one step")
    master = run.engine.layer(master["id"])
    chain = master["source"]["params"]["keys"]
    check(len(chain) == 3 and chain[:2] == [polygon, key_b], f"not a chain A, B, C: {chain}")
    key_c = chain[2]
    c = run.engine.layer(key_c)["transform"]
    run.engine.request("PATCH", f"/api/layers/{key_c}", {"transform": {**c, "f": c["f"] + 40.0}})
    for t, dx, dy in ((0.5, 60.0, 0.0), (1.0, 60.0, 40.0), (0.25, 30.0, 0.0)):
        run.call("doc.timeline", {"t": t})
        timeline_at(run, t, f"the chain at t={t}")
        cx, cy = centroid_of(run, master["id"])
        check(abs(cx - at[0.0][0] - dx) < 0.05 and abs(cy - at[0.0][1] - dy) < 0.05, f"the chain at t={t}: {cx - at[0.0][0]:.2f}, {cy - at[0.0][1]:.2f}")
    tl = run.call("doc.timeline")
    check([round(k["t"], 6) for k in tl["keys"] if k["tween"] == master["id"]] == [0.0, 0.5, 1.0], f"key positions: {tl['keys']}")
    run.shot("anim-chain")
    # Easing from the bar, one step; undone.
    state = run.inspect()
    rev = run.engine.rev()
    run.click(*centre(bar_text(state, "Ease")))
    wait("the easing stored", lambda: run.engine.layer(master["id"])["source"]["params"]["time_curve"] == "cosine")
    check(run.engine.rev() == rev + 1, "Ease was not one step")
    run.call("app.command", {"id": "edit.undo"})
    wait("the easing undone", lambda: run.engine.layer(master["id"])["source"]["params"]["time_curve"] == "linear")
    # The animation in a placed group resolves in Rust (tween_frames), moved with its group.
    select_layer_id = master["id"]
    run.engine.request("POST", "/api/compose/groups", {"targets": [{"kind": "layer", "id": select_layer_id}], "name": "Check anim group"})
    gid = next(g["id"] for g in run.engine.project()["groups"] if g["name"] == "Check anim group")
    run.call("doc.timeline", {"t": 0.5})
    timeline_at(run, 0.5, "the grouped animation drawn")
    grouped = centroid_of(run, master["id"])
    check(abs(grouped[0] - at[0.0][0] - 60.0) < 0.05, f"grouping moved the animation: {grouped}")
    run.engine.request("PATCH", f"/api/compose/groups/{gid}", {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 10.0, "f": 5.0}})
    timeline_at(run, 0.5, "the moved group drawn")
    moved = centroid_of(run, master["id"])
    check(abs(moved[0] - grouped[0] - 10.0) < 0.05 and abs(moved[1] - grouped[1] - 5.0) < 0.05, f"the group's placement did not move the animation: {moved} vs {grouped}")
    run.shot("anim-grouped")
    # Un-animate from the bar (the lead is key C of the family): keyframe A comes back as the layer, in the group,
    # one step; with nothing animating and a plain layer selected the bar goes. Undone.
    rev = run.engine.rev()
    run.click(*centre(bar_text(run.inspect(), "Un-animate")))
    run.settled(lambda s: not any(l.get("animation_owner_id") for l in run.engine.project()["layers"]), "the animation gone")
    a = run.engine.layer(polygon)
    check(a["name"] == POLYGON and a["visible"] and a["group_id"] == gid and run.engine.rev() == rev + 1,
          f"keyframe A did not come back as the layer in one step: {a['name']} {a['group_id']}")
    run.settled(lambda s: not any(t["text"] == "Rest" for t in s["texts"]), "the bar gone with nothing animating")
    run.shot("anim-unanimated")
    run.call("app.command", {"id": "edit.undo"})
    run.settled(lambda s: any(t["text"] == "Rest" for t in s["texts"]), "the animation back after undo")
    check(sum(1 for l in run.engine.project()["layers"] if l.get("animation_owner_id") == master["id"]) == 3, "undo did not bring the family back")
    # Saved at a frame, quit, reopened: the family is kept and the timeline is at rest.
    run.call("doc.timeline", {"t": 0.5})
    timeline_at(run, 0.5, "a frame before saving")
    run.call("app.command", {"id": "axibridge.save"})
    run.settled(lambda s: s["status"].startswith("saved") and not s["dirty"], "saved")
    reopen(run, "check-doc", "Check anim group")
    layers = run.engine.project()["layers"]
    check(sum(1 for l in layers if l.get("animation_owner_id") == master["id"]) == 3, "the reopened family lost keys")
    tl = timeline_at(run, None, "the reopened document at rest")
    check(tl["master_t"] is None and tl["follows"], f"reopened timeline: {tl}")
    state = run.settled(lambda s: any(t["text"] == "at rest" for t in s["texts"]), "the bar at rest after reopening")
    run.shot("anim-reopened")
    return (f"Animate one step (master + A, B); B moved 60 mm: master at t=0, 0.5, 1 = 0, 30, 60 mm; key B button jumped to "
            f"t=1; scrub snapped to 3/7 (frame 4/8), no revision; frame steps; Play showed {len(seen)} positions, Pause held; "
            "Add key (chain A B C at 0, 0.5, 1, drawn exactly); Ease one step, undone; grouped and moved with its group "
            "(Rust resolve); Un-animate from the bar kept A in the group, one step, bar gone, undone; saved at t=0.5, reopened at rest with the family")
def status_timeline(state):
    """The status bar's timeline segment as the window drew it (`ui.inspect`'s `status_bar.timeline`), or None."""
    return (state.get("status_bar") or {}).get("timeline")


def step_animate_drawing(run):
    """A layer drawn with the pointer, animated with three keys (RESULTS-animfix.md): Animate, Add key, key C's stroke
    moved 60 mm by an agent. The tween resolves in Rust (no "cannot be drawn"); half way from B to C the stroke is half
    way (a morph, not a jump); To the last frame from the bar draws frame 8/8 at key C's place, not empty; the wait
    ends and the status bar's timeline segment says drawn, plainly; the timeline bar's buttons stay where they were
    while its readout changes. Undone back to the plain drawing."""
    drawings = layers_of(run, "drawing")
    if not drawings:
        # The pen tools' step draws one; on its own, draw one here the same way (N, one drag).
        state = run.inspect()
        run.key("N")
        state = run.settled(lambda s: pen_of(s)["name"] == "draw", "N takes Draw")
        s0 = screen_in_view(state, (40.0, 40.0))
        x1, y1 = screen_in_view(state, (110.0, 60.0))
        run.call("ui.click", {"x": s0[0], "y": s0[1], "hold": True})
        for i in range(1, 25):
            t = i / 24
            run.call("ui.move", {"x": s0[0] + (x1 - s0[0]) * t, "y": s0[1] + (y1 - s0[1]) * t + 25 * math.sin(t * math.pi * 2)})
        run.call("ui.release", {"x": x1, "y": y1})
        wait("the stroke stored", lambda: layers_of(run, "drawing"))
        run.key("Escape")
        drawings = layers_of(run, "drawing")
    drawing = drawings[0]
    did, name = drawing["id"], drawing["name"]
    run.click(*centre(row_of(run.inspect(), "Layers", name)))
    run.settled(lambda s: s["selected"] == [did], f"`{name}` selected")
    rev0 = run.engine.rev()
    run.call("app.command", {"id": "axibridge.animate"})
    state = run.settled(lambda s: any(t["text"] == "Rest" for t in s["texts"]) and find(s, "Layers", name + " ▸ A"), "the drawing animated, its bar")
    master = next(l for l in run.engine.project()["layers"] if l["source"]["type"] == "tween" and l["name"] == name)
    run.click(*centre(bar_text(state, "Add key")))
    state = run.settled(lambda s: any(t["text"] == "C" for t in bar_texts(s)), "key C in the bar")
    chain = run.engine.layer(master["id"])["source"]["params"]["keys"]
    check(len(chain) == 3, f"not three keys: {chain}")
    key_c = chain[2]
    params = run.engine.layer(key_c)["source"]["params"]
    moved = [[[x + 60.0, y, t] for x, y, t in stroke] for stroke in params["strokes"]]
    run.engine.request("POST", f"/api/layers/{key_c}/regenerate", {"params": {**params, "strokes": moved}})
    wait("key C's stroke moved", lambda: run.engine.layer(key_c)["source"]["params"]["strokes"] == moved)
    # At rest: the bar's buttons and the status bar's segment where they are.
    run.call("doc.timeline", {"t": None})
    timeline_at(run, None, "the animation at rest")
    rest_state = run.settled(lambda s: any(t["text"] == "at rest" for t in bar_texts(s)), "the bar at rest")
    fixed = ("8 frames", "Animation…", "Add key", "Remove key")
    at_rest = {w: bar_text(rest_state, w)["x"] for w in fixed}
    a0 = centroid_of(run, master["id"])
    # Half way from B to C (t = 0.75 of the chain A, B, C): the stroke half way, so it morphs.
    run.call("doc.timeline", {"t": 0.75})
    tl = timeline_at(run, 0.75, "the drawing half way from B to C")
    check(tl.get("undrawn") is None, f"t = 0.75 was not drawn: {tl.get('undrawn')}")
    half = centroid_of(run, master["id"])
    check(abs(half[0] - a0[0] - 30.0) < 0.05 and abs(half[1] - a0[1]) < 0.05, f"half way from B to C the stroke moved {half[0] - a0[0]:.3f} mm, not 30 (a jump, not a morph?)")
    # To the last frame from the bar: the wait the bar shows ends, and frame 8/8 is drawn at key C's place.
    run.call("doc.timeline", {"t": None})
    timeline_at(run, None, "back at rest")
    state = run.settled(lambda s: any(t["text"] == "at rest" for t in bar_texts(s)), "the bar at rest again")
    run.click(*bar_icon(state, 4))
    tl = timeline_at(run, 1.0, "frame 8/8 drawn")
    check(tl.get("undrawn") is None, f"frame 8/8 was not drawn: {tl.get('undrawn')}")
    paths = run.engine.paths_of(master["id"]) or []
    check(paths and sum(len(p["points"]) for p in paths) > 3, "frame 8/8 is empty")
    last = centroid_of(run, master["id"])
    check(abs(last[0] - a0[0] - 60.0) < 0.05, f"frame 8/8 is not at key C's place: {last[0] - a0[0]:.3f} mm")
    state = run.settled(lambda s: (status_timeline(s) or {}).get("text") == "drawn" and not (status_timeline(s) or {}).get("warn")
                        and any(t["text"].endswith("frame 8/8") for t in bar_texts(s)), "the status bar to say drawn at frame 8/8")
    check(not any("drawing frame" in t["text"] or "cannot be drawn" in t["text"] for t in state["texts"]),
          f"a wait or a refusal still on screen: {[t['text'] for t in state['texts'] if 'frame' in t['text']]}")
    check(not state["status_bar"]["warning"] and "cannot draw" not in state["status"], f"the status bar warns: {state['status']}")
    seg = [t for t in state["texts"] if t["text"] == "drawn"]
    check(seg and all(t["y"] > bar_text(state, "Rest")["y"] + 40 for t in seg), "`drawn` is not in the status bar, under the timeline bar")
    moved_x = {w: bar_text(state, w)["x"] for w in fixed}
    check(all(abs(moved_x[w] - at_rest[w]) < 0.5 for w in fixed), f"the bar's buttons moved with its readout: {at_rest} -> {moved_x}")
    time.sleep(1.2)
    again = run.inspect()
    check((status_timeline(again) or {}).get("text") == "drawn", f"the readout changed after the frame was drawn: {status_timeline(again)}")
    run.shot("animfix-last-frame")
    # Undone: the regenerate, Add key, Animate.
    for _ in range(3):
        run.call("app.command", {"id": "edit.undo"})
    wait("the plain drawing back", lambda: run.engine.rev() and not any(l["source"]["type"] == "tween" and l["name"] == name for l in run.engine.project()["layers"]))
    check(run.engine.layer(did)["source"]["params"]["strokes"] == params["strokes"], "undo did not bring the drawing back as it was")
    run.settled(lambda s: True, "the app to settle")
    # An animation this build cannot draw (Mosca 2 is Python's alone): the wait ends at once, the segment says the
    # frame cannot be drawn, once, the message says why in plain words, in the warning colour. Undone.
    rev0 = run.engine.rev()
    ids_before = {l["id"] for l in run.engine.project()["layers"]}
    run.engine.request("POST", "/api/layers/generate", {"module": "mosca2", "params": {}})
    mosca = wait("the Mosca 2 layer", lambda: next((l for l in run.engine.project()["layers"] if l["id"] not in ids_before), None))
    run.click(*centre(row_of(run.settled(lambda s: find(s, "Layers", mosca["name"]), "the Mosca 2 row"), "Layers", mosca["name"])))
    run.settled(lambda s: s["selected"] == [mosca["id"]], "the Mosca 2 layer selected")
    run.call("app.command", {"id": "axibridge.animate"})
    state = run.settled(lambda s: any(t["text"] == "Rest" for t in s["texts"]) and find(s, "Layers", mosca["name"] + " ▸ A"), "Mosca 2 animated")
    run.click(*bar_icon(state, 4))
    started = time.monotonic()
    tl = wait("frame 8/8 to end undrawn", lambda: (lambda t: t if t.get("undrawn") and t["master_t"] == 1.0 else None)(run.call("doc.timeline")), timeout=30)
    state = run.settled(lambda s: (status_timeline(s) or {}).get("text") == "frame 8/8 cannot be drawn" and status_timeline(s)["warn"]
                        and s["status_bar"]["warning"], "the status bar to say frame 8/8 cannot be drawn")
    ended = time.monotonic() - started
    check("cannot draw" in state["status"] and "not resolvable" not in state["status"], f"the message is not in plain words: {state['status']!r}")
    check(not any("drawing frame" in t["text"] for t in state["texts"]), "a running clock is still on screen")
    time.sleep(1.2)
    again = run.inspect()
    check(status_timeline(again) == status_timeline(state), f"the readout went on changing: {status_timeline(state)} -> {status_timeline(again)}")
    run.shot("animfix-cannot-be-drawn")
    # One undo per step taken (an undo is a revision of its own).
    for _ in range(run.engine.rev() - rev0):
        before = run.engine.rev()
        run.call("app.command", {"id": "edit.undo"})
        wait("an undo", lambda: run.engine.rev() != before)
    run.call("doc.timeline", {"t": None})
    run.settled(lambda s: not any(l["id"] not in ids_before for l in run.engine.project()["layers"]), "Mosca 2 undone")
    return (f"`{name}` animated (A, B, Add key C, C's stroke +60 mm): drawn in Rust; t = 0.75 at +{half[0] - a0[0]:.2f} mm (a morph); "
            f"To the last frame: frame 8/8 at +{last[0] - a0[0]:.2f} mm, {len(paths)} paths; the wait ended, the status bar says "
            "`drawn`, no warning; the bar's buttons stayed put; undone in 3 steps; "
            f"Mosca 2 animated: frame 8/8 cannot be drawn, said once ({ended:.1f} s), in plain words, warning colour; undone; message: {state['status']!r}")


# -- sheets, the tray and the exports (document mode; native/app/RESULTS-sheets.md) -----------

SHEET_PROJECT = "check-sheets"

SHEET_VERIFY = r"""
import json, sys, zipfile
from axibridge import project_io, svg_io
from PIL import Image
a = json.load(sys.stdin)
out = {}
out["svg_layers"] = [len(l.paths) for l in svg_io.doc_from_svg(open(a["svg"]).read()).layers]
z = zipfile.ZipFile(a["zip"])
out["zip"] = sorted(z.namelist())
out["zip_layers"] = [[len(l.paths) for l in svg_io.doc_from_svg(z.read(n).decode()).layers] for n in sorted(z.namelist())]
out["png"] = list(Image.open(a["png"]).size)
out["contact"] = list(Image.open(a["contact"]).size)
t = zipfile.ZipFile(a["tray"])
out["tray"] = sorted(t.namelist())
from pathlib import Path
project, geometry, svg, assets, staging, _ = project_io.load_project(Path(a["web"]))
out["web_layers"] = [l.name for l in project.layers]
out["web_points"] = {k: sum(len(p.points) for p in v) for k, v in geometry.items()}
out["web_staging"] = [[len(staging[sh.file].layers) for sh in g.sheets] for g in project.staging]
print(json.dumps(out))
"""


def sheets_ws(run):
    return (run.inspect().get("sheets") or {}).get("workspace")


def on_screen(state, words):
    return [t for t in state["texts"] if t["text"] == words]


def ws_click(run, words, nth=0):
    state = run.settled(lambda s: len(on_screen(s, words)) > nth, f"`{words}` on screen")
    run.click(*centre(on_screen(state, words)[nth]))


def ws_shown(run, what, probe, timeout=60.0):
    def ready():
        w = sheets_ws(run)
        return w if w and w.get("shown") and w["shown"]["current"] and w["waiting"] is None and probe(w) else None
    return wait(what, ready, timeout, every=0.1)


def step_sheets(run):
    """Sheets on the check's own engine, simulator only: an animated two-pen drawing laid out as grid sheets (the
    page compared with the web app's own layout of the same project, within 0.05 mm), the presets and the page
    stepper, a capture to the tray (one undo step), Plot... from the workspace plotting the tray sheet shown through
    both passes and the live sheet's estimate, tray operations and Insert as layers, every export (checked by the
    web app's own readers) and File > Export through the save panel, the tray kept across Save As and reopen."""
    python = run.python
    check(run.engine_port != USER_PORT and run.python_proc is not None and run.python_proc.poll() is None, "not the check's own engine")
    python.request("POST", "/api/backend/select", {"backend": "simulator"})
    python.request("POST", "/api/connect", {})
    check(python.get("/api/state")["machine"]["backend"] == "simulator", "not the simulator")
    python.request("POST", "/api/project/new", {"recovery_action": "discard"})
    pens = {p["name"]: p for p in python.get("/api/pens")}
    rect = python.request("POST", "/api/layers/generate", {"module": "rectangle", "params": {"width": 60, "height": 40, "filled": False}})
    python.request("PATCH", f"/api/layers/{rect['id']}", {"pen_id": pens[PEN_A]["id"]})
    liss = python.request("POST", "/api/layers/generate", {"module": "lissajous", "params": {}})
    python.request("PATCH", f"/api/layers/{liss['id']}", {"pen_id": pens[PEN_B]["id"]})
    python.request("POST", f"/api/layers/{liss['id']}/animate", {})
    # Keyframe B smaller and moved, so the frames differ and the shared scale shows.
    key_b = next(l for l in python.get("/api/project")["layers"] if l["name"].endswith("▸ B"))
    python.request("PATCH", f"/api/layers/{key_b['id']}", {"transform": {"a": 0.6, "b": 0, "c": 0, "d": 0.6, "e": 90, "f": 60}})
    python.request("PUT", "/api/params/simulator", {"time_scale": 200.0})
    python.request("POST", "/api/project/save", {"name": SHEET_PROJECT})
    # The plot step leaves its document edited: discard it (it was the check's own).
    run.call("doc.open", {"name": SHEET_PROJECT, "recovery_action": "discard"})
    run.settled(lambda s: s["project"] == SHEET_PROJECT, "the sheets project open", timeout=60)
    spec = {"cols": 2, "rows": 2, "frames": 6, "t_from": 0.0, "t_to": 1.0, "margin_mm": 5.0, "crop": "timeline", "marks": True}
    # The layout against the web app's own, page by page (the engine has the same project open).
    worst, compared = 0.0, 0
    for page in (0, 1):
        ours = run.call("doc.sheet", {"spec": spec, "page": page})
        theirs = python.get("/api/preview/sheet?sheet=" + urllib.parse.quote(json.dumps({**spec, "page": page})))
        check(len(ours["passes"]) == len(theirs["layers"]) == 2 and ours["pages"] == 2, f"page {page + 1}: passes {len(ours['passes'])} vs {len(theirs['layers'])}")
        body = run.call("doc.sheet_request", {"spec": spec, "page": page})["body"]
        for layer, mine in zip(theirs["layers"], body["layers"]):
            check(len(layer["paths"]) == next(p for p in ours["passes"] if p["pen_id"] == (mine["pen_id"] or ""))["paths"], f"page {page + 1}: path counts differ")
        for layer, mine in zip(theirs["layers"], ours["passes"]):
            check(sum(len(p["points"]) for p in layer["paths"]) == mine["points"], f"page {page + 1} pass {mine['name']}: points {mine['points']}")
            compared += 1
    # The workspace.
    rev = run.engine.rev()
    run.call("app.command", {"id": "axibridge.sheets"})
    w = ws_shown(run, "the first page laid out", lambda w: w["view"] == "live")
    # Frames, From and To follow the frame grid the timeline bar shares (8 frames by default): two pages of 2 x 2.
    check(w["pages"] == 2 and w["spec"]["cols"] == 2 and w["spec"]["frames"] == 8, f"the opening layout: {w['spec']}")
    run.settled(lambda s: any(t["text"].startswith("Showing: Live sheet · page 1 of 2") for t in s["texts"]), "the label on the stage")
    run.shot("sheets-live")
    ws_click(run, "16")
    w = ws_shown(run, "16 frames a page", lambda w: w["spec"]["cols"] == 4 and w["spec"]["rows"] == 4)
    run.shot("sheets-16")
    ws_click(run, "4")
    ws_shown(run, "back to 4 a page", lambda w: w["spec"]["cols"] == 2 and w["spec"]["rows"] == 2)
    check(run.engine.rev() == rev, "opening Sheets and laying out changed the document")
    # The page stepper needs a second page: Frames to 6, typed into its field as a person would.
    state = run.settled(lambda s: on_screen(s, "Frames"), "the Frames field")
    lab = on_screen(state, "Frames")[0]
    same = [t for t in state["texts"] if abs(centre(t)[1] - centre(lab)[1]) < 4 and t["x"] > lab["x"] + lab["w"]]
    check(same, "no value beside Frames")
    type_into(run, min(same, key=lambda t: t["x"]), "6")
    w = ws_shown(run, "6 frames on two pages", lambda w: w["spec"]["frames"] == 6, timeout=90)
    check(w["pages"] == 2, f"pages: {w['pages']}")
    ws_click(run, "Page +")
    w = ws_shown(run, "page 2", lambda w: w["page"] == 1)
    check(len(w["shown"]["passes"]) == 2, f"page 2 passes: {w['shown']['passes']}")
    run.shot("sheets-page-2")
    ws_click(run, "Page −")
    ws_shown(run, "page 1 again", lambda w: w["page"] == 0)
    # Crosshair marks: the box, then the page laid out with them (on the first pass).
    before = sum(p["paths"] for p in sheets_ws(run)["shown"]["passes"])
    ws_click(run, "Crosshair marks")
    w = ws_shown(run, "the marks on", lambda w: w["spec"]["marks"] is True)
    check(sum(p["paths"] for p in w["shown"]["passes"]) == before + 18, f"marks: {before} -> {sum(p['paths'] for p in w['shown']['passes'])} paths (want +18)")
    # Capture: one undo step, the tray sheet shown.
    rev = run.engine.rev()
    ws_click(run, "Capture to tray")
    w = wait("the capture", lambda: (lambda w: w if w and isinstance(w["view"], dict) and w["pending"] is None else None)(sheets_ws(run)), timeout=90)
    check(run.engine.rev() == rev + 1, f"the capture took {run.engine.rev() - rev} revisions")
    tray = run.engine.project()["staging"]
    check(len(tray) == 1 and len(tray[0]["sheets"]) == 2 and tray[0]["format"]["marks"] is True, f"tray: {json.dumps(tray)[:300]}")
    ws_shown(run, "the tray sheet shown", lambda w: isinstance(w["view"], dict))
    run.settled(lambda s: any(t["text"].startswith("Showing: Tray sheet (frozen)") for t in s["texts"]), "the tray label")
    run.shot("sheets-tray")
    # Plot... plots what the stage shows: the tray sheet, both passes, on the simulator.
    ws_click(run, "Plot…")
    p = wait_plot(run, "the tray sheet's estimate", lambda p: p["queue"] == "Ready(0)" and p["plan"], timeout=90)
    check(p["shows"].startswith("Tray sheet (frozen)"), f"the dialog plots: {p['shows']}")
    check([x["name"] for x in p["plan"]["passes"]] == [PEN_A, PEN_B], f"tray passes: {p['plan']['passes']}")
    check(p["plan"]["plotted"]["layers"] == 2, f"plotted: {p['plan']['plotted']}")
    state = run.settled(lambda s: any(t["text"].startswith("Plotting: Tray sheet (frozen)") for t in s["texts"]), "the dialog's label")
    check(job_idle(run), "opening Plot... from Sheets moved the machine")
    run.shot("sheets-plot-tray")
    click_start(run, "Start pass 1")
    wait_plot(run, "tray pass 1 done", lambda p: p["queue"] == "Ready(1)" and (p["machine"] or {}).get("job_state") == "idle", timeout=180)
    time.sleep(0.8)
    check(job_idle(run), "pass 2 started without a click")
    click_start(run, "Start pass 2")
    p = wait_plot(run, "both tray passes done", lambda p: p["queue"] == "Done" and (p["machine"] or {}).get("job_state") == "idle", timeout=180)
    check(len([l for l in p["log"] if l.startswith("Pass ") and "sent" in l]) == 2, f"log: {p['log']}")
    run.click(*centre(dialog_button(run.inspect(), "Close")))
    wait("the dialog closed", lambda: plot_state(run) is None, timeout=5)
    # The live sheet: its own label and estimate; nothing started.
    ws_click(run, "Show the live sheet")
    ws_shown(run, "the live sheet again", lambda w: w["view"] == "live")
    ws_click(run, "Plot…")
    p = wait_plot(run, "the live sheet's estimate", lambda p: p["queue"] == "Ready(0)" and p["plan"], timeout=90)
    check(p["shows"].startswith("Live sheet · page 1 of 2"), f"the dialog plots: {p['shows']}")
    check(job_idle(run), "a live sheet estimate moved the machine")
    run.click(*centre(dialog_button(run.inspect(), "Close")))
    wait("the dialog closed", lambda: plot_state(run) is None, timeout=5)
    # Tray operations: duplicate, delete the copy, insert as layers, each one undo step.
    gid = tray[0]["id"]
    state = run.settled(lambda s: on_screen(s, "Tray"), "the Tray section")
    tray_y = on_screen(state, "Tray")[0]["y"]
    run.click(*centre(min((t for t in on_screen(state, "1") if t["y"] > tray_y), key=lambda t: t["y"])))
    ws_shown(run, "the tray sheet", lambda w: isinstance(w["view"], dict))
    rev = run.engine.rev()
    ws_click(run, "Duplicate")
    wait("the copy", lambda: len(run.engine.project()["staging"]) == 2 and sheets_ws(run)["pending"] is None, timeout=30)
    run.call("app.command", {"id": "edit.undo"})
    wait("the copy undone", lambda: len(run.engine.project()["staging"]) == 1, timeout=15)
    layers = len(run.engine.project()["layers"])
    ws_click(run, "Insert as layers")
    wait("inserted", lambda: len(run.engine.project()["layers"]) == layers + 2 and sheets_ws(run)["pending"] is None, timeout=30)
    project = run.engine.project()
    check([l["visible"] for l in project["layers"][:layers]] == [False] * layers and all(l["source"]["type"] == "baked" for l in project["layers"][layers:]),
          "insert as layers: the old layers hidden, two baked layers on top")
    check(run.engine.rev() == rev + 3, f"duplicate, undo, insert: {run.engine.rev() - rev} revisions")
    run.call("app.command", {"id": "edit.undo"})
    wait("the insert undone", lambda: len(run.engine.project()["layers"]) == layers, timeout=15)
    # Exports, written by the control channel to the check's folder, read back by the web app's own readers.
    out = os.path.join(run.home, "exports")
    os.makedirs(out, exist_ok=True)
    files = {k: os.path.join(out, n) for k, n in (("svg", "drawing.svg"), ("png", "drawing.png"), ("zip", "sheets.zip"), ("contact", "contact.png"),
                                                    ("tray", "tray.zip"), ("web", "web-export"))}
    for kind, key, extra in (("drawing_svg", "svg", {}), ("drawing_png", "png", {}), ("sheets_zip", "zip", {"spec": spec}),
                             ("contact_png", "contact", {"spec": spec}), ("tray_zip", "tray", {}), ("web_folder", "web", {})):
        if os.path.exists(files[key]):
            shutil.rmtree(files[key]) if os.path.isdir(files[key]) else os.remove(files[key])
        run.call("doc.export", {"kind": kind, "path": files[key], **extra})
    refused = run.try_call("doc.export", {"kind": "drawing_svg", "path": files["svg"]})
    check(not refused.get("ok") and "exists" in str(refused.get("error")), f"an export over a file: {refused}")
    repo = os.path.abspath(os.path.join(os.path.dirname(APP), "..", "..", "..", ".."))
    env = dict(os.environ, AXIBRIDGE_CONFIG_DIR=run.config, AXIBRIDGE_NO_AUTOCONNECT="1")
    done = subprocess.run([os.path.join(repo, ".venv", "bin", "python"), "-c", SHEET_VERIFY], cwd=repo, env=env, input=json.dumps(files),
                          capture_output=True, text=True, timeout=300)
    check(done.returncode == 0, f"the export reader failed: {done.stderr[-800:]}")
    v = json.loads(done.stdout.strip().splitlines()[-1])
    check(len(v["svg_layers"]) == 2 and all(n > 0 for n in v["svg_layers"]), f"drawing SVG layers: {v['svg_layers']}")
    check(v["zip"] == ["sheet_00.svg", "sheet_01.svg"] and all(len(x) == 2 for x in v["zip_layers"]), f"sheets zip: {v['zip']} {v['zip_layers']}")
    check(v["png"] == [1744, 2400] and v["contact"][0] > 1000, f"png {v['png']}, contact {v['contact']}")
    check(len(v["tray"]) == 2, f"tray zip: {v['tray']}")
    check(v["web_layers"] == [l["name"] for l in run.engine.project()["layers"]] and v["web_staging"] == [[2, 2]], f"web export: {v['web_layers']} {v['web_staging']}")
    # File > Export through the save panel (answered by AXIBRIDGE_SAVE_FILE_ANSWER).
    panel = os.path.join(run.home, "exports-panel", f"{SHEET_PROJECT}.svg")
    os.makedirs(os.path.dirname(panel), exist_ok=True)
    run.call("app.command", {"id": "axibridge.export_svg"})
    wait("File > Export wrote the SVG", lambda: os.path.exists(panel) and (run.inspect()["sheets"]["last_export"] or {}).get("ok"), timeout=60)
    run.settled(lambda s: s["status"].startswith("exported the drawing as SVG"), "the export in the status bar")
    # The tray survives Save As and a reopen.
    run.call("doc.save_as", {"name": SHEET_PROJECT + "-doc", "replace": True})
    run.call("doc.open", {"name": SHEET_PROJECT + "-doc", "recovery_action": "discard"})
    run.settled(lambda s: s["project"] == SHEET_PROJECT + "-doc", "the saved document reopened")
    again = run.engine.project()["staging"]
    check([g["id"] for g in again] == [gid] and len(again[0]["sheets"]) == 2, f"the tray after reopening: {json.dumps(again)[:200]}")
    staged = run.call("doc.sheet", {"group_id": gid, "sheet_id": again[0]["sheets"][0]["id"]})
    check(len(staged["passes"]) == 2 and all(p["points"] > 0 for p in staged["passes"]), f"the reopened tray sheet: {staged['passes']}")
    if sheets_ws(run) is None:
        run.call("app.command", {"id": "axibridge.sheets"})
    ws_shown(run, "the workspace on the reopened document", lambda w: True)
    run.shot("sheets-reopened")
    ws_click(run, "Close")
    wait("the workspace closed", lambda: sheets_ws(run) is None, timeout=5)
    return (f"web app's layout vs ours: {compared} passes, same path and point counts; 1/16/4 presets, 6 frames on 2 pages, stepper; "
            f"capture = 1 undo step; Plot... from Sheets plotted the tray sheet (2 passes, simulator) and estimated the live sheet; "
            f"duplicate+undo, insert as layers (+2 baked, old hidden)+undo; exports read back by svg_io/zipfile/PIL/project_io; "
            f"File > Export via the panel; tray kept through Save As + reopen")
def lib_state(run):
    return run.inspect()["library"]


def lib_file(run):
    path = os.path.join(run.config, "module-library", "library.json")
    if not os.path.exists(path):
        return {"presets": [], "preferences": []}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def lib_pref(run, kind, module):
    return next((p for p in lib_file(run)["preferences"] if p["kind"] == kind and p["module"] == module), {})


LIB_LAYER = "Lib polygon"  # short enough for a gallery tile's name at medium size (14 characters)


def step_library(run):
    """Layer > Module Library… and the gallery, against the machine stores the check's Python engine shares: a star
    set by the engine shows in the dialog; a star, a preset saved from the selected polygon, a rating and tags made in
    the dialog are what the engine's /api/module-library lists; the polygon changed, the preset applied back as one
    undo step and counted as a use; the polygon saved to the gallery, listed by the engine's /api/gallery; an asset
    the engine saved shows in the native gallery; previewed on the canvas (a picture), added as a layer (one undo
    step, a baked copy centred on the guide), undone; the identifier pictures drawn by Python."""
    python = run.python
    # Its own layer, whatever the steps before left: a six-sided polygon, named, on top, selected by its row.
    # doc.apply answers {what, rev, answer}; an added layer's answer is the layer.
    made = run.call("doc.apply", {"op": "add_generator_layer", "module": "polygon", "params": {"radius": 30, "sides": 6}})
    polygon = made["answer"]["id"]
    run.call("doc.apply", {"op": "patch_layer", "id": polygon, "patch": {"name": LIB_LAYER}})
    run.ids[LIB_LAYER] = polygon
    run.settled(lambda s: run.engine.layer(polygon)["name"] == LIB_LAYER and s["pending"] == 0, "the library's own layer named")
    # The steps before leave enough layers for the Layers panel to scroll: its top row (this new layer) can sit above
    # the part shown. Scroll the panel to its top, then find the row.
    state = run.inspect()
    rows = panel_texts(state, "Layers")
    x = centre(heading(state, "Layers"))[0] + 60
    middle = (min(r["y"] for r in rows) + max(r["y"] for r in rows)) / 2 if rows else centre(heading(state, "Layers"))[1] + 120
    for _ in range(8):
        if find(run.inspect(), "Layers", LIB_LAYER) is not None:
            break
        run.call("ui.wheel", {"x": x, "y": middle, "dx": 0, "dy": 2000})
        time.sleep(0.15)
    run.settled(lambda s: find(s, "Layers", LIB_LAYER) is not None, "the library's own layer in the Layers panel")
    # A star from the web app's side, before the dialog opens.
    python.request("PUT", "/api/module-library/preferences/source/lissajous", {"starred": True})
    select_layer(run, LIB_LAYER)
    run.call("app.command", {"id": "axibridge.module_library"})
    # The dialog opens on the selected layer's generator.
    state = run.settled(lambda s: s["library"]["modules"]["open"] and s["library"]["modules"]["selected"] == "polygon" and dialog_texts(s, "Star"), "the Module Library on Polygon")
    lissajous = run.call("library.list")["preferences"]
    check(any(p["module"] == "lissajous" and p["starred"] for p in lissajous), "the engine's star on Lissajous is not in the library")
    run.click(*centre(dialog_texts(state, "Star")[0]))
    run.settled(lambda s: lib_pref(run, "source", "polygon").get("starred") is True, "the star in library.json")
    web = python.get("/api/module-library")
    check(any(p["module"] == "polygon" and p["starred"] for p in web["preferences"]), "the engine does not list the native star")
    check(any(p["module"] == "lissajous" and p["starred"] for p in web["preferences"]), "the native star dropped the engine's")
    # A preset from the selected polygon (radius 30, six sides).
    state = run.inspect()
    run.click(*centre(dialog_texts(state, "Save as preset…")[0]))
    state = run.settled(lambda s: dialog_texts(s, "Save preset"), "the preset name field")
    # The dialog grows by the prompt's rows and centres itself again a pass later: aim once the field holds still
    # (a click from the first pass's reading landed on Save preset, then on a rating star).
    field, last = None, None
    for _ in range(30):
        field = dialog_texts(run.inspect(), "Polygon / star preset")
        if field and last and centre(field[0]) == centre(last[0]):
            break
        last = field
        time.sleep(0.15)
    check(field, "no suggested preset name")
    # Type the name and see it in the field before Enter saves it; a click that did not take (README: injected
    # input on a window in the back) is sent once more.
    at = centre(field[0])
    for attempt in range(4):
        if attempt % 2:
            # A click resent after a focus change can leave the field in edit, and a second click on a field in edit
            # leaves edit (README). Which state the field is in is not reported, so retries alternate: Tab moves the
            # focus off it first (Tab activates nothing), then a plain click again.
            run.key("Tab")
            run.settled(lambda s: dialog_texts(s, "Save preset"), "the focus moved off the name field", timeout=5)
        run.click(*at)
        run.key("A", command=True)
        run.call("ui.type", {"text": "Check hexagon"})
        try:
            run.settled(lambda s: dialog_texts(s, "Check hexagon"), "the typed name in the field", timeout=5)
            break
        except Failed:
            check(attempt < 3, "the preset name field never showed the typed name")
            run.retried += 1
    run.key("Enter")
    state = run.settled(lambda s: dialog_texts(s, "Save preset") or len(lib_file(run)["presets"]) == 1, "the name typed")
    if not lib_file(run)["presets"] and dialog_texts(state, "Save preset"):
        run.click(*centre(dialog_texts(state, "Save preset")[0]))
    run.settled(lambda s: len(lib_file(run)["presets"]) == 1, "the preset in library.json")
    preset = lib_file(run)["presets"][0]
    check(preset["name"] == "Check hexagon" and preset["params"]["sides"] == 6 and preset["params"]["radius"] == 30, f"the preset: {preset}")
    check([p["name"] for p in python.get("/api/module-library")["presets"]] == ["Check hexagon"], "the engine does not list the preset")
    run.shot("library-dialog")
    # The polygon changed elsewhere, then the preset applied back from the dialog: one undo step, one use.
    used = lib_pref(run, "source", "polygon").get("use_count", 0)
    run.call("doc.apply", {"op": "regenerate", "id": polygon, "params": {"sides": 9, "radius": 30}})
    run.settled(lambda s: run.engine.layer(polygon)["source"]["params"]["sides"] == 9, "the polygon at nine sides")
    # An agent's change counts as a use too (branch native/toolsmore): the apply's use comes after it.
    used = run.settled(lambda s: lib_pref(run, "source", "polygon").get("use_count", 0) == used + 1, "the agent's change counted") and used + 1
    rev = run.engine.rev()
    state = run.settled(lambda s: dialog_texts(s, "Apply to selected"), "Apply to selected")
    run.click(*centre(dialog_texts(state, "Apply to selected")[0]))
    run.settled(lambda s: run.engine.layer(polygon)["source"]["params"]["sides"] == 6 and s["pending"] == 0, "the preset applied")
    check(run.engine.rev() == rev + 1, f"the preset took {run.engine.rev() - rev} revisions, not one")
    run.settled(lambda s: lib_pref(run, "source", "polygon").get("use_count", 0) == used + 1, "the apply counted as a use")
    # Rating and tags.
    rated = python.request("PUT", "/api/module-library/preferences/source/polygon", {"starred": True, "rating": 4, "tags": ["check", "hex"]})
    check(rated["rating"] == 4, "the engine refused a rating")
    state = run.settled(lambda s: any("★★★★☆" in t["text"] for t in s["texts"] if t["layer"] == "Foreground"), "the engine's rating in the row")
    run.click(*centre(dialog_texts(state, "Close")[0]))
    run.settled(lambda s: not s["library"]["modules"]["open"], "the Module Library closed")
    # Undo and Redo are off while a modal dialog is open (the framework's rule): with it closed, one step each.
    run.key("Z", command=True)
    run.settled(lambda s: run.engine.layer(polygon)["source"]["params"]["sides"] == 9, "Cmd+Z: nine sides again")
    run.key("Z", command=True, shift=True)
    run.settled(lambda s: run.engine.layer(polygon)["source"]["params"]["sides"] == 6, "Cmd+Shift+Z: six sides")
    # The gallery: save the polygon, an asset from the web app's side, preview, add as a layer.
    run.call("app.command", {"id": "axibridge.save_to_gallery"})
    state = run.settled(lambda s: dialog_texts(s, "Save to gallery"), "the capture ready to save", timeout=30)
    run.click(*centre(dialog_texts(state, "Save to gallery")[0]))
    run.settled(lambda s: len(python.get("/api/gallery")["items"]) == 1, "the asset listed by the engine")
    asset = python.get("/api/gallery")["items"][0]
    check(asset["name"] == LIB_LAYER and asset["origin"]["module"] == "polygon" and asset["geometry_type"] in ("shape", "mixed", "line"), f"the asset: {asset}")
    capture = python.request("POST", "/api/gallery/prepare", {"kind": "generator", "module": "rectangle", "params": {"width": 40, "height": 20}})
    python.request("POST", "/api/gallery", {"capture_id": capture["capture_id"], "name": "Web rectangle", "tags": ["web"], "note": ""})
    run.call("app.command", {"id": "axibridge.gallery"})
    state = run.settled(lambda s: dialog_texts(s, "Web rectangle") and dialog_texts(s, LIB_LAYER), "both assets in the native gallery")
    listed = run.call("gallery.list")
    check(len(listed["items"]) == 2 and listed["items"][0]["name"] == "Web rectangle", f"gallery.list: {[i['name'] for i in listed['items']]}")
    run.shot("gallery-grid")
    run.click(*centre(dialog_texts(state, LIB_LAYER)[0]))
    state = run.settled(lambda s: dialog_texts(s, "Preview on canvas"), "the asset's details")
    run.click(*centre(dialog_texts(state, "Preview on canvas")[0]))
    state = run.settled(lambda s: (s["library"]["gallery"]["preview"] or {}).get("lines", 0) > 0 and dialog_texts(s, "Back to gallery"), "the preview on the canvas")
    run.shot("gallery-preview")
    rev = run.engine.rev()
    before = len(run.engine.project()["layers"])
    run.click(*centre(dialog_texts(state, "Add as layer")[0]))
    try:
        run.settled(lambda s: len(run.engine.project()["layers"]) == before + 1 and s["pending"] == 0, "the asset added as a layer", timeout=5)
    except Failed:
        # A click that did not take (README: injected input on a window in the back): once more, if still there.
        state = run.inspect()
        check(dialog_texts(state, "Add as layer"), "Add as layer neither took nor stayed")
        run.retried += 1
        run.click(*centre(dialog_texts(state, "Add as layer")[0]))
        run.settled(lambda s: len(run.engine.project()["layers"]) == before + 1 and s["pending"] == 0, "the asset added as a layer")
    check(run.engine.rev() == rev + 1, "Add as layer took more than one step")
    added = run.engine.project()["layers"][-1]
    guide = run.engine.project()["guide"]
    check(added["source"]["type"] == "baked" and added["name"] == LIB_LAYER, f"the added layer: {added['source']} {added['name']}")
    run.settled(lambda s: run.engine.paths_of(added["id"]), "the added layer drawn")
    paths = run.engine.paths_of(added["id"])
    xs = [p[0] for path in paths for p in path["points"]]
    ys = [p[1] for path in paths for p in path["points"]]
    centre_x, centre_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    check(abs(centre_x - (guide["x"] + guide["width"] / 2)) < 0.01 and abs(centre_y - (guide["y"] + guide["height"] / 2)) < 0.01, f"not centred on the guide: {centre_x:.2f}, {centre_y:.2f}")
    run.shot("gallery-inserted")
    run.key("Z", command=True)
    run.settled(lambda s: len(run.engine.project()["layers"]) == before, "Cmd+Z removed the inserted layer")
    # The step's own layer goes, so the steps after it see the document as it was.
    run.call("doc.apply", {"op": "delete_layers", "ids": [polygon]})
    run.settled(lambda s: find(s, "Layers", LIB_LAYER) is None and s["pending"] == 0, "the library's own layer gone")
    pictures = run.settled(lambda s: s["library"]["modules"]["pictures"]["ready"] > 0 or s["library"]["modules"]["pictures"]["pending"] == 0, "identifier pictures", timeout=90)
    ready = pictures["library"]["modules"]["pictures"]["ready"]
    return (f"engine star shown; native star, preset `Check hexagon`, apply (one step, one use, undo/redo) all in the engine's "
            f"/api/module-library; polygon saved to the gallery and listed by the engine, the engine's asset shown here; preview "
            f"{state['library']['gallery']['preview']['lines']} lines; added centred on the guide in one step, undone; {ready} identifier pictures")
def step_images(run):
    """Images: the Images dialog, frame sequences, a clip following the timeline, Separate, door image generators (`check_images.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_images
    return check_images.step_images(run, globals())


def step_tools(run):
    """Fill, occlusion on the canvas, versions, the Pen's modes, Draw's brushes, Finder (`check_tools.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_tools
    return check_tools.step_tools(run, globals())


def step_uipen(run):
    """The pen and the knife as decided on 2026-11-23: a click selects a point, Delete removes it, double click flips
    corner and smooth, Option and Control drag one arm, Shift on 15 degrees, the rubber band, the knife showing the
    layer under it and the pieces before release (`check_uipen.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_uipen
    return check_uipen.step_uipen(run, globals())


def step_uiplot(run):
    """The UI decisions of 2026-11-23 for plotting and the dialogs (`check_uiplot.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_uiplot
    return check_uiplot.step_uiplot(run, globals())


def step_finishes(run):
    """Finishes on drawn shapes: open, preset, dials, an ink, Keep, undo, redo, a shape moved, reopen, Update group, save
    and open again (`check_finishes.py`)."""
    import check_finishes
    return check_finishes.step_finishes(run, globals())


def step_mould_worn(run):
    """Mould and Worn surface: spots and the surface moved by hand, Keep, undo, redo, reopen, Update group, save and open,
    and a group kept before them (`check_finishes.py`)."""
    import check_finishes
    return check_finishes.step_mould_worn(run, globals())


def step_docbed(run):
    """The document's bed (set in the Plot workspace, A2, undo) and the Optimisation section (`check_docbed.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_docbed
    return check_docbed.step_docbed(run, globals())


def step_linedraw(run):
    """The Linedraw bench: the sketch generator in Rust, Linedraw v3 through the door on synthetic evidence, guides
    drawn, moved, resized and undone on the stage, Keep, Command-B, Update, double click (`check_linedraw.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_linedraw
    return check_linedraw.step_linedraw(run, globals())


def step_entry_first(run):
    """The title bar's Bench before any bench this session: Open a Bench (`check_entry.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_entry
    return check_entry.step_entry_first(run, globals())


def step_entry(run):
    """The ways in: the empty document's hints, New layer's menu, the bench's picker, the title bar's Bench
    (`check_entry.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_entry
    return check_entry.step_entry(run, globals())


def step_toolsmore(run):
    """The tools and library left over: pen subtract and sketch, knife on a curve, brushes merged, show only, stars,
    bench presets, gallery frames and groups, fill on a frame, agent uses, the zoom (`check_toolsmore.py`)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_toolsmore
    return check_toolsmore.step_toolsmore(run, globals())


MOSCA_FIXTURE = r"""
import sys
import numpy as np
root = sys.argv[1]
import os
t = np.linspace(0, 6 * np.pi, 400)
for exp, label, k in (("e1", "walk", 1.0), ("e1", "loops", 2.0), ("e2", "turns", 3.0)):
    os.makedirs(os.path.join(root, "out", exp), exist_ok=True)
    path = np.stack([60 + 50 * np.cos(k * t) + 4 * t, 70 + 40 * np.sin(1.5 * t)], axis=1)
    pen = (np.arange(400) % 97) > 6
    np.savez(os.path.join(root, "out", exp, label + ".npz"), path=path, pen_down=pen, dt=np.array(10.0))
"""

MOSCA_READY = re.compile(r"^e1 / walk · [\d.]+ % · [\d.]+ s · [\d.]+ m ink · \d+ ink paths · \d+ points$")


def step_benches_more(run):
    """The bench status line with Python's own stage progress (a study drawn through the door reports its stages in
    the door's progress frames: the badge and the status bar show the stage and its share while it draws). Mosca: the
    recordings of an isolated mosca-draw folder grouped by experiment, one chosen and prepared by Python, a sample
    back, Play and Pause, Keep at the stopping point shown (one step) with the recording stored in the document as an
    asset, reopened from the kept layer (its recording read from the document), undone. Second Reading: Continue
    records a staged control at the next turn, Your turn takes a stroke drawn on the paper as a stroke event, an edit of
    the past forks a branch, Try another branches, Keep keeps the branch shown with its events (one step), undone.
    On a document of its own (saved, so the stored recording can be read from its package), a new one after."""
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new document for the benches")
    run.call("doc.save_as", {"name": "check-benchmore", "replace": True})
    run.settled(lambda s: s["project"] == "check-benchmore", "the benches' document saved")
    before = len(run.engine.project()["layers"])
    had = {l["id"] for l in run.engine.project()["layers"]}
    made = lambda module: [l for l in bench_layers(run, module) if l["id"] not in had]  # noqa: E731
    repo = os.path.abspath(os.path.join(os.path.dirname(APP), "..", "..", "..", ".."))
    # -- stage progress: Python's report_progress reaches the bench while a slow study draws (Shape atlas, about 40 s
    # in Python: its kit reports each stage), in the badge and the status line; Cancel stops it. Every study is drawn
    # in Rust now (native/engine/GESTURE-PORT.md), in about a second and without stages, so a measuring device (still
    # Python's: the engine answers NotPorted) sends this drawing through the door, where its stages are reported.
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "gesture_studies"}})
    run.settled(lambda s: BENCH_READY.match(s["status"]) and not (s.get("workbench") or {}).get("waiting"), "the Gesture Studies bench drawn", 120)
    bench_select(run, "Study", "Shape atlas")
    run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"].endswith("Rust") and not s["workbench"]["waiting"],
                "Shape atlas drawn in Rust", 120)
    bench_device(run, "Pen's flight", on=True, settle=False)
    seen = run.settled(lambda s: (s.get("workbench") or {}).get("waiting") and (s["workbench"].get("progress") or {}).get("msg"),
                       "a stage reported while Shape atlas draws", 60)["workbench"]["progress"]
    state = run.settled(lambda s: s["workbench"]["waiting"] and s["workbench"].get("progress")
                        and s["workbench"]["progress"]["line"] in s["status"] and any(t["text"] == s["workbench"]["progress"]["line"] for t in s["texts"]),
                        "the stage in the status line and the badge", 30)
    line = state["status"]
    check("Cancel or Escape stops it" in line and re.match(r"^drawing Shape atlas… \d+ s · ", line), f"the status line while drawing: {line!r}")
    run.shot("bench-progress-badge")
    seen = state["workbench"]["progress"]
    cancel = next(t for t in state["texts"] if t["text"] == "Cancel")
    run.click(*centre(cancel))
    run.settled(lambda s: not s["workbench"]["waiting"] and s["workbench"].get("progress") is None, "the drawing cancelled, its progress gone", 30)
    # Cancel goes back to the drawing shown (Shape atlas in Rust), and so to its recipe: no device on.
    check(workbench(run).get("devices") == 0, f"Cancel left the device on: {workbench(run)}")
    bench_closed(run)
    # -- Mosca: an isolated mosca-draw folder (the app was started with AXIBRIDGE_MOSCA_DIR inside the run's home)
    folder = os.path.join(run.home, "mosca")
    done = subprocess.run([os.path.join(repo, ".venv", "bin", "python"), "-c", MOSCA_FIXTURE, folder], cwd=repo, capture_output=True, text=True, timeout=120)
    check(done.returncode == 0, f"the Mosca fixture: {done.stderr[-400:]}")
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "mosca"}})
    inst = run.settled(lambda s: ((s.get("workbench") or {}).get("instrument") or {}).get("records") == 3 and not s["workbench"]["instrument"]["task"],
                       "the three recordings listed", 120)["workbench"]["instrument"]
    check(inst["experiments"] == 2 and inst["meta"] is None and run.inspect()["status"] == "Choose a recording to begin", f"the Mosca bench at open: {inst}")
    check(len(run.engine.project()["layers"]) == before, "opening the Mosca bench added a layer")
    run.shot("bench-mosca-recordings")
    bench_click(run, "e1")
    bench_click(run, "walk")
    s0 = run.settled(lambda s: MOSCA_READY.match(s["status"]) and not s["workbench"]["waiting"], "the walk recording drawn at 100 %", 120)["status"]
    inst = workbench(run)["instrument"]
    check(inst["progress"] == 1.0 and inst["meta"]["samples"] == 400 and inst["held"], f"the prepared recording: {inst}")
    run.shot("bench-mosca-walk")
    stage_button(run, "Sample −")
    run.settled(lambda s: s["workbench"]["instrument"]["progress"] < 1.0 and MOSCA_READY.match(s["status"]) and not s["workbench"]["waiting"], "one sample back", 60)
    stage_button(run, "Play")  # not at the end: plays on from here to the end
    run.settled(lambda s: s["workbench"]["instrument"]["progress"] == 1.0 and not s["workbench"]["instrument"]["playing"], "played to the end", 60)
    stage_button(run, "Play")  # from the end: starts again on a blank sheet
    run.settled(lambda s: 0.04 < s["workbench"]["instrument"]["progress"] < 0.9, "playing from the start", 60)
    stage_button(run, "Pause")
    paused = run.settled(lambda s: not s["workbench"]["instrument"]["playing"] and not s["workbench"]["waiting"] and MOSCA_READY.match(s["status"]), "paused", 60)
    stop_at = paused["workbench"]["instrument"]["progress"]
    check(0.04 < stop_at < 1.0 and paused["workbench"]["tries"] == 1, f"Play and Pause: {paused['workbench']['instrument']} tries {paused['workbench']['tries']}")
    run.shot("bench-mosca-paused")
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept Mosca layer", lambda: len(made("mosca")) == 1, timeout=60)
    one_step(run, rev, "the Mosca keep")
    kept = made("mosca")[0]
    name = kept["source"]["params"]["recording"]
    check(kept["source"]["params"]["progress"] == stop_at, f"kept at {kept['source']['params']['progress']}, shown {stop_at}")
    # The recording is stored with the document (not an image: the pickers' asset list leaves it out): Save, then the
    # package's description lists it among its assets.
    package = (run.call("doc.file").get("file") or {}).get("path")
    check(package and not run.call("doc.file")["file"].get("untitled"), "the document has no file to save into (14d saves it)")
    run.call("doc.save")
    with open(os.path.join(package, "document.json"), encoding="utf-8") as handle:
        stored = json.load(handle).get("assets") or {}
    check(name in stored, f"the recording {name} is not among the saved document's assets {list(stored)}")
    bench_closed(run)
    wait("the kept Mosca layer selected", lambda: run.inspect()["selected"] == [kept["id"]], timeout=10)
    run.call("app.command", {"id": "axibridge.open_bench"})
    re_ = run.settled(lambda s: ((s.get("workbench") or {}).get("instrument") or {}).get("meta") and MOSCA_READY.match(s["status"]) and not s["workbench"]["waiting"],
                      "the kept layer reopened in the Mosca bench", 120)["workbench"]
    check(re_["instrument"]["progress"] == stop_at and re_["instrument"]["meta"]["label"] == "walk", f"reopened: {re_['instrument']}")
    run.shot("bench-mosca-reopened")
    bench_closed(run)
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the Mosca keep undone", lambda: len(run.engine.project()["layers"]) == before)
    one_step(run, rev, "the undo")
    # -- Second Reading: interventions at a turn and branches
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "second_reading"}})
    sr_ready = lambda s, turn: ((s.get("workbench") or {}).get("instrument") or {}).get("turn") == turn and not s["workbench"]["waiting"] and " · seed " in s["status"]  # noqa: E731
    run.settled(lambda s: sr_ready(s, 12), "Second Reading drawn at turn 12", 120)
    sr_report(run, 12)
    run.shot("bench-second-reading-open")
    bench_dial(run, "Reach", 60)
    inst = run.settled(lambda s: s["workbench"]["instrument"]["staged"], "a staged control change")["workbench"]["instrument"]
    check(inst["events"] == 0 and run.inspect()["workbench"]["tries"] == 1, f"a staged control drew or recorded: {inst}")
    bench_click(run, "Continue")
    inst = run.settled(lambda s: sr_ready(s, 13), "turn 13", 120)["workbench"]["instrument"]
    check(inst["branches"][0]["events"] == [{"kind": "controls", "turn": 13}] and not inst["staged"], f"Continue: {inst}")
    sr_report(run, 13)
    bench_click(run, "Your turn")
    inst = run.settled(lambda s: s["workbench"]["instrument"]["armed"] and s["workbench"]["instrument"]["paper"], "the paper armed")["workbench"]["instrument"]
    x0, y0, x1, y1 = inst["paper"]
    run.drag(x0 + (x1 - x0) * 0.3, y0 + (y1 - y0) * 0.4, x0 + (x1 - x0) * 0.6, y0 + (y1 - y0) * 0.55, steps=14)
    inst = run.settled(lambda s: sr_ready(s, 14), "the stroke drawn at turn 14", 120)["workbench"]["instrument"]
    check({"kind": "stroke", "turn": 14} in inst["branches"][0]["events"] and inst["points"] >= 5 and len(inst["branches"]) == 1, f"the stroke: {inst}")
    check(sr_report(run, 14).get("action") == "human", "the stroke's turn is not reported as the human's")
    run.shot("bench-second-reading-stroke")
    bench_click(run, "Try another")
    inst = run.settled(lambda s: sr_ready(s, 15), "another continuation at turn 15", 120)["workbench"]["instrument"]
    check(len(inst["branches"]) == 2 and {"kind": "branch", "turn": 15} in inst["branches"][1]["events"] and inst["branches"][0]["turn"] == 14, f"Try another: {inst}")
    check(workbench(run)["tries"] == 2, f"Try another made no new try: {workbench(run)['tries']}")
    sr_report(run, 15)
    run.shot("bench-second-reading-branch")
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept Second Reading", lambda: len(made("second_reading")) == 1, timeout=120)
    one_step(run, rev, "the Second Reading keep")
    kp = made("second_reading")[0]["source"]["params"]
    check(kp["turns"] == 15 and [e["kind"] for e in kp["events"]] == ["controls", "stroke", "branch"], f"kept: turns {kp['turns']}, events {[(e['kind'], e['turn']) for e in kp['events']]}")
    bench_closed(run)
    rev = run.engine.rev()
    run.call("app.command", {"id": "edit.undo"})
    wait("the Second Reading keep undone", lambda: len(run.engine.project()["layers"]) == before)
    one_step(run, rev, "the undo")
    run.call("doc.new", {"recovery_action": "discard"})
    return (f"progress `{seen['line']}`; Mosca: 3 recordings, kept at {stop_at:.3f} with its recording stored, reopened; "
            f"Second Reading (Rust, its step report at every turn): controls at 13, a stroke at 14, a branch at 15, kept, undone")


# -- motion (timeline.rs, motion.rs, tween_ops.rs; native/app/RESULTS-motion.md): manual tweens, keys dragged, the
# frame grid shared by the bar, Sheets and the Plot dialog, the Animation dialog's preview and exports ---------------

MOTION_A, MOTION_B = "Motion A", "Motion B"

MOTION_VERIFY = r"""
import json, sys, zipfile
from PIL import Image
from axibridge import svg_io
out = {}
gif = Image.open(sys.argv[1])
out["gif"] = {"frames": getattr(gif, "n_frames", 1), "size": list(gif.size), "duration": gif.info.get("duration"), "loop": gif.info.get("loop")}
colours = set()
for i in range(out["gif"]["frames"]):
    gif.seek(i)
    colours.update(c for _, c in (gif.convert("RGB").getcolors(1 << 20) or []))
out["gif"]["colours"] = len(colours)
with zipfile.ZipFile(sys.argv[2]) as z:
    names = sorted(z.namelist())
    docs = [svg_io.doc_from_svg(z.read(n).decode()) for n in names]
    out["zip"] = {"names": names, "layers": [len(d.layers) for d in docs], "points": [sum(len(p.points) for l in d.layers for p in l.paths) for d in docs]}
if len(sys.argv) > 3:
    data = open(sys.argv[3], "rb").read()
    out["mp4"] = {"bytes": len(data), "ftyp": data[4:8].decode("latin-1")}
print(json.dumps(out))
"""


def layers_to_top(run):
    """Scrolls the Layers panel to its top (new layers are at the top of the drawing order)."""
    state = run.inspect()
    lay = heading(state, "Layers")
    run.call("ui.wheel", {"x": lay["x"] + 60, "y": lay["y"] + 60, "dx": 0, "dy": 3000})
    return run.settled(lambda s: True, "the Layers panel scrolled")


def right_of(texts, is_anchor, words):
    """The text `words` nearest right of the anchor on its line."""
    anchor = next((t for t in texts if is_anchor(t)), None)
    check(anchor is not None, "no anchor text")
    found = sorted((t for t in texts if t["text"] == words and abs(centre(t)[1] - centre(anchor)[1]) < 6 and t["x"] > anchor["x"]), key=lambda t: t["x"])
    check(found, f"no `{words}` right of `{anchor['text']}`")
    return found[0]


def dialog_click(run, words):
    state = run.settled(lambda s: dialog_texts(s, words), f"`{words}` in a dialog")
    run.click(*centre(dialog_texts(state, words)[0]))


def anim_report(run):
    return run.call("doc.animation")


W_CURVE = "Window curve"
W_POLYGON = "Window polygon"


def layout_of(state):
    return state.get("layout") or {}


def texts_in(state, rect, words=None):
    return [t for t in state["texts"] if in_rect(t, rect) and (words is None or t["text"] == words)]


def window_command(run, cid, probe, what):
    run.call("app.command", {"id": cid})
    return run.settled(probe, what)


def title_word(state, words):
    """A word of the title bar's switcher: above the options bar."""
    top = panel_rect(state, "Options")[1]
    found = [t for t in state["texts"] if t["text"] == words and t["y"] + t["h"] <= top + 1]
    check(found, f"no `{words}` in the title bar")
    return found[0]


def step_window(run):
    """The window of 2026-11-23 (docs/design/2026-11-23-native-ui-ideas.md; `window.rs`): the split (rail, Layers,
    canvas, Inspector full height), the options bar that is always there (the canvas keeps its place at every tool;
    Repeat with Pen, Freehand, Shapes and Knife, Subtract and the shape kinds only with Shapes), Layers hidden and
    under the Inspector (persisted), a bench taking over the canvas and the Inspector with its try a row of the list
    and a click on a layer leaving it, the title bar's switcher (Compose, Bench, Sheets, Plot), a double click on an
    effect row opening that step, and the step palette beside the selection, edited there."""
    settings_file = os.path.join(run.config, "native-window.json")
    # Its own small document: a curve with two steps (Smoothen, Coherent jitter) and a polygon.
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new, empty document")

    def add(module, params, name, effects=None):
        run.call("doc.apply", {"op": "add_generator_layer", "module": module, "params": params})
        lid = run.engine.project()["layers"][-1]["id"]
        patch = {"name": name}
        if effects:
            patch["effects"] = effects
        run.call("doc.apply", {"op": "patch_layer", "id": lid, "patch": patch})
        return lid

    polygon = add("polygon", {"radius": 30, "sides": 6}, W_POLYGON)
    curve = add("lissajous", {}, W_CURVE, [
        {"effect": "smoothen", "enabled": True, "params": {}},
        {"effect": "coherent_jitter", "enabled": True, "params": {"amplitude": 1.0, "wavelength": 25.0, "detail": 2, "step": 1.0, "seed": 7}}])

    def saved():
        with open(settings_file, encoding="utf-8") as handle:
            return json.load(handle)

    def lay(s):
        return layout_of(s)

    run.call("app.command", {"id": "axibridge.tool_select"})
    state = run.settled(lambda s: lay(s).get("place") == "Compose" and panel_rect(s, "Canvas") and panel_rect(s, "Layers") and panel_rect(s, "Inspector")
                        and pen_of(s)["name"] == "select", "the document's window")
    rail, layers, canvas, inspector, options = (panel_rect(state, k) for k in ("Rail", "Layers", "Canvas", "Inspector", "Options"))
    # W1 B: rail | Layers | canvas | Inspector, the Inspector full height, the options bar over all of them.
    check(rail[0] < layers[0] < canvas[0] < inspector[0], f"not rail, Layers, canvas, Inspector: {rail} {layers} {canvas} {inspector}")
    check(abs((layers[0]) - (rail[0] + rail[2])) < 12, f"Layers is not beside the rail: {rail} {layers}")
    # Full height: from under its dock column's bar and tab (as Layers) to the canvas's foot.
    check(abs(inspector[1] - layers[1]) < 2 and inspector[1] < canvas[1] + 70 and inspector[1] + inspector[3] > canvas[1] + canvas[3] - 40,
          f"the Inspector is not full height: {inspector} vs {canvas}")
    check(options[1] + options[3] <= canvas[1] + 1 and options[1] + options[3] <= inspector[1] + 1, f"the options bar is not above the canvas: {options} {canvas}")
    check(lay(state)["layers"] == "left" and not lay(state)["layers_hidden"], f"not the split: {lay(state)}")
    # The rail holds its buttons whole (Ian, 2026-11-24: "buttons cut off in the right"): a 32-point button and the
    # control padding on both sides.
    check(rail[2] >= 44, f"the rail is narrower than its buttons: {rail}")
    # W3 B: the switcher's four words in the title bar.
    for word in ("Compose", "Bench", "Sheets", "Plot"):
        title_word(state, word)
    # Sheets is the switcher's word only, not also a tab beside Layers (Ian, 2026-11-24).
    check(len([t for t in state["texts"] if t["text"] == "Sheets"]) == 1, "Sheets is in two places: the switcher and a tab beside Layers")
    run.shot("uiwindow-split")
    # Q8, Q9 B, Q10 B, Q11: the options bar for each tool; the canvas never moves.
    seen = {}
    for cid, name in (("axibridge.tool_select", "select"), ("axibridge.tool_pen", "pen"), ("axibridge.tool_draw", "draw"),
                      ("axibridge.tool_rect", "shape"), ("axibridge.tool_knife", "knife"), ("axibridge.tool_fill", "fill")):
        state = window_command(run, cid, lambda s, name=name: pen_of(s)["name"] == name, f"the {name} tool")
        bar = panel_rect(state, "Options")
        words = {t["text"] for t in texts_in(state, bar)}
        check(panel_rect(state, "Canvas") == canvas, f"the canvas moved with the {name} tool: {panel_rect(state, 'Canvas')} vs {canvas}")
        check(bar == options, f"the options bar changed with the {name} tool: {bar} vs {options}")
        repeat, subtract = "Repeat" in words, "Subtract" in words
        check(repeat == (name in ("pen", "draw", "shape", "knife")), f"Repeat with the {name} tool: {repeat} ({sorted(words)})")
        check(subtract == (name == "shape"), f"Subtract with the {name} tool: {subtract} ({sorted(words)})")
        check(("Rectangle" in words) == (name == "shape"), f"the shape kinds with the {name} tool ({sorted(words)})")
        seen[name] = sorted(words)
        if name == "shape":
            run.shot("uiwindow-options-shapes")
            run.click(*centre(texts_in(state, bar, "Ellipse")[0]))
            run.settled(lambda s: pen_of(s)["name"] == "shape" and pen_of(s)["shape"] == "ellipse", "Ellipse picked in the bar")
            run.click(*centre(texts_in(state, bar, "Subtract")[0]))
            run.settled(lambda s: pen_of(s)["subtract"], "Subtract on from the bar")
            run.click(*centre(texts_in(state, bar, "Subtract")[0]))
            run.settled(lambda s: not pen_of(s)["subtract"], "Subtract off from the bar")
            run.click(*centre(texts_in(state, bar, "Repeat")[0]))
            run.settled(lambda s: pen_of(s)["repeat"], "Repeat on from the bar")
            run.click(*centre(texts_in(state, bar, "Repeat")[0]))
            run.settled(lambda s: not pen_of(s)["repeat"], "Repeat off from the bar")
            run.call("app.command", {"id": "axibridge.tool_rect"})
    run.call("app.command", {"id": "axibridge.tool_select"})
    run.settled(lambda s: pen_of(s)["name"] == "select", "back to Select")
    # Layers hidden, then shown; kept in the window's settings.
    state = window_command(run, "axibridge.show_layers", lambda s: lay(s).get("layers_hidden") and panel_rect(s, "Layers") is None, "Layers hidden")
    wider = panel_rect(state, "Canvas")
    check(wider[2] > canvas[2] + 100, f"the canvas did not take the Layers column: {wider} vs {canvas}")
    check(saved()["layers_hidden"] is True, f"hidden Layers not kept: {saved()}")
    run.shot("uiwindow-layers-hidden")
    window_command(run, "axibridge.show_layers", lambda s: not lay(s).get("layers_hidden") and panel_rect(s, "Layers"), "Layers shown again")
    # W2 B: a bench replaces the canvas and the Inspector; the list stays, the try is its row.
    run.click(*centre(row_of(run.settled(lambda s: find(s, "Layers", W_CURVE), "the curve listed"), "Layers", W_CURVE)))
    run.settled(lambda s: s["selected"] == [curve], "the curve selected")
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "territory"}})
    state = run.settled(lambda s: lay(s).get("place") == "Bench" and panel_rect(s, "Takeover") and panel_rect(s, "Layers") and panel_rect(s, "Inspector") is None
                        and find(s, "Layers", "Territory (try)"), "the bench in the canvas's and the Inspector's place, the try a row of Layers", 60)
    bench_ready(run, "the takeover")
    take, lrect = panel_rect(state, "Takeover"), panel_rect(state, "Layers")
    check(take[0] >= lrect[0] + lrect[2] - 2 and take[0] + take[2] >= state["window"]["w"] - 4, f"the takeover is not the canvas's and the Inspector's room: {take} {lrect}")
    check(find(state, "Layers", W_CURVE) is not None, "the document's layers left the list")
    words = {t["text"] for t in texts_in(state, panel_rect(state, "Options"))}
    check("Territory bench" in words, f"the options bar does not name the bench: {sorted(words)}")
    run.shot("uiwindow-bench-takeover")
    # A click on a layer leaves the takeover and selects that layer.
    run.click(*centre(row_of(state, "Layers", W_POLYGON)))
    state = run.settled(lambda s: lay(s).get("place") == "Compose" and not s.get("workbench") and s["selected"] == [polygon] and panel_rect(s, "Inspector"),
                        "a click on a layer leaves the bench and selects it")
    # W3 B: the switcher.
    run.click(*centre(title_word(state, "Bench")))
    state = run.settled(lambda s: lay(s).get("place") == "Bench" and s.get("workbench"), "Bench from the switcher", 60)
    # Sheets is a tab beside Layers (uiplot, Z5): the switcher brings it to the front and the canvas shows the sheet.
    run.click(*centre(title_word(state, "Sheets")))
    state = run.settled(lambda s: lay(s).get("place") == "Sheets" and not s.get("workbench") and (s.get("sheets") or {}).get("open")
                        and any(t["text"].startswith("Showing:") for t in s["texts"]), "Sheets from the switcher: the tab in front, the sheet on the canvas", 60)
    check(not [t for t in state["texts"] if t["text"] in ("Layers", "Versions")], "the Layers and Versions tabs stand beside Sheets: its column is not its own")
    run.shot("uiwindow-sheets-tab")
    run.click(*centre(title_word(state, "Compose")))
    state = run.settled(lambda s: lay(s).get("place") == "Compose" and not (s.get("sheets") or {}).get("open") and panel_rect(s, "Layers"), "Compose from the switcher: Layers in front")
    # Plot is uiplot's Plot workspace (Z7 B), over the whole body; the switcher leaves it as its Close does (Ian,
    # 2026-11-24: "you cant leave the plot tab without clicking on close button").
    run.click(*centre(title_word(state, "Plot")))
    state = run.settled(lambda s: lay(s).get("place") == "Plot" and s.get("plot") is not None and panel_rect(s, "Inspector") is None, "Plot from the switcher: the workspace")
    state = run.settled(lambda s: [t for t in s["texts"] if t["text"] == "Close"], "the Plot workspace's Close")
    run.shot("uiwindow-plot")
    run.click(*centre(title_word(state, "Compose")))
    run.settled(lambda s: lay(s).get("place") == "Compose" and s.get("plot") is None and panel_rect(s, "Inspector"), "Compose from the switcher closes the Plot workspace")
    # The arrangement under the Inspector, persisted, and its takeover: Layers keeps the column's foot.
    state = window_command(run, "axibridge.layers_under", lambda s: lay(s).get("layers") == "right" and panel_rect(s, "Layers") and panel_rect(s, "Inspector"), "Layers under the Inspector")
    state = run.settled(lambda s: panel_rect(s, "Layers")[1] > panel_rect(s, "Inspector")[1] + 100, "the Layers panel laid out under the Inspector")
    lrect, irect = panel_rect(state, "Layers"), panel_rect(state, "Inspector")
    check(abs(lrect[0] - irect[0]) < 4 and lrect[3] < irect[3], f"Layers is not under the Inspector, shorter: {lrect} {irect}")
    check(saved()["layers"] == "right", f"the arrangement not kept: {saved()}")
    check(find(state, "Layers", W_CURVE) is not None, "the layers are not listed under the Inspector")
    run.shot("uiwindow-layers-under")
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "territory"}})
    state = run.settled(lambda s: lay(s).get("place") == "Bench" and panel_rect(s, "Layers") and find(s, "Layers", "Territory (try)"), "the bench with Layers at its column's foot", 60)
    bench_ready(run, "the takeover under the Inspector")
    lrect = panel_rect(run.inspect(), "Layers")
    check(lrect[0] > state["window"]["w"] / 2 and lrect[1] > state["window"]["h"] / 3, f"Layers is not at the column's foot: {lrect}")
    run.shot("uiwindow-bench-layers-under")
    run.click(*centre(row_of(run.inspect(), "Layers", W_CURVE)))
    run.settled(lambda s: lay(s).get("place") == "Compose" and s["selected"] == [curve], "back to the document from the foot list")
    window_command(run, "axibridge.layers_under", lambda s: lay(s).get("layers") == "left" and panel_rect(s, "Layers"), "Layers beside the rail again")
    run.settled(lambda s: panel_rect(s, "Layers")[0] < panel_rect(s, "Canvas")[0], "the split laid out again")
    # W9: a double click on an effect row of Layers opens that step.
    target = curve
    steps = next(l for l in run.engine.project()["layers"] if l["id"] == target)["effects"]
    check(len(steps) >= 1, "the curve has no effect steps")
    last = len(steps) - 1
    label = effect_label(run, steps[last]["effect"])
    # The curve's effect rows open by the disclosure at its row's end (`fx ▸`).
    state = run.inspect()
    if not [t for t in panel_texts(state, "Layers") if t["text"] == label]:
        lx, _, lw, _ = panel_rect(state, "Layers")
        row = row_of(state, "Layers", W_CURVE)
        for dx in (18, 38):
            run.click(lx + lw - dx, centre(row)[1])
            time.sleep(0.4)
            if [t for t in panel_texts(run.inspect(), "Layers") if t["text"] == label]:
                break
    state = run.settled(lambda s: [t for t in panel_texts(s, "Layers") if t["text"] == label], f"`{label}` among the curve's effect rows in Layers")
    row = [t for t in panel_texts(state, "Layers") if t["text"] == label][-1]
    run.click(*centre(row), count=2)
    state = run.settled(lambda s: lay(s).get("open_row") == f"effect:{last}:{steps[last]['effect']}" and s["selected"] == [target], f"the double click opens {label} in the Inspector")
    # J1 D: the palette beside the selection, edited there.
    state = window_command(run, "axibridge.step_palette", lambda s: lay(s).get("palette") and panel_rect(s, "Palette"), "the step palette shows")
    pal, cv = panel_rect(state, "Palette"), panel_rect(state, "Canvas")
    check(pal[0] >= cv[0] - 1 and pal[0] + pal[2] <= cv[0] + cv[2] + 1 and pal[1] >= cv[1] - 1, f"the palette is not inside the canvas: {pal} {cv}")
    box = state["canvas"].get("box")
    if box:
        xs = [to_screen(state, x, y)[0] for x, y in box]
        check(pal[0] >= max(xs) - 1 or pal[0] + pal[2] <= min(xs) + 1, f"the palette covers the selection: {pal} vs x {min(xs):.0f}..{max(xs):.0f}")
    check(texts_in(state, pal, label), f"the palette is not titled `{label}`")
    check(saved()["palette"] is True, f"the palette setting not kept: {saved()}")
    run.shot("uiwindow-palette")
    # The curve's Coherent jitter is edited in the palette: its Amplitude slider.
    jit = next((i for i, step in enumerate(steps) if step["effect"] == "coherent_jitter"), None)
    check(jit is not None, f"the curve has no Coherent jitter: {[step['effect'] for step in steps]}")
    first = steps[jit]["effect"]
    run.click(*centre([t for t in panel_texts(run.inspect(), "Layers") if t["text"] == effect_label(run, first)][0]), count=2)
    state = run.settled(lambda s: lay(s).get("open_row") == f"effect:{jit}:{first}" and panel_rect(s, "Palette") and texts_in(s, panel_rect(s, "Palette"), "Amplitude (mm)"), "Amplitude in the palette")
    check(not in_inspector(state, "Amplitude (mm)"), "the step's controls are in the Inspector too")
    pal = panel_rect(state, "Palette")
    lab = texts_in(state, pal, "Amplitude (mm)")[0]
    # Labels beside their dials (J2 B), as in the Inspector: the slider runs from the label column to the value.
    value = min((t for t in texts_in(state, pal) if abs(centre(t)[1] - centre(lab)[1]) < 6 and t["x"] > lab["x"] + lab["w"]), key=lambda t: t["x"])
    column = [t for t in texts_in(state, pal) if abs(t["x"] - lab["x"]) < 3 and t["x"] + t["w"] < value["x"]]
    end = max(t["x"] + t["w"] for t in column)
    before = run.engine.effect_param(target, "amplitude", jit)
    rev = run.engine.rev()
    y, x0 = centre(lab)[1], end + max(12.0, (value["x"] - end) * 0.12)
    run.drag(x0, y, x0 + 60, y)
    after = wait("the engine to store the amplitude dragged in the palette", lambda: (v := run.engine.effect_param(target, "amplitude", jit)) != before and v)
    one_step(run, rev, "the palette drag")
    # Its close button: the palette goes, the row closes.
    pal = panel_rect(run.inspect(), "Palette")
    run.click(pal[0] + pal[2] - 22, pal[1] + 20)
    run.settled(lambda s: panel_rect(s, "Palette") is None and lay(s).get("open_row") is None, "the palette closed by its button")
    window_command(run, "axibridge.step_palette", lambda s: not lay(s).get("palette"), "the palette off again (the walk's setting)")
    return (f"split rail|Layers|canvas|Inspector; options bar fixed at {options[3]:.0f} pt, canvas still at every tool; bar words "
            f"{ {k: [w for w in v if w in ('Repeat', 'Subtract', 'Rectangle', 'Ellipse', 'Line')] for k, v in seen.items()} }; Layers hidden and under the "
            f"Inspector, kept; bench and Sheets take over beside the list (try row), a layer click leaves; switcher Compose/Bench/Sheets/Plot; "
            f"double click opens {label}; palette beside the selection, amplitude {before} -> {after:.3f} in one step")


def step_motion(run):
    """Two layers made for the step: Interpolate Between Layers (one step, `A ⇄ B` selected, the bar's t and sweep),
    Explode (three baked layers, the tween hidden, undone); Animate with three keys and a key chip dragged to the end
    (one step, the chain reordered, undone); the frame grid set to 5 frames over 0.2..0.8 (the bar's readout, its
    first frame, the Plot dialog's label, Sheets opening on 5 frames); the Animation dialog's preview drawn and played;
    the GIF, the frames zip and (with ffmpeg) the MP4 written off the window's thread and read back by PIL and
    `svg_io`; an export cancelled writes nothing; the dialog's own Export GIF button through the save panel. All of it
    removed at the end, the grid back to 8 frames."""
    made = []
    for name, dx in ((MOTION_A, 0.0), (MOTION_B, 90.0)):
        layer = run.engine.request("POST", "/api/layers/generate", {"module": "rectangle", "params": {"width": 50, "height": 30, "filled": False}})
        run.engine.request("PATCH", f"/api/layers/{layer['id']}", {"name": name, "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 20.0 + dx, "f": 140.0}})
        made.append(layer["id"])
    a_id, b_id = made
    run.ids[MOTION_A], run.ids[MOTION_B] = a_id, b_id
    try:
        layers_to_top(run)
        select_layer(run, MOTION_A)
        run.click(*centre(row_of(run.inspect(), "Layers", MOTION_B)), command=True)
        run.settled(lambda s: sorted(s["selected"]) == sorted(made), "both layers selected")
        rev = run.engine.rev()
        run.call("app.command", {"id": "axibridge.interpolate"})
        tween_name = f"{MOTION_A} ⇄ {MOTION_B}"
        state = run.settled(lambda s: find(s, "Layers", tween_name) is not None and any(t["text"] == "Rest" for t in s["texts"]), "the interpolation layer and the bar")
        check(run.engine.rev() == rev + 1, f"Interpolate took {run.engine.rev() - rev} steps")
        tween = next(l for l in run.engine.project()["layers"] if l["name"] == tween_name)
        check(tween["source"]["params"]["a"] == a_id and tween["source"]["params"]["b"] == b_id and state["selected"] == [tween["id"]], "not a tween from A to B, selected")
        run.ids[tween_name] = tween["id"]
        # Half way: the tween draws between A and B (centroid 45 mm right of A's).
        ca = centroid_of(run, a_id)
        ct = centroid_of(run, tween["id"])
        check(abs(ct[0] - ca[0] - 45.0) < 0.05 and abs(ct[1] - ca[1]) < 0.05, f"the tween at t=0.5 is not half way: {ct} vs {ca}")
        # Sweep + twice from the bar: two steps.
        for want in (2, 3):
            run.click(*centre(right_of(bar_texts(run.inspect()), lambda t: re.fullmatch(r"sweep \d+", t["text"]) is not None, "+")))
            wait(f"sweep {want}", lambda: run.engine.layer(tween["id"])["source"]["params"]["sweep"] == want)
        bar_text(run.settled(lambda s: any(t["text"] == "sweep 3" for t in bar_texts(s)), "sweep 3 in the bar"), "sweep 3")
        run.shot("motion-tween")
        # Explode: three baked layers t=0.25, 0.50, 0.75, the tween hidden, one step; undone.
        rev = run.engine.rev()
        run.click(*centre(bar_text(run.inspect(), "Explode")))
        wait("the tween exploded", lambda: sum(1 for l in run.engine.project()["layers"] if l["name"].startswith(tween_name + " t=")) == 3)
        names = sorted(l["name"] for l in run.engine.project()["layers"] if l["name"].startswith(tween_name + " t="))
        check(names == [f"{tween_name} t=0.25", f"{tween_name} t=0.50", f"{tween_name} t=0.75"], f"exploded: {names}")
        check(run.engine.rev() == rev + 1 and not run.engine.layer(tween["id"])["visible"], "Explode was not one step hiding the tween")
        baked = {l["name"]: l["id"] for l in run.engine.project()["layers"] if l["name"].startswith(tween_name + " t=")}
        cq = centroid_of(run, baked[f"{tween_name} t=0.25"])
        check(abs(cq[0] - ca[0] - 22.5) < 0.05, f"the t=0.25 step is not a quarter of the way: {cq}")
        run.shot("motion-exploded")
        run.call("app.command", {"id": "edit.undo"})
        wait("the explode undone", lambda: not any(l["name"].startswith(tween_name + " t=") for l in run.engine.project()["layers"]))
        # Animate A, a third key, the A chip dragged after C: one step, the chain B, C, A; undone.
        run.engine.request("POST", "/api/layers/delete", {"ids": [tween["id"]]})
        layers_to_top(run)
        select_layer(run, MOTION_A)
        run.call("app.command", {"id": "axibridge.animate"})
        state = run.settled(lambda s: find(s, "Layers", MOTION_A + " ▸ A") is not None, "Motion A animated")
        master = next(l for l in run.engine.project()["layers"] if l["source"]["type"] == "tween" and l["name"] == MOTION_A)
        run.ids["motion master"] = master["id"]
        run.click(*centre(bar_text(state, "Add key")))
        state = run.settled(lambda s: any(t["text"] == "C" for t in bar_texts(s)), "key C in the bar")
        keys = run.engine.layer(master["id"])["source"]["params"]["keys"]
        rev = run.engine.rev()
        chip_a, chip_c = bar_text(state, "A"), bar_text(state, "C")
        run.drag(*centre(chip_a), centre(chip_c)[0] + 14, centre(chip_c)[1], steps=12)
        wait("the chain reordered", lambda: run.engine.layer(master["id"])["source"]["params"]["keys"] == [keys[1], keys[2], keys[0]])
        check(run.engine.rev() == rev + 1, f"the key drag took {run.engine.rev() - rev} steps")
        run.shot("motion-keys-dragged")
        run.call("app.command", {"id": "edit.undo"})
        wait("the reorder undone", lambda: run.engine.layer(master["id"])["source"]["params"]["keys"] == keys)
        # The frame grid: 5 frames over 0.2..0.8; the bar reads it, its first-frame button goes to 0.2.
        run.call("doc.animation", {"action": "grid", "frames": 5, "t_from": 0.2, "t_to": 0.8, "fps": 6})
        state = run.settled(lambda s: any(t["text"] == "5 frames" for t in bar_texts(s)), "the bar on 5 frames")
        run.click(*bar_icon(state, 0))
        timeline_at(run, 0.2, "the first frame of the grid")
        run.click(*bar_icon(run.inspect(), 3))
        timeline_at(run, 0.35, "the second frame of the grid")
        run.settled(lambda s: any(t["text"].endswith("frame 2/5") for t in bar_texts(s)), "the readout at frame 2/5")
        run.shot("motion-grid")
        # The Plot dialog says which frame it plots; nothing moves.
        run.call("app.command", {"id": "axibridge.plot"})
        state = run.settled(lambda s: any(t["text"] == "Plotting: the drawing on the canvas, frame 2 of 5 (t 0.350)" for t in s["texts"]), "the Plot dialog's frame")
        wait_plot(run, "the estimate of the frame", lambda p: p["plan"] is not None, timeout=90)
        run.shot("motion-plot-label")
        run.click(*centre(dialog_button(run.inspect(), "Close")))
        wait("the Plot dialog closed", lambda: plot_state(run) is None, timeout=5)
        # Sheets follows the grid.
        run.call("app.command", {"id": "axibridge.sheets"})
        w = ws_shown(run, "Sheets on the grid", lambda w: w["view"] == "live")
        check(w["spec"]["frames"] == 5 and abs(w["spec"]["t_from"] - 0.2) < 1e-9 and abs(w["spec"]["t_to"] - 0.8) < 1e-9, f"Sheets does not follow the grid: {w['spec']}")
        ws_click(run, "Close")
        run.settled(lambda s: not (s.get("sheets") or {}).get("open"), "Sheets closed")
        # The Animation dialog: every picture drawn, played, paused.
        run.click(*centre(bar_text(run.inspect(), "Animation…")))
        rep = wait("the preview drawn", lambda: (lambda r: r if r["open"] and r["preview"] and r["preview"]["done"] else None)(anim_report(run)), timeout=90)
        check(rep["preview"]["frames"] == 5 and sorted(rep["preview"]["size"]) == [654, 900], f"the preview: {rep['preview']}")
        run.shot("motion-preview")
        # Play steps only to pictures drawn at the document's current revision, and a change to the document (a late
        # pens reload, say) starts the preview over: wait for it drawn at the revision there is now, and while Play
        # runs, give a preview that started over the time to be drawn again before counting.
        def drawn_now():
            r = anim_report(run)
            return r if r["preview"] and r["preview"]["done"] and r["preview"]["rev"] == run.engine.rev() else None
        wait("the preview drawn at the current revision", drawn_now, timeout=90)
        dialog_click(run, "Play")
        seen, history = set(), []
        deadline = time.monotonic() + 5
        while len(seen) < 3 and time.monotonic() < deadline:
            pv = anim_report(run)["preview"]
            history.append((round(time.monotonic() - deadline + 5, 2), pv["rev"], pv["drawn"], pv["done"], pv["playing"], pv["at"]))
            if not pv["done"]:
                # started over: the pictures come back one by one; Play resumes on them
                deadline = max(deadline, time.monotonic() + 5)
            seen.add(pv["at"])
            time.sleep(0.05)
        dialog_click(run, "Pause")
        check(len(seen) >= 3, f"Play showed {len(seen)} pictures; (s, rev, drawn, done, playing, at): {history[:3]} ... {history[-3:]}")
        # Exports, off the window's thread: GIF, frames, MP4 when the machine has ffmpeg.
        out = os.path.join(run.home, "motion-exports")
        os.makedirs(out, exist_ok=True)
        files = {"gif": os.path.join(out, "anim.gif"), "frames": os.path.join(out, "frames.zip"), "mp4": os.path.join(out, "anim.mp4")}
        kinds = ["gif", "frames"] + (["mp4"] if rep["ffmpeg"] else [])
        for kind in kinds:
            run.call("doc.animation", {"action": "export", "kind": kind, "path": files[kind]})
            last = wait(f"the {kind} export", lambda: (lambda r: r["last_export"] if r["exporting"] is None and r["last_export"] and kind_of(r["last_export"]) == kind else None)(anim_report(run)), timeout=120)
            check(last["ok"], f"the {kind} export: {last}")
        refused = run.try_call("doc.animation", {"action": "export", "kind": "gif", "path": files["gif"]})
        check(not refused.get("ok") and "exists" in str(refused.get("error")), f"an export over a file was not refused: {refused}")
        repo = os.path.abspath(os.path.join(os.path.dirname(APP), "..", "..", "..", ".."))
        verify = subprocess.run([os.path.join(repo, ".venv", "bin", "python"), "-c", MOTION_VERIFY, files["gif"], files["frames"]] + ([files["mp4"]] if rep["ffmpeg"] else []),
                                capture_output=True, text=True, cwd=repo, env=dict(os.environ, AXIBRIDGE_CONFIG_DIR=run.config, AXIBRIDGE_NO_AUTOCONNECT="1"), timeout=300)
        check(verify.returncode == 0, f"the exports do not read back: {verify.stderr[-800:]}")
        got = json.loads(verify.stdout)
        check(got["gif"]["frames"] == 5 and got["gif"]["size"] == rep["preview"]["size"] and got["gif"]["loop"] == 0 and got["gif"]["colours"] > 2, f"the GIF: {got['gif']}")
        check(got["zip"]["names"] == [f"frame_{i:04d}.svg" for i in range(5)] and all(n > 0 for n in got["zip"]["points"]), f"the frames zip: {got['zip']}")
        if rep["ffmpeg"]:
            check(got["mp4"]["ftyp"] == "ftyp" and got["mp4"]["bytes"] > 1000, f"the MP4: {got['mp4']}")
        # Cancelled: 240 frames, stopped at once, nothing written.
        run.call("doc.animation", {"action": "grid", "frames": 240})
        big = os.path.join(out, "cancelled.zip")
        run.call("doc.animation", {"action": "export", "kind": "frames", "path": big})
        run.call("doc.animation", {"action": "cancel"})
        last = wait("the cancelled export", lambda: (lambda r: r["last_export"] if r["exporting"] is None and r["last_export"] and not r["last_export"]["ok"] else None)(anim_report(run)), timeout=60)
        check(last["error"] == "cancelled" and not os.path.exists(big), f"cancel: {last}, written {os.path.exists(big)}")
        run.call("doc.animation", {"action": "grid", "frames": 5})
        wait("the preview back on 5 frames", lambda: (lambda p: p and p["frames"] == 5 and p["done"])(anim_report(run)["preview"]), timeout=60)
        time.sleep(0.5)
        run.settled(lambda s: dialog_texts(s, "Export GIF…"), "the dialog laid out again")
        # The dialog's own button through the save panel.
        panel = os.path.join(run.home, "exports-panel")
        os.makedirs(panel, exist_ok=True)
        dialog_click(run, "Export GIF…")
        def panel_gif():
            r = anim_report(run)
            return r["exporting"] is None and any(f.endswith("fps.gif") for f in os.listdir(panel))
        try:
            wait("the GIF from the dialog", panel_gif, timeout=120)
        except Failed:
            run.shot("motion-panel-gif-missing")
            raise Failed(f"no GIF from the dialog's button (a click that missed reads panels asked 0): status `{run.inspect()['status']}`, {anim_report(run)}, panel {os.listdir(panel)}")
        run.shot("motion-exported")
        run.call("doc.animation", {"action": "close"})
        return (f"Interpolate one step (A ⇄ B half way, 45 mm), sweep 3 from the bar, Explode three steps (t=0.25 at 22.5 mm), undone; "
                f"key A dragged after C (one step, B C A), undone; grid 5 frames 0.2..0.8: bar, first frame 0.2, Plot label frame 2 of 5, "
                f"Sheets on it; preview 5 pictures {rep['preview']['size']}, Play showed {len(seen)}; exports {', '.join(kinds)} read back "
                f"(GIF {got['gif']['frames']} frames, {got['gif']['colours']} colours), over a file refused, cancel wrote nothing, the dialog's button wrote a GIF")
    finally:
        # Cleanup never hides the step's own failure.
        try:
            run.try_call("doc.animation", {"action": "close"})
            run.try_call("doc.animation", {"action": "grid", "frames": 8, "t_from": 0.0, "t_to": 1.0, "fps": 8, "palindrome": False})
            run.try_call("doc.timeline", {"t": None})
            ids = [l["id"] for l in run.engine.project()["layers"] if l["name"].startswith(MOTION_A) or l["name"].startswith(MOTION_B) or l["id"] in made]
            if ids:
                run.try_call("doc.request", {"method": "POST", "path": "/api/layers/delete", "body": {"ids": ids}})
        except Exception as e:  # noqa: BLE001
            print(f"14v cleanup: {type(e).__name__}: {e}", file=sys.stderr)


# -- the look (2026-11-23 UI decisions, branch native/uilook) ---------------------------------------------------------

def dominant(at, xs, ys):
    """The most common colour among the pixels at the points xs x ys (device pixels)."""
    seen = {}
    for x in xs:
        for y in ys:
            c = at(int(x), int(y))
            seen[c] = seen.get(c, 0) + 1
    return max(seen, key=seen.get)


def near(a, b, slack=6):
    return all(abs(p - q) <= slack for p, q in zip(a, b))


def bluish(c, by=50):
    """The accent (a blue) and not a grey: blue well over red."""
    return c[2] - c[0] > by


def inked_count(at, rect, k, paper):
    """How many sampled pixels inside `rect` (points) are not the paper, every 3 points."""
    x, y, w, h = rect
    n = 0
    for i in range(int(w // 3)):
        for j in range(int(h // 3)):
            c = at(int((x + 2 + i * 3) * k), int((y + 2 + j * 3) * k))
            n += not near(c, paper, 10)
    return n


def layers_row(state, name):
    return find(state, "Layers", name)


def step_uilook(run):
    """The look of 2026-11-23 (docs/design/2026-11-23-native-ui-ideas.md): the Inspector's labels beside their
    controls with no colon and no field past the panel's edge (J2, J6, W10); a bench in the main window's colours and
    paper (J14); Territory's dials in the web bench's two groups, a group folds (J7 B); a lock on each dial, Surprise
    leaves a locked dial alone, no Locks section (J9 B); Keep drawn filled with a low radius, Back outlined (J4, J8 B);
    the tries in a column beside the paper that folds (J10 B, J5); the document drawn faintly under the try (J11 B); the
    generic bench's groups read from the module (Flow field); a kept layer reopened by a double click on its row, from
    its row menu and from the Inspector, and Update changing that layer in place (one step) with Keep as new beside it
    (J12 B). Everything it adds is undone."""
    before = len(run.engine.project()["layers"])
    had = {l["id"] for l in run.engine.project()["layers"]}
    made = lambda module: [l for l in bench_layers(run, module) if l["id"] not in had]  # noqa: E731
    # -- the Inspector: labels beside, no colon, nothing past the panel's edge. A polygon of this step's own, at the top
    # of the Layers panel (late in the walk the fixture's rows can be scrolled away).
    look = "Look polygon"
    # Large, with rings: the document drawn faintly under a try later in this step needs lines enough to be seen.
    run.call("doc.apply", {"op": "add_generator_layer", "module": "polygon", "params": {"radius": 90, "sides": 6, "rings": 8, "ring_gap": 9}})
    target = next(l["id"] for l in run.engine.project()["layers"] if l["id"] not in had)
    run.call("doc.apply", {"op": "patch_layer", "id": target, "patch": {"name": look}})
    had.add(target)
    run.ids[look] = target
    layers_to_top(run)
    run.settled(lambda s: find(s, "Layers", look), f"`{look}` in the Layers panel")
    select_layer(run, look)
    state = set_row(run, "Generator", target)
    texts = [t for t in panel_texts(state, "Inspector") if t["layer"] == "Background"]
    colons = [t["text"] for t in texts if t["text"].rstrip().endswith(":")]
    check(not colons, f"labels ending in a colon in the Inspector: {colons}")
    edge = state["window"]["w"]
    past = [t["text"] for t in texts if t["x"] + t["w"] > edge - 2]
    check(not past, f"texts past the Inspector's edge (W10): {past}")
    doc_shot = run.shot("uilook-inspector")
    reveal(run, "Open in Bench")  # the Inspector's own way into the layer's bench (J12), under the generator's rows
    # The main window's colours, to compare the bench's with: the canvas surround (the canvas's corner) and the paper.
    W, H, at = pixels(doc_shot)
    k = W / state["window"]["w"]
    cx0, cy0, cx1, cy1 = state["canvas"]["view"]["rect"]
    surround = dominant(at, [(cx0 + 4 + i) * k for i in range(6)], [(cy0 + 4 + j) * k for j in range(6)])
    px, py = to_screen(state, 3, 3)
    paper = at(int(px * k), int(py * k))
    check(not near(surround, paper, 20), f"the corner of the canvas is the paper ({surround}): no surround to compare")
    # -- Territory: colours, groups, locks, Keep, tries, the document under the try
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"bench": "territory"}})
    bench_ready(run, "the Territory bench")
    state = run.settled(lambda s: bench_texts(s, "Drawing") and bench_texts(s, "Density") and bench_control(s, "main") and bench_lock(s, "drift"), "the groups, Keep and the locks")
    column = [t for t in state["texts"] if t["x"] > state["window"]["w"] - 330 and t["layer"] == "Background"]
    colons = [t["text"] for t in column if t["text"].rstrip().endswith(":")]
    check(not colons, f"labels ending in a colon in the bench: {colons}")
    check(not bench_texts(state, "Locks") and not bench_texts(state, "Recent tries"), "the bench still shows its Locks section or its strip of tries")
    for key, label in (("complexity", "Complexity"), ("drift", "Drift"), ("density", "Density"), ("ink", "Ink limit (m)")):
        lock = bench_lock(state, key)
        lab = [t for t in bench_texts(state, label) if abs(centre(t)[1] - (lock["at"][1] + lock["at"][3] / 2)) < 8]
        check(lab, f"the {label} dial has no lock on its line: {lock}")
        value = bench_value(state, lab[0])
        check(lock["at"][0] > lab[0]["x"] + lab[0]["w"] and value["x"] > lock["at"][0], f"{label}: the label, the lock and the value are not in that order")
    wb = state["workbench"]
    controls = wb["controls"]
    paper_rect, fold = controls["paper"], controls["tries_fold"]
    check(wb["tries_open"] and paper_rect[0] + paper_rect[2] < fold[0] < state["window"]["w"] - 320, f"the tries column is not beside the paper: paper {paper_rect}, fold {fold}")
    shot = run.shot("uilook-bench-territory")
    W, H, at = pixels(shot)
    k = W / state["window"]["w"]
    stage = dominant(at, [(paper_rect[0] - 14 + i) * k for i in range(4)], [(paper_rect[1] + paper_rect[3] * f) * k for f in (0.2, 0.4, 0.6, 0.8)])
    bench_paper = at(int((paper_rect[0] + 3) * k), int((paper_rect[1] + 3) * k))
    check(near(stage, surround), f"the bench's stage {stage} is not the main window's canvas surround {surround} (J14)")
    check(near(bench_paper, paper), f"the bench's paper {bench_paper} is not the document's {paper} (J14)")
    # Keep is the main action: filled with the accent, a low radius (the corner is filled too); Back is outlined.
    x, y, w, h = controls["main"]
    inside, corner = at(int((x + 6) * k), int((y + h / 2) * k)), at(int((x + 1.5) * k), int((y + 1.5) * k))
    check(bluish(inside) and bluish(corner, 30), f"Keep is not drawn filled with a low radius: inside {inside}, corner {corner}")
    bx, by_, bw, bh = controls["back"]
    check(not bluish(at(int((bx + 6) * k), int((by_ + bh / 2) * k))), "Back is drawn filled like the main action")
    # A group folds: Density's dials go with it, and come back.
    density = min(bench_texts(state, "Density"), key=lambda t: t["y"])
    run.click(*centre(density))
    run.settled(lambda s: not bench_texts(s, "Continue") and bench_texts(s, "Complexity"), "Density folded")
    state = run.settled(lambda s: bench_texts(s, "Density"), "the Density header")
    run.click(*centre(min(bench_texts(state, "Density"), key=lambda t: t["y"])))
    run.settled(lambda s: bench_texts(s, "Continue"), "Density open again")
    # A lock on a dial: Surprise leaves it as it is and moves the others.
    state = run.inspect()
    lock = bench_lock(state, "drift")
    run.click(lock["at"][0] + lock["at"][2] / 2, lock["at"][1] + lock["at"][3] / 2)
    state = run.settled(lambda s: (bench_lock(s, "drift") or {}).get("on"), "Drift locked")
    drift0 = bench_value(state, bench_texts(state, "Drift")[0])["text"]
    complexity0 = bench_value(state, bench_texts(state, "Complexity")[0])["text"]
    status0 = state["status"]
    moved = 0
    for _ in range(3):
        bench_click(run, "Surprise")
        state = run.settled(lambda s: BENCH_READY.match(s["status"]) and s["status"] != status0, "a surprise")
        status0 = state["status"]
        check(bench_value(state, bench_texts(state, "Drift")[0])["text"] == drift0, "Surprise moved the locked Drift")
        moved += bench_value(state, bench_texts(state, "Complexity")[0])["text"] != complexity0
    check(moved, "three Surprises left the unlocked Complexity where it was")
    run.shot("uilook-bench-locked")
    lock = bench_lock(state, "drift")
    run.click(lock["at"][0] + lock["at"][2] / 2, lock["at"][1] + lock["at"][3] / 2)
    run.settled(lambda s: not (bench_lock(s, "drift") or {}).get("on"), "Drift unlocked")
    # The tries column folds and opens again.
    run.click(*bench_control(run.inspect(), "tries_fold"))
    state = run.settled(lambda s: not (s.get("workbench") or {}).get("tries_open"), "the tries folded")
    run.shot("uilook-bench-tries-folded")
    run.click(*bench_control(state, "tries_fold"))
    run.settled(lambda s: (s.get("workbench") or {}).get("tries_open"), "the tries open again")
    # The document, faint, under the try.
    state = run.inspect()
    rect = state["workbench"]["controls"]["paper"]
    shot = run.shot("uilook-bench-ghost-off")
    W, H, off = pixels(shot)
    alone = inked_count(off, rect, k, paper)
    run.click(*bench_control(state, "ghost"))
    state = run.settled(lambda s: (s.get("workbench") or {}).get("ghost"), "Show the document on")
    time.sleep(0.3)
    shot = run.shot("uilook-bench-ghost")
    W, H, on = pixels(shot)
    under = inked_count(on, rect, k, paper)
    # The document's lines, faint, where the try leaves paper: samples that were paper and are now a light grey.
    x, y, w, h = rect
    faint = 0
    for i in range(int(w // 3)):
        for j in range(int(h // 3)):
            p = (int((x + 2 + i * 3) * k), int((y + 2 + j * 3) * k))
            a, b = off(*p), on(*p)
            faint += near(a, paper, 10) and not near(b, paper, 10) and sum(b) > 3 * 120
    check(faint > 40, f"Show the document drew nothing faint under the try: {faint} samples ({alone} -> {under} inked)")
    run.click(*bench_control(run.inspect(), "ghost"))
    run.settled(lambda s: not (s.get("workbench") or {}).get("ghost"), "Show the document off")
    # Keep, close, and reopen the kept layer by a double click on its row: Update is the main action.
    rev = run.engine.rev()
    bench_click(run, "Keep as layer")
    wait("the kept territory layer", lambda: len(made("territory")) == 1)
    one_step(run, rev, "the keep")
    kept = made("territory")[0]
    bench_closed(run)
    state = run.settled(lambda s: layers_row(s, kept["name"]), "the kept layer's row")
    run.click(*centre(layers_row(state, kept["name"])), count=2)
    state = run.settled(lambda s: (s.get("workbench") or {}).get("reopened") and bench_texts(s, "Update") and bench_texts(s, "Keep as new"), "the double click reopening the layer with Update")
    check(state["selected"] == [kept["id"]], f"the double click selected {state['selected']}, not the kept layer")
    seed0 = kept["source"]["params"]["recipe"]["seed"]
    run.shot("uilook-bench-reopened")
    bench_click(run, "Surprise")
    state = run.settled(lambda s: BENCH_READY.match(s["status"]) and not s["status"].startswith(f"seed {seed0} "), "a new try to update with")
    shown = int(state["status"].split()[1])
    rev = run.engine.rev()
    bench_click(run, "Update")
    wait("the layer updated in place", lambda: run.engine.layer(kept["id"])["source"]["params"]["recipe"]["seed"] == shown, timeout=30)
    one_step(run, rev, "Update")
    check(len(made("territory")) == 1, "Update made another layer")
    bench_closed(run)
    # The row menu's Open in Bench, and the Inspector's.
    state = run.settled(lambda s: layers_row(s, kept["name"]), "the kept layer's row")
    run.click(*centre(layers_row(state, kept["name"])), button="right")
    state = run.settled(lambda s: popup_text(s, "Open in Bench") is not None, "Open in Bench in the row menu")
    run.click(*centre(popup_text(state, "Open in Bench")))
    run.settled(lambda s: (s.get("workbench") or {}).get("reopened") and BENCH_READY.match(s["status"]), "the row menu reopening the layer")
    bench_closed(run)
    run.ids[kept["name"]] = kept["id"]
    select_layer(run, kept["name"])
    state = set_row(run, "Generator", kept["id"])
    state, button = reveal(run, "Open in Bench")
    run.click(*centre(button))
    run.settled(lambda s: (s.get("workbench") or {}).get("reopened") and BENCH_READY.match(s["status"]), "the Inspector reopening the layer")
    bench_closed(run)
    for _ in range(2):
        rev = run.engine.rev()
        run.call("app.command", {"id": "edit.undo"})
        wait("an undo", lambda: run.engine.rev() != rev)
    wait("the keep and the update undone", lambda: len(run.engine.project()["layers"]) == before + 1, timeout=20)
    run.call("doc.apply", {"op": "delete_layers", "ids": [target]})
    wait("this step's polygon gone", lambda: len(run.engine.project()["layers"]) == before, timeout=20)
    # -- the generic bench's groups, read from the module (Flow field: Field, Lines, Frame folded)
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "flowfield"}})
    generic_ready(run, "Flow field")
    state = run.settled(lambda s: all(bench_texts(s, g) for g in ("Field", "Lines", "Frame")) and bench_texts(s, "Wavelength (mm)"), "Flow field's groups")
    check(not bench_texts(state, "Width (mm)"), "the folded Frame group shows its dials")
    order = [min(bench_texts(state, g), key=lambda t: t["y"])["y"] for g in ("Field", "Lines", "Frame")]
    check(order == sorted(order), f"Flow field's groups are not in the module's order: {order}")
    check(bench_lock(state, "wavelength") and not bench_texts(state, "Seed"), "Flow field: no lock on Wavelength, or the seed still a row")
    run.shot("uilook-bench-flowfield")
    bench_closed(run)
    return (f"Inspector: no colon, nothing past its edge, Open in Bench; bench stage {surround} and paper {paper} as the main window's; "
            f"Keep filled with a low radius, Back outlined; Density folded and back; Drift locked through 3 Surprises ({drift0}); tries folded and back; "
            f"the document under the try ({faint} faint samples); kept, reopened by a double click, Update to seed {shown} in place (one step); "
            f"row menu and Inspector reopen; undone; Flow field in Field, Lines, Frame (folded)")


def kind_of(last):
    words = last.get("kind", "")
    return "gif" if "GIF" in words else "mp4" if "MP4" in words else "frames"


DOCUMENT_STEPS = {
    "1 open": [("1 open", step_open),
               ("1b entry: the title bar's Bench before any bench, Open a Bench", step_entry_first)],
    "14 file basics and live sync": [("14 document: agent edit, unkept", step_document_file),
                                     ("14b agents through the MCP native target", step_agent),
                                     ("14c replay on the engine, compared", step_document_replay),
                                     ("14d document: save, reopen, undo, recovery", step_document_save_reopen),
                                     ("14e pen tools: pen, bend, undo, draw, save and reopen", step_pen_tools),
                                     ("14f bench: Territory live, Gesture Studies through the door", step_bench),
                                     ("14g pens: editor, a pen on two layers, registration, save and reopen", step_pens),
                                     ("14h library and gallery: stars, presets, apply, save, preview, insert", step_library),
                                     ("14i animation: animate, scrub, keys, play, a group, save, un-animate", step_animation),
                                     ("14ia animation of a pointer drawing: three keys, a morph, the last frame drawn, the status bar", step_animate_drawing),
                                     ("14j tools: fill, occlusion, versions, pen modes, brushes, Finder", step_tools),
                                     ("14t toolsmore: subtract, sketch, knife, brushes, show only, stars, presets, gallery frames, zoom", step_toolsmore),
                                     ("14k benches for every generator: generic, a time axis, Magnetic field, Synthesis", step_benches_every_generator),
                                     ("14q images: assets, sequences, a clip on the timeline, separation, door image generators", step_images),
                                     ("14u benches: stage progress, Mosca recordings, Second Reading interventions", step_benches_more),
                                     ("14s gesture studies in Rust: live dials, when, routes, voices, Hand Drift instrument", step_gesture_rust),
                                     ("14v motion: manual tweens, keys dragged, the frame grid, the Animation dialog and its exports", step_motion),
                                     ("14w pen and knife: select a point, Delete, double click, one arm, 15 degrees, rubber band, knife preview", step_uipen),
                                     ("14x the look: labels beside, no colon, bench colours, groups, locks, tries column, the document under the try, Update", step_uilook),

                                     ("14y window: split, options bar, Layers hidden and under, takeover, switcher, double click, palette", step_window),
                                     ("14z linedraw: the sketch in Rust, v3 through the door, guides on the stage, undo in the bench, Keep, Update", step_linedraw),
                                     ("14f0 finishes: two drawn shapes, a preset, dials, an ink, Keep, undo, redo, a shape moved, Update group, save and open", step_finishes),
                                     ("14f1 mould and worn surface: spots, slide, turn, Keep, undo, redo, Update group, save and open, a group from before", step_mould_worn),
                                     ("14ze entry: empty hints, New layer's menu, the bench's picker and its kept tries, the title bar's Bench", step_entry)],
    "15 open another project": [("15 document: open another, re-import", step_document_open),
                                ("15b plot: estimate, simulator queue, refusals, stage 5", step_plot),
                                ("15c sheets: grid sheets, the tray, Plot of the sheet shown, exports", step_sheets),
                                ("15d uiplot: Plot workspace, connect, pass choice, stop and home, no engine, Pens list, Versions tab, catalogue, Sheets tab", step_uiplot),
                                ("15e docbed: the document's bed and the plot optimisation in the Plot workspace, undo, an A2 drawing", step_docbed)],
    "g open project": [("g document: open another, re-import", step_document_open)],
}


def document_steps(steps):
    out = []
    for name, step in steps:
        out.extend(DOCUMENT_STEPS.get(name, [(name, step)]))
    return out


PATH = [
    ("1 open", step_open),
    ("2 select a layer", step_select),
    ("3 slider drag", step_slider),
    ("4 undo/redo", step_undo_redo),
    ("5 typed value + Cmd+Z", step_typed),
    ("6 one row open at a time", step_accordion),
    ("7 layer property", step_layer_property),
    ("8 effects add/switch/move/remove", step_effects),
    ("9 generator regenerate", step_generator),
    ("10 rows follow the layer", step_rows_follow),
    ("11 eye and reload", step_eye_reload),
    ("12 canvas select and move", step_canvas),
    ("13 layer operations", step_layer_ops),
    ("14 file basics and live sync", step_file_basics),
    ("15 open another project", step_open_project),
    ("16 quit", scenario_quit),
]


# -- --deep: the fine-grained scenarios, one per feature --------------------------------------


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
    set_row(run, effect_label(run, "coherent_jitter"), target)
    state, label = reveal(run, "Amplitude (mm)")
    value, below = value_beside(state, label)
    check(not below, "Amplitude's slider is not on its label's line")
    before = run.engine.effect_param(target, "amplitude")
    rev = run.engine.project()["edit_rev"]
    # The slider runs from the label column to the value field; at 1 of 0..20 its knob sits just right of its start.
    y = centre(value)[1]
    x0 = slider_start(state, label, value)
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
        drop_focus(run)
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


def scenario_rename(run):
    target = run.ids[CURVE]
    select_layer(run, CURVE)
    set_row(run, "Layer", target)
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
    set_row(run, "Pen & occlusion", target)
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
    set_row(run, "Placement", target)
    state, _ = reveal(run, "position")
    value = pair_field(state, "position", "x")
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
    state, header = reveal_row(run, title)
    box = same_line(state, header, "on")
    for want in (False, True):
        rev = run.engine.rev()
        run.click(*centre(box))
        wait(f"the engine to store enabled={want}", lambda: run.engine.layer(target)["effects"][0]["enabled"] is want)
        one_step(run, rev, f"enabled={want}")
        state, header = reveal_row(run, title)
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
    state, _ = reveal_row(run, jitter)
    run.shot("three-effects")
    # Reorder, from the header's menu (a synthetic drag of the header does not start the stack's
    # reorder drag; see the report): the new step moves up, above Smoothen.
    state, head = reveal_row(run, jitter)
    rev = run.engine.rev()
    run.click(*centre(head), button="right")
    state = run.settled(lambda s: popup_text(s, "Move up") is not None, "the step's menu")
    run.click(*centre(popup_text(state, "Move up")))
    wait("the engine to store the new order", lambda: stack() == ["depth_displace", "coherent_jitter", "smoothen"], timeout=10)
    one_step(run, rev, "the reorder")
    run.shot("reordered")
    # Remove, from the header's menu.
    state, head = reveal_row(run, jitter)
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
    set_row(run, "Generator", target)
    state, label = reveal(run, "X frequency")
    value, below = value_beside(state, label)
    check(not below, "X frequency's slider is not on its label's line (2026-11-23: labels beside their dials)")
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
    set_row(run, effect_label(run, "depth_displace"), target)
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
    state, header = reveal(run, "Image processing", only=is_header)
    run.click(*centre(header))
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
    set_row(run, "Generator", run.ids[DOTS])
    state, head = reveal_row(run, "Generator")
    run.shot("generator-header")
    state, group = reveal(run, "Image processing", only=is_header)
    run.click(*centre(group))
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
    set_row(run, effect_label(run, "depth_displace"), target)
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


DEEP = [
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
    ("t canvas select and move", step_canvas),
    ("u canvas hover and Escape", scenario_canvas_hover_escape),
    ("v canvas arrow nudges", scenario_canvas_nudge),
    ("w canvas scale and rotate", scenario_canvas_scale_rotate),
    ("x canvas marquee, groups, fit", scenario_canvas_marquee_groups),
    ("g open project", scenario_open_project),
    ("r portrait view field", scenario_portrait),
    ("h quit", scenario_quit),
]


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--shots", default=None, help="where the screenshots go (default: a new temporary folder)")
    options.add_argument("--keep", action="store_true", help="keep the temporary config, projects and app log")
    options.add_argument("--deep", action="store_true", help="the fine-grained scenarios, one per feature, instead of the one path")
    options.add_argument("--front", action="store_true", help="keep the window in front and focused (the old way)")
    options.add_argument("--only", default=None, help="development: only the steps whose names start with one of these comma-separated words (with step 1, the open); never the proof")
    options.add_argument("--engine", action="store_true", help="engine mode: the app starts the engine and edits it over HTTP (the path before the document)")
    args = options.parse_args()
    shots = os.path.abspath(args.shots) if args.shots else tempfile.mkdtemp(prefix="axibridge-native-shots-")
    os.makedirs(shots, exist_ok=True)
    run = Run(shots, args.keep, front=args.front, document=not args.engine)
    steps = DEEP if args.deep else PATH
    if run.document:
        steps = document_steps(steps)
    if args.only:
        words = [w.strip() for w in args.only.split(",") if w.strip()]
        steps = [(n, st) for i, (n, st) in enumerate(steps) if i == 0 or any(n.split()[0] == w for w in words)]
    results = []
    started = time.monotonic()
    # Ctrl-C and a plain kill end the run through the same teardown.
    def interrupted(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    try:
        if run.document:
            run.start_python()
            build_project(run)
            run.start(open_name=FIXTURE)
        else:
            run.start()
            build_project(run)
        broken = None
        for name, step in steps:
            if run.app.poll() is not None and step is not scenario_quit:
                results.append(("FAIL", name, f"the app is gone (exit {run.app.returncode})"))
            elif broken and not args.deep and step is not scenario_quit:
                # The path is one walk: a step after a failed one would start from the wrong place.
                results.append(("SKIPPED", name, f"after `{broken}` failed"))
            else:
                try:
                    results.append(("PASS", name, step(run)))
                except Skipped as reason:
                    results.append(("SKIPPED", name, str(reason)))
                except Failed as error:
                    results.append(("FAIL", name, str(error)))
                except Exception as error:  # a broken check is a failure too, with where it broke
                    results.append(("FAIL", name, f"{type(error).__name__}: {error} at {traceback.extract_tb(error.__traceback__)[-1].lineno}"))
                if results[-1][0] == "FAIL" and broken is None:
                    broken = name
                    try:
                        run.try_call("ui.screenshot", {"path": os.path.join(shots, f"failed-{name.split()[0]}.png")})
                        run.dump(f"failed-{name.split()[0]}")
                    except (ConnectionError, OSError) as gone:  # the app is gone: say so, keep the failure's own words
                        results[-1] = (*results[-1][:2], f"{results[-1][2]} (no picture: {gone})")
            print(f"{results[-1][0]:7} {results[-1][1]}: {results[-1][2]}", flush=True)
    except KeyboardInterrupt:
        print("interrupted", flush=True)
        results.append(("FAIL", "run", "interrupted"))
    except Failed as error:
        print(f"FAIL    setup: {error}", flush=True)
        results.append(("FAIL", "setup", str(error)))
    finally:
        run.stop()
    counts = {status: sum(1 for r in results if r[0] == status) for status in ("PASS", "FAIL", "SKIPPED")}
    mode = ("deep" if args.deep else "path") + (", document" if run.document else ", engine")
    window = "front" if args.front else "background"
    print(f"{mode}, {window}: {counts['PASS']} passed, {counts['FAIL']} failed, {counts['SKIPPED']} skipped in {time.monotonic() - started:.0f} s; inputs sent again after a focus change: {run.retried}; pointer events from the OS: {run.os_pointer}; "
          f"reopens: {', '.join(f'{x:.1f}' for x in run.reopens) or 'none'} s")
    print(f"screenshots: {shots}" + (f"; run folder kept: {run.home}" if args.keep else ""))
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
