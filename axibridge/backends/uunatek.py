"""UUNA TEK 3.0 backend: GRBL / FluidNC G-code over USB serial.

Written before the machine arrived (it is due early 2027), from the research
in ``docs/research/uunatek-3-a2-2026-11-23.md``. Every machine fact here is
second-hand (one owner's A3 unit, the maker's own sender), so everything the
real machine may contradict is a *parameter* with a cautious default, grouped
"Bring-up" in the form: axis directions, pen heights, feeds, the streaming
method. ``docs/UUNATEK.md`` is the bring-up checklist.

What the machine is, as far as known:

* plain G-code lines at 115200 baud over a CH340 USB-serial chip;
* the pen is a Z-axis stepper: heights are millimetres, 0 = fully up (the
  power-on position), larger = lower, about 12 mm of travel;
* no limit switches and no homing: machine zero is wherever the carriage
  stood at power-on, so it must be switched on in the home corner;
* the firmware plans motion (look-ahead, acceleration); the host only sets
  feed rates. There is no host-side planner as plotink is for the AxiDraw.

Frames. The app's frame is millimetres, x right, y down, origin at the home
corner. ``_pos`` and ``_origin`` are kept in that frame ("connect frame"),
exactly as the native backend keeps them, so set-origin is host-side and
survives a controller reset. ``_to_machine`` applies the axis options, and
the work-coordinate offset the controller reports (``WCO``) is subtracted so
a stray ``G92`` on the machine cannot shift a plot.

Never sends ``G0``: rapids run at the firmware's maximum rate, where the
heavy Y gantry is reported to lose steps. Travel is ``G1`` at ``feed_travel``.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

from ..model import PathDocument, PlannedJob
from .base import BackendCapabilities, EmitFn, ExecutionBackend, JobControl
from .grbl_link import (HOLD, RESUME, SOFT_RESET, STATUS, GrblError, GrblLink,
                        GrblStatus, parse_settings)

logger = logging.getLogger(__name__)

#: writing area per model (mm), from the maker's own table (PAPER_TRAVEL)
UUNATEK_TRAVELS: dict[str, tuple[float, float]] = {
    "A3": (420.0, 297.0),
    "A2": (594.0, 420.0),
    "A1": (841.0, 594.0),
    "A0": (1189.0, 841.0),
}

_BRINGUP = {"group": "Bring-up"}
_MACHINE = {"group": "Machine"}


class UunatekParams(BaseModel):
    """The firmware's own vocabulary: feeds in mm/min, heights in mm."""

    feed_draw: float = Field(
        default=3000, ge=60, le=11000, title="Pen-down feed (mm/min)",
        description="3000 mm/min = 50 mm/s. The firmware caps X/Y at about 11000.")
    feed_travel: float = Field(
        default=8000, ge=60, le=11000, title="Pen-up feed (mm/min)",
        description="Stay under the firmware cap: lost steps are reported on "
                    "the Y gantry at maximum rate.")
    feed_z: float = Field(default=3000, ge=60, le=5000, title="Pen lift feed (mm/min)")
    pen_z_down: float = Field(
        default=4.0, ge=0, le=12, title="Pen height: down (mm)",
        description="Z position while drawing. 0 = fully up; larger = lower. "
                    "Too small only misses the paper; too large crushes the nib.")
    pen_z_up: float = Field(default=1.0, ge=0, le=12, title="Pen height: up (mm)")
    pen_delay_down: float = Field(default=0, ge=0, le=2000, title="Delay after lowering (ms)")
    pen_delay_up: float = Field(default=0, ge=0, le=2000, title="Delay after raising (ms)")
    send_tolerance_mm: float = Field(
        default=0.01, ge=0.0, le=0.5, title="Send tolerance (mm)",
        description="Points that deviate less than this from the line are not "
                    "sent. The drawing keeps its full resolution; this only "
                    "keeps the firmware's planner from starving on segments "
                    "below what the machine can resolve (about ±0.02 mm).")
    model: Literal["A3", "A2", "A1", "A0"] = Field(
        default="A2", title="Model",
        description="Writing area: A3 420×297 · A2 594×420 · A1 841×594 · "
                    "A0 1189×841 mm. The travel the firmware reports on "
                    "connect ($130/$131) wins when it can be read.",
        json_schema_extra=_MACHINE)
    estimate_accel: float = Field(
        default=800, ge=10, le=20000, title="Acceleration for estimates (mm/s²)",
        description="Only the time estimate uses it, and only until the "
                    "firmware's own value ($120/$121) has been read on connect.",
        json_schema_extra=_MACHINE)
    streaming: Literal["wait", "buffered"] = Field(
        default="wait", title="Streaming",
        description="wait = one line, then its acknowledgement (simplest). "
                    "buffered = keep the controller's receive buffer filled "
                    "(smoother on dense short segments).",
        json_schema_extra=_BRINGUP)
    rx_buffer: int = Field(
        default=100, ge=32, le=250, title="Receive buffer (bytes)",
        description="For buffered streaming. GRBL's is 127; keep a margin.",
        json_schema_extra=_BRINGUP)
    pause_mode: Literal["pen_up", "immediate"] = Field(
        default="pen_up", title="Pause",
        description="pen_up = finish the current line and lift. immediate = "
                    "feed hold at once, pen stays on the paper.",
        json_schema_extra=_BRINGUP)
    invert_x: bool = Field(default=False, title="Invert X", json_schema_extra=_BRINGUP)
    invert_y: bool = Field(default=False, title="Invert Y", json_schema_extra=_BRINGUP)
    swap_xy: bool = Field(default=False, title="Swap X and Y", json_schema_extra=_BRINGUP)
    home_command: Literal["off", "$H", "G28"] = Field(
        default="off", title="Mechanical home",
        description="Leave off until bring-up shows the machine homes. "
                    "$H = GRBL's homing cycle (needs limit switches; a firmware "
                    "without homing refuses it). G28 = what the maker's software "
                    "sends: a move at the firmware's maximum rate to the stored "
                    "G28 position (machine zero unless changed), not a homing "
                    "cycle. Either one clears a custom origin.",
        json_schema_extra=_BRINGUP)
    #: Per-job, never stored, never in the form: pen-down height (mm) for the
    #: paths of a given layer id, over ``pen_z_down``. The pen-height ladder
    #: (``calibration.z_ladder``) is the one user. It lives here, on the
    #: execution side, because the IPR's layers never carry pen heights
    #: (model.py). The estimate ignores it (Z time is a small share).
    layer_pen_z_down: SkipJsonSchema[dict[int, Annotated[float, Field(ge=0, le=12)]]] = Field(
        default_factory=dict, exclude=True)


def _fmt(v: float) -> str:
    """Micrometre resolution, no trailing zeros, never ``-0``."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def thin(points: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    """Drop points that deviate less than ``tolerance`` mm (Douglas-Peucker).
    End points always stay; a closed path stays closed."""
    if tolerance <= 0 or len(points) < 3:
        return points
    from shapely.geometry import LineString
    out = [(float(x), float(y)) for x, y in
           LineString(points).simplify(tolerance, preserve_topology=False).coords]
    return out if len(out) >= 2 else points


class GcodeWriter:
    """Document geometry -> G-code lines. Pure: no port, no state but the
    axis mapping, so the tests can read exactly what a plot would send."""

    def __init__(self, params: UunatekParams, origin: tuple[float, float] = (0.0, 0.0),
                 wco: tuple[float, ...] = (0.0, 0.0, 0.0)) -> None:
        self.p = params
        self.origin = origin
        self.wco = tuple(wco) + (0.0,) * (3 - len(wco))

    def to_machine(self, x: float, y: float) -> tuple[float, float]:
        """Connect frame (app axes) -> machine coordinates."""
        if self.p.swap_xy:
            x, y = y, x
        return (-x if self.p.invert_x else x, -y if self.p.invert_y else y)

    def from_machine(self, mx: float, my: float) -> tuple[float, float]:
        x = -mx if self.p.invert_x else mx
        y = -my if self.p.invert_y else my
        return (y, x) if self.p.swap_xy else (x, y)

    def xy(self, x: float, y: float) -> str:
        """Words for a connect-frame point, in the controller's work frame."""
        mx, my = self.to_machine(x, y)
        return f"X{_fmt(mx - self.wco[0])} Y{_fmt(my - self.wco[1])}"

    def user_xy(self, x: float, y: float) -> str:
        return self.xy(self.origin[0] + x, self.origin[1] + y)

    def header(self) -> list[str]:
        return ["G21", "G90", "G94"]

    def pen(self, down: bool, z: float | None = None) -> list[str]:
        """Lower or raise; ``z`` overrides the pen-down height (mm)."""
        if z is None:
            z = self.p.pen_z_down if down else self.p.pen_z_up
        lines = [f"G1 Z{_fmt(z - self.wco[2])} F{_fmt(self.p.feed_z)}"]
        delay = self.p.pen_delay_down if down else self.p.pen_delay_up
        if delay > 0:
            lines.append(f"G4 P{_fmt(delay / 1000.0)}")
        return lines

    def travel(self, x: float, y: float) -> str:
        return f"G1 {self.user_xy(x, y)} F{_fmt(self.p.feed_travel)}"

    def layer_z(self, layer_id: int) -> float | None:
        """The pen-down height a layer's paths use when the job sets one."""
        return self.p.layer_pen_z_down.get(layer_id)

    def path(self, points: list[tuple[float, float]], z_down: float | None = None) -> list[str]:
        """One polyline: travel, lower, draw, raise."""
        pts = thin(points, self.p.send_tolerance_mm)
        lines = [self.travel(*pts[0])]
        lines += self.pen(True, z_down)
        feed = f" F{_fmt(self.p.feed_draw)}"
        for x, y in pts[1:]:
            lines.append(f"G1 {self.user_xy(x, y)}{feed}")
            feed = ""
        lines += self.pen(False)
        return lines

    def document(self, doc: PathDocument) -> list[str]:
        """The whole job as text (for tests and a dry look): header, pen up,
        every path, return to the user origin."""
        lines = self.header() + self.pen(False)
        for layer, path in doc.iter_paths():
            lines += self.path(path.points, self.layer_z(layer.id))
        lines.append(self.travel(0.0, 0.0))
        return lines


def find_ch340_ports() -> list[str]:
    """Candidate ports: the CH340/CH341 USB-serial chip (vendor 0x1A86). It is
    a generic chip, so a candidate is only confirmed by a GRBL reply."""
    from serial.tools import list_ports

    out = []
    for p in list_ports.comports():
        text = f"{p.device} {p.description or ''} {p.product or ''}".lower()
        if p.vid == 0x1A86 or any(k in text for k in ("ch340", "ch341", "wchusb")):
            out.append(p.device)
    return out


class UunatekBackend(ExecutionBackend):
    id = "uunatek"
    label = "UUNA TEK 3.0 (G-code)"
    description = ("GRBL / FluidNC G-code over USB. The firmware plans the motion; "
                   "pen heights are millimetres on the Z axis. Untested on hardware.")
    Params = UunatekParams
    own_envelope = True

    BAUD = 115200
    POSITION_EMIT_S = 0.25
    #: longer than the longest dwell a job can contain (pen delays cap at 2 s):
    #: a machine dwelling may report Idle while it still owes the ok
    LOST_OK_S = 5.0
    POLL_S = 0.25
    RESET_SETTLE_S = 0.5
    #: a homing cycle searches slowly, then again slower; minutes on a big bed
    HOME_TIMEOUT_S = 180.0
    PROBE_TIMEOUT_S = 2.0

    def __init__(self) -> None:
        self._link: GrblLink | None = None
        self._lock = threading.RLock()
        self._pos = (0.0, 0.0)        # connect frame, app axes
        self._origin = (0.0, 0.0)     # user origin, connect frame
        self._firmware = ""
        self._settings: dict[int, float] = {}
        self._axis = UunatekParams()  # axis options last used (status -> position)
        self._plotting = False

    # -- capability ----------------------------------------------------------

    def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            requires_serial_port=True,
            jog=True,
            pen_control=True,
            set_origin=True,
            raw_ebb=True,
            pause_resume=True,
            live_position=True,
            progress_granularity="path",
            notes="G-code machine: the raw console takes GRBL lines ($$, $I, ?), "
                  "not EBB commands. Switch it on with the carriage in the home "
                  "corner: it is assumed to have no limit switches and no homing "
                  "(Mechanical home stays off until bring-up shows otherwise).",
        )

    def bed(self, params: BaseModel | None = None) -> tuple[float, float]:
        """The firmware's travel when it was read on connect, else the model's."""
        fw = self.firmware_travel()
        if fw is not None:
            return fw
        model = getattr(params, "model", None) or "A2"
        return UUNATEK_TRAVELS.get(model, UUNATEK_TRAVELS["A2"])

    def firmware_travel(self) -> tuple[float, float] | None:
        x, y = self._settings.get(130), self._settings.get(131)
        if not x or not y or x < 10 or y < 10:
            return None
        return (y, x) if self._axis.swap_xy else (x, y)

    # -- lifecycle -------------------------------------------------------------

    def _open(self, port: str) -> Any:
        import serial  # pyserial, a hard dependency

        return serial.Serial(port, self.BAUD, timeout=0.1, write_timeout=2.0)

    def connect(self, port: str | None) -> dict[str, Any]:
        with self._lock:
            self.disconnect()
            candidates = [port] if port else find_ch340_ports()
            if not candidates:
                raise RuntimeError(
                    "no CH340 serial port found: plug the plotter in, or pick the port by hand")
            errors = []
            for dev in candidates:
                try:
                    return self._connect_one(dev)
                except Exception as exc:
                    errors.append(f"{dev}: {exc}")
                    self._drop()
            raise RuntimeError("could not reach a G-code controller (" + "; ".join(errors) + ")")

    def _connect_one(self, dev: str) -> dict[str, Any]:
        link = GrblLink(self._open(dev), on_status=self._on_status,
                        lost_ok_s=self.LOST_OK_S, poll_s=self.POLL_S)
        self._link = link
        # Opening the port does not reset this controller, so no banner
        # comes: wake the line parser and ask who is there.
        link.realtime(b"\n")
        time.sleep(0.1)
        link.reset_queue()
        link.clear_faults()
        try:
            st = link.query_status(timeout=2.0)
        except GrblError as exc:
            raise RuntimeError("no GRBL status reply at 115200 baud") from exc
        if st.base_state == "Alarm":
            link.clear_faults()
            link.send("$X")
            link.clear_faults()
        info_lines = self._try(link, "$I")
        self._firmware = next(
            (ln.strip("[]") for ln in info_lines if ln.startswith(("[VER", "[MSG:Machine", "[MSG"))),
            "GRBL (version not reported)")
        self._settings = parse_settings(self._try(link, "$$"))
        for line in ("G21", "G90", "G94"):
            link.send(line)
        st = link.query_status(timeout=2.0)
        self._sync_position(st)
        self._origin = (0.0, 0.0)
        info: dict[str, Any] = {"port": dev, "firmware": self._firmware, "state": st.state}
        travel = self.firmware_travel()
        if travel is not None:
            info["travel"] = list(travel)
        for key, num in (("max_rate_x", 110), ("max_rate_y", 111), ("max_rate_z", 112),
                         ("accel_x", 120), ("accel_y", 121), ("accel_z", 122),
                         ("soft_limits", 20), ("junction_deviation", 11)):
            if num in self._settings:
                info[key] = self._settings[num]
        return info

    @staticmethod
    def _try(link: GrblLink, line: str) -> list[str]:
        """A query whose refusal is information, not a failure (a firmware
        build may not answer ``$$``)."""
        try:
            return link.send(line)
        except GrblError as exc:
            if exc.kind != "error":
                raise
            return []

    def _drop(self) -> None:
        link, self._link = self._link, None
        if link is not None:
            link.close()

    def disconnect(self) -> None:
        with self._lock:
            link = self._link
            if link is not None and not link.dead:
                try:  # leave the pen up; never fatal
                    link.send(GcodeWriter(self._axis, wco=link.status.wco).pen(False)[0])
                except Exception:
                    pass
            self._drop()
            self._settings = {}

    def deactivate(self) -> None:
        self.disconnect()

    @property
    def connected(self) -> bool:
        return self._link is not None and not self._link.dead

    def _require(self) -> GrblLink:
        if self._link is None:
            raise RuntimeError("not connected")
        if self._link.dead:
            self._drop()
            raise RuntimeError("the serial link to the plotter was lost")
        return self._link

    # -- position ----------------------------------------------------------------

    def _on_status(self, st: GrblStatus) -> None:
        if self._plotting and st.mpos is not None and len(st.mpos) >= 2:
            self._pos = GcodeWriter(self._axis).from_machine(st.mpos[0], st.mpos[1])

    def _sync_position(self, st: GrblStatus) -> None:
        if st.mpos is not None and len(st.mpos) >= 2:
            self._pos = GcodeWriter(self._axis).from_machine(st.mpos[0], st.mpos[1])

    def _writer(self, params: UunatekParams) -> GcodeWriter:
        self._axis = params
        link = self._require()
        return GcodeWriter(params, origin=self._origin, wco=link.status.wco)

    def position(self) -> tuple[float, float]:
        return (self._pos[0] - self._origin[0], self._pos[1] - self._origin[1])

    def origin_offset(self) -> tuple[float, float]:
        return self._origin

    def set_origin(self, x: float = 0.0, y: float = 0.0) -> None:
        with self._lock:
            self._origin = (self._pos[0] - x, self._pos[1] - y)

    # -- interactive -----------------------------------------------------------

    def pen(self, down: bool, params: UunatekParams) -> None:
        with self._lock:
            link = self._require()
            for line in self._writer(params).pen(down):
                link.send(line)
            link.wait_idle(timeout=30.0)

    def _move(self, x: float, y: float, params: UunatekParams) -> tuple[float, float]:
        """Pen-up move to a connect-frame point, waiting for it to end."""
        link = self._require()
        w = self._writer(params)
        link.send(w.pen(False)[0])
        dist = math.dist(self._pos, (x, y))
        link.send(f"G1 {w.xy(x, y)} F{_fmt(params.feed_travel)}")
        done = link.wait_idle(timeout=dist / (params.feed_travel / 60.0) + 30.0)
        self._pos = (x, y)
        if not done:
            self._sync_position(link.status)
            raise RuntimeError("the move did not finish in time; position re-read from the machine")
        return self.position()

    def jog(self, dx: float, dy: float, params: UunatekParams) -> tuple[float, float]:
        with self._lock:
            return self._move(self._pos[0] + dx, self._pos[1] + dy, params)

    def goto(self, x: float, y: float, params: UunatekParams) -> tuple[float, float]:
        with self._lock:
            return self._move(self._origin[0] + x, self._origin[1] + y, params)

    def raw(self, command: str, expect_reply: bool = True) -> str:
        """The trapdoor: one G-code or ``$`` line, verbatim. Motion sent here
        bypasses the soft limits; position is re-read from the machine after."""
        with self._lock:
            link = self._require()
            cmd = command.strip()
            if cmd in ("?", "!", "~"):
                if cmd == "?":
                    st = link.query_status()
                    return f"<{st.state}|MPos:{','.join(_fmt(v) for v in st.mpos or ())}>"
                link.realtime(cmd.encode("ascii"))
                return ""
            if not expect_reply:
                link.write(cmd)
                link.wait_ack()
                return ""
            lines = link.send(cmd)
            self._sync_position(link.query_status())
            return "\n".join(lines + ["ok"])

    def block(self) -> None:
        with self._lock:
            link = self._require()
            link.wait_idle()
            self._sync_position(link.status)

    def mechanical_home(self, params: UunatekParams) -> dict[str, Any]:
        """Run the configured home command (``home_command``): lift the pen,
        send ``$H`` or ``G90 G28``, wait for Idle, read the machine position.

        Afterwards the custom origin is cleared: the origin is the machine
        zero again, whatever set-origin said before. ``$H`` may redefine the
        machine coordinates, so an origin kept from before would point at
        a different physical spot; ``G28`` does not, but one rule for both
        keeps "after homing, the origin is home" true. Set it again after.

        A refused command (``error:n``, e.g. a firmware with no homing) moved
        nothing and changes nothing. An alarm (a failed homing cycle) ends
        the way a stop does: reset, unlock, pen up, position re-read."""
        if params.home_command == "off":
            raise RuntimeError("Mechanical home is off (Motion parameters > Bring-up): "
                               "turn it on only once bring-up has shown the machine homes")
        line = "$H" if params.home_command == "$H" else "G90 G28"
        with self._lock:
            if self._plotting:
                raise RuntimeError("a job is running")
            link = self._require()
            try:
                link.send(self._writer(params).pen(False)[0])
                if not link.wait_idle(timeout=30.0):
                    raise RuntimeError("the pen did not lift in time; nothing else was sent")
                link.send(line)       # $H answers when the cycle has ended
                done = link.wait_idle(timeout=self.HOME_TIMEOUT_S)
            except GrblError as exc:
                if exc.kind == "link" or link.dead:
                    self._drop()
                    raise RuntimeError(f"the link was lost while homing: {exc}") from exc
                if exc.kind == "error":
                    link.clear_faults()
                    self._sync_position(link.query_status(timeout=3.0))
                    raise RuntimeError(
                        f"the controller refused {line} ({exc}); nothing moved. This firmware "
                        "probably does not home that way: set Mechanical home back to off") from exc
                self._recover(link, params)
                raise RuntimeError(
                    f"homing failed ({exc}); the controller was reset and unlocked, the pen "
                    "lifted and the position re-read. Check the carriage by eye before "
                    "trusting the position") from exc
            if not done:
                self._halt(link, params)
                raise RuntimeError(
                    f"homing did not end within {self.HOME_TIMEOUT_S:g} s; stopped, "
                    "position re-read from the machine")
            st = link.query_status(timeout=3.0)
            self._sync_position(st)
            cleared = self._origin != (0.0, 0.0)
            self._origin = (0.0, 0.0)
            return {"command": line, "position": list(self.position()),
                    "origin_cleared": cleared}

    def probe(self, port: str) -> bool:
        """Whether a GRBL controller answers on ``port``. Sends a newline and
        a status request (``?``), never a G-code line: nothing moves. The
        port is closed again; auto-connect uses this to tell a plotter from
        any other CH340 device before selecting this backend."""
        with self._lock:
            if self.connected:
                return False
            try:
                link = GrblLink(self._open(port), lost_ok_s=self.LOST_OK_S, poll_s=self.POLL_S)
            except Exception:
                return False
            try:
                link.realtime(b"\n")
                time.sleep(0.1)
                link.query_status(timeout=self.PROBE_TIMEOUT_S)
                return True
            except Exception:
                return False
            finally:
                link.close()

    # -- estimate -----------------------------------------------------------------

    def accel(self, params: UunatekParams) -> float:
        fw = [self._settings[n] for n in (120, 121) if self._settings.get(n)]
        return min(fw) if fw else params.estimate_accel

    def estimate(self, doc: PathDocument, params: UunatekParams) -> PlannedJob:
        from ..estimate import plan_feed_job

        z = abs(params.pen_z_down - params.pen_z_up)
        z_time = z / (params.feed_z / 60.0) if z else 0.0
        fw_z = self._settings.get(122)
        if fw_z and z:  # triangle profile on short Z strokes
            z_time = max(z_time, 2.0 * math.sqrt(z / fw_z))
        tol = params.send_tolerance_mm
        if tol > 0:
            doc = doc.model_copy(update={"layers": [
                layer.model_copy(update={"paths": [
                    p.model_copy(update={"points": thin(p.points, tol)}) for p in layer.paths]})
                for layer in doc.layers]})
        return plan_feed_job(
            doc,
            v_down=params.feed_draw / 60.0, v_up=params.feed_travel / 60.0,
            accel=self.accel(params),
            junction_deviation=self._settings.get(11) or 0.01,
            t_lower=z_time + params.pen_delay_down / 1000.0,
            t_lift=z_time + params.pen_delay_up / 1000.0,
        )

    # -- plotting -------------------------------------------------------------------

    def plot(self, doc: PathDocument, params: UunatekParams, control: JobControl,
             emit: EmitFn) -> None:
        """Stream the document. Progress counts a path when its last line is
        acknowledged, which runs ahead of the pen by what the firmware's
        planner holds (a few dozen segments); position events come from the
        machine's own status reports."""
        with self._lock:
            link = self._require()
            w = self._writer(params)
            paths = list(doc.iter_paths())
            paths_total = len(paths)
            total_len = sum(p.length() for _, p in paths) or 1.0
            done_len = 0.0
            stream = _Streamer(link, params, control, self._emit_position(emit))
            self._plotting = True
            emit({"kind": "started", "paths_total": paths_total})
            failed = False
            try:
                stream.run(w.header() + w.pen(False))
                for i, (layer, path) in enumerate(paths):
                    if control.stopped:
                        break
                    if control.paused:           # pen is up here in either mode
                        stream.drain()
                        control.wait_if_paused()
                        if control.stopped:
                            break
                    stream.run(w.path(path.points, w.layer_z(layer.id)))
                    done_len += path.length()
                    emit({"kind": "progress", "paths_done": i + 1, "paths_total": paths_total,
                          "progress": done_len / total_len,
                          "position": list(self.position()), "pen_down": False})
                if control.stopped:
                    self._halt(link, params)
                else:
                    stream.run([w.travel(0.0, 0.0)])
                    stream.drain()
                    link.wait_idle(check=lambda: control.stopped)
                    if control.stopped:
                        self._halt(link, params)
                    else:
                        self._pos = self._origin
            except _Stopped:
                self._halt(link, params)
            except GrblError as exc:
                failed = True
                if exc.kind == "link" or link.dead:
                    self._drop()  # no zombie handle: status must say disconnected
                    raise
                self._recover(link, params)
                raise
            finally:
                self._plotting = False
                if not failed and self._link is not None and link.lost_oks:
                    emit({"kind": "message",
                          "message": f"{link.lost_oks} acknowledgement(s) went missing and were recovered"})
            emit({"kind": "stopped" if control.stopped else "finished",
                  "paths_total": paths_total})

    def _emit_position(self, emit: EmitFn):
        last = [0.0]

        def tick() -> None:
            now = time.monotonic()
            if now - last[0] >= self.POSITION_EMIT_S and self._link is not None:
                last[0] = now
                self._link.realtime(STATUS)  # the reply updates _pos (reader thread)
                st = self._link.status
                z_down = bool(st and st.mpos and len(st.mpos) >= 3
                              and st.mpos[2] > (self._axis.pen_z_up + self._axis.pen_z_down) / 2)
                emit({"kind": "position", "position": list(self.position()), "pen_down": z_down})
        return tick

    def _halt(self, link: GrblLink, params: UunatekParams) -> None:
        """Stop now and keep the position valid: feed hold, wait until the
        machine stands still, soft reset (empties the planner), unlock if that
        alarmed, lift the pen, read where the carriage really is."""
        link.realtime(HOLD)
        try:
            link.wait_state(("Hold", "Idle", "Alarm", "Door"), timeout=5.0)
        except GrblError:
            pass
        self._reset(link, params)

    def _recover(self, link: GrblLink, params: UunatekParams) -> None:
        """After an ``error:n`` or an alarm: same ending as a stop, best effort."""
        try:
            self._halt(link, params)
        except Exception:
            logger.exception("uunatek: recovery after a controller fault failed")

    def _reset(self, link: GrblLink, params: UunatekParams) -> None:
        link.realtime(SOFT_RESET)
        time.sleep(self.RESET_SETTLE_S)
        link.reset_queue()
        link.clear_faults()
        st = link.query_status(timeout=3.0)
        if st.base_state == "Alarm":
            link.clear_faults()
            link.send("$X")
        link.reset_queue()
        link.clear_faults()
        w = GcodeWriter(params, origin=self._origin, wco=link.query_status(timeout=3.0).wco)
        for line in w.header() + [w.pen(False)[0]]:
            link.send(line)
        link.wait_idle(timeout=30.0)
        self._sync_position(link.status)


class _Stopped(Exception):
    pass


class _Streamer:
    """Feeds lines to the controller in one of the two streaming methods and
    honours stop and immediate pause between lines."""

    def __init__(self, link: GrblLink, params: UunatekParams, control: JobControl, tick) -> None:
        self.link = link
        self.p = params
        self.control = control
        self.tick = tick
        self.inflight: list[int] = []   # byte lengths awaiting an ack (buffered)

    def _checkpoint(self) -> None:
        if self.control.stopped:
            raise _Stopped()
        if self.control.paused and self.p.pause_mode == "immediate":
            self.link.realtime(HOLD)
            self.control.wait_if_paused()
            if self.control.stopped:
                raise _Stopped()
            self.link.realtime(RESUME)
        self.tick()

    def _ack(self) -> None:
        ack = self.link.wait_ack()
        if self.inflight:
            self.inflight.pop(0)
        if ack != "ok":
            raise GrblError(f"{ack} while plotting", "error")

    def run(self, lines: list[str]) -> None:
        for line in lines:
            self._checkpoint()
            if self.p.streaming == "wait":
                self.link.write(line)
                self._ack()
                continue
            size = len(line) + 1
            while self.inflight and sum(self.inflight) + size > self.p.rx_buffer:
                self._ack()
                self._checkpoint()
            self.link.write(line)
            self.inflight.append(size)

    def drain(self) -> None:
        """Wait for every line sent so far to be acknowledged."""
        while self.inflight:
            self._ack()
