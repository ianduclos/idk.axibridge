"""Where tools point. `live` is Ian's running app — attach-only, never
started or killed here. `sandbox` is a server this process owns: temp port,
temp config, temp projects folder, killed on close(). `native` is the open
document of Ian's native app (document mode), through its control channel —
attach-only like `live` (see native.py)."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import json
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Literal

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from .client import ApiClient

REPO = Path(__file__).resolve().parent.parent
PYTHON = REPO / ".venv" / "bin" / "python"
DEFAULT_LIVE_URL = "http://127.0.0.1:2942"
TargetName = Literal["live", "sandbox", "native"]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Sandbox:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.dir: Path | None = None
        self.url: str | None = None
        self._log = None
        self._lock = threading.RLock()

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, timeout: float = 45.0, seed: str | None = None,
              seed_root: Path | None = None) -> str:
        # seeding happens under the same lock as start/stop, so it covers both
        # the already-running and the fresh-start branch
        with self._lock:
            if seed:
                self._check_seed_name(seed)  # before any start or copy
            fresh = not self.running
            url = self._start(timeout)
            if seed:
                try:
                    self._seed(seed, seed_root)
                except BaseException:
                    if fresh:
                        self._stop()
                    raise
            return url

    @staticmethod
    def _check_seed_name(name: str) -> None:
        if (not name or name in (".", "..") or "/" in name or "\\" in name
                or "\0" in name or Path(name).name != name):
            raise ToolError(f"invalid project name {name!r} — a plain folder name is required")

    def _seed(self, name: str, root: Path | None) -> None:
        """Copy a saved project folder into the sandbox and open it there."""
        self._check_seed_name(name)
        base = (root or Path("~/AxidrawProjects").expanduser()).resolve()
        src = (base / name).resolve()
        if src.parent != base:
            raise ToolError(f"invalid project name {name!r}")
        if not src.is_dir():
            raise ToolError(f"no saved project folder {src}")
        proj_root = (self.dir / "projects").resolve()  # type: ignore[operator]
        dest = (proj_root / name).resolve()
        if dest.parent != proj_root:
            raise ToolError(f"invalid project name {name!r}")
        shutil.copytree(src, dest, dirs_exist_ok=True)
        r = httpx.post(self.url + "/api/project/load",  # type: ignore[operator]
                       json={"name": name, "recovery_action": "discard"}, timeout=120)
        if r.status_code >= 400:
            raise ToolError(f"sandbox could not open {name}: {r.text[:300]}")

    def _start(self, timeout: float) -> str:
        if self.running:
            return self.url  # type: ignore[return-value]
        self.stop()  # clear a dead one
        self.dir = Path(tempfile.mkdtemp(prefix="axibridge-mcp-sandbox-"))
        port = _free_port()
        # projects_root goes into the config dir BEFORE the server exists, so
        # there is never a window where it points at Ian's real folder
        (self.dir / "config").mkdir()
        (self.dir / "config" / "settings.json").write_text(
            json.dumps({"projects_root": str(self.dir / "projects")}))
        env = {**os.environ, "AXIBRIDGE_CONFIG_DIR": str(self.dir / "config"),
               "AXIBRIDGE_NO_AUTOCONNECT": "1"}
        python = str(PYTHON if PYTHON.exists() else sys.executable)
        self._log = open(self.dir / "server.log", "wb")
        self.proc = subprocess.Popen(
            [python, "-m", "axibridge", "--host", "127.0.0.1", "--port", str(port)],
            cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=self._log,
            stderr=subprocess.STDOUT)
        self.url = f"http://127.0.0.1:{port}"
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                tail = self.log_tail()
                self.stop()
                raise ToolError(f"sandbox server exited during startup:\n{tail}")
            try:
                httpx.get(self.url + "/api/project", timeout=1.0)
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            self.stop()
            raise ToolError(f"sandbox server did not answer within {timeout:.0f} s")
        return self.url

    def log_tail(self, n: int = 20) -> str:
        if not self.dir or not (self.dir / "server.log").exists():
            return "(no sandbox log)"
        lines = (self.dir / "server.log").read_text(errors="replace").splitlines()
        return "\n".join(lines[-n:]) or "(sandbox log empty)"

    def stop(self) -> None:
        with self._lock:
            self._stop()

    def _stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
        if self._log is not None:
            self._log.close()
            self._log = None
        if self.dir is not None:
            shutil.rmtree(self.dir, ignore_errors=True)
            self.dir = None
        self.url = None


class Targets:
    def __init__(self, live_url: str | None = None,
                 stale_check: Callable[[str], str | None] | None = None) -> None:
        self.live_url = (live_url or os.environ.get("AXIBRIDGE_MCP_LIVE_URL")
                         or DEFAULT_LIVE_URL).rstrip("/")
        self.sandbox = Sandbox()
        self._stale_check = stale_check
        self._live = ApiClient(
            self.live_url, "live",
            lambda: f"the live app isn't running at {self.live_url} — open AxiBridge.app")
        self._sandbox_client: ApiClient | None = None
        self._native = None
        self._live_checked = False
        self._lock = threading.RLock()
        self._warning: str | None = None

    def client(self, target: TargetName) -> ApiClient:
        with self._lock:
            return self._client(target)

    def _client(self, target: TargetName) -> ApiClient:
        if target == "live":
            if not self._live_checked:
                self._live_checked = True
                if self._stale_check is not None:
                    try:
                        self._warning = self._stale_check(self.live_url)
                    except Exception:
                        self._warning = None  # a diagnostic must never break the call
            return self._live
        if target == "sandbox":
            url = self.sandbox.start()
            if self._sandbox_client is None or self._sandbox_client.base_url != url:
                if self._sandbox_client is not None:
                    self._sandbox_client.close()
                self._sandbox_client = ApiClient(
                    url, "sandbox",
                    lambda: "the sandbox server died:\n" + self.sandbox.log_tail())
            return self._sandbox_client
        if target == "native":
            if self._native is None:
                from .native import NativeClient
                self._native = NativeClient()
            return self._native
        raise ToolError(f"unknown target {target!r} — use 'live', 'sandbox' or 'native'")

    def live_only(self, target: TargetName) -> ApiClient:
        if target != "live":
            raise ToolError("motion tools only drive the live app — the sandbox has no machine")
        return self.client("live")

    def take_warning(self) -> str | None:
        with self._lock:
            warning, self._warning = self._warning, None
            return warning

    def close(self) -> None:
        with self._lock:
            self.sandbox.stop()
            self._live.close()
            if self._sandbox_client is not None:
                self._sandbox_client.close()
                self._sandbox_client = None
            if self._native is not None:
                self._native.close()
                self._native = None
