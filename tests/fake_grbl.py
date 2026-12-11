"""A fake serial port that speaks enough GRBL for the UUNA TEK backend tests.

Not a simulator of the machine: it answers the protocol (``ok``, ``error:n``,
status reports, hold, soft reset, alarm lock) and can misbehave on request
the ways the research says the real controller does (a lost ``ok``, a status
report glued to an ``ok``). Lines are processed by a worker thread with a
small delay, so "bytes sent but not yet acknowledged" is a real quantity.
"""

from __future__ import annotations

import queue
import re
import threading
import time


class FakeGrbl:
    def __init__(self, *, line_delay: float = 0.0, move_s: float = 0.0,
                 settings: dict[int, float] | None = None, version: str = "[VER:3.7 FluidNC v3.7.8:]",
                 wco: tuple[float, float, float] = (0.0, 0.0, 0.0), answer_settings: bool = True) -> None:
        self.line_delay = line_delay
        self.move_s = move_s
        self.settings = {130: 594.0, 131: 420.0, 132: 12.0, 110: 11000.0, 111: 11000.0,
                         112: 5000.0, 120: 1000.0, 121: 800.0, 122: 500.0, 11: 0.01, 20: 1.0,
                         **(settings or {})}
        self.version = version
        self.wco = wco
        self.answer_settings = answer_settings
        self.lines: list[str] = []          # every line received, in order
        self.realtime: list[bytes] = []
        self.pos = [0.0, 0.0, 0.0]          # machine coordinates
        self.hold = False
        self.alarm = False
        self.resets = 0
        self.closed = False
        self.drop_ok_for: set[int] = set()  # indexes into self.lines
        self.glue_status = False            # next status is glued to the next ok
        self.error_on: str | None = None    # substring -> error:20
        self.alarm_on: str | None = None    # substring -> ALARM:2
        self.die_on: str | None = None      # substring -> the port dies
        # $H: "ok" homes to home_pos (taking move_s), "error" answers error:5
        # (homing not enabled, as FluidNC without homing does), "alarm" fails
        # the cycle with ALARM:9. G28 always moves to machine zero.
        self.homing = "ok"
        self.home_pos = (0.0, 0.0, 0.0)
        self.pending = 0                    # bytes received, not yet answered
        self.max_pending = 0
        self._busy_until = 0.0
        self._buf = b""
        self._in: queue.Queue[str | None] = queue.Queue()
        self._out: queue.Queue[bytes] = queue.Queue()
        self._glued: str | None = None
        self._lock = threading.Lock()
        self._gen = 0
        self._worker = threading.Thread(target=self._work, daemon=True)
        self._worker.start()

    # -- pyserial surface --------------------------------------------------

    def write(self, data: bytes) -> int:
        if self.closed:
            raise OSError("port is closed")
        for byte in data:
            b = bytes([byte])
            if b in (b"?", b"!", b"~", b"\x18", b"\x85"):
                self._realtime(b)
            elif b == b"\n":
                line, self._buf = self._buf.decode("ascii").strip(), b""
                with self._lock:
                    self.pending += len(line) + 1
                    self.max_pending = max(self.max_pending, self.pending)
                self._in.put((self._gen, line))
            elif b != b"\r":
                self._buf += b
        return len(data)

    def readline(self) -> bytes:
        if self.closed:
            raise OSError("port is closed")
        try:
            return self._out.get(timeout=0.02)
        except queue.Empty:
            return b""

    def close(self) -> None:
        self.closed = True
        self._in.put(None)

    # -- behaviour ------------------------------------------------------------

    def state(self) -> str:
        if self.alarm:
            return "Alarm"
        if self.hold:
            return "Hold:0"
        return "Run" if time.monotonic() < self._busy_until else "Idle"

    def _status(self) -> str:
        w = [p - o for p, o in zip(self.pos, self.wco)]
        return ("<%s|WPos:%.3f,%.3f,%.3f|FS:0,0|WCO:%.3f,%.3f,%.3f>"
                % (self.state(), *w, *self.wco))

    def _emit(self, text: str) -> None:
        self._out.put(text.encode("ascii") + b"\r\n")

    def _realtime(self, b: bytes) -> None:
        self.realtime.append(b)
        if b == b"?":
            if self.glue_status:
                self.glue_status = False
                self._glued = self._status()
            else:
                self._emit(self._status())
        elif b == b"!":
            self.hold = True
        elif b == b"~":
            self.hold = False
        elif b == b"\x18":
            self.resets += 1
            self.hold = False
            self._busy_until = 0.0
            with self._lock:
                self._gen += 1            # lines queued before the reset are gone
                self.pending = 0
            self._emit("")
            self._emit("Grbl 3.7 [FluidNC v3.7.8 (wifi) '$' for help]")

    def _work(self) -> None:
        while True:
            item = self._in.get()
            if item is None:
                return
            gen, line = item
            if self.line_delay:
                time.sleep(self.line_delay)
            while self.hold and gen == self._gen and not self.closed:
                time.sleep(0.005)
            if gen != self._gen:
                continue
            index = len(self.lines)
            self.lines.append(line)
            with self._lock:
                self.pending = max(0, self.pending - len(line) - 1)
            reply = self._answer(line)
            if reply is None or index in self.drop_ok_for:
                continue
            if self._glued is not None and reply == "ok":
                reply, self._glued = self._glued + "ok", None
            self._emit(reply)

    def _answer(self, line: str) -> str | None:
        if self.die_on and self.die_on in line:
            self.closed = True
            return None
        if not line:
            return "ok"
        if line == "$X":
            self.alarm = False
            return "ok"
        if self.alarm:
            return "error:9"
        if self.alarm_on and self.alarm_on in line:
            self.alarm = True
            self._emit("ALARM:2")
            return None
        if self.error_on and self.error_on in line:
            return "error:20"
        if line == "$I":
            self._emit(self.version)
            self._emit("[OPT:PHS,35,255]")
            return "ok"
        if line == "$$":
            if not self.answer_settings:
                return "error:3"
            for num, val in sorted(self.settings.items()):
                self._emit(f"${num}={val:.3f}")
            return "ok"
        if line == "$H":
            if self.homing == "error":
                return "error:5"
            if self.homing == "alarm":
                self.alarm = True
                self._emit("ALARM:9")
                return None
            if self.move_s:
                time.sleep(self.move_s)   # GRBL answers $H when the cycle has ended
            self.pos = list(self.home_pos)
            return "ok"
        if "G28" in line:
            self.pos = [0.0, 0.0, 0.0]
            if self.move_s:
                self._busy_until = max(self._busy_until, time.monotonic()) + self.move_s
            return "ok"
        moved = False
        for axis, val in re.findall(r"([XYZ])(-?\d+(?:\.\d+)?)", line):
            i = "XYZ".index(axis)
            self.pos[i] = float(val) + self.wco[i]
            moved = True
        if moved and self.move_s:
            self._busy_until = max(self._busy_until, time.monotonic()) + self.move_s
        return "ok"
