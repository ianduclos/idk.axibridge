"""Event bus: thread-side emit -> per-client asyncio queues -> SSE.

Progress and status flow one way (machine -> UI), so the transport is
Server-Sent Events, not WebSockets: EventSource reconnects automatically
(handy over Tailscale), proxies don't need upgrade support, and commands are
ordinary POSTs. Backends run in worker threads, so ``emit`` hops onto the
event loop with ``call_soon_threadsafe``.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, AsyncIterator, Callable, Iterator


#: pushed into every subscriber queue at shutdown — see EventBus.close.
_CLOSE = object()


class EventBus:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queues: set[asyncio.Queue] = set()
        self._closing = False

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Called once at app startup from inside the running loop. Clears the
        closing flag too: this is a module-level singleton, so a process that
        builds a second app after shutting the first down (the test suite does
        exactly that) must get a live bus back, not a permanently closed one."""
        self._loop = loop
        self._closing = False

    def emit(self, event: dict[str, Any]) -> None:
        """Thread-safe publish. Safe to call before startup (drops events)."""
        if self._loop is None:
            return
        event.setdefault("ts", time.time())
        self._loop.call_soon_threadsafe(self._fanout, event)

    def _fanout(self, event: dict[str, Any]) -> None:
        for q in list(self._queues):
            if q.qsize() > 500:  # slow client: drop oldest rather than grow
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(event)

    def close(self) -> None:
        """End every open stream. Called from the lifespan's shutdown side.

        An SSE response never finishes on its own, and uvicorn's graceful
        shutdown waits for open connections — so without this the server sat
        out its whole ``timeout_graceful_shutdown`` on every quit (measured:
        0.16 s with no client attached, 2.20 s with one). The browser always
        holds a stream open, so that cost was paid every single time. Waking
        the subscribers lets the responses end and shutdown finish promptly.
        """
        self._closing = True
        for q in list(self._queues):
            q.put_nowait(_CLOSE)

    def close_threadsafe(self) -> None:
        """:meth:`close` from outside the event loop (a signal handler)."""
        if self._loop is None:
            self.close()
            return
        try:
            self._loop.call_soon_threadsafe(self.close)
        except RuntimeError:  # loop already closed — nothing left to wake
            pass

    async def subscribe(self) -> AsyncIterator[str]:
        """Yields SSE-formatted frames, with a 15s heartbeat comment so idle
        connections survive proxies. Ends when :meth:`close` runs."""
        if self._closing:
            return
        q: asyncio.Queue = asyncio.Queue()
        self._queues.add(q)
        try:
            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if event is _CLOSE:
                    return
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            self._queues.discard(q)


bus = EventBus()


# -- generation progress over SSE ---------------------------------------------
#
# ``registry.report_progress`` is a no-op until a request installs a sink; this
# is the one sink, broadcasting ``{"type": "gen", "frac", "msg"}``. A request
# that carries an ``X-Axb-Task`` header (a bench task: ``benchTask`` in
# static/js/bench_host.js) gets its events tagged ``"task": <id>`` so the bench
# status bar follows its own task and Compose's generator bar ignores it.
# ``app.TaskTagMiddleware`` sets the tag; the contextvar survives the threadpool.

TASK_HEADER = "x-axb-task"
_TASK_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
progress_task: ContextVar[str | None] = ContextVar("axibridge_progress_task", default=None)


def clean_task_tag(value: str | None) -> str | None:
    """A header value as a task tag, or None when it is not a short plain id."""
    return value if value and _TASK_RE.match(value) else None


def progress_sink() -> Callable[[float, str], None]:
    """SSE sink for report_progress. The request itself blocks until done (the
    caller awaits it), so progress is a broadcast-only UI feed. Throttled here,
    not in the modules: they may call per inner-loop row."""
    last = {"t": 0.0, "frac": -1.0, "msg": ""}
    task = progress_task.get()

    def sink(frac: float | None, msg: str = "") -> None:
        now = time.monotonic()
        moved = (frac or 0.0) - last["frac"] if frac is not None else 0.0
        if msg == last["msg"] and now - last["t"] < 0.1 and moved < 0.02:
            return
        last.update(t=now, frac=-1.0 if frac is None else frac, msg=msg)
        value = None if frac is None else round(min(max(frac, 0.0), 1.0), 3)
        event: dict[str, Any] = {"type": "gen", "frac": value, "msg": msg}
        if task:
            event["task"] = task
        bus.emit(event)

    return sink


@contextmanager
def progress_feed() -> Iterator[None]:
    """Stream this request's report_progress calls as SSE ``gen`` events.
    Slow bench endpoints wrap their work in it (docs/MODULES.md, "Bench status bar")."""
    from .registry import progress_scope  # noqa: PLC0415 — registry imports the model; keep events light

    with progress_scope(progress_sink()):
        yield
