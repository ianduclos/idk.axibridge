"""The `native` target: the open document of Ian's native app (document mode), reached
through the app's control channel (loopback + token, `native/app/src/control.rs`) instead
of the engine's HTTP API. Ian sees every edit at once, as on `live`, and his cmd-Z undoes
yours (one history).

`NativeClient` answers the HTTP-shaped calls the tools make (`get`, `post`, `patch`, ...), so
the tools speak one vocabulary on every target: reads come from `doc.state`, `doc.resolved`
and `doc.catalog`; edits go to `doc.request`, which maps each engine edit endpoint to the
same document operation the app's own window uses. The project endpoints map onto the
document's file commands (stage 2): `/api/project/save` to `doc.save` (with a name,
`doc.save_as` into the projects folder, replacing a document of that name as the engine
replaces a folder), `/api/project/load` to `doc.open`, `/api/project/new` to `doc.new` (both
with the engine's `recovery_action` rule for unsaved work), `/api/projects` and
`/api/recovery` to `doc.file`. The module library and the gallery (`/api/module-library*`,
`/api/gallery*`) map onto the app's `library.*` and `gallery.*` methods, which share the web
app's files. Anything else, motion above all, is refused here: the native app has no machine
and no route to one.

The app listens only when started with `--control-port N --control-token-file F`. The port
and token file come from AXIBRIDGE_MCP_NATIVE_PORT (default 2943) and
AXIBRIDGE_MCP_NATIVE_TOKEN_FILE (default ~/.axibridge/native-control-token).
"""

from __future__ import annotations

import base64
import json
import os
import socket
import threading
import time
from pathlib import Path
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

DEFAULT_PORT = 2943

# `call_api` paths for the native document's animation and output methods (control-channel names): the grid
# sheet's layout and its plot handover body (nothing moves), the exports to a path on this Mac, the Animation
# dialog's grid, preview and exports. GET /api/timeline and PUT /api/timeline {t} read and move the master timeline.
NATIVE_METHODS = {
    "/api/native/sheet": "doc.sheet",
    "/api/native/sheet_request": "doc.sheet_request",
    "/api/native/export": "doc.export",
    "/api/native/animation": "doc.animation",
}

# Paths only the native target answers (the engine has no such route); the MCP freshness test exempts exactly these.
NATIVE_ONLY_PATHS = {"/api/timeline", *NATIVE_METHODS}
DEFAULT_TOKEN_FILE = "~/.axibridge/native-control-token"


class NativeResponse:
    """The parts of an httpx.Response the tools read."""

    def __init__(self, data: Any = None, content: bytes | None = None, ctype: str = "application/json"):
        self.status_code = 200
        self.headers = {"content-type": ctype}
        self._data = data
        self.content = content if content is not None else json.dumps(data).encode()
        self.text = self.content.decode(errors="replace") if ctype != "image/png" else ""

    def json(self) -> Any:
        return self._data


class NativeClient:
    label = "native"

    def __init__(self, port: int | None = None, token_file: str | None = None, timeout: float = 120.0) -> None:
        self.port = int(port or os.environ.get("AXIBRIDGE_MCP_NATIVE_PORT") or DEFAULT_PORT)
        self.token_file = Path(token_file or os.environ.get("AXIBRIDGE_MCP_NATIVE_TOKEN_FILE") or DEFAULT_TOKEN_FILE).expanduser()
        self.base_url = f"native-control://127.0.0.1:{self.port}"
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._lines = None
        self._next = 1
        self._lock = threading.RLock()
        # gallery captures prepared and not yet saved: capture id -> what to capture (`_gallery`)
        self._captures: dict[str, dict] = {}

    # -- the channel ---------------------------------------------------------------------

    def _hint(self) -> str:
        return (f"the native app isn't listening on 127.0.0.1:{self.port} — start it with "
                f"--control-port {self.port} --control-token-file {self.token_file}")

    def _connect(self) -> None:
        try:
            token = self.token_file.read_text().strip()
        except OSError:
            raise ToolError(f"{self._hint()} (no token file)") from None
        try:
            self._sock = socket.create_connection(("127.0.0.1", self.port), timeout=self.timeout)
        except OSError:
            raise ToolError(self._hint()) from None
        self._lines = self._sock.makefile("r", encoding="utf-8", newline="\n")
        if not self._send("auth", {"token": token}).get("ok"):
            self.close()
            raise ToolError("native: the control token was refused")

    def _send(self, method: str, params: dict) -> dict:
        rid = self._next
        self._next += 1
        self._sock.sendall((json.dumps({"id": rid, "method": method, "params": params}) + "\n").encode())
        while True:
            line = self._lines.readline()
            if not line:
                raise ConnectionError("the native app closed the connection")
            reply = json.loads(line)
            if reply.get("id") in (None, rid):
                return reply

    def call(self, method: str, params: dict | None = None) -> Any:
        """One control-channel call; an error reply becomes a ToolError."""
        with self._lock:
            for attempt in (0, 1):
                if self._sock is None:
                    self._connect()
                try:
                    reply = self._send(method, params or {})
                    break
                except (OSError, ConnectionError):
                    self.close()
                    if attempt:
                        raise ToolError(self._hint()) from None
            if not reply.get("ok"):
                raise ToolError(f"native: {reply.get('error')}")
            return reply.get("result")

    # -- the HTTP-shaped surface ---------------------------------------------------------

    def _project(self) -> dict:
        return self.call("doc.state")["project"]

    def _resolved(self, wait: float = 60.0) -> dict:
        deadline = time.monotonic() + wait
        while True:
            r = self.call("doc.resolved", {"points": True})
            if r.get("ready"):
                break
            if r.get("unsupported"):
                raise ToolError(f"native: the drawing needs the Python engine ({', '.join(r['unsupported'])})")
            if time.monotonic() > deadline:
                raise ToolError("native: the drawing did not resolve in time")
            time.sleep(0.05)
        project = self._project()
        meta = {l["id"]: l for l in project["layers"]}
        layers = []
        for l in r["layers"]:
            m = meta.get(l["id"], {})
            paths = l.get("paths", [])
            layers.append({**l, "name": m.get("name"), "visible": m.get("visible", True), "pen_id": m.get("pen_id"),
                           "region": m.get("region", False), "occluder": m.get("occluder", False),
                           "stats": {"paths": len(paths), "points": sum(len(p["points"]) for p in paths)}})
        return {"layers": layers, "bed": r["bed"], "rev": r["rev"], "exact": r["exact"]}

    def _resolved_at(self, t: float, wait: float = 60.0) -> dict:
        """The drawing at master `t` (the web app's `?t=` read): the window's timeline goes there for the read and
        back to where it was, so Ian's view is left as it was."""
        before = self.call("doc.timeline")["master_t"]
        try:
            self.call("doc.timeline", {"t": t})
            deadline = time.monotonic() + wait
            while True:
                tl = self.call("doc.timeline")
                if tl["drawn_t"] is not None and abs(tl["drawn_t"] - t) < 1e-9 and tl["drawing"] and tl["drawing"]["rev"] == tl["rev"]:
                    break
                if time.monotonic() > deadline:
                    raise ToolError(f"native: the drawing at t={t} did not resolve in time")
                time.sleep(0.05)
            return {**self._resolved(wait), "master_t": t}
        finally:
            self.call("doc.timeline", {"t": before})

    def _sheet_info(self, q: dict) -> dict:
        """`/api/animation/sheet_info`'s shape from `doc.sheet`: sheets, the page, its cells and passes."""
        spec = {k: q[k] for k in ("cols", "rows", "frames", "t_from", "t_to", "margin_mm", "crop", "marks") if k in q}
        page = int(q.get("page", 0))
        r = self.call("doc.sheet", {"spec": spec, "page": page})
        return {"sheets": r["pages"], "page": page, "cells": r["cells"],
                "passes": [{"pen_id": p.get("pen_id", ""), "name": p.get("name"), "color": p.get("color")} for p in r["passes"]]}

    def _file(self) -> dict:
        return self.call("doc.file")

    def _state(self) -> dict:
        catalog = self.call("doc.catalog")
        state = self.call("doc.state")
        return {
            "modules": {**catalog["modules"], "transforms": []},
            "project": state["project"],
            "project_dir": (self._file().get("file") or {}).get("path"),
            "pens": [],
            "assets": state.get("assets", []),
            "machine": {"backend": "none (native document)", "connected": False, "job_state": None, "position": None},
        }

    def request(self, method: str, path: str, body: Any = None, params: dict[str, Any] | None = None) -> NativeResponse:
        m = method.upper()
        stores = self._stores(m, path, body if body is not None else {}, params or {})
        if stores is not None:
            return NativeResponse(stores)
        if m == "GET":
            if path == "/api/project":
                return NativeResponse(self._project())
            if path == "/api/state":
                return NativeResponse(self._state())
            if path == "/api/compose/resolved":
                t = (params or {}).get("t")
                if t is not None:
                    return NativeResponse(self._resolved_at(float(t)))
                return NativeResponse(self._resolved())
            if path == "/api/timeline":
                return NativeResponse(self.call("doc.timeline"))
            if path == "/api/animation/sheet_info":
                return NativeResponse(self._sheet_info(params or {}))
            if path == "/api/projects":
                names = sorted({d["name"] for d in self._file().get("documents", [])})
                return NativeResponse(names)
            if path == "/api/recovery":
                return NativeResponse({"offer": (self._file().get("file") or {}).get("recovery")})
            raise ToolError(f"native: GET {path} is not available on the native document")
        body = body if body is not None else {}
        if m == "POST" and path in ("/api/project/save", "/api/project/load", "/api/project/new"):
            return NativeResponse(self._project_call(path, body))
        # The native document's own animation and output methods (no engine route has their shape).
        if m == "PUT" and path == "/api/timeline":
            return NativeResponse(self.call("doc.timeline", {"t": body.get("t")}))
        if m == "POST" and path in NATIVE_METHODS:
            return NativeResponse(self.call(NATIVE_METHODS[path], body))
        return NativeResponse(self.call("doc.request", {"method": m, "path": path, "body": body}))

    # -- the machine-level stores: the module library and the gallery -------------------------------
    #
    # The engine's `/api/module-library*` and `/api/gallery*` routes onto the app's `library.*` and `gallery.*`
    # control methods (`native/app/src/library.rs` `control`), which read and write the same files the web app
    # does (CONFIG_DIR/module-library/library.json, CONFIG_DIR/gallery/). The gallery's two-step save (prepare a
    # capture, then save it with its name) is kept here: prepare remembers what to capture under a capture id, save
    # captures and saves in one `gallery.save`. Thumbnails and previews are pictures the native target does not draw.

    def _stores(self, m: str, path: str, body: dict, params: dict) -> Any:
        seg = path.strip("/").split("/")
        if len(seg) < 2 or seg[0] != "api" or seg[1] not in ("module-library", "gallery"):
            return None
        rest = seg[2:]
        if seg[1] == "module-library":
            return self._library(m, rest, body)
        return self._gallery(m, rest, body, params)

    def _library(self, m: str, rest: list[str], body: dict) -> Any:
        if m == "GET" and not rest:
            listed = self.call("library.list")
            return {k: listed[k] for k in ("presets", "preferences", "warnings")}
        if rest[:1] == ["presets"]:
            if m == "POST" and len(rest) == 1:
                return self.call("library.change", {"change": "create", **{k: body.get(k) for k in ("kind", "module", "name")},
                                                    "params": body.get("params") or {}})
            if len(rest) == 2:
                pid = rest[1]
                if m == "GET":
                    found = [p for p in self.call("library.list")["presets"] if p.get("id") == pid]
                    if not found:
                        raise ToolError("native: Preset not found")
                    return found[0]
                if m == "PATCH":
                    return self.call("library.change", {"change": "update", "id": pid,
                                                        **{k: body[k] for k in ("name", "params") if body.get(k) is not None}})
                if m == "DELETE":
                    self.call("library.change", {"change": "delete", "id": pid})
                    return {"ok": True}
        if m == "POST" and rest == ["resolve"]:
            return self.call("library.resolve", {k: body[k] for k in ("kind", "module", "preset_id", "current_params") if body.get(k) is not None})
        if m == "PUT" and len(rest) == 3 and rest[0] == "preferences":
            # Python's PUT sets only the fields it was given (exclude_unset); a given null rating clears it.
            change = {"change": "preference", "kind": rest[1], "module": rest[2]}
            change.update({k: body[k] for k in ("starred", "tags", "rating") if k in body})
            return self.call("library.change", change)
        raise ToolError(f"native: {m} /api/module-library/{'/'.join(rest)} is not available on the native document")

    def _gallery(self, m: str, rest: list[str], body: dict, params: dict) -> Any:
        if m == "GET" and not rest:
            listed = self.call("gallery.list", {k: v for k, v in params.items() if v})
            return {k: listed[k] for k in ("items", "tag_counts", "generators", "warnings") if k in listed}
        if m == "POST" and rest == ["prepare"]:
            if body.get("kind") != "layer":
                raise ToolError("native: the native target captures layers (kind 'layer'); a generator's drawing is "
                                "saved from its bench")
            import uuid
            capture = uuid.uuid4().hex
            self._captures[capture] = {"layer_id": body.get("layer_id"), "master_t": body.get("master_t")}
            return {"capture_id": capture, "layer_id": body.get("layer_id"), "master_t": body.get("master_t")}
        if m == "POST" and not rest:
            wanted = self._captures.pop(body.get("capture_id"), None)
            if wanted is None:
                raise ToolError("native: Capture expired; prepare the drawing again")
            meta = {k: body[k] for k in ("name", "tags", "note") if body.get(k) is not None}
            return self.call("gallery.save", {**{k: v for k, v in wanted.items() if v is not None}, **meta})
        if len(rest) == 1 and m in ("GET", "PATCH", "DELETE"):
            aid = rest[0]
            if m == "GET":
                found = [i for i in self.call("gallery.list")["items"] if i.get("id") == aid]
                if not found:
                    raise ToolError("native: Gallery asset not found")
                return found[0]
            if m == "PATCH":
                return self.call("gallery.update", {"id": aid, "name": body.get("name"), "tags": body.get("tags") or [],
                                                    "note": body.get("note") or ""})
            self.call("gallery.delete", {"id": aid})
            return {"ok": True}
        if m == "POST" and len(rest) == 2 and rest[1] == "insert":
            return self.call("gallery.insert", {"id": rest[0]})
        raise ToolError(f"native: {m} /api/gallery/{'/'.join(rest)} is not available on the native document")

    def _project_call(self, path: str, body: dict) -> Any:
        """The engine's project endpoints as the document's file commands."""
        action = body.get("recovery_action")
        if path == "/api/project/save":
            name = body.get("name")
            if name:
                return self.call("doc.save_as", {"name": name, "replace": True})
            return self.call("doc.save")
        if path == "/api/project/new":
            return self.call("doc.new", {"recovery_action": action} if action else {})
        name = body.get("name")
        if not name:
            raise ToolError("native: open needs a name")
        params = {"name": name, **({"recovery_action": action} if action else {})}
        self.call("doc.open", params)
        return self._project()

    def json(self, method: str, path: str, body: Any = None, params: dict[str, Any] | None = None) -> Any:
        return self.request(method, path, body, params).json()

    def get(self, path: str, **params: Any) -> Any:
        return self.json("GET", path, params={k: v for k, v in params.items() if v is not None} or None)

    def post(self, path: str, body: Any = None) -> Any:
        return self.json("POST", path, {} if body is None else body)

    def put(self, path: str, body: Any) -> Any:
        return self.json("PUT", path, body)

    def patch(self, path: str, body: Any) -> Any:
        return self.json("PATCH", path, body)

    def delete(self, path: str) -> Any:
        return self.json("DELETE", path)

    def screenshot(self) -> bytes:
        """The native window as a PNG (`ui.screenshot`)."""
        r = self.call("ui.screenshot", {})
        data = r.get("png") or r.get("data") or r.get("base64") if isinstance(r, dict) else r
        if not isinstance(data, str):
            raise ToolError(f"native: unexpected screenshot reply {str(r)[:120]}")
        return base64.b64decode(data)

    def alive(self) -> bool:
        try:
            self.call("doc.state")
            return True
        except ToolError:
            return False

    def close(self) -> None:
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                except OSError:
                    pass
            self._sock = None
            self._lines = None
