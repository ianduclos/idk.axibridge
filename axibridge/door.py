"""The Python door: a stateless worker for the native app (native/DOCUMENT.md section F).

    .venv/bin/python -m axibridge.door

The native app starts this process from the repo's `.venv` when it needs a module the Rust
engine lacks, and talks to it over stdin and stdout. Nothing here changes the web app: the
worker has its own asset store and generate memo (they are process-wide singletons), needs
no port, takes no lock and touches no project. It is stateless apart from those caches.

Framing (little endian): every request and every reply is `u64 length` + that many bytes.

    request: str command | str header JSON | payload
    reply:   u8 status (0 ok, 1 error, 2 progress) | str header JSON | payload
    str:     u32 byte length + UTF-8

The payload of `generate` and `apply` is a request in the parity harness's binary format
(`AXEN0001`, `native/engine/src/io.rs`, `native/engine/parity/common.py`): kind (0 source,
1 effect), module id, params JSON, ctx JSON, doc. Their reply's payload is a doc in that same
encoding, coordinates as raw f64 bits, never decimal text. Other commands have no payload.

Commands:

- `hello`: the Python build and each module's `output_rev` (1 until modules declare one).
- `catalog`: `/api/state`'s `modules`, the fonts, and the Gesture Studies library and studies
  for the pickers.
- `generate`: header `{keep, roll, placement, view, frame_offset, assets}`. With `keep` the
  params pass `complete_params` (and, unless `roll` is false, the seed roll) exactly as
  `Session.add_generated_layer` / `regenerate_layer` pass them, and the reply's header carries
  the completed params and, unless `placement` is false, the layer's opening `transform`
  (`Session._placement_transform` for `view`) and `frame_follow`. `frame_offset` is folded into
  the module's time axis as `Session._effective_gen_params` folds it. The reply's doc is the
  full-precision document (every layer, names and colours).
- `apply`: one effect step on the payload's paths with the payload's ctx (the full
  `EffectContext`), as `compose` calls it.
- `complete_effect`: header `{effect, params, previous}`: `complete_params` for a kept step.
- `keep_group`: header `{params, view, assets}`: a Gesture Studies study kept as a group
  (`Session.keep_gesture_study_group`); the reply's payload holds each member's geometry, its header the pens the
  group uses and those the machine's library lacks (`pens_new`), which the door does not store.
- `keep_synthesis`: header `{params, view, assets}`: a Synthesis score kept as a group (`Session.keep_synthesis`,
  a new group), in `keep_group`'s reply shape. Swapping a kept group (`replace`) is the document's own work.
- `synthesis`: header `{op, body}`: the Synthesis bench's score operations as `/api/synthesis/*` answers them
  (`catalogue`, `start`, `compose`, `recompose`, `lock`, `unlock`, `hold`, `validate`); nothing is saved.
- The door is stateless: it never writes a machine-level store (`_stateless`).
  `generate` without `keep` also answers the source's preview report (`styles`, `extra`; a time-axis process adds
  `extra.process`: the step's turn, telemetry and metadata, and `trace`, each numeric telemetry value from the first step
  to this one).
- `placement_frame`: header `{module, params}`: the source's declared frame (`set_view` turns a
  layer placed by its frame through it).
- `frames`: header `{paths, frames, start, every}`: a frame sequence's JPEG frames from a video or several
  images, as `POST /api/assets/sequence` makes them (its own helpers); the reply lists their sizes, the payload
  holds them one after another. Nothing is stored.

- `mosca`: header `{op, ...}`: the Mosca recording bench's reads, as `/api/mosca/*` answers them (`recordings`,
  `prepare {id}`, `info {recording}`), and `bytes {recording}`: a prepared recording's compact NPZ as the payload, for
  the document to store beside a kept layer as `Session.add_generated_layer` stores it. Nothing is written: the
  mosca-draw folder is only read, and a prepared recording lives in this process's cache.

- `linedraw`: header `{op, assets, ...}`: the Linedraw v3 bench's analysis and drawing jobs, as `/api/linedraw/*`
  answers them (`linedraw_api`): `status` (the local models' readiness), `start {params, operation, revision}`
  (`analyze` or `render`; answers the job at once), `get {id}` (its state, progress and, once complete, the result:
  the accepted params with detected faces and identities, the preview's components in millimetres, warnings) and
  `cancel {id}` (cooperative: the model process group is ended by the job itself). The jobs run on the job manager's
  own thread in this process, so polling and cancelling never wait for one; nothing touches a project.

Progress (additive): a request whose header carries `"progress": true` may be answered by any number of progress
frames before its reply, each `u8 2 | str header JSON {frac, msg} | no payload`: `registry.report_progress` as the
web app's bench status bar receives it (`X-Axb-Task`, docs/MODULES.md "Bench status bar"), throttled the same way. A
request without it gets no frames, so a client that does not know them is unaffected.

`assets` is `{name: path}`; changed files are loaded into this process's store, names no longer
listed are dropped. The worker exits when stdin closes (its parent went away, however) and
when its parent process changes (an orphan never outlives the app).
"""
from __future__ import annotations

import io
import json
import os
import struct
import sys
import threading
import time
import traceback
from typing import Any

MAGIC = b"AXEN0001"


# --- the binary format ---------------------------------------------------------------------

class _Reader:
    def __init__(self, buf: bytes, pos: int = 0):
        self.buf, self.pos = buf, pos

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.buf):
            raise ValueError("truncated input")
        out = self.buf[self.pos:self.pos + n]
        self.pos += n
        return out

    def u8(self) -> int:
        return self.take(1)[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.take(8))[0]

    def i64(self) -> int:
        return struct.unpack("<q", self.take(8))[0]

    def f64(self) -> float:
        return struct.unpack("<d", self.take(8))[0]

    def str(self) -> str:
        return self.take(self.u32()).decode()

    def paths(self):
        import numpy as np
        from .model import Path
        out = []
        for _ in range(self.u64()):
            filled = self.u8() == 1
            n = self.u64()
            raw = self.take(16 * n)
            pts = [tuple(p) for p in np.frombuffer(raw, dtype="<f8").reshape(n, 2).tolist()]
            out.append(Path(points=pts, filled=filled))
        return out

    def doc(self):
        layers = []
        for _ in range(self.u32()):
            lid = self.i64()
            name = self.str()
            color = self.str()
            layers.append((lid, name, color, self.paths()))
        w, h = self.f64(), self.f64()
        source = self.str()
        return layers, (None if w != w else w), (None if h != h else h), source


def _str(s: str) -> bytes:
    b = s.encode()
    return struct.pack("<I", len(b)) + b


def encode_paths(paths) -> bytes:
    import numpy as np
    parts = [struct.pack("<Q", len(paths))]
    for p in paths:
        parts.append(struct.pack("<BQ", 1 if p.filled else 0, len(p.points)))
        if len(p.points):
            parts.append(np.asarray(p.points, dtype="<f8").reshape(-1, 2).tobytes())
    return b"".join(parts)


def encode_doc(doc) -> bytes:
    """A `PathDocument` in the harness's doc encoding."""
    parts = [struct.pack("<I", len(doc.layers))]
    for layer in doc.layers:
        parts.append(struct.pack("<q", int(layer.id)) + _str(layer.name or "") + _str(layer.color or "")
                     + encode_paths(layer.paths))
    nan = float("nan")
    parts.append(struct.pack("<dd", nan if doc.width is None else float(doc.width),
                             nan if doc.height is None else float(doc.height)))
    parts.append(_str(doc.source or ""))
    return b"".join(parts)


def decode_request(buf: bytes) -> dict[str, Any]:
    """An `AXEN0001` request: {kind, module, params, ctx, layers, width, height, source, assets_dir}."""
    if buf[:8] != MAGIC:
        raise ValueError("not an AXEN0001 request")
    r = _Reader(buf, 8)
    kind = r.u8()
    module = r.str()
    params = json.loads(r.str() or "{}")
    ctx_text = r.str()
    layers, w, h, source = r.doc()
    assets_dir = r.str() if r.pos < len(buf) else ""
    return {"kind": kind, "module": module, "params": params, "ctx": json.loads(ctx_text) if ctx_text else None,
            "layers": layers, "width": w, "height": h, "source": source, "assets_dir": assets_dir}


# --- the worker ----------------------------------------------------------------------------

def _stateless() -> None:
    """The door never writes a machine-level store (`CONFIG_DIR`: pens.json, settings, the module library, the gallery,
    saved studies): it is a worker the app starts beside the Python app, which keeps those stores in its memory and
    rewrites them whole, so a write from here would land behind its back. Reads stay as they are; a JSON store's save
    and any file replaced or renamed into `CONFIG_DIR` raise instead, so a module that tries says so loudly."""
    from . import stores
    root = os.path.realpath(stores.CONFIG_DIR)

    def inside(path) -> bool:
        target = os.path.realpath(os.path.abspath(os.fspath(path)))
        try:
            return os.path.commonpath([root, target]) == root
        except ValueError:
            return False

    def refuse(what) -> PermissionError:
        return PermissionError(f"the Python door is stateless: it does not write {what} (the app's machine stores)")

    def json_save(self, obj) -> None:
        raise refuse(self.path)
    stores._JsonStore.save = json_save
    for name in ("replace", "rename"):
        real = getattr(os, name)

        def guarded(src, dst, *args, _real=real, **kwargs):
            if inside(dst):
                raise refuse(dst)
            return _real(src, dst, *args, **kwargs)
        setattr(os, name, guarded)


class Door:
    def __init__(self) -> None:
        from .registry import load_builtin_modules
        load_builtin_modules()
        _stateless()
        #: name -> (path, size, mtime_ns) of what is in this process's asset store
        self.assets: dict[str, tuple[str, int, int]] = {}

    # -- assets

    def use_assets(self, table: dict[str, str] | None) -> None:
        from .assets import asset_store
        if table is None:
            return
        wanted = {}
        for name, path in table.items():
            st = os.stat(path)
            wanted[name] = (path, st.st_size, st.st_mtime_ns)
        if wanted == self.assets:
            return
        if set(self.assets) - set(wanted):
            # A name dropped: rebuild the store (replace_all also clears the decode caches).
            asset_store.replace_all({n: open(p, "rb").read() for n, (p, _, _) in wanted.items()})
        else:
            for name, facts in wanted.items():
                if self.assets.get(name) != facts:
                    asset_store.put(name, open(facts[0], "rb").read())
        self.assets = wanted

    # -- commands

    def hello(self, _h: dict) -> dict:
        from .registry import _EFFECTS, _SOURCES
        revs = {mid: int(getattr(type(m), "output_rev", 1)) for mid, m in {**_SOURCES, **_EFFECTS}.items()}
        return {"door": 1, "python": sys.version.split()[0], "pid": os.getpid(), "build": _build(),
                "sources": sorted(_SOURCES), "effects": sorted(_EFFECTS), "output_rev": revs}

    def catalog(self, _h: dict) -> dict:
        from .registry import describe_modules
        out: dict[str, Any] = {"modules": describe_modules(), "fonts": _fonts()}
        try:
            out["gesture_studies"] = _gesture_studies()
        except Exception as e:  # the pickers fall back to text fields
            out["gesture_studies"] = None
            out["gesture_studies_error"] = str(e)
        return out

    def generate(self, h: dict, payload: bytes) -> tuple[dict, bytes]:
        from . import gencache
        from .registry import fold_time_axis, get_source
        from .session import Session
        req = decode_request(payload)
        if req["kind"] != 0:
            raise ValueError("generate takes a source request")
        self.use_assets(h.get("assets"))
        module = req["module"]
        src = get_source(module)
        params = dict(req["params"])
        keep = bool(h.get("keep"))
        if keep and h.get("roll", True):
            params = Session._rolled_seed(src, params)
        if keep:
            params = Session._completed(src, params)
        shift = float(h.get("frame_offset") or 0.0)
        effective = fold_time_axis(src, params, shift) if shift else params
        doc = gencache.generate_cached(src, effective)
        header: dict[str, Any] = {"module": module, "params": params, "rev": int(getattr(type(src), "output_rev", 1)),
                                  "label": src.label}
        if not keep:
            # A bench's preview: how each run of paths is inked, and what else the bench shows beside the drawing
            # (Gesture Studies: each measuring device's run, the measurement roles Keep splits off).
            styles = getattr(src, "preview_styles", None)
            extra = getattr(src, "preview_extra", None)
            if styles is not None and (runs := styles(doc)):
                header["styles"] = runs
            if extra is not None and (more := extra(doc)):
                header["extra"] = more
            # A time-axis process: the step's own report (turn, telemetry, metadata), as /api/generators/preview
            # answers it, for the bench's trace.
            from .process import ProcessModule
            if isinstance(src, ProcessModule):
                pp = src.Params(**effective)
                run = src.trajectory(pp)
                turn = min(int(getattr(pp, src.time_axis)), len(run.steps) - 1)
                if turn >= 0:
                    meta = run.metadata[turn] if run.metadata else {}
                    # `trace`: every numeric telemetry value from the first step to this one (the run is already
                    # made), so the bench charts the essential variables over time, not only the steps it visited.
                    keys = [k for k, v in run.telemetry[turn].items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
                    trace = {k: [float(t.get(k)) if isinstance(t.get(k), (int, float)) else None for t in run.telemetry[:turn + 1]] for k in keys}
                    header.setdefault("extra", {})["process"] = {**meta, "turn": turn, "telemetry": run.telemetry[turn], "trace": trace}
        if keep and h.get("placement", True):
            s = Session()
            s.project.view = "portrait" if h.get("view") == "portrait" else "landscape"
            paths = [p for layer in doc.layers for p in layer.paths]
            header["transform"] = s._placement_transform(module, params, doc, paths).model_dump()
            header["frame_follow"] = Session._sequence_driven(module, params)
        return header, encode_doc(doc)

    def apply(self, h: dict, payload: bytes) -> tuple[dict, bytes]:
        from .model import PathDocument, Layer
        from .registry import EffectContext, get_effect
        req = decode_request(payload)
        if req["kind"] != 1:
            raise ValueError("apply takes an effect request")
        self.use_assets(h.get("assets"))
        eff = get_effect(req["module"])
        params = eff.Params(**req["params"])
        ctx = EffectContext(**(req["ctx"] or {}))
        paths = req["layers"][0][3] if req["layers"] else []
        out = eff.apply(paths, params, ctx)
        doc = PathDocument(layers=[Layer(id=0, name="", paths=list(out))])
        return {"effect": req["module"], "rev": int(getattr(type(eff), "output_rev", 1))}, encode_doc(doc)

    def keep_group(self, h: dict) -> tuple[dict, bytes]:
        """`Session.keep_gesture_study_group(params)` in a throwaway session: the group a Gesture Studies study keeps
        as (a voices study, measuring devices on, or measurements the study draws itself), exactly as the web bench's
        Keep makes it. The header: the group, its layers in drawing order and the pens they use (any missing pen is
        added to the machine's pen library, as the web app does); `minted`: the layers' ids in the order the session
        made them (the document mints its own ids in that order); the payload: one doc layer per member, its source
        geometry. A study that keeps as one layer is refused, as the session refuses it."""
        from . import gesture_studies_session as GSS
        from .model import Layer, PathDocument
        from .registry import get_source
        from .session import Session
        from .stores import PenLibrary
        self.use_assets(h.get("assets"))
        s = Session()
        s.project.view = "portrait" if h.get("view") == "portrait" else "landscape"
        # The keep chooses pens from the machine's library as it is on disk now, and adds the ones it lacks to a copy
        # held here only: those come back in the reply (`pens_new`), for the app to store the way its Pens editor
        # does. Their ids were minted before the group's.
        held = PenLibrary()
        held._persist = lambda: None
        known = {p.id for p in held.all()}
        machine, GSS.pen_library = GSS.pen_library, held
        try:
            group, layers = s.keep_gesture_study_group(dict(h["params"]))
        finally:
            GSS.pen_library = machine
        new = [p for p in held.all() if p.id not in known]
        pens_minted = len(new)
        devices = [d["id"] for d in (layers[0].source.params or {}).get("devices") or []] if layers else []
        made = [x for x in layers if not (x.source.params or {}).get("measure_device")]
        made += sorted((x for x in layers if (x.source.params or {}).get("measure_device")),
                       key=lambda x: devices.index(x.source.params["measure_device"]))
        used = {x.pen_id for x in layers if x.pen_id}
        header = {"group": group.model_dump(mode="json"), "layers": [x.model_dump(mode="json") for x in layers],
                  "minted": [x.id for x in made], "pens_minted": pens_minted,
                  "pens_new": [p.model_dump(mode="json") for p in new],
                  "pens_used": {pid: pen.model_dump(mode="json") for pid, pen in s.project.pens_used.items() if pid in used},
                  "rev": int(getattr(type(get_source("gesture_studies")), "output_rev", 1))}
        doc = PathDocument(layers=[Layer(id=i + 1, name=x.id, paths=list(s.source_geometry[x.id])) for i, x in enumerate(layers)])
        return header, encode_doc(doc)

    def synthesis(self, h: dict) -> dict:
        """The Synthesis bench's score operations, as `/api/synthesis/*` answers them (`synthesis_api`): `op` is
        `catalogue`, `start`, `compose`, `recompose`, `lock`, `unlock`, `hold` or `validate`, `body` that route's
        body. Whole scores in, whole scores out; nothing is saved (saved syntheses are only listed)."""
        from fastapi import HTTPException
        from . import synthesis_api as A
        routes = {"start": (A.start, A.Start), "compose": (A.compose, A.Compose), "recompose": (A.recompose, A.Recompose),
                  "lock": (A.lock, A.Ids), "unlock": (A.unlock, A.Ids), "hold": (A.hold, A.Hold), "validate": (A.validate, A.Ids)}
        op = h.get("op")
        try:
            if op == "catalogue":
                return A.catalogue()
            if op not in routes:
                raise ValueError(f"unknown synthesis op: {op!r}")
            fn, body = routes[op]
            return fn(body(**(h.get("body") or {})))
        except HTTPException as e:
            raise ValueError(str(e.detail)) from e

    def keep_synthesis(self, h: dict) -> tuple[dict, bytes]:
        """`Session.keep_synthesis(params)` in a throwaway session: a score kept as a group, one member per score
        layer that drew (and Measure), exactly as the web bench's Keep makes it, in `keep_group`'s reply shape. The
        document swaps a kept group itself (`replace`): Python's session holds no such group here."""
        from . import gesture_studies_session as GSS
        from . import synthesis_session as SS
        from .model import Layer, PathDocument
        from .registry import get_source
        from .session import Session
        from .stores import PenLibrary
        self.use_assets(h.get("assets"))
        s = Session()
        s.project.view = "portrait" if h.get("view") == "portrait" else "landscape"
        held = PenLibrary()
        held._persist = lambda: None
        known = {p.id for p in held.all()}
        machine = (GSS.pen_library, SS.pen_library)
        GSS.pen_library = SS.pen_library = held
        try:
            group, layers = s.keep_synthesis(dict(h["params"]))
        finally:
            GSS.pen_library, SS.pen_library = machine
        new = [p for p in held.all() if p.id not in known]
        used = {x.pen_id for x in layers if x.pen_id}
        header = {"group": group.model_dump(mode="json"), "layers": [x.model_dump(mode="json") for x in layers],
                  "minted": [x.id for x in layers], "pens_minted": len(new),
                  "pens_new": [p.model_dump(mode="json") for p in new],
                  "pens_used": {pid: pen.model_dump(mode="json") for pid, pen in s.project.pens_used.items() if pid in used},
                  "rev": int(getattr(type(get_source("synthesis")), "output_rev", 1))}
        doc = PathDocument(layers=[Layer(id=i + 1, name=x.id, paths=list(s.source_geometry[x.id])) for i, x in enumerate(layers)])
        return header, encode_doc(doc)

    def mosca(self, h: dict) -> tuple[dict, bytes]:
        """The Mosca recording bench's reads (`mosca_api`): `recordings`, `prepare {id}`, `info {recording}`, and
        `bytes {recording}` (the prepared recording's compact NPZ as the payload). The mosca-draw folder is only read;
        a prepared recording stays in this process's cache, as it does in the web app's."""
        from . import mosca as M
        self.use_assets(h.get("assets"))
        op = h.get("op")
        if op == "recordings":
            return {"recordings": M.list_recordings()}, b""
        if op == "prepare":
            return M.prepare_recording(str(h["id"])), b""
        if op == "info":
            return M.recording_info(str(h["recording"])), b""
        if op == "bytes":
            data = M.recording_bytes(str(h["recording"]))
            return {"recording": h["recording"], "size": len(data)}, data
        raise ValueError(f"unknown mosca op: {op!r}")

    def linedraw(self, h: dict) -> dict:
        """The Linedraw v3 bench's jobs (`linedraw_api`): `status`, `start`, `get`, `cancel`. A job reads its image from
        this process's asset store (the `assets` table names it); its evidence is cached in this process as in the web
        app's, so a later `generate` of the same recipe (Keep) reuses it."""
        from .linedraw import runtime
        from .linedraw.jobs import manager
        self.use_assets(h.get("assets"))
        op = h.get("op")
        if op == "status":
            return runtime.status()
        if op == "start":
            return manager.start(str(h.get("revision") or "native"), dict(h.get("params") or {}), str(h.get("operation") or ""))
        if op in ("get", "cancel"):
            try:
                return getattr(manager, op)(str(h.get("id") or ""))
            except KeyError:
                raise ValueError("Drawing job expired") from None
        raise ValueError(f"unknown linedraw op: {op!r}")

    def placement_frame(self, h: dict) -> dict:
        from .registry import get_source
        frame = get_source(h["module"]).placement_frame(h.get("params") or {})
        return {"frame": None if frame is None else [float(frame[0]), float(frame[1])]}

    def frames(self, h: dict) -> tuple[dict, bytes]:
        """A frame sequence's frames, exactly as ``POST /api/assets/sequence`` makes them (the route's own helpers):
        one video (by extension) decoded, or several images in file-name order, the frames chosen by ``frames``,
        ``start`` and ``every``, each re-encoded as a JPEG. Read from files; nothing is stored here (the document
        keeps them). Returns the frames' sizes and their bytes one after another."""
        from PIL import Image, ImageOps
        from fastapi import HTTPException
        from .api import _MAX_SEQUENCE_FRAMES, _VIDEO_EXTS, _extract_video_frames, _reencode_jpeg, _select_indices
        paths = [str(p) for p in h.get("paths") or []]
        if not paths:
            raise ValueError("no files")
        frames, start, every = h.get("frames"), int(h.get("start") or 0), h.get("every")
        ext = os.path.splitext(paths[0])[1].lower()
        try:
            if len(paths) == 1 and ext in _VIDEO_EXTS:
                with open(paths[0], "rb") as f:
                    jpegs = _extract_video_frames(f.read(), ext, frames, start, every)
            else:
                blobs = []
                for p in sorted(paths, key=os.path.basename):
                    with open(p, "rb") as f:
                        if b := f.read():
                            blobs.append(b)
                if not blobs:
                    raise ValueError("no image data")
                n = min(_MAX_SEQUENCE_FRAMES, frames) if frames else frames
                blobs = [blobs[i] for i in _select_indices(len(blobs), n, start, every)]
                jpegs = [_reencode_jpeg(ImageOps.exif_transpose(Image.open(io.BytesIO(b)))) for b in blobs]
        except HTTPException as e:  # the route's selection refusals, as one line
            raise ValueError(str(e.detail)) from None
        return {"sizes": [len(j) for j in jpegs]}, b"".join(jpegs)

    def complete_effect(self, h: dict) -> dict:
        from .registry import get_effect
        eff = get_effect(h["effect"])
        return {"params": eff.complete_params(h.get("params") or {}, h.get("previous"))}


def _build() -> str:
    """The checkout's commit, informational (REV decides)."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        head = open(os.path.join(root, ".git", "HEAD")).read().strip()
        if head.startswith("ref: "):
            ref = os.path.join(root, ".git", head[5:])
            if os.path.exists(ref):
                return open(ref).read().strip()[:12]
            packed = os.path.join(root, ".git", "packed-refs")
            for line in open(packed):
                if line.strip().endswith(head[5:]):
                    return line.split()[0][:12]
        return head[:12]
    except OSError:
        return ""


def _fonts() -> list[dict[str, str]]:
    """`api._fonts_payload` without importing the web app."""
    from . import system_fonts
    from .assets import asset_store
    fonts = [{"id": f.id, "label": f.label, "source": f.source} for f in system_fonts.catalogue()]
    fonts += [{"id": n, "label": label, "source": "uploaded"} for n, label in asset_store.font_names()]
    return fonts


def _gesture_studies() -> dict:
    """`GET /api/gesture-studies` without the web app (no thumbnails)."""
    from .gesture_studies_store import gesture_study_store
    from .sources._gesture_studies import devices as DV
    from .sources._gesture_studies import frozen_library as FL
    from .sources._gesture_studies import studies as ST
    from .sources.gesture_studies import frozen_from

    def out(study, builtin):
        return {**study.model_dump(mode="json"), "builtin": builtin, "defaults": ST.defaults(study)}
    saved = gesture_study_store.list()
    return {"studies": [out(ST.check_study(s), True) for s in ST.builtin_studies()]
            + [out(s, False) for s in saved["items"]],
            "warnings": saved["warnings"],
            "library": {k: FL.options(k) for k in ("hand", "tempo", "dance_trail")},
            "devices": DV.catalogue(), "snapshot": FL.current_snapshot(), "frozen_from": frozen_from()}


# --- the loop ------------------------------------------------------------------------------

def _read_exact(f, n: int) -> bytes | None:
    chunks, left = [], n
    while left:
        b = f.read(left)
        if not b:
            return None
        chunks.append(b)
        left -= len(b)
    return b"".join(chunks)


def _watch_parent(parent: int) -> None:
    """Exits when the parent process is gone, even mid-request (stdin EOF only shows between
    requests)."""
    while True:
        time.sleep(1.0)
        if os.getppid() != parent:
            os._exit(0)


def serve(inp, out) -> None:
    door = None
    while True:
        command = "?"
        head = _read_exact(inp, 8)
        if head is None:
            return
        (n,) = struct.unpack("<Q", head)
        body = _read_exact(inp, n)
        if body is None:
            return
        try:
            r = _Reader(body)
            command = r.str()
            header = json.loads(r.str() or "{}")
            payload = body[r.pos:]
            if door is None:
                door = Door()
            if command == "quit":
                _send(out, 0, {"bye": True}, b"")
                return
            with _progress_frames(out, bool(header.get("progress"))):
                reply, data = _dispatch(door, command, header, payload)
            _send(out, 0, reply, data)
        except Exception as e:  # one request failed; the worker goes on
            msg = (e.args[0] if isinstance(e, KeyError) and e.args else str(e)) or type(e).__name__
            # A refused request (bad params, an unknown module) is one line; anything else the trace.
            trace = "" if isinstance(e, (KeyError, ValueError)) else "\n" + traceback.format_exc()
            print(f"axibridge.door: {command}: {msg}{trace}", file=sys.stderr, flush=True)
            _send(out, 1, {"error": msg, "type": type(e).__name__}, b"")


def _dispatch(door: "Door", command: str, header: dict, payload: bytes) -> tuple[dict, bytes]:
    if command in ("generate", "apply"):
        return getattr(door, command)(header, payload)
    if command == "keep_group":
        return door.keep_group(header)
    if command == "keep_synthesis":
        return door.keep_synthesis(header)
    if command == "frames":
        return door.frames(header)
    if command == "mosca":
        return door.mosca(header)
    if command == "synthesis":
        return door.synthesis(header), b""
    if command == "linedraw":
        return door.linedraw(header), b""
    if command in ("hello", "catalog", "complete_effect", "placement_frame"):
        return getattr(door, command)(header), b""
    raise ValueError(f"unknown door command: {command!r}")


#: One frame at a time on stdout: a progress frame from a module's own thread never splits another frame.
_OUT = threading.Lock()


class _progress_frames:
    """`registry.report_progress` inside a request as progress frames (status 2) on `out`, when the request asked
    for them; throttled as the web app's sink (`events.progress_sink`): a frame when the message changes, the fraction
    moves by 2 %, or 0.1 s has passed. Nothing is sent once the request has answered."""

    def __init__(self, out, on: bool):
        self.out, self.on, self.open = out, on, False
        self.last = {"t": 0.0, "frac": -1.0, "msg": ""}

    def sink(self, frac, msg: str = "") -> None:
        if not self.open:
            return
        now = time.monotonic()
        moved = (frac or 0.0) - self.last["frac"] if frac is not None else 0.0
        if msg == self.last["msg"] and now - self.last["t"] < 0.1 and moved < 0.02:
            return
        self.last.update(t=now, frac=-1.0 if frac is None else frac, msg=msg)
        value = None if frac is None else round(min(max(float(frac), 0.0), 1.0), 3)
        try:
            _send(self.out, 2, {"frac": value, "msg": str(msg or "")}, b"")
        except (OSError, ValueError):
            self.open = False

    def __enter__(self):
        if self.on:
            from .registry import progress_scope
            self.open = True
            self.scope = progress_scope(self.sink)
            self.scope.__enter__()
        return self

    def __exit__(self, *exc):
        if self.on:
            self.open = False
            self.scope.__exit__(*exc)
        return False


def _send(out, status: int, header: dict, payload: bytes) -> None:
    body = bytes([status]) + _str(json.dumps(header)) + payload
    with _OUT:
        out.write(struct.pack("<Q", len(body)) + body)
        out.flush()


def main() -> None:
    os.environ.setdefault("AXIBRIDGE_NO_AUTOCONNECT", "1")
    inp = sys.stdin.buffer
    out = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)
    # Anything a module prints goes to stderr: stdout carries the protocol alone.
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = io.TextIOWrapper(os.fdopen(sys.stdout.fileno(), "wb", buffering=0), write_through=True)
    threading.Thread(target=_watch_parent, args=(os.getppid(),), daemon=True).start()
    serve(inp, out)


if __name__ == "__main__":
    main()
