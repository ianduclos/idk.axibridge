"""MachineManager: the single owner of "which backend, which port, what job".

Responsibilities, and why they live here rather than in backends:

* **Port arbitration.** Only one process may own the EBB serial port.
  ``select_backend`` always runs old.deactivate() (release port / kill saxi
  subprocess) before new.activate(). Backends never coordinate with each
  other.
* **Job threading.** ``plot()`` on a backend is blocking by design; the
  manager runs it in a worker thread, owns the JobControl, and serialises
  interactive ops against it (jog while plotting is refused, not queued).
* **Soft limits.** The machine is open-loop with no limit switches — driving
  past the envelope grinds the carriage into the frame. Guards are checked
  here so every backend gets them uniformly, and they are *toggleable*
  because pushing the envelope is a legitimate experiment. The raw EBB
  trapdoor intentionally bypasses them.
"""

from __future__ import annotations

import threading
from typing import Any

from pydantic import BaseModel, Field

from .backends.axidraw_native import NativeAxidrawBackend
from .backends.base import ExecutionBackend, JobControl
from .backends.pi_ssh import PiSshBackend
from .backends.saxi import SaxiBackend
from .backends.simulator import SimulatorBackend
from .backends import uunatek as uunatek_backend  # find_ch340_ports, patched by tests
from .backends.uunatek import UUNATEK_TRAVELS, UunatekBackend
from .events import bus
from .model import PathDocument
from .stores import settings_store


class SoftLimits(BaseModel):
    """Travel envelope guard. Measured from the *user origin*: if you re-set
    origin mid-bed, the guarded window shifts with it — re-origin at the home
    corner (or disable the guard knowingly)."""

    enabled: bool = True
    width: float = Field(default=300, ge=10, le=1200, title="Envelope width (mm)",
                         description="AxiDraw V3: 300 — SE/A3: 430 — push at your own risk")
    height: float = Field(default=218, ge=10, le=1200, title="Envelope height (mm)",
                          description="AxiDraw V3: 218 — SE/A3: 297")

    def check_point(self, x: float, y: float) -> bool:
        return (not self.enabled) or (0 <= x <= self.width and 0 <= y <= self.height)


class _NoParams(BaseModel):
    """Params of a backend that declares none."""


#: sub-0.1mm overshoot is float noise, not a real envelope violation
_ENVELOPE_TOL_MM = 0.1
#: the hard bed check's tolerance: a nanometre-scale overshoot is float noise
#: (vpype's crop to the bed edge lands at 300.00000000000006), far below one
#: motor step; anything larger is a real point outside the bed
BED_TOL_MM = 1e-6


def find_ebb_port() -> str | None:
    """The EBB enumerates as USB CDC with product string 'EiBotBoard'
    (VID 0x04D8, PID 0xFD92)."""
    from serial.tools import list_ports

    for p in list_ports.comports():
        text = f"{p.description or ''} {p.product or ''}"
        if "EiBotBoard" in text or (p.vid == 0x04D8 and p.pid == 0xFD92):
            return p.device
    return None


class MachineManager:
    def __init__(self) -> None:
        self.backends: dict[str, ExecutionBackend] = {}
        for b in (NativeAxidrawBackend(), SimulatorBackend(), SaxiBackend(), PiSshBackend(),
                  UunatekBackend()):
            self.backends[b.id] = b
        self.active_id = "simulator"  # safe default: usable with no hardware
        # Soft limits persist machine-level (~/.axibridge/settings.json). The
        # AxiDraw backends (native, simulator, saxi, pi_ssh) drive one
        # physical machine and share one envelope; a backend for another
        # machine (``own_envelope``) keeps its own, so switching machines
        # never carries the wrong envelope across.
        try:
            self._shared_limits = SoftLimits(**settings_store.settings.soft_limits)
        except Exception:
            self._shared_limits = SoftLimits()
        self._own_limits: dict[str, SoftLimits] = {}
        for bid, dump in settings_store.settings.soft_limits_by_backend.items():
            try:
                self._own_limits[bid] = SoftLimits(**dump)
            except Exception:
                pass
        self._lock = threading.RLock()
        self._job_thread: threading.Thread | None = None
        self._control: JobControl | None = None
        self._job_state = "idle"  # idle | plotting | paused
        self._return_home = False  # stop(return_home=True) pending
        self._last_connect_info: dict[str, Any] = {}

    # -- soft limits, per physical machine ---------------------------------

    def _machine_of(self, backend_id: str) -> str | None:
        """The backend whose physical machine ``backend_id`` drives when that
        is not the AxiDraw (None = the AxiDraw, the shared envelope). The
        simulator stands in for whichever machine its params name."""
        if getattr(self.backends[backend_id], "own_envelope", False):
            return backend_id
        if backend_id == "simulator":
            stand_in = getattr(self._stored_params("simulator"), "machine", "axidraw")
            if getattr(self.backends.get(stand_in), "own_envelope", False):
                return stand_in
        return None

    def _limits_for(self, backend_id: str) -> SoftLimits:
        owner = self._machine_of(backend_id)
        if owner is None:
            return self._shared_limits
        if owner not in self._own_limits:
            w, h = self.backends[owner].bed(self._stored_params(owner))
            self._own_limits[owner] = SoftLimits(width=w, height=h)
        return self._own_limits[owner]

    def active_machine(self) -> str:
        """The physical machine the active backend drives: ``"axidraw"``, or
        the id of a backend with its own machine (``"uunatek"``), the
        simulator's stand-in included."""
        return self._machine_of(self.active_id) or "axidraw"

    @property
    def limits(self) -> SoftLimits:
        """The active machine's soft envelope."""
        return self._limits_for(self.active_id)

    @limits.setter
    def limits(self, value: SoftLimits) -> None:
        self._set_limits(self.active_id, value)

    def _set_limits(self, backend_id: str, value: SoftLimits, persist: bool = False) -> None:
        owner = self._machine_of(backend_id)
        if owner is None:
            self._shared_limits = value
            if persist:
                settings_store.update({"soft_limits": value.model_dump()})
        else:
            self._own_limits[owner] = value
            if persist:
                settings_store.update({"soft_limits_by_backend": {
                    bid: lim.model_dump() for bid, lim in self._own_limits.items()}})

    def persist_limits(self) -> None:
        self._set_limits(self.active_id, self.limits, persist=True)

    def _stored_params(self, backend_id: str) -> BaseModel:
        """A backend's machine-level params (no project overlay)."""
        b = self.backends[backend_id]
        model = getattr(b, "Params", None)
        if model is None or model is BaseModel:
            return _NoParams()
        try:
            return model(**settings_store.settings.backend_params.get(backend_id, {}))
        except Exception:
            return model()

    def machine_bed(self, params: BaseModel | None = None) -> tuple[float, float]:
        """The active machine's physical travel (width, height) in mm: the
        hard limit of what may be sent to it. ``params`` are the job's
        effective params; without them the machine-level stored ones."""
        owner = self._machine_of(self.active_id)
        if owner is not None and owner != self.active_id:  # the simulator standing in
            return self.backends[owner].bed(self._stored_params(owner))
        b = self.active
        if not hasattr(b, "bed"):  # a duck-typed stand-in backend
            return (300.0, 218.0)
        if params is None or not isinstance(params, b.Params):
            params = self._stored_params(self.active_id)
        return b.bed(params)

    def sync_limits_for_bed(self, backend_id: str, bed: tuple[float, float]) -> bool:
        """Follow a backend's machine model to its physical travel, but ONLY
        while that machine's limits still match a stock size. A hand-tuned
        envelope is never stomped. Returns True when it changed (and
        persisted) the limits."""
        from .backends.axidraw_native import MODEL_TRAVELS
        stock = set(MODEL_TRAVELS.values()) | set(UUNATEK_TRAVELS.values())
        with self._lock:
            limits = self._limits_for(backend_id)
            current = (limits.width, limits.height)
            if current == tuple(bed) or current not in stock:
                return False  # already right, or a custom envelope: leave it
            self._set_limits(backend_id, limits.model_copy(
                update={"width": bed[0], "height": bed[1]}), persist=True)
            return True

    def sync_limits_for_model(self, model: int) -> bool:
        """The native backend's AxiDraw model -> its travel envelope."""
        from .backends.axidraw_native import MODEL_TRAVELS
        travel = MODEL_TRAVELS.get(int(model))
        if travel is None:
            return False
        return self.sync_limits_for_bed("native", travel)

    # -- introspection ---------------------------------------------------

    @property
    def active(self) -> ExecutionBackend:
        return self.backends[self.active_id]

    @property
    def job_state(self) -> str:
        return self._job_state

    def status(self) -> dict[str, Any]:
        b = self.active
        return {
            "backend": self.active_id,
            "connected": b.connected,
            "connect_info": self._last_connect_info,
            "job_state": self._job_state,
            "position": list(b.position()) if b.connected else None,
            "limits": self.limits.model_dump(),
            "bed": dict(zip(("width", "height"), self.machine_bed())),
        }

    def describe_backends(self) -> list[dict[str, Any]]:
        out = []
        for b in self.backends.values():
            ok, reason = b.available()
            out.append({
                "id": b.id,
                "label": b.label,
                "description": b.description,
                "available": ok,
                "unavailable_reason": reason,
                "capabilities": b.capabilities().model_dump(),
                "params_schema": b.Params.model_json_schema(),
                "params_defaults": b.Params().model_dump(),
                "active": b.id == self.active_id,
                "connected": b.connected,
            })
        return out

    # -- backend switching / connection -----------------------------------

    def select_backend(self, backend_id: str) -> None:
        with self._lock:
            if backend_id not in self.backends:
                raise KeyError(f"unknown backend: {backend_id!r}")
            if self._job_state != "idle":
                raise RuntimeError("cannot switch backends while a job is running")
            if backend_id == self.active_id:
                return
            self.active.deactivate()  # releases serial port / subprocess
            self.active_id = backend_id
            self._last_connect_info = {}
            self.active.activate()
            bus.emit({"type": "backend", "backend": backend_id})
            self._emit_status()

    def connect(self, port: str | None) -> dict[str, Any]:
        with self._lock:
            info = self.active.connect(port)
            self._last_connect_info = info
            self._emit_status()
            return info

    def disconnect(self) -> None:
        with self._lock:
            if self._job_state != "idle":
                raise RuntimeError("stop the current job before disconnecting")
            self.active.disconnect()
            self._last_connect_info = {}
            self._emit_status()

    # -- interactive ops ------------------------------------------------------

    def _require_idle(self) -> ExecutionBackend:
        if self._job_state != "idle":
            raise RuntimeError("machine is busy plotting")
        b = self.active
        if not b.connected:
            raise RuntimeError("not connected")
        return b

    def pen(self, down: bool, params: BaseModel) -> None:
        with self._lock:
            self._require_idle().pen(down, params)

    def jog(self, dx: float, dy: float, params: BaseModel) -> tuple[float, float]:
        with self._lock:
            b = self._require_idle()
            x, y = b.position()
            tx, ty = x + dx, y + dy
            if not self.limits.check_point(tx, ty):
                raise RuntimeError(
                    f"jog target ({tx:.1f}, {ty:.1f}) outside soft limits "
                    f"{self.limits.width}x{self.limits.height} mm (toggle limits to override)"
                )
            pos = b.jog(dx, dy, params)
            self._emit_status()
            return pos

    def goto(self, x: float, y: float, params: BaseModel) -> tuple[float, float]:
        with self._lock:
            b = self._require_idle()
            if not self.limits.check_point(x, y):
                raise RuntimeError(f"target ({x:.1f}, {y:.1f}) outside soft limits")
            pos = b.goto(x, y, params)
            self._emit_status()
            return pos

    def set_origin(self, x: float = 0.0, y: float = 0.0) -> None:
        with self._lock:
            self._require_idle().set_origin(x, y)
            self._emit_status()

    def raw(self, command: str, expect_reply: bool) -> str:
        with self._lock:
            b = self._require_idle()
            if not b.capabilities().raw_ebb:
                raise RuntimeError(f"backend {b.id!r} has no raw EBB access")
            return b.raw(command, expect_reply)

    def block(self) -> None:
        """Wait for the machine's motion queue to drain (raw-EBB companion)."""
        with self._lock:
            self._require_idle().block()

    def mechanical_home(self, params: BaseModel) -> dict[str, Any]:
        """The active backend's homing (the UUNA TEK only, and only when its
        ``home_command`` is on). Blocks until the machine has homed."""
        with self._lock:
            b = self._require_idle()
            home = getattr(b, "mechanical_home", None)
            if home is None:
                raise RuntimeError(f"backend {b.id!r} has no mechanical home")
            try:
                info = home(params)
            finally:
                self._emit_status()
        note = " (custom origin cleared)" if info.get("origin_cleared") else ""
        bus.emit({"type": "job", "kind": "message",
                  "message": f"mechanical home ({info['command']}) done; position "
                             f"{info['position'][0]:.2f}, {info['position'][1]:.2f} mm{note}"})
        return info

    # -- plotting ----------------------------------------------------------------

    def check_envelope(self, doc: PathDocument) -> list[str]:
        """Pre-flight warnings (also surfaced in the UI before start).

        The guarded window shifts with the machine origin: after a mid-bed
        set-origin, design coordinates land at origin+xy physically, so the
        usable design-frame window shrinks accordingly. Ignoring this is how
        an 'all inside the guide' plot grinds past the bed edge."""
        warnings = []
        b = doc.bounds()
        if b and self.limits.enabled:
            ox, oy = self.active.origin_offset() if self.active.connected else (0.0, 0.0)
            xmin, ymin, xmax, ymax = b
            if (xmin + ox < -_ENVELOPE_TOL_MM or ymin + oy < -_ENVELOPE_TOL_MM
                    or xmax + ox > self.limits.width + _ENVELOPE_TOL_MM
                    or ymax + oy > self.limits.height + _ENVELOPE_TOL_MM):
                offset_note = (
                    f" (machine origin is offset by ({ox:.1f}, {oy:.1f}) mm — "
                    "set-origin at the home corner to clear)"
                    if abs(ox) > 0.05 or abs(oy) > 0.05 else ""
                )
                warnings.append(
                    f"geometry bounds ({xmin:.1f},{ymin:.1f})–({xmax:.1f},{ymax:.1f}) "
                    f"exceed the soft envelope {self.limits.width}×{self.limits.height} mm"
                    + offset_note
                )
        return warnings

    def bed_problems(self, doc: PathDocument, width: float, height: float) -> list[str]:
        """A hard bed check, independent of the soft-limit toggle: every point,
        shifted by the machine origin, must lie in [0, width] x [0, height] mm
        within ``BED_TOL_MM`` (float noise only). Non-finite coordinates fail."""
        ox, oy = self.active.origin_offset() if self.active.connected else (0.0, 0.0)
        bad = 0
        xmin = ymin = float("inf")
        xmax = ymax = float("-inf")
        for layer in doc.layers:
            for path in layer.paths:
                for x, y in path.points:
                    px, py = x + ox, y + oy
                    if not (-BED_TOL_MM <= px <= width + BED_TOL_MM
                            and -BED_TOL_MM <= py <= height + BED_TOL_MM):  # NaN fails too
                        bad += 1
                    xmin, ymin = min(xmin, px), min(ymin, py)
                    xmax, ymax = max(xmax, px), max(ymax, py)
        if not bad:
            return []
        offset_note = (f" (machine origin is offset by ({ox:.1f}, {oy:.1f}) mm)"
                       if abs(ox) > 0.05 or abs(oy) > 0.05 else "")
        return [f"{bad} point(s) outside the bed 0..{width:g} x 0..{height:g} mm "
                f"(machine-frame bounds ({xmin:.3f},{ymin:.3f})-({xmax:.3f},{ymax:.3f}))"
                + offset_note]

    def start_plot(self, doc: PathDocument, params: BaseModel,
                   bed: tuple[float, float] | None = None) -> None:
        """Start ``doc`` on the active backend. ``bed`` (width, height), when
        given, adds :meth:`bed_problems` as a refusal that the soft-limit
        toggle cannot lift, checked under the same lock as the start."""
        with self._lock:
            b = self._require_idle()
            if bed is not None:
                hard = self.bed_problems(doc, *bed)
                if hard:
                    raise RuntimeError("; ".join(hard) + " — nothing was sent to the machine")
            problems = self.check_envelope(doc)
            if problems:
                raise RuntimeError("; ".join(problems) + " — disable soft limits to plot anyway")
            self._control = JobControl()
            self._job_state = "plotting"
            control = self._control

            def emit(e: dict) -> None:
                bus.emit({"type": "job", **e})

            def run() -> None:
                try:
                    b.plot(doc, params, control, emit)
                except Exception as exc:  # surface backend crashes to the UI
                    bus.emit({"type": "job", "kind": "error", "message": str(exc)})
                finally:
                    with self._lock:
                        # walk home only for a user STOP that asked for it —
                        # never after a normal finish or a crash
                        go_home = self._return_home and control.stopped
                        self._return_home = False
                        self._job_state = "idle"
                        self._control = None
                    if go_home:
                        try:  # backend is idle again; goto re-checks limits
                            self.goto(0.0, 0.0, params)
                            emit({"kind": "message", "message": "stopped — carriage returned home"})
                        except Exception as exc:
                            emit({"kind": "message",
                                  "message": f"stopped, but return-home failed: {exc}"})
                    self._emit_status()

            self._job_thread = threading.Thread(target=run, name="axibridge-plot", daemon=True)
            self._job_thread.start()
            self._emit_status()

    def pause(self) -> None:
        with self._lock:
            if self._control is None:
                raise RuntimeError("no job running")
            if not self.active.capabilities().pause_resume:
                raise RuntimeError(f"backend {self.active_id!r} cannot pause")
            self._control.pause()
            self._job_state = "paused"
            self._emit_status()

    def resume(self) -> None:
        with self._lock:
            if self._control is None:
                raise RuntimeError("no job running")
            self._control.resume()
            self._job_state = "plotting"
            self._emit_status()

    def stop(self, return_home: bool = False) -> None:
        with self._lock:
            if self._control is None:
                return
            self._return_home = return_home
            self._control.stop()
        # state flips to idle when the worker exits (which then walks home
        # if return_home was requested — see start_plot's finally)

    def auto_connect(self, only: str | None = None) -> bool:
        """If a plotter is plugged in and nothing is connected, select its
        backend and connect to it. Called in a background thread at startup
        (serial connect blocks for a couple of seconds) with ``only=None``:
        an AxiDraw first, exactly as before; only when no EBB port is found,
        the UUNA TEK. After a manual pick, the API calls it with ``only`` set
        to that backend ("native" or "uunatek") so it never switches away
        from the machine just chosen. Returns True on connect."""
        with self._lock:
            if self.active.connected or self._job_state != "idle":
                return False
            if only not in (None, "native"):
                return self._auto_connect_uunatek() if only == "uunatek" else False
            port = find_ebb_port()
            if port is None:
                return self._auto_connect_uunatek() if only is None else False
            native = self.backends.get("native")
            if native is None or not native.available()[0]:
                return False
            try:
                if self.active_id != "native":
                    self.select_backend("native")
                info = self.connect(port)
            except Exception as exc:
                bus.emit({"type": "job", "kind": "message",
                          "message": f"auto-connect failed: {exc}"})
                return False
            bus.emit({"type": "job", "kind": "message",
                      "message": f"auto-connected to AxiDraw on {info.get('port', port)}"})
            return True

    def _auto_connect_uunatek(self) -> bool:
        """The UUNA TEK's half of :meth:`auto_connect` (caller holds the lock
        and has checked nothing is connected and no job runs). Its USB chip,
        the CH340, is a generic one, so a candidate port counts only once a
        GRBL controller answers on it (``probe``: a status request, nothing
        moves). Exactly one answer: select the backend, connect. None: do
        nothing. Several: do nothing and say so, the port is a human's pick.
        Already the active backend with a single candidate: connect directly,
        since connecting confirms GRBL by itself."""
        uu = self.backends.get("uunatek")
        if uu is None or not hasattr(uu, "probe") or not uu.available()[0]:
            return False
        candidates = uunatek_backend.find_ch340_ports()
        if not candidates:
            return False
        if self.active_id == "uunatek" and len(candidates) == 1:
            confirmed = candidates
        else:
            confirmed = [dev for dev in candidates if uu.probe(dev)]
        if len(confirmed) > 1:
            bus.emit({"type": "job", "kind": "message",
                      "message": f"auto-connect: {len(confirmed)} G-code controllers answered "
                                 f"({', '.join(confirmed)}); pick the UUNA TEK's port by hand"})
            return False
        if not confirmed:
            return False
        try:
            if self.active_id != "uunatek":
                self.select_backend("uunatek")
            info = self.connect(confirmed[0])
        except Exception as exc:
            bus.emit({"type": "job", "kind": "message",
                      "message": f"auto-connect failed: {exc}"})
            return False
        bus.emit({"type": "job", "kind": "message",
                  "message": f"auto-connected to the UUNA TEK on {info.get('port', confirmed[0])}"})
        return True

    def shutdown(self) -> None:
        self.stop()
        if self._job_thread is not None and self._job_thread.is_alive():
            self._job_thread.join(timeout=10)
        self.active.deactivate()

    def _emit_status(self) -> None:
        bus.emit({"type": "status", **self.status()})


manager = MachineManager()
