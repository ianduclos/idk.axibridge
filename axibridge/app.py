"""FastAPI app factory: API router + static frontend + lifecycle wiring."""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import logbuf
from .api import router
from .linedraw_api import router as linedraw_router
from .events import TASK_HEADER, bus, clean_task_tag, progress_task
from .machine import manager
from .registry import load_builtin_modules

#: Frontend source — the files you edit. Also what gets served when there is
#: no build (see ``frontend_dir``).
STATIC_DIR = Path(__file__).parent / "static"
#: `npm run build` output (gitignored). Vite's config points here.
DIST_DIR = Path(__file__).parent / "static_dist"


def frontend_dir() -> Path:
    """Which frontend the server hands out. **This is the whole switch:**
    the BUILT output when it exists, the SOURCE when it does not.

    No env var and no third mode, deliberately. The fallback is what lets a
    machine with no Node toolchain (the Pi) serve the UI exactly as it did
    before there was a build step — the source is real, runnable ES modules,
    not an intermediate form.

    The trap it creates is worth knowing: a STALE `static_dist/` shadows your
    edits to `static/`, so "I changed the JS and nothing happened" means
    either re-run `npm run build` or delete the build. The startup log says
    which one is live, so the answer is always one line away.
    """
    return DIST_DIR if (DIST_DIR / "index.html").is_file() else STATIC_DIR


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # ring the logs for the in-app panel — from the LIFESPAN, not create_app:
    # uvicorn applies its dictConfig between the two, which would strip the
    # handler from its propagate=False loggers (uvicorn.error / .access).
    logbuf.install()
    bus.attach_loop(asyncio.get_running_loop())
    load_builtin_modules()
    # If an AxiDraw is plugged in, grab it right away (background thread —
    # serial connect blocks ~2 s). Tests and CI set AXIBRIDGE_NO_AUTOCONNECT
    # so the suite never touches real hardware.
    if not os.environ.get("AXIBRIDGE_NO_AUTOCONNECT"):
        threading.Thread(target=manager.auto_connect, name="axibridge-autoconnect",
                         daemon=True).start()
    from .session import session
    stop_recovery = asyncio.Event()

    async def recover_changed_projects():
        last = None
        while not stop_recovery.is_set():
            try:
                await asyncio.wait_for(stop_recovery.wait(), timeout=30)
            except asyncio.TimeoutError:
                status = session.recovery_status()
                token = (status["session_id"],status["revision"])
                if status["dirty"] and token != last:
                    try:
                        metadata = await asyncio.to_thread(session.checkpoint_recovery)
                        last = (metadata["id"],metadata["revision"])
                    except Exception:
                        logging.getLogger("axibridge").exception("recovery checkpoint failed")
    recovery_task = asyncio.create_task(recover_changed_projects())
    yield
    stop_recovery.set()
    await recovery_task
    if session.recovery_status()["dirty"]:
        try: await asyncio.to_thread(session.checkpoint_recovery)
        except Exception: logging.getLogger("axibridge").exception("shutdown recovery failed")
    bus.close()  # end the SSE streams so graceful shutdown doesn't wait them out
    from .linedraw.jobs import manager as linedraw_jobs
    linedraw_jobs.shutdown()
    from .mosca2.jobs import manager as mosca2_jobs
    mosca2_jobs.shutdown()
    from .gesture_studies_thumbs import thumbnails as gesture_study_thumbs
    gesture_study_thumbs.shutdown()
    manager.shutdown()


class _RevalidatedStatic(StaticFiles):
    """Static files with `Cache-Control: no-cache` — the browser revalidates
    every file on every load (cheap 304s when unchanged). Without this, a
    cached index.html can pair with freshly-fetched JS modules after a server
    update: the version mix throws at module scope and the whole UI goes
    blank. The server owns cache correctness.

    Still required after the Vite port (2026-08-07), for both modes: the
    source mode is unhashed and would cache forever, and the built mode
    hashes its assets but NOT index.html — a cached index pointing at a
    deleted hash is the same blank page by another route."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


class TaskTagMiddleware:
    """A bench task's id (`X-Axb-Task`, sent by `benchTask` in bench_host.js)
    into `events.progress_task` for the whole request, so the progress events
    it emits carry it. Plain ASGI, outermost: a contextvar set here is copied
    into every task and worker thread below it."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        raw = next((v for k, v in scope.get("headers", ()) if k == TASK_HEADER.encode()), b"")
        token = progress_task.set(clean_task_tag(raw.decode("latin-1")))
        try:
            await self.app(scope, receive, send)
        finally:
            progress_task.reset(token)


def create_app() -> FastAPI:
    app = FastAPI(title="axibridge", lifespan=_lifespan)
    @app.middleware("http")
    async def observe_persistent_edits(request, call_next):
        response = await call_next(request)
        if request.method in {"POST","PUT","PATCH","DELETE"} and response.status_code < 400:
            from .session import session
            session.recovery_status()
        return response

    @app.middleware("http")
    async def announce_project_edits(request, call_next):
        """Live sync: one {type: "project"} event per request that changed the
        project, emitted AFTER the handler returned so subscribers refetch the
        new state (Session._checkpoint runs before the mutation, so it cannot
        announce). Concurrent requests may each see the other's bump; that only
        costs a duplicate refetch, and every change still gets an event that
        carries its own request's origin. A handler that raises after its
        checkpoint still changed edit_rev, so the comparison runs in `finally`."""
        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return await call_next(request)
        from .session import session
        before = session.edit_rev
        try:
            return await call_next(request)
        finally:
            if session.edit_rev != before:
                bus.emit({"type": "project", "rev": session.edit_rev,
                          "origin": request.headers.get("x-axb-client")})

    app.add_middleware(TaskTagMiddleware)
    app.include_router(router)
    app.include_router(linedraw_router)
    served = frontend_dir()
    logging.getLogger("axibridge").info(
        "serving the %s frontend from %s",
        "BUILT" if served is DIST_DIR else "source", served)
    # html=True serves index.html at "/"; mounted last so /api wins.
    app.mount("/", _RevalidatedStatic(directory=served, html=True), name="static")
    return app
