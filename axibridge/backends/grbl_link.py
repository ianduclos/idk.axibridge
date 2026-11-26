"""A GRBL / FluidNC serial link: line protocol, acknowledgements, status.

Used by the UUNA TEK backend (``uunatek.py``). Everything machine-specific
(feeds, heights, axis mapping) lives there; this module only knows the wire:

* a G-code line ends in ``\\n`` and is answered by ``ok`` or ``error:n``;
* real-time bytes (``?`` status, ``!`` hold, ``~`` resume, ``0x18`` soft
  reset, ``0x85`` jog cancel) are single bytes, never acknowledged;
* status reports look like ``<Idle|MPos:0.000,0.000,0.000|FS:0,0|WCO:...>``;
* ``ALARM:n`` locks the machine until ``$X``.

Two things the research on the UUNA TEK 3.0 (FluidNC) says go wrong, and
what this module does about them (docs/research/uunatek-3-a2-2026-11-23.md,
Part 1 section 8):

* replies arrive glued together (``<Run|...>ok``, ``okok``): the reader
  tokenises each received line instead of comparing it whole;
* an ``ok`` can go missing: a sender that has waited ``lost_ok_s`` for an
  acknowledgement while the machine reports ``Idle`` counts it as lost and
  carries on (``lost_oks`` counts them). A machine that stops answering
  status requests altogether is a dead link and raises.

The port is anything with pyserial's ``write`` / ``readline`` / ``close``
(``readline`` must time out), so the tests drive it with a fake.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import deque
from typing import Any, Callable

logger = logging.getLogger(__name__)

HOLD = b"!"
RESUME = b"~"
STATUS = b"?"
SOFT_RESET = b"\x18"
JOG_CANCEL = b"\x85"

_STATUS_RE = re.compile(r"<([^>]*)>")
_SETTING_RE = re.compile(r"^\$(\d+)\s*=\s*([-+0-9.eE]+)")


class GrblError(RuntimeError):
    """The controller refused a line (``error:n``), raised an alarm, or the
    link died. ``kind`` is ``"error"``, ``"alarm"``, ``"reset"`` or ``"link"``."""

    def __init__(self, message: str, kind: str = "error") -> None:
        super().__init__(message)
        self.kind = kind


class GrblStatus:
    """The last status report, parsed. Positions are machine coordinates."""

    def __init__(self) -> None:
        self.state = ""                       # Idle, Run, Hold:0, Jog, Alarm, ...
        self.mpos: tuple[float, ...] | None = None
        self.wco: tuple[float, ...] = (0.0, 0.0, 0.0)
        self.stamp = 0.0                      # time.monotonic() of the report
        self.count = 0

    @property
    def base_state(self) -> str:
        return self.state.split(":")[0]


def _floats(text: str) -> tuple[float, ...]:
    return tuple(float(v) for v in text.split(",") if v.strip())


class GrblLink:
    """One open port. Thread-safe for one sender plus real-time bytes."""

    def __init__(self, port: Any, *, lost_ok_s: float = 2.0, dead_s: float = 10.0,
                 poll_s: float = 0.25,
                 on_status: Callable[[GrblStatus], None] | None = None) -> None:
        self._port = port
        self._write_lock = threading.Lock()
        self._cv = threading.Condition()
        self._acks: deque[str] = deque()      # "ok" | "error:n"
        self._lines: list[str] = []           # non-ack, non-status replies
        self._alarm: str | None = None
        self._banner = False                  # controller restarted
        self._dead: str | None = None
        self.status = GrblStatus()
        self.lost_oks = 0
        self.lost_ok_s = lost_ok_s
        self.dead_s = dead_s
        self.poll_s = poll_s
        self._on_status = on_status
        self._closing = False
        self._reader = threading.Thread(target=self._read_loop, name="grbl-reader", daemon=True)
        self._reader.start()

    # -- reader ------------------------------------------------------------

    def _read_loop(self) -> None:
        while not self._closing:
            try:
                raw = self._port.readline()
            except Exception as exc:  # port unplugged / closed under us
                if not self._closing:
                    with self._cv:
                        self._dead = f"serial link lost: {exc}"
                        self._cv.notify_all()
                return
            if not raw:
                continue
            text = raw.decode("ascii", errors="replace").strip()
            if text:
                self._feed(text)

    def _feed(self, text: str) -> None:
        """Tokenise one received line: status reports and ``ok`` can be glued
        to each other and to nothing else."""
        with self._cv:
            while text:
                if text.startswith("<"):
                    m = _STATUS_RE.match(text)
                    if not m:
                        break  # truncated report: drop it, the next poll repeats
                    self._parse_status(m.group(1))
                    text = text[m.end():].lstrip()
                elif text.startswith("ok"):
                    self._acks.append("ok")
                    text = text[2:].lstrip()
                elif text.startswith("error:"):
                    m = re.match(r"error:\s*\d+", text)
                    self._acks.append((m.group(0) if m else text).replace(" ", ""))
                    text = text[m.end():].lstrip() if m else ""
                else:
                    if text.startswith("ALARM"):
                        self._alarm = text
                    elif "for help" in text or text.lower().startswith("grbl "):
                        self._banner = True
                    self._lines.append(text)
                    text = ""
            self._cv.notify_all()

    def _parse_status(self, body: str) -> None:
        parts = body.split("|")
        st = self.status
        st.state = parts[0]
        wpos = None
        for part in parts[1:]:
            key, _, val = part.partition(":")
            try:
                if key == "MPos":
                    st.mpos = _floats(val)
                elif key == "WPos":
                    wpos = _floats(val)
                elif key == "WCO":
                    st.wco = _floats(val)
            except ValueError:
                continue
        if wpos is not None:
            wco = st.wco + (0.0,) * (len(wpos) - len(st.wco))
            st.mpos = tuple(w + o for w, o in zip(wpos, wco))
        st.stamp = time.monotonic()
        st.count += 1
        if st.base_state == "Alarm" and self._alarm is None:
            self._alarm = "ALARM (reported in status)"
        if self._on_status is not None:
            try:
                self._on_status(st)
            except Exception:  # a listener must never kill the reader
                logger.exception("grbl status listener failed")

    # -- writing ------------------------------------------------------------

    def _put(self, data: bytes) -> None:
        with self._write_lock:
            try:
                self._port.write(data)
            except Exception as exc:  # unplugged: pyserial raises an OSError
                with self._cv:
                    self._dead = self._dead or f"serial link lost: {exc}"
                    self._cv.notify_all()
                raise GrblError(self._dead, "link") from exc

    def realtime(self, byte: bytes) -> None:
        self._put(byte)

    def _write_line(self, line: str) -> None:
        self._put(line.encode("ascii") + b"\n")

    def _check_faults(self) -> None:
        if self._dead:
            raise GrblError(self._dead, "link")
        if self._alarm:
            raise GrblError(f"controller alarm: {self._alarm}", "alarm")
        if self._banner:
            raise GrblError("the controller restarted (start-up banner received)", "reset")

    def clear_faults(self) -> None:
        with self._cv:
            self._alarm = None
            self._banner = False

    def reset_queue(self) -> None:
        """Forget acknowledgements and replies in flight (after a soft reset)."""
        with self._cv:
            self._acks.clear()
            self._lines.clear()

    def send(self, line: str) -> list[str]:
        """Send one line, wait for its acknowledgement, return the reply
        lines that came before it (``$I``, ``$$``). Raises on ``error:n``."""
        with self._cv:
            self._check_faults()
            self._lines.clear()
        self._write_line(line)
        ack = self.wait_ack()
        with self._cv:
            lines, self._lines = self._lines, []
        if ack != "ok":
            raise GrblError(f"{ack} on line {line!r}", "error")
        return lines

    def write(self, line: str) -> None:
        """Send one line without waiting (the buffered streamer pairs every
        call with one :meth:`wait_ack`)."""
        with self._cv:
            self._check_faults()
        self._write_line(line)

    def wait_ack(self) -> str:
        """Block for the next ``ok`` / ``error:n``. While waiting, poll status:
        an ``Idle`` machine that has owed an ack for ``lost_ok_s`` lost it."""
        start = time.monotonic()
        last_poll = 0.0
        polled_since = self.status.count
        while True:
            with self._cv:
                if self._acks:
                    return self._acks.popleft()
                self._check_faults()
                self._cv.wait(timeout=min(self.poll_s, 0.05))
                if self._acks:
                    return self._acks.popleft()
                self._check_faults()
            now = time.monotonic()
            if now - start < min(self.lost_ok_s, self.poll_s):
                continue
            if now - last_poll >= self.poll_s:
                last_poll = now
                self.realtime(STATUS)
            waited = now - start
            fresh = self.status.count > polled_since and now - self.status.stamp < 2 * self.poll_s + 0.5
            if waited >= self.lost_ok_s and fresh and self.status.base_state == "Idle":
                self.lost_oks += 1
                logger.warning("grbl: acknowledgement lost (%d so far)", self.lost_oks)
                return "ok"
            if waited >= self.dead_s and self.status.count == polled_since:
                raise GrblError(
                    f"no reply from the controller for {self.dead_s:g} s", "link")

    # -- status -------------------------------------------------------------

    def query_status(self, timeout: float = 1.0) -> GrblStatus:
        """Ask for a status report and wait for it."""
        with self._cv:
            before = self.status.count
        self.realtime(STATUS)
        deadline = time.monotonic() + timeout
        with self._cv:
            while self.status.count == before:
                if self._dead:
                    raise GrblError(self._dead, "link")
                left = deadline - time.monotonic()
                if left <= 0:
                    raise GrblError("the controller did not answer a status request", "link")
                self._cv.wait(timeout=left)
        return self.status

    def wait_state(self, states: tuple[str, ...], timeout: float,
                   settle: int = 1, check: Callable[[], bool] | None = None) -> bool:
        """Poll until the machine reports one of ``states`` ``settle`` times
        in a row. False on timeout or when ``check()`` turns true."""
        deadline = time.monotonic() + timeout
        seen = 0
        while time.monotonic() < deadline:
            if check is not None and check():
                return False
            try:
                st = self.query_status(timeout=max(self.poll_s * 4, 1.0))
            except GrblError as exc:
                if exc.kind == "link" and self._dead:
                    raise
                continue
            if st.base_state in states:
                seen += 1
                if seen >= settle:
                    return True
            else:
                seen = 0
                if st.base_state == "Alarm" and "Alarm" not in states:
                    raise GrblError(f"controller alarm: {self._alarm or st.state}", "alarm")
            time.sleep(self.poll_s)
        return False

    def wait_idle(self, timeout: float = 600.0, check: Callable[[], bool] | None = None) -> bool:
        """Wait until the planner is empty: two ``Idle`` reports in a row (one
        can land between a line's ``ok`` and the start of its motion)."""
        return self.wait_state(("Idle",), timeout, settle=2, check=check)

    # -- lifecycle ----------------------------------------------------------

    @property
    def dead(self) -> bool:
        return self._dead is not None

    def close(self) -> None:
        self._closing = True
        try:
            self._port.close()
        except Exception:
            pass
        if self._reader is not threading.current_thread():
            self._reader.join(timeout=2.0)


def parse_settings(lines: list[str]) -> dict[int, float]:
    """``$$`` reply lines -> {number: value}."""
    out: dict[int, float] = {}
    for line in lines:
        m = _SETTING_RE.match(line.strip())
        if m:
            try:
                out[int(m.group(1))] = float(m.group(2))
            except ValueError:
                pass
    return out
