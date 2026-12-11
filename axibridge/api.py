"""HTTP API. Commands are plain POSTs; live status flows out via SSE.

Handlers that touch the machine or run geometry are sync ``def`` — FastAPI
executes them in its thread pool, keeping the event loop free for SSE.
Errors become 409 (machine/state conflicts) or 400/404/422 (bad input).

The compose endpoints all read through ``session.resolved*`` — the single
resolve pipeline — so what this API serves the canvas is byte-for-byte what
the estimator times and the plotter draws.
"""

from __future__ import annotations

import io
import anyio
import json
import math
from collections import Counter
from functools import wraps
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path as FsPath
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, BeforeValidator, Field, model_validator

from . import calibration, compose, curvefit, depth_pro, gencache, logbuf, plot_handover, project_io, svg_io, system_fonts, trajectory
from .plot_handover import Handover, PlotHandover
from .assets import AssetStore, SEQUENCE_FRAME_RE, asset_store, safe_asset_name
from .fill_geometry import MAX_ANCHORS, MAX_RING_VERTICES
from .compose import PaperGuide, PlotOptions, Project
from .estimate import EstimatorConstants, MotionParams, plan_job
from .events import bus, progress_sink
from .machine import SoftLimits, manager
from .process import ProcessModule
from .registry import describe_modules, get_effect, get_source, progress_scope
from .render_work import RenderCancelled, checkpoint
from .session import RevisionConflict, _regen_coalesce_key, session
from .stores import Pen, pen_library, settings_store
from .gallery_api import router as gallery_router
from .gesture_studies_api import router as gesture_studies_router
from .synthesis_api import router as synthesis_router
from .mosca_api import router as mosca_router
from .mosca2_api import router as mosca2_router
from .module_library_api import router as module_library_router
from .module_library import record_module_use
from .tween import TweenParams

router = APIRouter(prefix="/api")
router.include_router(gallery_router)
router.include_router(gesture_studies_router)
router.include_router(synthesis_router)
router.include_router(mosca_router)
router.include_router(mosca2_router)
router.include_router(module_library_router)

def _preview_render(handler):
    """Cancel only read-only UI work; plotting and mutations stay atomic.

    Register before taking the session lock so a queued edit can cancel a
    queued reader too. Keep metadata and geometry from the same snapshot.
    """
    @wraps(handler)
    def wrapped(*args, **kwargs):
        try:
            with session.render_work.scope(), session._lock:
                checkpoint()
                result = handler(*args, **kwargs)
                checkpoint()
                return result
        except RenderCancelled:
            raise HTTPException(409, detail={
                "code": "render_cancelled", "message": "Drawing update superseded",
            }) from None
    return wrapped


# Homebrew's two install prefixes (Apple Silicon, Intel) — checked when
# shutil.which comes back empty. THE BUG (2026-08-11, Ian's bench check):
# Finder launches the app bundle with a bare login-shell PATH that never
# sourced .zshrc/.zprofile, so `which ffmpeg` fails even with ffmpeg genuinely
# brew-installed — the app said "no ffmpeg" on a machine that had it. A
# Terminal-launched dev server doesn't hit this (its shell already sourced
# brew's PATH export), which is why it's easy to miss in normal testing.
_FFMPEG_WELL_KNOWN: tuple[str, ...] = ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg")


def _find_ffmpeg() -> str | None:
    """Resolve an ffmpeg binary: PATH first, then the well-known Homebrew
    locations above. Returns the resolved path (never just a bool) so the
    one caller that actually shells out (export_animation_mp4) uses the
    exact binary this function found, rather than re-deriving it and
    risking the two disagreeing."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in _FFMPEG_WELL_KNOWN:
        path = FsPath(candidate)
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


def _fail(exc: Exception, code: int = 409) -> HTTPException:
    return HTTPException(status_code=code, detail=str(exc))


def _project_payload() -> dict[str, Any]:
    with session._lock:
        return {**session.project.model_dump(exclude={"staging": {"__all__": {"snapshot"}}}), **session.recovery_status(), "edit_rev": session.edit_rev}


def _consts() -> EstimatorConstants:
    return EstimatorConstants(**settings_store.settings.model_dump())


def _estimate_plot(doc, params):
    if manager.active_id == "native":
        from .native_estimate import estimate_native_job
        origin = manager.active.origin_offset() if manager.active.connected else (0.0, 0.0)
        return estimate_native_job(doc, params, origin=origin)
    own = manager.active.estimate(doc, params)
    if own is not None:
        return own
    raw = params.model_dump()
    motion = MotionParams(**{k: v for k, v in raw.items() if k in MotionParams.model_fields})
    return plan_job(doc, motion, consts=_consts())


def _estimator_note():
    if manager.active_id == "native":
        return "Native motion estimate; USB/host overhead and manual pauses add time."
    return "Approximate motion estimate; actual backend timing may differ."


# -- state / events ----------------------------------------------------------


@router.get("/state")
def get_state() -> dict[str, Any]:
    """Full snapshot — the frontend hydrates from this on (re)connect."""
    return {
        "machine": manager.status(),
        "backends": manager.describe_backends(),
        "modules": describe_modules(),
        "project": _project_payload(),
        "pens": [p.model_dump() for p in pen_library.all()],
        "settings": settings_store.settings.model_dump(),
        "project_dir": session.project_dir,
        "assets": asset_store.info(),
        "fonts": _fonts_payload(),
        # the open project's bed (Project.bed; 300 x 218 unless set_bed changed it)
        "bed": session.project.bed.model_dump(),
        # a machine-level install (ffmpeg), not a Python dependency — the render
        # popup's MP4 export button disables itself with this as its reason when
        # false. _find_ffmpeg() (not a bare shutil.which) so a Finder-launched
        # app bundle with no brew PATH still reports true when ffmpeg is
        # genuinely installed at a well-known Homebrew location.
        "ffmpeg_available": _find_ffmpeg() is not None,
        # schemas the frontend renders forms from (same mechanism as modules)
        "schemas": {
            "plot_options": PlotOptions.model_json_schema(),
            "pen": Pen.model_json_schema(),
            "settings": settings_store.settings.model_json_schema(),
            "tween": TweenParams.model_json_schema(),
        },
    }


@router.post("/server/restart")
def restart_server(body: dict[str, Any] | None = None) -> dict[str, str]:
    """Re-exec the server process in place: same interpreter, same CLI args,
    same environment — picks up code changes without touching the launcher.
    The open project lives in memory only, so unsaved changes are lost (the
    UI warns). Python fds are close-on-exec (PEP 446): the serial port and
    the listening socket release across the exec, and uvicorn's SO_REUSEADDR
    lets the new process rebind immediately."""
    if manager.job_state != "idle":
        raise HTTPException(status_code=409, detail="stop the current job before restarting")

    if session.recovery_status()["dirty"]:
        if not (body or {}).get("continue_with_recovery"):
            raise HTTPException(409, "unsaved work: explicitly continue with recovery before restarting")
        _recovery_checkpoint()

    def _restart() -> None:
        time.sleep(0.5)  # let this response reach the browser first
        # No edit may slip between the final checkpoint and exec. The first
        # checkpoint above lets the HTTP caller receive any write failure.
        with session._recovery_write_lock, session._lock:
            if session.recovery_status()["dirty"]:
                if not (body or {}).get("continue_with_recovery"):
                    session._recovery_error = "Restart canceled: new unsaved work needs explicit continuation"
                    return
                try: _recovery_checkpoint()
                except Exception: return
            if manager.job_state != "idle": return
            try: manager.shutdown()
            except Exception: pass
            os.execv(sys.executable, [sys.executable, "-m", "axibridge", *sys.argv[1:]])

    threading.Thread(target=_restart, name="axibridge-restart", daemon=True).start()
    return {"restarting": "now"}


@router.get("/logs")
def get_logs(after: int = Query(default=0, ge=0)) -> dict[str, Any]:
    """Server log ring (last ~500 records) — the Settings tab's log panel;
    the app-shell window has no terminal. ``after`` is the last-seen entry id
    (cheap incremental polling)."""
    return {"entries": logbuf.entries(after)}


@router.get("/events")
async def events() -> StreamingResponse:
    return StreamingResponse(
        bus.subscribe(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# -- connection / machine (the execution column — unchanged from v1) -----------


@router.get("/ports")
def list_ports() -> list[dict[str, str]]:
    from serial.tools import list_ports as lp

    return [{"device": p.device, "description": p.description or ""} for p in lp.comports()]


class SelectBackendBody(BaseModel):
    backend: str
    #: the web app connects an AxiDraw found on USB as soon as the native
    #: backend is picked; the native app's plot surface sends False, so
    #: connecting stays a second, visible step there
    connect: bool = True


@router.post("/backend/select")
def select_backend(body: SelectBackendBody) -> dict[str, Any]:
    try:
        manager.select_backend(body.backend)
    except (KeyError, RuntimeError) as e:
        raise _fail(e)
    if body.connect and body.backend in ("native", "uunatek") and not manager.active.connected:
        # machine present? grab it right away — that machine only, never a switch away
        manager.auto_connect(only=body.backend)
    return manager.status()


class ConnectBody(BaseModel):
    port: str | None = None


@router.post("/connect")
def connect(body: ConnectBody) -> dict[str, Any]:
    try:
        return manager.connect(body.port)
    except Exception as e:
        raise _fail(e)


@router.post("/disconnect")
def disconnect() -> dict[str, Any]:
    try:
        manager.disconnect()
    except RuntimeError as e:
        raise _fail(e)
    return manager.status()


class PenBody(BaseModel):
    down: bool


@router.post("/machine/pen")
def machine_pen(body: PenBody) -> dict[str, Any]:
    try:
        manager.pen(body.down, session.params_for(manager.active_id))
    except (RuntimeError, NotImplementedError) as e:
        raise _fail(e)
    return manager.status()


class JogBody(BaseModel):
    dx: float = 0
    dy: float = 0


@router.post("/machine/jog")
def jog(body: JogBody) -> dict[str, Any]:
    try:
        pos = manager.jog(body.dx, body.dy, session.params_for(manager.active_id))
    except (RuntimeError, NotImplementedError) as e:
        raise _fail(e)
    return {"position": list(pos)}


class GotoBody(BaseModel):
    x: float
    y: float


@router.post("/machine/goto")
def goto(body: GotoBody) -> dict[str, Any]:
    try:
        pos = manager.goto(body.x, body.y, session.params_for(manager.active_id))
    except (RuntimeError, NotImplementedError) as e:
        raise _fail(e)
    return {"position": list(pos)}


class OriginBody(BaseModel):
    x: float = 0.0
    y: float = 0.0


@router.post("/machine/origin")
def set_origin(body: OriginBody | None = None) -> dict[str, Any]:
    """Declare the current carriage position to be design point (x, y) —
    (0,0) re-zeroes; the paper-guide corner binds the frame to the sheet."""
    b = body or OriginBody()
    try:
        manager.set_origin(b.x, b.y)
    except (RuntimeError, NotImplementedError) as e:
        raise _fail(e)
    return manager.status()


@router.post("/machine/mechanical_home")
def mechanical_home() -> dict[str, Any]:
    """Run the active machine's homing (UUNA TEK, when its ``home_command``
    is not ``off``): pen up, ``$H`` or ``G90 G28``, wait for Idle, position
    re-read; a custom origin is cleared. Blocks until homed (minutes at most)."""
    try:
        info = manager.mechanical_home(session.params_for(manager.active_id))
    except (RuntimeError, NotImplementedError) as e:
        raise _fail(e)
    return {**manager.status(), "home": info}


class RawBody(BaseModel):
    command: str
    expect_reply: bool = True


@router.post("/machine/raw")
def raw(body: RawBody) -> dict[str, str]:
    """The trapdoor endpoint. Bypasses planner and soft limits by design."""
    try:
        reply = manager.raw(body.command, body.expect_reply)
    except (RuntimeError, NotImplementedError) as e:
        raise _fail(e)
    return {"reply": reply}


@router.post("/machine/block")
def block() -> dict[str, bool]:
    """Wait until the machine's motion queue drains — the raw-EBB companion."""
    try:
        manager.block()
    except (RuntimeError, NotImplementedError) as e:
        raise _fail(e)
    return {"ok": True}


@router.get("/limits")
def get_limits() -> SoftLimits:
    return manager.limits


@router.put("/limits")
def put_limits(limits: SoftLimits) -> SoftLimits:
    manager.limits = limits
    manager.persist_limits()  # survives restarts, per physical machine
    return limits


# -- layers --------------------------------------------------------------------


class GenerateBody(BaseModel):
    module: str
    params: dict[str, Any] = Field(default_factory=dict)


#: the shared SSE progress sink (events.progress_sink): tags a bench task's events
_gen_progress_sink = progress_sink


#: live-preview responses cap their point count; the wire and the canvas both
#: stay light, and the real layer (created on "Convert to layer") is exact.
_PREVIEW_MAX_PTS = 60_000


@router.post("/generators/preview")
def preview_generator(body: GenerateBody) -> dict[str, Any]:
    """Run a generator WITHOUT touching the project: no layer, no undo
    checkpoint, no lock — safe to call on every (debounced) slider move.
    Feeds the dashed preview overlay; progress streams like a real generate."""
    try:
        src = get_source(body.module)
    except KeyError as e:
        raise _fail(e, 404)
    try:
        with progress_scope(_gen_progress_sink()):
            # runs outside the session lock (a debounced slider hits this on
            # every move) — gencache has its own lock, so this is safe.
            doc = gencache.generate_cached(src, body.params,
                                           bed=compose.project_bed(session.project))
    except Exception as e:
        raise _fail(e, 400)
    paths = [p for layer in doc.layers for p in layer.paths]
    result = {**_preview_payload(paths), "width": doc.width, "height": doc.height}
    if len(doc.layers) > 1:
        # a source that draws several inks (Gesture Studies' chorus): which
        # consecutive run of `lines` each is, so a preview can colour them
        result["layers"] = [{"name": layer.name, "color": layer.color, "paths": len(layer.paths)}
                            for layer in doc.layers]
    styles = getattr(src, "preview_styles", None)
    if styles is not None and (runs := styles(doc)):
        # a source that knows each path's ink (Gesture Studies): runs of
        # consecutive `lines` with their colour and pen width
        result["styles"] = runs
    extra = getattr(src, "preview_extra", None)
    if extra is not None and (more := extra(doc)):
        # anything else the source reports beside its preview (Gesture
        # Studies: what each measuring device read, which layer is Measure)
        result.update({k: v for k, v in more.items() if k not in result})
    if isinstance(src, ProcessModule):
        params = src.Params(**body.params)
        run = src.trajectory(params)
        turn = min(int(getattr(params, src.time_axis)), len(run.steps) - 1)
        if turn >= 0:
            metadata = run.metadata[turn] if run.metadata else {}
            result["process"] = {
                **metadata, "turn": turn,
                "telemetry": run.telemetry[turn],
            }
    return result


def _preview_payload(paths: list[Any]) -> dict[str, Any]:
    lines = [[(round(x, 2), round(y, 2)) for x, y in p.points] for p in paths]
    total = sum(len(line) for line in lines)
    stride = -(-total // _PREVIEW_MAX_PTS)  # ceil
    if stride > 1:
        lines = [
            line[::stride] + (line[-1:] if (len(line) - 1) % stride else [])
            for line in lines
        ]
    return {"lines": lines, "points": total, "decimated": stride > 1}


class EffectsPreviewBody(BaseModel):
    effects: list[dict[str, Any]]


@router.post("/layers/{layer_id}/effects/preview")
@_preview_render
def preview_layer_effects(layer_id: str, body: EffectsPreviewBody) -> dict[str, Any]:
    """Shape one layer with a candidate effect stack, read-only — the live
    preview for effect-param drags. Output is paper-space (post transform +
    effects, pre occlusion), so the overlay needs no client transform."""
    try:
        with progress_scope(_gen_progress_sink()):
            paths = session.preview_layer_effects(layer_id, body.effects)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    return _preview_payload(paths)


@router.post("/layers/generate")
def add_generated_layer(body: GenerateBody) -> dict[str, Any]:
    try:
        with progress_scope(_gen_progress_sink()):
            layer = session.add_generated_layer(body.module, body.params)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    record_module_use("source", body.module)
    return layer.model_dump()


class LineartStackBody(BaseModel):
    image: str = Field(..., min_length=1)
    flavor: Literal["faithful", "artistic"]
    rotate: Literal[0, 90, 180, 270] = 0
    width: float = Field(default=150.0, ge=10, le=400)


@router.post("/layers/lineart_stack")
def add_lineart_stack(body: LineartStackBody) -> dict[str, Any]:
    """One-click lineart v2 stack (session.add_lineart_stack): same
    progress-scope + error-mapping shape as add_generated_layer above, since
    it's the same "run a generator, add a layer" primitive repeated per
    preset in the chosen flavor."""
    try:
        with progress_scope(_gen_progress_sink()):
            layers = session.add_lineart_stack(body.image, body.flavor, body.rotate, body.width)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    for module_id in {layer.source.generator for layer in layers if layer.source.generator}:
        record_module_use("source", module_id)
    return {"layers": [layer.model_dump() for layer in layers]}


class SeparationPlate(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    #: None = use the stack's base generator (the ordinary case)
    generator: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    pen_id: str | None = None


class SeparateBody(BaseModel):
    module: str
    params: dict[str, Any] = Field(default_factory=dict)
    plates: list[SeparationPlate] = Field(..., min_length=1, max_length=8)
    misregistration_mm: float = Field(default=0.0, ge=0.0, le=3.0)
    seed: int = Field(default=0, ge=0, le=9999)


@router.post("/layers/separate")
def add_separation_stack(body: SeparateBody) -> dict[str, Any]:
    """Separate an image into plates, one layer per plate
    (session.add_separation_stack) — same progress-scope and error-mapping
    shape as the lineart stack above, since it is the same "run a generator,
    add a layer" primitive repeated per plate.

    ``plates[].params`` is an open dict by design: it is merged over the base
    params and then validated by the target generator's own Pydantic model
    before anything is created, which is the trust boundary /layers/generate
    already sits on. The checks that can't be expressed statically — this
    generator has no channel; that plate names an unknown generator — live in
    the session and come back as 400/404."""
    try:
        with progress_scope(_gen_progress_sink()):
            layers = session.add_separation_stack(
                body.module,
                body.params,
                [plate.model_dump() for plate in body.plates],
                body.misregistration_mm,
                body.seed,
            )
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    for module_id in {layer.source.generator for layer in layers if layer.source.generator}:
        record_module_use("source", module_id)
    return {"layers": [layer.model_dump() for layer in layers]}


@router.post("/layers/upload")
async def upload_svg_layers(file: UploadFile, quantization_mm: float = 0.1) -> dict[str, Any]:
    text = (await file.read()).decode("utf-8", errors="replace")
    try:
        created = session.add_svg_layers(text, file.filename or "upload.svg", quantization_mm)
    except Exception as e:
        raise _fail(e, 400)
    return {"layers": [layer.model_dump() for layer in created]}


def _asset_project_token():
    with session._lock:
        return session.recovery_status()["session_id"]


def _check_asset_project(token):
    # Caller holds Session._lock, as does project replacement.
    if session.recovery_status()["session_id"] != token:
        raise HTTPException(status_code=409, detail="project changed while processing assets")


@router.post("/assets")
async def upload_asset(file: UploadFile) -> dict[str, Any]:
    """Image asset (PNG/JPEG depth map). Stored with the project; effects
    reference it by name."""
    token = _asset_project_token()
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="empty file")
    probe = AssetStore()
    name = probe.put(file.filename or "asset.png", data)
    try:
        probe.grayscale(name)  # validate without replacing an existing asset
    except Exception as e:
        raise _fail(e, 400)
    with session._lock:
        _check_asset_project(token)
        asset_store.put(name, data)
        return {"name": name, "assets": asset_store.info()}


@router.post("/assets/font")
async def upload_font_asset(file: UploadFile) -> dict[str, Any]:
    """A dropped-in font file (TTF/OTF/TTC) — same store as images, but
    validated via fontTools instead of PIL. Referenced by name from
    text_fill.py's `font` param, same as an image asset is from `image`."""
    token = _asset_project_token()
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="empty file")
    probe = AssetStore()
    name = probe.put(file.filename or "font.ttf", data)
    if probe.font_label(name) is None:
        raise HTTPException(status_code=400, detail="not a valid font file")
    with session._lock:
        _check_asset_project(token)
        asset_store.put(name, data)
        return {"name": name, "fonts": _fonts_payload()}


class DepthProAssetBody(BaseModel):
    image: str = Field(..., min_length=1)
    frame: float = Field(default=0.0, ge=0.0, le=1.0)
    near_white: bool = True


@router.get("/assets/depth-pro/status")
def depth_pro_asset_status() -> dict[str, Any]:
    return depth_pro.status()


@router.post("/assets/depth-pro")
def create_depth_pro_asset(body: DepthProAssetBody) -> dict[str, Any]:
    with session._lock:
        token = _asset_project_token()
        source = asset_store.resolve_frame(body.image, body.frame)
        data = asset_store.get(source)
    if data is None:
        raise HTTPException(status_code=404, detail=f"no asset named {body.image!r}")
    name = depth_pro.depth_asset_name(body.image, body.frame)
    try:
        png = depth_pro.depth_png_from_image(data, source, near_white=body.near_white)
        probe = AssetStore()
        probe.grayscale(probe.put(name, png))
    except depth_pro.DepthProUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise _fail(e, 400)
    with session._lock:
        _check_asset_project(token)
        stored = asset_store.put(name, png)
    return {
        "name": stored,
        "source": body.image,
        "frame": body.frame,
        "assets": asset_store.info(),
    }


#: video containers the sequence importer decodes (single-file uploads);
#: multiple files are always treated as an ordered image sequence.
_VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
_MAX_SEQUENCE_FRAMES = 240


def _even_indices(total: int, n: int) -> list[int]:
    """``n`` indices spread evenly across ``range(total)``, both ends inclusive.
    Fewer than ``n`` available -> take them all; ``n<=1`` -> just the first."""
    if total <= 0:
        return []
    if n >= total:
        return list(range(total))
    if n <= 1:
        return [0]
    return [round(i * (total - 1) / (n - 1)) for i in range(n)]


def _select_indices(
    total: int, frames: int | None, start: int, every: int | None,
    max_frames: int | None = None,
) -> list[int]:
    """Which source indices survive the import controls (shared by the video
    and multi-image paths). Drop the first ``start`` items; ``every`` picks
    every Nth of the remainder (capped at ``frames`` when set), otherwise
    ``frames`` are spread evenly across the remainder. If ``frames`` is omitted,
    every source frame is kept up to the global sequence cap.

    ``total == 1`` (a single-image "sequence") passes through untouched; the
    "fewer than 2" guard only fires when the controls drop a genuinely
    multi-frame source below two frames."""
    if total > 1 and total - start < 2:
        raise HTTPException(status_code=400, detail="start leaves fewer than 2 frames")
    start = min(start, max(total - 1, 0))  # a lone remaining frame still resolves
    if every is not None:
        idxs = list(range(start, total, every))
        idxs = idxs[:frames] if frames is not None else idxs
    else:
        n = frames if frames is not None else total - start
        idxs = [start + i for i in _even_indices(total - start, n)]
    cap = _MAX_SEQUENCE_FRAMES if max_frames is None else max_frames
    if frames is None and cap is not None and len(idxs) > cap:
        idxs = [idxs[i] for i in _even_indices(len(idxs), cap)]
    return idxs


def _reencode_jpeg(img: Any) -> bytes:
    """Downscale a PIL image to <=1024 px on its long edge and re-encode as
    JPEG quality 85 (sequences hold many frames — keep each one light; depth /
    grayscale sampling doesn't miss the discarded alpha or chroma)."""
    from PIL import Image

    w, h = img.size
    long_edge = max(w, h)
    if long_edge > 1024:
        s = 1024 / long_edge
        img = img.resize((max(round(w * s), 1), max(round(h * s), 1)), Image.LANCZOS)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _extract_video_frames(
    data: bytes, suffix: str, frames: int | None, start: int, every: int | None,
    sink: Any = None,
) -> list[bytes]:
    """Decode the selected frames (see :func:`_select_indices`) to JPEG bytes,
    applying selection BEFORE re-encoding so dropped frames are never encoded.
    imageio + imageio-ffmpeg, imported lazily to keep server start fast; ffmpeg
    reads from a real path, so the upload is spooled to a temp file first.

    ``sink`` (the SSE progress sink) reports the decode as an asymptotic 0..0.5
    (total frame count is unknown mid-stream) and the re-encode as 0.5..1.0."""
    import imageio.v3 as iio  # lazy: pulls in the bundled static ffmpeg
    from PIL import Image

    def _report(frac: float, msg: str) -> None:
        if sink is not None:
            sink(frac, msg)

    with tempfile.NamedTemporaryFile(suffix=suffix or ".mp4", delete=False) as tf:
        tf.write(data)
        path = tf.name
    try:
        # tiny clips: read every frame, then subsample. (Large videos would be
        # heavy here — acceptable for hand-authored sequence sources.)
        decoded: list[Any] = []
        for i, frame in enumerate(iio.imiter(path, plugin="FFMPEG")):
            decoded.append(frame)
            if i % 5 == 0:  # total unknown mid-stream: asymptotic fraction
                _report(min(0.5, i / (i + 40.0)), f"decoding video · {i} frames")
        if not decoded:
            raise ValueError("no frames decoded from video")
        idxs = _select_indices(len(decoded), frames, start, every)
        n = len(idxs)
        out: list[bytes] = []
        for i, idx in enumerate(idxs):
            out.append(_reencode_jpeg(Image.fromarray(decoded[idx])))
            _report(0.5 + 0.5 * (i + 1) / n, f"encoding frame {i + 1}/{n}")
        return out
    finally:
        os.unlink(path)


@router.post("/assets/sequence")
async def upload_sequence(
    files: list[UploadFile],
    frames: int | None = Form(default=None, ge=1, le=_MAX_SEQUENCE_FRAMES),
    start: int = Form(default=0, ge=0, le=100000),
    every: int | None = Form(default=None, ge=1, le=1000),
) -> dict[str, Any]:
    """Import a frame sequence: EITHER several image files (ordered by filename)
    OR one video file. ``frames`` is an optional max frame count (bound 1..240);
    when omitted, every source frame is imported up to the sequence cap.
    ``start`` drops the first N source frames; ``every`` takes every Nth of the
    remainder. Frames are stored as plain assets ``<stem>#0000.jpg`` …; image
    consumers pick one via a normalized ``frame`` param. Returns the ``<stem>#``
    prefix + frame count."""
    from PIL import Image, ImageOps  # lazy, like the single-asset upload probe

    token = _asset_project_token()
    if not files:
        raise HTTPException(status_code=400, detail="no files")
    sink = _gen_progress_sink()  # import progress rides the same SSE feed
    first = files[0]
    ext = FsPath(first.filename or "clip").suffix.lower()
    # name the sequence from the first upload's stem, stripping a trailing frame
    # number ("frame_0001" -> "frame") so the prefix reads cleanly; keep the
    # whole stem if stripping would empty it (e.g. a purely numeric name).
    raw_stem = FsPath(first.filename or "clip").stem
    base = raw_stem.rstrip("0123456789").rstrip("-_. ") or raw_stem
    stem = safe_asset_name(base) or "clip"

    if len(files) == 1 and ext in _VIDEO_EXTS:
        try:
            jpegs = _extract_video_frames(await first.read(), ext, frames, start, every, sink)
        except HTTPException:
            raise  # a selection error (e.g. start leaves fewer than 2 frames)
        except Exception as e:
            raise _fail(e, 400)
    else:
        blobs = [b for f in sorted(files, key=lambda f: f.filename or "")
                 if (b := await f.read())]
        if not blobs:
            raise HTTPException(status_code=400, detail="no image data")
        # bound the count exactly like the video path (1..240) before selecting
        n = min(_MAX_SEQUENCE_FRAMES, frames) if frames else frames
        blobs = [blobs[i] for i in _select_indices(len(blobs), n, start, every)]
        try:
            jpegs = []
            total = len(blobs)
            for i, b in enumerate(blobs):
                jpegs.append(
                    _reencode_jpeg(ImageOps.exif_transpose(Image.open(io.BytesIO(b)))))
                sink((i + 1) / total, f"frame {i + 1}/{total}")
        except Exception as e:
            raise _fail(e, 400)

    prefix = f"{stem}#"
    try:
        probe = AssetStore()
        probe.grayscale(probe.put(f"{prefix}0000.jpg", jpegs[0]))
    except Exception as e:
        raise _fail(e, 400)
    # collision: a re-import replaces the sequence wholesale — drop the old
    # frames of this prefix first so a shorter clip leaves no stale tail frames.
    with session._lock:
        _check_asset_project(token)
        kept = {k: v for k, v in asset_store.all().items()
                if not (k.startswith(prefix) and SEQUENCE_FRAME_RE.match(k))}
        kept.update({f"{prefix}{i:04d}.jpg": jpg for i, jpg in enumerate(jpegs)})
        asset_store.replace_all(kept)
    sink(1.0, "")  # done — clears the progress bar
    return {"name": prefix, "frames": len(jpegs), "assets": asset_store.info()}


@router.get("/assets")
def list_assets() -> dict[str, Any]:
    return {"assets": asset_store.info()}


def _fonts_payload() -> list[dict[str, str]]:
    """Bundled + system-discovered + uploaded fonts for `format: "font"`
    picker fields (text_fill.py's `font` param). One generic lookup
    regardless of how many source modules bundle a font — see
    system_fonts.register_bundled — or how a font got onto the machine."""
    fonts = [{"id": f.id, "label": f.label, "source": f.source}
            for f in system_fonts.catalogue()]
    fonts += [{"id": name, "label": label, "source": "uploaded"}
             for name, label in asset_store.font_names()]
    return fonts


@router.get("/fonts")
def list_fonts() -> dict[str, Any]:
    return {"fonts": _fonts_payload()}


def _asset_param_fields(schema: dict[str, Any]) -> list[str]:
    """Field names in a module's Params JSON Schema that hold an asset-store
    reference — ``format == "asset"`` (images) or ``"font"`` (a font may
    name an uploaded asset OR a bundled/system id that was never in the
    store at all; harmless either way, ``clear_assets`` only ever deletes
    actual store keys) — possibly nested in an ``anyOf`` for an optional
    field. Mirrors the frontend's own detection (compose.js / forms.js), so
    any current or future asset-backed module is covered without
    hardcoding field names like ``image``."""
    fields = []
    for name, spec in (schema.get("properties") or {}).items():
        fmt = spec.get("format") or next(
            (a.get("format") for a in spec.get("anyOf", []) if a.get("format")), None)
        if fmt in ("asset", "font"):
            fields.append(name)
    return fields


def _referenced_asset_names() -> set[str]:
    """Every asset/sequence-prefix name referenced by any layer's source or
    effect-step params, across the whole project. Region layers are plain
    ``CanvasLayer``s with a source + effect stack like any other layer, so
    iterating ``session.project.layers`` covers them too."""
    referenced: set[str] = set()

    def _collect(module_id: str | None, params: dict[str, Any] | None, lookup: Any) -> None:
        if not module_id or not params:
            return
        try:
            module = lookup(module_id)
        except Exception:
            return  # unknown module id (e.g. stale/renamed) — nothing to keep for it
        for field in _asset_param_fields(module.Params.model_json_schema()):
            value = params.get(field)
            if isinstance(value, str) and value:
                referenced.add(value)

    for layer in session.project.layers:
        _collect(layer.source.generator, layer.source.params, get_source)
        for step in layer.effects:
            _collect(step.effect, step.params, get_effect)
    return referenced


def _expand_sequence_frames(names: set[str]) -> set[str]:
    """A referenced name may be a sequence prefix (e.g. ``clip#``), which is
    never itself a stored key — expand it to every concrete frame key so the
    whole clip survives a clear, not just whichever frame a param happened to
    freeze. Plain names pass through unchanged."""
    keep: set[str] = set()
    for name in names:
        frames = asset_store.sequence_frames(name)
        keep.update(frames) if frames else keep.add(name)
    return keep


@router.delete("/assets")
def clear_assets(force: bool = Query(default=False)) -> dict[str, Any]:
    """Drop assets from the in-memory store so a long session doesn't grow it
    unboundedly. Mutates only the asset store (no undo checkpoint — assets
    aren't part of the project's undo history).

    Default: removes only assets no layer currently references (a sequence
    clip is kept whole if any frame is referenced). ``force=true`` removes
    everything, including referenced assets — the next regenerate/resolve of
    a layer that depended on one raises "no asset named ..." until it's
    re-picked."""
    with session._lock:
        current = asset_store.all()
        if force:
            removed = sorted(current)
            asset_store.replace_all({})
            return {"removed": removed, "kept": []}
        keep = _expand_sequence_frames(_referenced_asset_names())
        kept = {name: data for name, data in current.items() if name in keep}
        removed = sorted(set(current) - keep)
        asset_store.replace_all(kept)
        return {"removed": removed, "kept": sorted(kept)}


@router.get("/assets/{name}")
def get_asset(
    name: str, frame: float | None = Query(default=None, ge=0.0, le=1.0)
) -> Response:
    """Raw image bytes — the canvas's show-map overlay reads this. For a
    sequence prefix, ``frame`` (0..1) picks the frame the overlay should show
    (the same mapping the generators use); without it a prefix serves its
    first frame."""
    if frame is not None:
        name = asset_store.resolve_frame(name, frame)
    data = asset_store.get(name)
    if data is None:
        raise HTTPException(status_code=404, detail=f"no asset named {name!r}")
    media = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    return Response(content=data, media_type=media)


@router.patch("/layers/{layer_id}")
def patch_layer(layer_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    try:
        # Cancellation must precede lock acquisition, including this accounting
        # snapshot around the normal mutation pipeline.
        with session.render_work.mutation(), session._lock:
            before = session.project.layer(layer_id)
            # Match settings as a multiset: reorder, removal and enable toggles
            # do not masquerade as applying a tool. Identical copies still count.
            # The old steps are compared as they would be kept now, so state a
            # module completes on its own (pinning a legacy Hand step while
            # another step is edited) is not a use either.
            old = Counter((step["effect"], json.dumps(step["params"], sort_keys=True))
                          for step in session._completed_effects(list(before.effects), before.effects))
            updated = session.update_layer(layer_id, patch)
            new = Counter((step.effect, json.dumps(step.params, sort_keys=True))
                          for step in updated.effects)
            used = {module_id for module_id, _ in (new - old)}
            payload = updated.model_dump()
        for module_id in used:
            record_module_use("effect", module_id)
        return payload
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 422)


class RegenerateBody(BaseModel):
    params: dict[str, Any] | None = None
    #: latched live-edit: consecutive regenerates of one layer share one undo
    #: entry. ``True`` folds every coalesced regenerate of the layer; a short
    #: string token folds only regenerates carrying the same token (the pen
    #: sends a fresh one per drag, so each drag is its own undo step).
    coalesce: bool | Annotated[str, Field(min_length=1, max_length=64)] = False
    expected_revision: int | None = Field(default=None, ge=0, strict=True)


@router.post("/layers/{layer_id}/regenerate")
def regenerate_layer(layer_id: str, body: RegenerateBody) -> dict[str, Any]:
    try:
        with progress_scope(_gen_progress_sink()):
            with session.render_work.mutation(), session._lock:
                key = _regen_coalesce_key(layer_id, body.coalesce)
                continuing = key is not None and session._coalesce_key == key
                layer = session.regenerate_layer(layer_id, body.params, coalesce=body.coalesce, expected_revision=body.expected_revision)
                module_id = layer.source.generator
                payload = layer.model_dump()
            if not continuing:
                record_module_use("source", module_id)
            return payload
    except RevisionConflict as e:
        raise _fail(e, 409)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)


class ShapeOpBody(BaseModel):
    op: dict[str, Any]


@router.post("/layers/{layer_id}/shape_op")
def append_shape_op(layer_id: str, body: ShapeOpBody) -> dict[str, Any]:
    """Commit one add/subtract op to a pen/brush/shape layer, converting the
    layer to a shape layer first when needed (one undo step for both)."""
    try:
        layer = session.append_shape_op(layer_id, body.op)
        record_module_use("source", layer.source.generator)
        return layer.model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)


def _nonfinite_as_text(v: Any) -> Any:
    """A NaN/inf float becomes its text before validation, so the 422 that
    ``allow_inf_nan=False`` raises echoes a JSON-safe string: echoing the
    float itself makes FastAPI's error response unserialisable (a 500)."""
    return repr(v) if isinstance(v, float) and not math.isfinite(v) else v


#: one fit-input coordinate (mm): finite, and generously past the bed so a
#: sketch that strays off the paper still fits (the pen source bed-clamps)
FitCoord = Annotated[float, Field(ge=-10_000.0, le=10_000.0, allow_inf_nan=False),
                     BeforeValidator(_nonfinite_as_text)]


class FitBody(BaseModel):
    points: list[tuple[FitCoord, FitCoord]] = Field(min_length=2, max_length=20_000)
    closed: bool = False
    #: 0 = fewest anchors (2 mm tolerance), 1 = closest (0.05 mm)
    detail: Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False),
                      BeforeValidator(_nonfinite_as_text)] = 0.5


@router.post("/geometry/fit")
def fit_geometry(body: FitBody) -> dict[str, Any]:
    """Fit a sampled stroke with cubic Beziers and return pen anchors
    (``PenAnchor``-shaped). Pure computation: touches no project state."""
    try:
        return {"anchors": curvefit.fit_bezier(body.points, body.closed, body.detail)}
    except ValueError as e:
        raise _fail(e, 422)


# Face picks share stroke-fit coordinate bounds; all controls reject NaN/inf.
FaceUnit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False),
                     BeforeValidator(_nonfinite_as_text)]


class FaceBody(BaseModel):
    point: tuple[FitCoord, FitCoord]
    gap_mm: Annotated[float, Field(ge=0, le=5, allow_inf_nan=False),
                      BeforeValidator(_nonfinite_as_text)] = 0
    detail: FaceUnit = 1
    master_t: FaceUnit | None = None


#: the fill effects the Fill tool offers; each has an ``outline`` param
FILL_EFFECTS = ("hatch_fill", "offset_fill", "offset_fill_v2", "eigen_fill")


class FillBody(FaceBody):
    revision: int = Field(ge=0, strict=True)
    #: chosen before the click: the new face is created already styled, in
    #: the same single undo step. None = outline only (the old behaviour).
    fill_effect: Literal[FILL_EFFECTS] | None = None  # type: ignore[valid-type]
    outline: bool = True

    @model_validator(mode="after")
    def _something_visible(self) -> "FillBody":
        if self.fill_effect is None and not self.outline:
            raise ValueError("Fill and Outline can't both be off")
        return self


class FaceFitBody(BaseModel):
    # The helper additionally bounds the combined vertices and output anchors.
    rings: list[Annotated[
        list[tuple[FitCoord, FitCoord]],
        Field(min_length=4, max_length=MAX_RING_VERTICES),
    ]] = Field(min_length=1, max_length=MAX_ANCHORS)
    detail: FaceUnit = 1


@router.post("/geometry/face")
async def preview_face(body: FaceBody, request: Request) -> dict[str, Any]:
    client = request.headers.get("X-Axb-Client")
    key = (client, "fill-preview") if client else None

    def compute():
        with session._lock:
            checkpoint()
            result = session.preview_fill_face(**body.model_dump())
            checkpoint()
            return result

    try:
        with session.render_work.scope(key) as event:
            async def watch_disconnect():
                # The body is consumed. Await the disconnect directly: Starlette's
                # immediately-cancelled poll cannot traverse our middleware chain.
                while not event.is_set():
                    if (await request.receive())["type"] == "http.disconnect":
                        event.set()
                        return

            error = None
            async with anyio.create_task_group() as group:
                group.start_soon(watch_disconnect)
                try:
                    result = await anyio.to_thread.run_sync(compute)
                except (RenderCancelled, Exception) as exc:
                    error = exc
                finally:
                    group.cancel_scope.cancel()
            if error is not None:
                raise error
            return result
    except RenderCancelled:
        raise HTTPException(409, detail={
            "code": "render_cancelled", "message": "Drawing update superseded",
        }) from None
    except ValueError as e:
        raise _fail(e, 422)


@router.post("/geometry/face/fit")
@_preview_render
def refit_face(body: FaceFitBody) -> dict[str, Any]:
    from shapely.geometry import Polygon
    from .fill_geometry import fit_face
    try:
        if any(len(ring) < 4 or ring[0] != ring[-1] for ring in body.rings):
            raise ValueError("Face rings must be closed and have at least four vertices")
        if sum(map(len, body.rings)) > MAX_RING_VERTICES:
            raise ValueError("Fill ring vertex limit exceeded; simplify the drawing")
        return {"subpaths": fit_face(Polygon(body.rings[0], body.rings[1:]), body.detail)}
    except ValueError as e:
        raise _fail(e, 422)


@router.post("/layers/fill")
def commit_face(body: FillBody) -> dict[str, Any]:
    try:
        return session.add_fill_layer(**body.model_dump()).model_dump()
    except ValueError as e:
        raise _fail(e, 422)
    except RuntimeError as e:
        raise _fail(e, 409)


@router.delete("/layers/{layer_id}")
def delete_layer(layer_id: str) -> dict[str, Any]:
    """Delete one keyframe or a complete master family; return removed IDs.

    Removing the penultimate owned keyframe restores the surviving drawing.
    Independent tween dependencies still cascade.
    """
    try:
        deleted = session.delete_layer(layer_id)
    except KeyError as e:
        raise _fail(e, 404)
    return {"deleted": deleted}


class DeleteLayersBody(BaseModel):
    ids: list[str]
    cascade: bool = True


@router.post("/layers/delete")
def delete_layers(body: DeleteLayersBody) -> dict[str, Any]:
    """Bulk delete (one undo step) — what Backspace on a multi-selection sends.
    Cascades by default (see :func:`delete_layer`); ``cascade=false`` refuses if
    a surviving tween still references a doomed layer. ``deleted`` lists every
    removed id in z-order."""
    try:
        deleted = session.delete_layers(body.ids, cascade=body.cascade)
    except KeyError as e:
        raise _fail(e, 404)
    except RuntimeError as e:
        raise _fail(e, 409)
    return {"deleted": deleted}


class TweenBody(BaseModel):
    a: str
    b: str


@router.post("/layers/tween")
def create_tween(body: TweenBody) -> dict[str, Any]:
    """Interpolation layer between two compatible layers."""
    try:
        return session.create_tween_layer(body.a, body.b).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)


@router.put("/layers/{layer_id}/tween")
def put_tween_params(layer_id: str, values: dict[str, Any]) -> dict[str, Any]:
    try:
        return session.set_tween_params(layer_id, values).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 422)


@router.post("/layers/{layer_id}/unanimate")
def unanimate_layer(layer_id: str) -> dict[str, Any]:
    """Keep the first owned keyframe as an ordinary drawing."""
    try:
        return session.unanimate_layer(layer_id).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except RuntimeError as e:
        raise _fail(e, 409)


@router.post("/layers/{layer_id}/chain/keyframe")
def add_chain_keyframe(layer_id: str) -> dict[str, Any]:
    """Append a keyframe to an interpolation layer, growing A/B into a chain
    (A▸B▸C…). The new key duplicates the LAST one — hidden, letter-suffixed —
    so the animation is unchanged until it is edited. Creates a layer, hence
    its own endpoint rather than a ``keys`` value on PUT .../tween.

    409 when the layer is not a tween or the chain is already at its bound."""
    try:
        return session.add_chain_keyframe(layer_id).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 409)


@router.delete("/layers/{layer_id}/chain/keyframe/{key_layer_id}")
def remove_chain_keyframe(layer_id: str, key_layer_id: str) -> dict[str, Any]:
    """Remove a keyframe; return the master or the final surviving drawing.

    Independent/manual tweens still require at least two referenced sources.
    """
    try:
        return session.remove_chain_keyframe(layer_id, key_layer_id).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 409)


class ChainOrderBody(BaseModel):
    order: list[str]


@router.put("/layers/{layer_id}/chain/order")
def reorder_chain_keyframes(layer_id: str, body: ChainOrderBody) -> dict[str, Any]:
    """Re-order a chain's keyframes — the same ids, a new order (segments and
    their isometric spacing follow from the list)."""
    try:
        return session.reorder_chain_keyframes(layer_id, body.order).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 422)


@router.post("/layers/{layer_id}/explode")
def explode_tween(layer_id: str) -> dict[str, Any]:
    """Split a tween's sweep into individual baked layers."""
    try:
        return {"layers": [l.model_dump() for l in session.explode_tween(layer_id)]}
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)


@router.post("/layers/{layer_id}/duplicate")
def duplicate_layer(layer_id: str) -> dict[str, Any]:
    try:
        return session.duplicate_layer(layer_id).model_dump()
    except KeyError as e:
        raise _fail(e, 404)


@router.post("/layers/{layer_id}/split-hatch")
def split_hatch_layer(layer_id: str, step: int | None = None) -> dict[str, Any]:
    """Move a hatch_fill's fill onto its own layer, so it can plot with its
    own pen. ``step`` picks which hatch_fill step when the stack has several
    (default: the first)."""
    try:
        return session.split_hatch_layer(layer_id, step).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)


@router.post("/layers/{layer_id}/animate")
def animate_layer(layer_id: str) -> dict[str, Any]:
    """One-click: turn a layer into a keyframed (A/B) tween animation."""
    try:
        return session.animate_layer(layer_id).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e)


@router.post("/layers/{layer_id}/rehearse")
def rehearse_layer(layer_id: str, moments: int = Query(default=4, ge=2, le=12)) -> dict[str, Any]:
    """Stamp `moments` moments of a process layer's time axis onto the
    sheet — one new ordinary generator layer per moment, one undo step."""
    try:
        layers = session.rehearse_layer(layer_id, moments)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    return {"layers": [l.model_dump() for l in layers]}


@router.post("/layers/{layer_id}/consolidate")
def consolidate_layer(layer_id: str) -> dict[str, Any]:
    """Bake the layer's transform + effect stack into its source geometry."""
    try:
        return session.consolidate_effects(layer_id).model_dump()
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)


@router.post("/layers/merge")
def merge_layers(body: dict[str, Any]) -> dict[str, Any]:
    """Bake the given layers and join them into one (the top-most survives)."""
    ids = body.get("ids") or []
    if not isinstance(ids, list):
        raise HTTPException(status_code=422, detail="ids must be a list")
    try:
        merged = session.merge_layers([str(i) for i in ids])
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    return merged.model_dump()


@router.post("/undo")
def undo() -> dict[str, Any]:
    if not session.undo():
        raise HTTPException(status_code=409, detail="nothing to undo")
    return _project_payload()


@router.post("/redo")
def redo() -> dict[str, Any]:
    """Step back into what undo stepped out of. Empty after any real edit —
    the redo branch is abandoned the moment the project changes."""
    if not session.redo():
        raise HTTPException(status_code=409, detail="nothing to redo")
    return _project_payload()


class OrderBody(BaseModel):
    ids: list[str]


@router.post("/layers/order")
def reorder_layers(body: OrderBody) -> dict[str, Any]:
    try:
        session.reorder_layers(body.ids)
    except ValueError as e:
        raise _fail(e, 422)
    return {"ids": [l.id for l in session.project.layers]}


# -- compose: the single source of truth ------------------------------------------


@router.get("/compose/resolved")
@_preview_render
def get_resolved(
    t: float | None = Query(default=None, ge=0.0, le=1.0),
    stats: bool = Query(default=True),
) -> dict[str, Any]:
    """Per-layer RESOLVED geometry (post transform+effects+occlusion) plus
    per-layer stats and time estimates. This is what the canvas renders —
    identical to what plotting consumes.

    ``t`` (0..1) is the ephemeral master-timeline scrub: it drives every tween
    with ``follow_master`` set, live, without touching the stored project.
    Out-of-range values 422 (FastAPI bounds). Stats/estimates below reflect the
    scrubbed geometry because they read from the same ``resolved`` map.

    ``stats=False`` skips the per-layer ``flatten_to_document`` + ``plan_job``
    pass (est_s/pen_down_distance come back ``None``) — the timeline scrubs
    through this on every tick and doesn't need per-frame timing, only the
    geometry. ``paths`` is byte-identical either way."""
    try:
        resolved = session.resolved(master_t=t)
    except Exception as e:
        raise _fail(e, 400)
    pens = session.pens()
    layers_out = []
    from .groups import placed_project
    for layer in placed_project(session.project).layers:
        checkpoint()
        paths = resolved.get(layer.id, []) if layer.visible else []
        pen = pens.get(layer.pen_id or "")
        pen_down: float | None = None
        est: float | None = None
        estimate_error: str | None = None
        if stats:
            pen_down = sum(p.length() for p in paths)
            est = 0.0
            if paths:
                doc = compose.flatten_to_document(
                    session.project, {layer.id: paths}, pens, target=layer.id
                )
                try:
                    est = _estimate_plot(session._optimize(doc),
                                         session.effective_params(manager.active_id, layer.id)).total_duration
                except Exception as e:
                    # A planner failure must not hide editable geometry or
                    # substitute a misleading generic native estimate.
                    est = None
                    estimate_error = str(e)
        # region layers resolve to nothing (never plotted) but the canvas
        # still needs their silhouette to select/drag — display-only paths
        display = paths
        if layer.region and layer.visible:
            display = compose.transform_paths(
                session.source_geometry.get(layer.id, []), layer.transform)
        layers_out.append({
            "id": layer.id,
            "name": layer.name,
            "visible": layer.visible,
            "pen_id": layer.pen_id,
            "color": pen.color if pen else compose.INK,
            "line_diameter_mm": pen.line_diameter_mm if pen else compose.DEFAULT_LINE_DIAMETER_MM,
            "opacity": pen.opacity if pen else 1.0,
            "occluder": layer.occluder,
            "receives_occlusion": layer.receives_occlusion,
            "region": layer.region,
            "paths": [{"points": p.points, "filled": p.filled} for p in display],
            "stats": {
                "paths": len(paths),
                "points": sum(len(p.points) for p in paths),
                "pen_down_distance": pen_down,
                "est_s": est,
                "estimate_error": estimate_error,
            },
        })
    return {"layers": layers_out, "bed": session.project.bed.model_dump()}


@router.get("/plan")
@_preview_render
def get_plan(
    target: str = "all",
    sheet: str | None = Query(default=None),
    staged: str | None = Query(default=None),
) -> dict[str, Any]:
    """Planned job for a plot pass — explicit travel moves + timing, computed
    on the SAME plot document the backend will receive (pen compensation and
    plot-pass optimisation included). ``sheet`` (a JSON-encoded SheetSpec) plans
    the grid-sheet document for one page instead, so the canvas plan overlay
    previews the real page layout and the estimate reflects the shrunk cells."""
    try:
        if staged is not None:
            spec = StagedSpec.model_validate_json(staged)
            doc = session._optimize(_staged_document(spec))
            pen = session.pens().get(spec.pen_id) if spec.pen_id else None
            params = session.effective_params(manager.active_id, pen=pen)
        elif sheet is not None:
            spec = SheetSpec.model_validate_json(sheet)
            doc = session._optimize(_sheet_document(spec))
            pen = session.pens().get(spec.pen_id) if spec.pen_id else None
            params = session.effective_params(manager.active_id, pen=pen)
        else:
            doc = session.plot_document(target)
            params = session.effective_params(manager.active_id, target)
        job = _estimate_plot(doc, params)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    return {
        "target": target,
        "job": job.model_dump(),
        "warnings": manager.check_envelope(doc),
        "estimator_note": _estimator_note(),
        "estimator_kind": "native" if manager.active_id == "native" else "approximate",
    }


@router.post("/plan/document")
def plan_handed_over_document(body: PlotHandover) -> dict[str, Any]:
    """``/api/plan`` for a drawing the native app hands over: the planned job
    for exactly the document ``/api/plot/document`` would send, with the
    soft-envelope warnings plus the bed check that route refuses on, and the
    drawing's pen passes. Read-only: no machine, no session."""
    try:
        handover = Handover(body)
        doc = handover.document()
        params = handover.params(manager.active_id)
        job = _estimate_plot(doc, params)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    return {
        "target": handover.target,
        "job": job.model_dump(),
        "warnings": manager.bed_problems(doc, *manager.machine_bed(params)) + manager.check_envelope(doc),
        "estimator_note": _estimator_note(),
        "estimator_kind": "native" if manager.active_id == "native" else "approximate",
        "plotted": plot_handover.summary(doc),
        "passes": handover.passes(),
    }


def _doc_preview_layers(doc: Any, pen_ids: list[str]) -> dict[str, Any]:
    """Per-layer payload for a transient sheet/staged document, shaped like
    :func:`get_resolved` so the canvas can render it through the same
    ``setData({layers})`` path. ``pen_ids`` is parallel to ``doc.layers`` (each
    a pen id, ``""`` for the no-pen group) — the layer's colour comes off the
    document (set at assembly time), the ink-sim ``line_diameter_mm``/``opacity``
    off the pen. Display-only — no stats, no occlusion flags."""
    pens = session.pens()
    layers_out = []
    for i, layer in enumerate(doc.layers):
        pen = pens.get(pen_ids[i] if i < len(pen_ids) else "")
        layers_out.append({
            "id": layer.id,
            "name": layer.name,
            "visible": True,  # canvas skips !visible layers — sheets always show
            "color": layer.color or (pen.color if pen else compose.INK),
            "line_diameter_mm": pen.line_diameter_mm if pen else compose.DEFAULT_LINE_DIAMETER_MM,
            "opacity": pen.opacity if pen else 1.0,
            "paths": [{"points": p.points, "filled": p.filled} for p in layer.paths],
        })
    return {"layers": layers_out, "width": doc.width, "height": doc.height}


@router.get("/preview/sheet")
@_preview_render
def preview_sheet_doc(
    sheet: str | None = Query(default=None),
    staged: str | None = Query(default=None),
) -> dict[str, Any]:
    """Display-only geometry for a transient grid-sheet or staged document, in
    the same per-layer shape as ``/compose/resolved``. The centre canvas swaps
    to this to show the ACTUAL page layout — the plan overlay only draws travel,
    so on its own it leaves the canvas blank.

    Exactly one of ``sheet`` (a JSON-encoded :class:`SheetSpec`) or ``staged``
    (a JSON-encoded :class:`StagedSpec`) selects the source; both resolve
    through the session's existing sheet/staged builders — NO second geometry
    path. The pen ids feeding the ink sim come from the same ordered sources the
    plotter uses (``sheet_passes`` for grids, the staged sheet's passes). 400 on
    an unknown group/sheet, an invalid spec, or if not exactly one source given."""
    if (sheet is None) == (staged is None):
        raise _fail(ValueError("provide exactly one of sheet or staged"), 400)
    try:
        if staged is not None:
            spec = StagedSpec.model_validate_json(staged)
            doc = _staged_document(spec)
            sh = session._find_sheet(session._find_capture(spec.group_id), spec.sheet_id)
            pen_ids = [p.pen_id for p in sh.passes
                       if spec.pen_id is None or p.pen_id == spec.pen_id]
        else:
            spec = SheetSpec.model_validate_json(sheet)
            doc = _sheet_document(spec)
            pen_ids = session.sheet_passes(
                spec.cols, spec.rows, spec.frames,
                spec.t_from, spec.t_to, spec.margin_mm, spec.page)
    except (KeyError, ValueError, IndexError) as e:
        raise _fail(e, 400)
    return _doc_preview_layers(doc, pen_ids)


@router.get("/doc/{target}/svg")
def download_svg(target: str) -> Response:
    try:
        doc = session.cropped(session.resolved_document(target))
    except KeyError as e:
        raise _fail(e, 404)
    name = project_io.safe_name(session.project.name)
    return Response(
        content=svg_io.doc_to_svg(doc),
        media_type="image/svg+xml",
        headers={"Content-Disposition": f'attachment; filename="{name}.svg"'},
    )


# -- animation: frame-sequence outputs ---------------------------------------------


@router.get("/animation/export.zip")
def export_animation_frames(
    frames: int = Query(ge=2, le=240),
    t_from: float = Query(default=0.0, ge=0.0, le=1.0),
    t_to: float = Query(default=1.0, ge=0.0, le=1.0),
    cols: int | None = Query(default=None, ge=1, le=12),
    rows: int | None = Query(default=None, ge=1, le=12),
    margin_mm: float = Query(default=5.0, ge=0.0, le=30.0),
    crop: Literal["timeline", "full"] = Query(default="timeline"),
    marks: bool = Query(default=False),
) -> Response:
    """SVG-sequence export: samples the master timeline ``frames`` times over
    [t_from, t_to] through the SAME resolve path the canvas and plotter use.

    Default (no cols/rows): one ``frame_NNNN.svg`` per sample. When BOTH
    ``cols`` and ``rows`` are given: grid-sheet mode instead — one
    ``sheet_NN.svg`` per physical sheet, every pen group a colored SVG layer
    (shared scale across sheets). 400 if the export resolves to no geometry."""
    buf = io.BytesIO()
    any_geometry = False
    grid = cols is not None and rows is not None
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if grid:
            n_pages = session.sheet_pages(frames, cols, rows)
            for page in range(n_pages):
                try:
                    doc = session.sheet_document(
                        cols, rows, frames, t_from, t_to, margin_mm, page,
                        pen_id=None, crop=crop, marks=marks)
                except (ValueError, IndexError, RuntimeError) as e:
                    raise HTTPException(status_code=400, detail=str(e))
                if any(layer.paths for layer in doc.layers):
                    any_geometry = True
                zf.writestr(f"sheet_{page:02d}.svg", svg_io.doc_to_svg(doc))
        else:
            for i in range(frames):
                t_i = t_from + (t_to - t_from) * i / (frames - 1) if frames > 1 else t_from
                doc = session.cropped(session.resolved_document(master_t=t_i))
                if any(layer.paths for layer in doc.layers):
                    any_geometry = True
                zf.writestr(f"frame_{i:04d}.svg", svg_io.doc_to_svg(doc))
    if not any_geometry:
        raise HTTPException(status_code=400, detail="project resolves to no geometry — nothing to export")
    name = project_io.safe_name(session.project.name)
    suffix = "sheets" if grid else "frames"
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}_{suffix}.zip"'},
    )


@router.get("/animation/sheet_info")
def sheet_info(
    frames: int = Query(ge=2, le=240),
    cols: int = Query(ge=1, le=12),
    rows: int = Query(ge=1, le=12),
    t_from: float = Query(default=0.0, ge=0.0, le=1.0),
    t_to: float = Query(default=1.0, ge=0.0, le=1.0),
    margin_mm: float = Query(default=5.0, ge=0.0, le=30.0),
    page: int = Query(default=0, ge=0, le=239),
) -> dict[str, Any]:
    """Grid-sheet layout summary for the stepper: total ``sheets``, ``cells``
    on the requested page, and the ordered pen ``passes`` for that page (each
    ``{pen_id, name, color}`` — one plot pass; ``pen_id=""`` is the no-pen
    group). Lets the two-dimensional stepper label sheets/passes without
    recomputing the assembly client-side."""
    per_page = cols * rows
    n_pages = session.sheet_pages(frames, cols, rows)
    page = min(page, n_pages - 1)
    cells = min(per_page, frames - page * per_page)
    pens = session.pens()
    try:
        pids = session.sheet_passes(cols, rows, frames, t_from, t_to, margin_mm, page)
    except (ValueError, IndexError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    passes = [
        {
            "pen_id": pid,
            "name": (pens[pid].name if pid and pid in pens else "no pen"),
            "color": (pens[pid].color if pid and pid in pens else compose.INK),
        }
        for pid in pids
    ]
    return {"sheets": n_pages, "page": page, "cells": cells, "passes": passes}


def _render_animation_frame(t: float, width_px: int, scale: float = 1.0) -> tuple[Any, bool]:
    """Raster render of the master timeline at ``t`` — the ONE bitmap path
    shared by preview.png and the GIF/MP4 sequence exporters below, so export
    pixels are byte-for-byte what the popup already showed, modulo re-encoding.
    Geometry still comes from the single resolve path (``session.resolved``).

    ``width_px`` is the base output width in px (bed-width-relative); ``scale``
    is an additional resolution multiplier (bounded by callers, typically
    1-4x) for zoomed-in / higher-DPI renders — separate from the fixed 2x
    antialiasing supersample, which is always on. Returns ``(image, any_geometry)``
    so exporters can 400 on a project that resolves to nothing, without a
    second resolve pass."""
    from PIL import Image, ImageColor, ImageDraw

    aa = 2
    eff_width_px = max(1, int(round(width_px * scale)))
    bed_w, bed_h = compose.project_bed(session.project)
    px_per_mm = eff_width_px / bed_w
    height_px = max(1, int(round(bed_h * px_per_mm)))
    draw_scale = px_per_mm * aa
    img = Image.new("RGB", (eff_width_px * aa, height_px * aa), "#faf7ef")
    draw = ImageDraw.Draw(img, "RGBA")

    def rgba(color: str, opacity: float) -> tuple[int, int, int, int]:
        try:
            r, g, b = ImageColor.getrgb(color)
        except Exception:
            r, g, b = ImageColor.getrgb(compose.INK)
        return (r, g, b, int(max(0.0, min(1.0, opacity)) * 255))

    resolved = session.resolved(master_t=t)
    pens = session.pens()
    any_geometry = False
    for layer in session.project.layers:
        checkpoint()
        if not layer.visible:
            continue
        paths = resolved.get(layer.id, [])
        if not paths:
            continue
        any_geometry = True
        pen = pens.get(layer.pen_id or "")
        color = rgba(pen.color if pen else compose.INK, pen.opacity if pen else 1.0)
        width = max(1, int(round((pen.line_diameter_mm if pen else compose.DEFAULT_LINE_DIAMETER_MM) * draw_scale)))
        for path in paths:
            checkpoint()
            if len(path.points) < 2:
                continue
            pts = [(x * draw_scale, y * draw_scale) for x, y in path.points]
            draw.line(pts, fill=color, width=width, joint="curve")

    img = img.resize((eff_width_px, height_px), Image.Resampling.LANCZOS)
    if session.project.view == "portrait":
        img = img.transpose(Image.Transpose.ROTATE_270)
    return img, any_geometry


def _frame_times(frames: int, t_from: float, t_to: float, palindrome: bool) -> list[float]:
    """Sample times for a ``frames``-long sequence over [t_from, t_to]. With
    ``palindrome``, append the reversed middle (excluding both endpoints) so
    A→D→A plays without doubling either end — e.g. 4 frames [A,B,C,D] becomes
    [A,B,C,D,C,B]."""
    times = [t_from + (t_to - t_from) * i / (frames - 1) if frames > 1 else t_from
             for i in range(frames)]
    if palindrome and frames > 2:
        times = times + times[-2:0:-1]
    return times


def _render_frame_sequence(
    frames: int, t_from: float, t_to: float, width_px: int, scale: float, palindrome: bool,
) -> tuple[list[Any], bool]:
    """Render a whole exportable sequence through :func:`_render_animation_frame`
    — the single per-frame render path shared with preview.png. Returns
    ``(images, any_geometry)``."""
    times = _frame_times(frames, t_from, t_to, palindrome)
    rendered = [_render_animation_frame(t, width_px, scale) for t in times]
    return [img for img, _ in rendered], any(g for _, g in rendered)


@router.get("/animation/preview.png")
@_preview_render
def animation_preview_png(
    t: float = Query(default=0.0, ge=0.0, le=1.0),
    width_px: int = Query(default=1200, ge=240, le=2400),
    scale: float = Query(default=1.0, ge=1.0, le=4.0),
) -> Response:
    """Raster preview frame for popup playback — see :func:`_render_animation_frame`.
    ``scale`` renders at a higher effective resolution (zoomed-in / high-DPI
    popup views); it costs render time roughly quadratically, which is why it's
    bounded to 4x."""
    try:
        img, _ = _render_animation_frame(t, width_px, scale)
    except Exception as e:
        raise _fail(e, 400)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return Response(content=buf.getvalue(), media_type="image/png")


_EXPORT_SEQ_WIDTH_PX = 900  # smaller than preview's default 1200 — sequences carry many frames


@router.get("/animation/export.gif")
def export_animation_gif(
    frames: int = Query(ge=2, le=240),
    t_from: float = Query(default=0.0, ge=0.0, le=1.0),
    t_to: float = Query(default=1.0, ge=0.0, le=1.0),
    fps: int = Query(default=8, ge=1, le=24),
    width_px: int = Query(default=_EXPORT_SEQ_WIDTH_PX, ge=240, le=2400),
    scale: float = Query(default=1.0, ge=1.0, le=4.0),
    palindrome: bool = Query(default=False),
) -> Response:
    """Animated-GIF sequence export — same per-frame render path as preview.png
    (:func:`_render_frame_sequence`), so this is a pure re-encode of what the
    popup already shows. ``palindrome`` mirrors the popup's ping-pong toggle
    (see :func:`_frame_times`); ``fps`` should come from the popup's existing
    fps control, not a second value. PIL writes the animation directly — no
    extra dependency."""
    try:
        images, any_geometry = _render_frame_sequence(frames, t_from, t_to, width_px, scale, palindrome)
    except Exception as e:
        raise _fail(e, 400)
    if not any_geometry:
        raise HTTPException(status_code=400, detail="project resolves to no geometry — nothing to export")

    buf = io.BytesIO()
    duration_ms = max(1, round(1000 / fps))
    images[0].save(
        buf, format="GIF", save_all=True, append_images=images[1:],
        duration=duration_ms, loop=0, disposal=2,
    )
    name = project_io.safe_name(session.project.name)
    filename = f"{name}_{len(images)}f_{fps}fps.gif"
    return Response(
        content=buf.getvalue(), media_type="image/gif",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/animation/export.mp4")
def export_animation_mp4(
    frames: int = Query(ge=2, le=240),
    t_from: float = Query(default=0.0, ge=0.0, le=1.0),
    t_to: float = Query(default=1.0, ge=0.0, le=1.0),
    fps: int = Query(default=8, ge=1, le=24),
    width_px: int = Query(default=_EXPORT_SEQ_WIDTH_PX, ge=240, le=2400),
    scale: float = Query(default=1.0, ge=1.0, le=4.0),
    palindrome: bool = Query(default=False),
) -> Response:
    """H.264 MP4 sequence export via an ``ffmpeg`` subprocess over the same
    rendered frames as export.gif/preview.png — checked at request time
    (``_find_ffmpeg``, no bundled/pip video dependency) since ffmpeg is a
    machine-level install, not every axibridge host has one (e.g. a bare Pi).
    501s with an install hint when it's missing; the frontend mirrors that
    reason on the disabled MP4 button rather than guessing."""
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise HTTPException(
            status_code=501,
            detail="ffmpeg not found on this machine — install it (e.g. `brew install ffmpeg` "
                   "or `apt install ffmpeg`) or use the GIF export instead",
        )
    try:
        images, any_geometry = _render_frame_sequence(frames, t_from, t_to, width_px, scale, palindrome)
    except Exception as e:
        raise _fail(e, 400)
    if not any_geometry:
        raise HTTPException(status_code=400, detail="project resolves to no geometry — nothing to export")

    from PIL import ImageOps

    w, h = images[0].size
    pad_r, pad_b = w % 2, h % 2
    if pad_r or pad_b:  # H.264 yuv420p needs even dimensions — pad, don't crop away content
        images = [ImageOps.expand(img, border=(0, 0, pad_r, pad_b), fill="#faf7ef") for img in images]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = FsPath(tmp)
        for i, img in enumerate(images):
            img.save(tmp_path / f"frame_{i:05d}.png")
        out_path = tmp_path / "out.mp4"
        cmd = [
            ffmpeg, "-y", "-framerate", str(fps), "-i", str(tmp_path / "frame_%05d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not out_path.exists():
            raise HTTPException(status_code=500, detail=f"ffmpeg failed: {proc.stderr[-2000:]}")
        data = out_path.read_bytes()

    name = project_io.safe_name(session.project.name)
    filename = f"{name}_{len(images)}f_{fps}fps.mp4"
    return Response(
        content=data, media_type="video/mp4",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# -- staging tray ---------------------------------------------------------------


@router.get("/staging")
def get_staging() -> dict[str, Any]:
    return {"groups": [g.model_dump(exclude={"snapshot"}) for g in session.project.staging]}


class StagingCaptureBody(BaseModel):
    kind: str = Field(pattern="^(plot|frame|sheet)$")
    name: str | None = None
    target: str = "all"
    master_t: float | None = Field(default=None, ge=0.0, le=1.0)
    cols: int = Field(default=1, ge=1, le=12)
    rows: int = Field(default=1, ge=1, le=12)
    frames: int = Field(default=2, ge=2, le=240)
    t_from: float = Field(default=0.0, ge=0.0, le=1.0)
    t_to: float = Field(default=1.0, ge=0.0, le=1.0)
    margin_mm: float = Field(default=5.0, ge=0.0, le=30.0)
    crop: Literal["timeline", "full"] = "timeline"
    marks: bool = False


@router.post("/staging/capture")
def capture_to_staging(body: StagingCaptureBody) -> dict[str, Any]:
    try:
        group = session.capture_to_staging(
            kind=body.kind,
            name=body.name,
            target=body.target,
            master_t=body.master_t,
            cols=body.cols,
            rows=body.rows,
            frames=body.frames,
            t_from=body.t_from,
            t_to=body.t_to,
            margin_mm=body.margin_mm,
            crop=body.crop,
            marks=body.marks,
        )
    except (KeyError, ValueError) as e:
        raise _fail(e, 400)
    except RuntimeError as e:
        raise _fail(e, 400)
    except Exception as e:
        raise _fail(e)
    return {"group": group.model_dump(exclude={"snapshot"})}


class RenameCaptureBody(BaseModel):
    name: str


@router.patch("/staging/groups/{group_id}")
def rename_capture_group(group_id: str, body: RenameCaptureBody) -> dict[str, Any]:
    try:
        group = session.rename_capture_group(group_id, body.name)
    except KeyError as e:
        raise _fail(e, 404)
    return {"group": group.model_dump(exclude={"snapshot"})}


class ReorderCapturesBody(BaseModel):
    ids: list[str]


@router.post("/staging/reorder")
def reorder_capture_groups(body: ReorderCapturesBody) -> dict[str, Any]:
    try:
        groups = session.reorder_capture_groups(body.ids)
    except ValueError as e:
        raise _fail(e, 422)
    return {"groups": [g.model_dump(exclude={"snapshot"}) for g in groups]}


@router.post("/staging/groups/{group_id}/duplicate")
def duplicate_capture_group(group_id: str) -> dict[str, Any]:
    try:
        group = session.duplicate_capture_group(group_id)
    except KeyError as e:
        raise _fail(e, 404)
    return {"group": group.model_dump(exclude={"snapshot"})}


@router.delete("/staging/groups/{group_id}")
def delete_capture_group(group_id: str) -> dict[str, Any]:
    try:
        removed = session.delete_capture_group(group_id)
    except KeyError as e:
        raise _fail(e, 404)
    return {"removed": removed}


@router.post("/staging/groups/{group_id}/sheets/{sheet_id}/insert")
def insert_staged_sheet(group_id: str, sheet_id: str) -> dict[str, Any]:
    try:
        layers = session.insert_staged_sheet(group_id, sheet_id)
    except KeyError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    return {"layers": [l.model_dump() for l in layers]}


class InterruptBody(BaseModel):
    seed: int = 0
    start: float | None = Field(default=None, ge=0.0, le=1.0)
    stop: float | None = Field(default=None, ge=0.0, le=1.0)
    optimized: bool = True


@router.post("/layers/interrupt")
def interrupt_fragment(body: InterruptBody) -> dict[str, Any]:
    """Recreate an interrupted plot: bake a contiguous pen-down slice of the
    whole project (draw order, strokes cut mid-line) into one new layer."""
    try:
        layer, start, stop = session.interrupt_fragment(
            seed=body.seed, start=body.start, stop=body.stop,
            optimized=body.optimized)
    except Exception as e:
        raise _fail(e, 400)
    return {"layer": layer.model_dump(), "start": start, "stop": stop}


class RelayoutCaptureBody(BaseModel):
    cols: int = Field(ge=1, le=12)
    rows: int = Field(ge=1, le=12)
    margin_mm: float | None = Field(default=None, ge=0.0, le=30.0)
    crop: Literal["timeline", "full"] | None = None
    marks: bool | None = None


@router.post("/staging/groups/{group_id}/relayout")
def relayout_capture_group(group_id: str, body: RelayoutCaptureBody) -> dict[str, Any]:
    """Re-render a captured animation at a new grid as a NEW tray group (the
    original stays). Sheet captures re-render from their snapshot; batches
    re-run the A⇄B interpolation from their source captures. 400 for non-grid
    kinds or when a batch's sources are gone."""
    try:
        group = session.relayout_capture(
            group_id, body.cols, body.rows,
            margin_mm=body.margin_mm, crop=body.crop, marks=body.marks,
        )
    except KeyError as e:
        raise _fail(e, 404)
    except (ValueError, RuntimeError) as e:
        raise _fail(e, 400)
    except Exception as e:
        raise _fail(e)
    return {"group": group.model_dump(exclude={"snapshot"})}


@router.post("/staging/groups/{group_id}/rebake")
def rebake_capture_group(group_id: str) -> dict[str, Any]:
    """9a: re-run this capture against CURRENT project state, replacing its
    sheets in place (same group id/name). One undo entry restores the prior
    bake. 400 for a "batch" (A⇄B) group — see Session.rebake_blocked."""
    try:
        group = session.rebake_capture_group(group_id)
    except KeyError as e:
        raise _fail(e, 404)
    except (ValueError, RuntimeError) as e:
        raise _fail(e, 400)
    except Exception as e:
        raise _fail(e)
    return {"group": group.model_dump(exclude={"snapshot"})}


class InterpolateCapturesBody(BaseModel):
    a: str
    b: str
    steps: int = Field(default=5, ge=2, le=60)
    name: str | None = None


@router.post("/staging/interpolate")
def interpolate_captures(body: InterpolateCapturesBody) -> dict[str, Any]:
    try:
        group = session.interpolate_captures(body.a, body.b, body.steps, body.name)
    except KeyError as e:
        raise _fail(e, 404)
    except ValueError as e:
        raise _fail(e, 400)
    except Exception as e:
        raise _fail(e)
    return {"group": group.model_dump(exclude={"snapshot"})}


@router.get("/staging/export.zip")
def export_staged_zip(group_id: str | None = None) -> Response:
    buf = io.BytesIO()
    groups = session.project.staging
    if group_id is not None:
        try:
            groups = [session._find_capture(group_id)]
        except KeyError as e:
            raise _fail(e, 404)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        any_geometry = False
        for group in groups:
            for i, sheet in enumerate(group.sheets):
                try:
                    doc = session._optimize(session.staged_document(group.id, sheet.id))
                except KeyError:
                    continue
                if any(layer.paths for layer in doc.layers):
                    any_geometry = True
                zf.writestr(
                    f"{project_io.safe_name(group.name)}_sheet_{i:02d}.svg",
                    svg_io.doc_to_svg(doc),
                )
    if not any_geometry:
        raise HTTPException(status_code=400, detail="no staged geometry to export")
    name = project_io.safe_name(session.project.name)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}_staging.zip"'},
    )


# -- plot control -------------------------------------------------------------------


class SheetSpec(BaseModel):
    """Grid-sheet assembly: ``frames`` timeline samples over [t_from, t_to]
    laid cols×rows per page, one shared scale across all sheets. ``page`` picks
    the physical sheet; ``pen_id`` picks a single pen pass (``""`` = the no-pen
    group, None = every group). Reused by plot/start, /plan and sheet_info."""
    cols: int = Field(ge=1, le=12)
    rows: int = Field(ge=1, le=12)
    frames: int = Field(ge=2, le=240)
    t_from: float = Field(default=0.0, ge=0.0, le=1.0)
    t_to: float = Field(default=1.0, ge=0.0, le=1.0)
    margin_mm: float = Field(default=5.0, ge=0.0, le=30.0)
    page: int = Field(default=0, ge=0, le=239)
    pen_id: str | None = None
    #: "timeline" (default) = one bbox unioned across every frame, applied
    #: identically to every frame — relative motion survives (flipbooks);
    #: "full" = no crop, every frame keeps the whole page (negative space
    #: preserved). NO per-frame mode — see Session._grid_place.
    crop: Literal["timeline", "full"] = "timeline"
    #: registration crosshairs at the grid intersections, on the first pass
    marks: bool = False


def _sheet_document(spec: SheetSpec) -> Any:
    return session.sheet_document(
        spec.cols, spec.rows, spec.frames, spec.t_from, spec.t_to,
        spec.margin_mm, spec.page, spec.pen_id,
        crop=spec.crop, marks=spec.marks,
    )


class StagedSpec(BaseModel):
    group_id: str
    sheet_id: str | None = None
    pen_id: str | None = None


def _staged_document(spec: StagedSpec) -> Any:
    return session.staged_document(spec.group_id, spec.sheet_id, spec.pen_id)


class PlotStartBody(BaseModel):
    target: str = "all"  # "all" or a layer id — the manual multi-pen selector
    #: ephemeral master-timeline scrub (see Session.resolved) — the hook for
    #: the frame-by-frame animation stepper. None = no scrub (unchanged).
    master_t: float | None = Field(default=None, ge=0.0, le=1.0)
    #: grid-sheet plot pass — when set, plots one pen group of one sheet
    #: (transient assembly; ``target``/``master_t`` are ignored).
    sheet: SheetSpec | None = None
    staged: StagedSpec | None = None


@router.post("/plot/start")
def plot_start(body: PlotStartBody) -> dict[str, Any]:
    try:
        if body.staged is not None:
            doc = session._optimize(_staged_document(body.staged))
            pen = session.pens().get(body.staged.pen_id) if body.staged.pen_id else None
            params = session.effective_params(manager.active_id, pen=pen)
        elif body.sheet is not None:
            doc = session._optimize(_sheet_document(body.sheet))
            pen = session.pens().get(body.sheet.pen_id) if body.sheet.pen_id else None
            params = session.effective_params(manager.active_id, pen=pen)
        else:
            doc = session.plot_document(body.target, master_t=body.master_t)
            params = session.effective_params(manager.active_id, body.target)
        if not any(layer.paths for layer in doc.layers):
            raise RuntimeError("nothing to plot (no resolved geometry in target)")
        manager.start_plot(doc, params)
    except (KeyError, ValueError, IndexError) as e:
        raise _fail(e, 400)
    except RuntimeError as e:
        raise _fail(e)
    return manager.status()


@router.post("/plot/document")
def plot_handed_over_document(body: PlotHandover) -> dict[str, Any]:
    """Plot a drawing the native app hands over (native/DOCUMENT.md section G):
    its canvas's exact resolved geometry per layer, run through the SAME
    plotting path as ``/api/plot/start`` (``axibridge.plotting``: flatten,
    pen-offset compensation, optimisation, effective params) and the same
    ``manager.start_plot``. Never resolves geometry and never touches the
    session's project. Refusals: 422 a malformed body, 400 a drawing that does
    not decode or validate, 409 busy / not connected / nothing to plot /
    outside the active machine's bed (``manager.machine_bed``; 0..300 x
    0..218 mm on the AxiDraw V3; with the machine origin, whatever the
    soft-limit toggle says) / outside the soft envelope. Progress: the usual
    SSE ``job`` and ``status`` events. Wire format: plot_handover.py."""
    try:
        handover = Handover(body)
        doc = handover.document()
        params = handover.params(manager.active_id)
        if not any(layer.paths for layer in doc.layers):
            raise RuntimeError("nothing to plot (no resolved geometry in target)")
        manager.start_plot(doc, params, bed=manager.machine_bed(params))
    except (KeyError, ValueError, IndexError) as e:
        raise _fail(e, 400)
    except RuntimeError as e:
        raise _fail(e)
    return {**manager.status(), "target": handover.target,
            "plotted": plot_handover.summary(doc), "passes": handover.passes()}


@router.post("/plot/pause")
def plot_pause() -> dict[str, Any]:
    try:
        manager.pause()
    except RuntimeError as e:
        raise _fail(e)
    return manager.status()


@router.post("/plot/resume")
def plot_resume() -> dict[str, Any]:
    try:
        manager.resume()
    except RuntimeError as e:
        raise _fail(e)
    return manager.status()


class PlotStopBody(BaseModel):
    #: after the job winds down, drive the carriage back to (0,0) — pen is
    #: already up (backend exit contract); skipped on normal finish or crash
    return_home: bool = False


@router.post("/plot/stop")
def plot_stop(body: PlotStopBody | None = None) -> dict[str, Any]:
    manager.stop(return_home=bool(body and body.return_home))
    return manager.status()


# -- backend params (stored in the project) -------------------------------------------


@router.get("/params/{backend_id}")
def get_params(backend_id: str) -> dict[str, Any]:
    if backend_id not in manager.backends:
        raise HTTPException(404, f"unknown backend {backend_id!r}")
    return session.params_for(backend_id).model_dump()


@router.put("/params/{backend_id}")
def put_params(backend_id: str, values: dict[str, Any]) -> dict[str, Any]:
    if backend_id not in manager.backends:
        raise HTTPException(404, f"unknown backend {backend_id!r}")
    try:
        return session.set_params(backend_id, values)
    except Exception as e:
        raise _fail(e, 422)


# -- pens ----------------------------------------------------------------------------


@router.get("/pens")
def get_pens() -> list[Pen]:
    return pen_library.all()


@router.post("/pens")
def upsert_pen(pen: Pen) -> Pen:
    saved = pen_library.upsert(pen)
    if saved.id in session.project.pens_used:
        session.project.pens_used[saved.id] = saved  # keep snapshot fresh
    return saved


@router.delete("/pens/{pen_id}")
def delete_pen(pen_id: str) -> dict[str, str]:
    pen_library.delete(pen_id)
    return {"deleted": pen_id}


# -- settings & calibration --------------------------------------------------------------


@router.get("/settings")
def get_settings() -> dict[str, Any]:
    return settings_store.settings.model_dump()


@router.put("/settings")
def put_settings(values: dict[str, Any]) -> dict[str, Any]:
    try:
        return settings_store.update(values).model_dump()
    except Exception as e:
        raise _fail(e, 422)


@router.post("/calibration/holder/mark")
def plot_calibration_mark() -> dict[str, Any]:
    """Step 1/2 of the holder wizard: plot the registration crosshair with
    the currently loaded pen (run once per pen)."""
    try:
        manager.start_plot(calibration.registration_mark(), session.params_for(manager.active_id))
    except RuntimeError as e:
        raise _fail(e)
    return manager.status()


class HolderComputeBody(BaseModel):
    diameter_1: float = Field(gt=0, description="Barrel ⌀ of the first pen (mm)")
    diameter_2: float = Field(gt=0, description="Barrel ⌀ of the second pen (mm)")
    dx_mm: float = Field(description="Mark-2 minus mark-1 displacement, machine X (mm)")
    dy_mm: float = Field(description="Mark-2 minus mark-1 displacement, machine Y (mm)")


@router.post("/calibration/holder/compute")
def compute_holder(body: HolderComputeBody) -> dict[str, Any]:
    try:
        cal = calibration.compute_holder_vector(
            body.diameter_1, body.diameter_2, body.dx_mm, body.dy_mm
        )
    except ValueError as e:
        raise _fail(e, 422)
    settings_store.update({"holder_calibration": cal.model_dump()})
    return cal.model_dump()


class TestStrokeBody(BaseModel):
    x: float = 20
    y: float = 20
    length: float = Field(default=20, ge=2, le=100)


@router.post("/calibration/teststroke")
def plot_test_stroke(body: TestStrokeBody) -> dict[str, Any]:
    """Pen-height test: one short stroke at the current live heights."""
    try:
        manager.start_plot(
            calibration.test_stroke(body.x, body.y, body.length),
            session.params_for(manager.active_id),
        )
    except RuntimeError as e:
        raise _fail(e)
    return manager.status()


class ZLadderBody(BaseModel):
    z_start: float = Field(default=2.0, ge=0, le=12, description="Pen-down height of the left stroke (mm)")
    z_step: float = Field(default=0.5, gt=0, le=4, description="Each stroke this much lower (mm)")
    count: int = Field(default=11, ge=1, le=20)
    x: float = Field(default=20, ge=0, le=1200)
    y: float = Field(default=20, ge=0, le=1200)
    length: float = Field(default=15, ge=2, le=100)
    spacing: float = Field(default=5, ge=1, le=50)


@router.post("/calibration/zladder")
def plot_z_ladder(body: ZLadderBody) -> dict[str, Any]:
    """Pen-height ladder for the UUNA TEK (docs/UUNATEK.md step 4): one plot
    of short parallel strokes, stroke i lowered to z_start + i*z_step mm
    (refused outside 0..12). A normal job through ``manager.start_plot`` with the
    bed check, so Stop, Pause and the envelope apply. Refused unless the
    active backend drives a UUNA TEK (the simulator standing in counts)."""
    try:
        if manager.active_machine() != "uunatek":
            raise RuntimeError("the pen-height ladder is for the UUNA TEK (pen heights in mm): "
                               "select its backend, or the simulator standing in for it")
        heights = calibration.z_heights(body.z_start, body.z_step, body.count)
        params = session.params_for(manager.active_id)
        if "layer_pen_z_down" in type(params).model_fields:   # the simulator has none
            params = type(params)(**params.model_dump(),
                                  layer_pen_z_down={i + 1: z for i, z in enumerate(heights)})
        doc = calibration.z_ladder(heights, body.x, body.y, body.length, body.spacing)
        manager.start_plot(doc, params, bed=manager.machine_bed(params))
    except ValueError as e:
        raise _fail(e, 422)
    except RuntimeError as e:
        raise _fail(e)
    listed = ", ".join(f"{z:g}" for z in heights)
    bus.emit({"type": "job", "kind": "message",
              "message": f"pen-height ladder, left to right: {listed} mm"})
    return {**manager.status(), "heights": heights}


# -- project ------------------------------------------------------------------------------


@router.get("/project")
def get_project() -> dict[str, Any]:
    return _project_payload()


class ProjectPatch(BaseModel):
    name: str | None = None
    guide: PaperGuide | None = None
    view: str | None = None
    plot_options: PlotOptions | None = None


@router.put("/project")
def patch_project(body: ProjectPatch) -> dict[str, Any]:
    session.update_project(body.model_dump(exclude_none=True))
    return _project_payload()


class BedBody(BaseModel):
    width: float
    height: float


@router.post("/project/bed")
def set_project_bed(body: BedBody) -> dict[str, Any]:
    """The bed the open project is made for (mm; 10..1200 each). Changes
    the bed only: layers keep their transforms. One undo step. The canvas,
    sheets, exports and the "bed" crop follow it; whether a drawing fits the
    machine is still checked against the active machine's bed at plot time."""
    try:
        session.set_bed(body.width, body.height)
    except ValueError as e:
        raise _fail(e, 400)
    return _project_payload()


@router.post("/project/new")
def new_project(body: dict[str, Any] | None = None) -> dict[str, Any]:
    _replace_project((Project(),{}, {},{}, {},[]),None,(body or {}).get("recovery_action"))
    return _project_payload()


@router.get("/projects")
def list_projects() -> list[str]:
    root = settings_store.settings.projects_dir()
    if not root.exists():
        return []
    return sorted(d.name for d in root.iterdir() if (d / "project.json").exists())


class SaveBody(BaseModel):
    name: str | None = None


@router.post("/project/save")
def save_project(body: SaveBody) -> dict[str, str]:
    with session._recovery_write_lock:
        with session._lock:
            if body.name and body.name != session.project.name:
                session._checkpoint()
                session.project.name = body.name
            snapshot = session.capture_recovery()
        name = project_io.safe_name(snapshot.project.name)
        target = settings_store.settings.projects_dir() / name
        try:
            project_io.save_project(snapshot.project,snapshot.source_geometry,snapshot.svg_files,target,
                                   assets=snapshot.assets,staging_documents=snapshot.staging_documents,
                                   history=snapshot.history)
        except OSError as exc: raise _fail(exc,400)
        with session._lock:
            status = session.recovery_status()
            if status["session_id"] == snapshot.session_id:
                session.project_dir = str(target)
                if status["revision"] == snapshot.revision:
                    session.mark_saved()
                    session.recovery_store.discard(snapshot.session_id)
        return {"saved":str(target)}


class LoadBody(BaseModel):
    name: str
    recovery_action: str | None = None


@router.post("/project/load")
def load_project(body: LoadBody) -> dict[str, Any]:
    target = settings_store.settings.projects_dir() / project_io.safe_name(body.name)
    try:
        project, geometry, svg_files, assets, staging_documents, history = project_io.load_project(target)
    except FileNotFoundError as e:
        raise _fail(e, 404)
    except Exception as e:
        raise _fail(e, 400)
    _replace_project((project,geometry,svg_files,assets,staging_documents,history),str(target),body.recovery_action)
    return _project_payload()


@router.get("/project/export.zip")
def export_project() -> Response:
    # Export remains an explicit save, using the same detached/revision-safe path.
    with session._recovery_write_lock:
        saved = save_project(SaveBody())
        target = FsPath(saved["saved"])
        data = project_io.export_zip(target)
    return Response(content=data,media_type="application/zip",
                    headers={"Content-Disposition":f'attachment; filename="{target.name}.zip"'})


@router.post("/project/import")
async def import_project(file: UploadFile, recovery_action: str | None = Query(default=None)) -> dict[str, Any]:
    data = await file.read()
    name = FsPath(file.filename or "imported").stem
    import tempfile
    try:
        with tempfile.TemporaryDirectory(prefix="axibridge-import-validation-") as work:
            folder = project_io.import_zip(data,FsPath(work),name)
            loaded = project_io.load_project(folder)
    except Exception as exc: raise _fail(exc,400)

    def install_validated_import():
        try:
            target = project_io.import_zip(data,settings_store.settings.projects_dir(),name)
        except Exception as exc: raise _fail(exc,400)
        return loaded,str(target)

    _replace_project(install_validated_import,None,recovery_action)
    return _project_payload()


# Recovery is machine-local and detached from named project folders.
_recovery_offered = False


def _recovery_checkpoint():
    try:
        for _ in range(3):
            entry = session.checkpoint_recovery()
            status = session.recovery_status()
            if entry["id"] == status["session_id"] and entry["revision"] == status["revision"]:
                return entry
        raise RuntimeError("project changed during checkpoint; try again")
    except Exception as exc:
        raise _fail(exc, 409)


def _guard_replacement(action):
    status = session.recovery_status()
    if not status["dirty"] or action == "discard":
        return status
    if action == "recover":
        entry = _recovery_checkpoint()
        return {"session_id":entry["id"],"revision":entry["revision"]}
    if action == "save":
        save_project(SaveBody())
        status = session.recovery_status()
        if not status["dirty"]: return status
        raise HTTPException(409,"project changed during save; try again")
    raise HTTPException(409,"unsaved work: choose Save, Continue with recovery, Discard or Cancel")


def _replace_project(loaded,project_dir,action):
    # Disk checkpoints and project transitions serialize; ordinary edits remain
    # possible during disk I/O, then a revision check prevents their loss.
    with session._recovery_write_lock:
        token = _guard_replacement(action)
        with session._lock:
            current = session.recovery_status()
            if (token["session_id"],token["revision"]) != (current["session_id"],current["revision"]):
                raise HTTPException(409,"project changed during recovery; try again")
            if callable(loaded): loaded,project_dir = loaded()
            if action == "discard": session.recovery_store.discard(current["session_id"])
            project,geometry,svg,assets,staging,history = loaded
            session.project = project
            session.project_dir = project_dir
            session.source_geometry = geometry
            session.svg_files = svg
            session.staging_documents = staging
            asset_store.replace_all(assets)
            session._shaped_cache.clear(); session._tween_cache.clear(); session._clip_cache.clear()
            session._occlusion_cache.clear()
            session.restore_history(history)
            session.begin_project()
            gencache.clear(); trajectory.clear_cache()


@router.get("/recovery")
def recovery_entries():
    global _recovery_offered
    offered = not _recovery_offered and not session.recovery_status()["dirty"]
    entries = session.recovery_store.list_entries()
    return {"entries": entries, "offered": offered,
            "limitation": "Only kept project content is recovered. Unkept bench drafts are excluded."}


@router.post("/recovery/checkpoint")
def recovery_checkpoint():
    if not session.recovery_status()["dirty"]:
        return {"checkpointed": False, **session.recovery_status()}
    return {"checkpointed": True, **_recovery_checkpoint()}


@router.post("/recovery/{recovery_id}/restore")
def recovery_restore(recovery_id: str, body: dict[str,Any] | None = None):
    try:
        metadata, loaded = session.recovery_store.load(recovery_id)
    except Exception as exc: raise _fail(exc,400)
    with session._recovery_write_lock:
        _replace_project(loaded,metadata.get("project_dir"),(body or {}).get("recovery_action"))
        with session._lock:
            session._recovery_baseline = None
            session._recovery_session_id = recovery_id
            session._recovery_revision = metadata["revision"]
            session._recovery_metadata = metadata
    return _project_payload()


@router.post("/recovery/{recovery_id}/discard")
def recovery_discard(recovery_id: str):
    try: session.recovery_store.discard(recovery_id)
    except Exception as exc: raise _fail(exc,400)
    return {"discarded": recovery_id}


class SelectionBody(BaseModel):
    targets: list[dict[str,str]]


class SelectionTransformBody(SelectionBody):
    delta: compose.Affine


class ReparentBody(SelectionBody):
    parent_id: str | None = None
    before_id: str | None = None


@router.post("/compose/groups")
def create_group(body: dict[str,Any]):
    try:
        g = session.create_group(body.get("targets",[]),body.get("name","Group"))
        return {"group":g.model_dump(),"project":_project_payload()}
    except Exception as exc: raise _fail(exc,400)


@router.patch("/compose/groups/{group_id}")
def update_group(group_id: str, patch: dict[str,Any]):
    try: session.update_group(group_id,patch)
    except Exception as exc: raise _fail(exc,400)
    return _project_payload()


@router.post("/compose/groups/{group_id}/ungroup")
def ungroup(group_id: str):
    try: targets = session.ungroup(group_id)
    except Exception as exc: raise _fail(exc,400)
    return {"targets":targets,"project":_project_payload()}


@router.post("/compose/selection/transform")
def transform_selection(body: SelectionTransformBody):
    try: targets = session.transform_selection(body.targets,body.delta)
    except Exception as exc: raise _fail(exc,400)
    return {"targets":targets,"project":_project_payload()}


@router.post("/compose/selection/reparent")
def reparent_selection(body: ReparentBody):
    try: targets = session.reparent_selection(body.targets,body.parent_id,body.before_id)
    except Exception as exc: raise _fail(exc,400)
    return {"targets":targets,"project":_project_payload()}


@router.post("/compose/selection/duplicate")
def duplicate_selection(body: SelectionBody):
    try: targets = session.duplicate_selection(body.targets)
    except Exception as exc: raise _fail(exc,400)
    return {"targets":targets,"project":_project_payload()}


@router.post("/compose/selection/delete")
def delete_selection(body: SelectionBody):
    try: removed = session.delete_selection(body.targets)
    except Exception as exc: raise _fail(exc,400)
    return {"removed":removed,"project":_project_payload()}


@router.post("/compose/selection/ungroup")
def ungroup_selection(body: SelectionBody):
    try: targets = session.ungroup_selection(body.targets)
    except Exception as exc: raise _fail(exc,400)
    return {"targets":targets,"project":_project_payload()}


@router.post("/recovery/ack")
def recovery_ack():
    global _recovery_offered
    _recovery_offered = True
    return {"acknowledged":True}
