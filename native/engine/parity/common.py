"""Shared setup for the engine parity harness.

Import BEFORE anything from axibridge: it points AXIBRIDGE_CONFIG_DIR at a
fresh temp dir, so no machine-level store is ever read or written, and it only
ever loads projects from a scratch COPY of ~/AxidrawProjects.
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path as P

PARITY = P(__file__).resolve().parent
ENGINE = PARITY.parent
REPO = ENGINE.parents[1]
#: `AXENGINE_BUILD=app` checks the engine as the native app links it: serde_json's
#: `preserve_order` on (Cargo unifies it in from the app) and the `app` profile
#: (native/DOCUMENT.md risk H2). The binary is then target/app/axengine.
APP_BUILD = os.environ.get("AXENGINE_BUILD") == "app"
BIN = ENGINE / "target" / ("app" if APP_BUILD else "release") / "axengine"

#: The bit-identical harnesses (parity, compose, project, bench, ...) prove only the bit-identical
#: ports. Fast marching is registered by default but is NOT bit-identical (RESULTS-rsfm.md); every
#: axengine these harnesses start leaves it to Python. `rsfm.py` measures it, passing "1" itself.
os.environ["AXENGINE_RSFM"] = "0"
#: rsoff: the offset fills erode from anchors by default (src/modules/
#: offset_anchor.rs), which is not bit-identical to Python. The harness pins
#: the reference route so every bit-identity check keeps its meaning; the
#: anchored route is checked in its own terms by offset_check.py (which sets
#: the variable per run). An explicit AXENGINE_OFFSET in the caller's
#: environment wins.
os.environ.setdefault("AXENGINE_OFFSET", "geos")
#: rsline: lineart_edges / lineart_hatch are bit-identical (RESULTS-rsline.md), so the harnesses
#: check the Rust route: pinned on, whatever the caller's environment says (AXENGINE_RSLINE=0 would
#: leave both ids to the door and parity.py would find no module to compare).
os.environ["AXENGINE_RSLINE"] = "1"
#: rsfx2: `hand` is bit-identical and stays in these harnesses; `eigen_fill` is not (its own
#: eigensolver, RESULTS-rsfx2.md), so "exact" leaves it to Python here. rsfx2.py measures it,
#: setting "1" itself.
os.environ["AXENGINE_RSFX2"] = "exact"

_cfg = tempfile.mkdtemp(prefix="axb-engine-parity-cfg-")
os.environ["AXIBRIDGE_CONFIG_DIR"] = _cfg
os.environ["AXIBRIDGE_NO_AUTOCONNECT"] = "1"
#: Gesture Studies draw in the fast mode by default (src/gesture/gfast.rs, RESULTS-gspeed.md); the
#: parity harnesses check the exact path, bit for bit, so every engine they start runs exact. A script
#: that wants the fast mode sets AXENGINE_GFAST=1 in its own subprocess's environment
#: (gspeed_sheets.py, gspeed_check.py, gspeed_profile.py --fast).
os.environ["AXENGINE_GFAST"] = "0"
sys.path.insert(0, str(REPO))

#: scratch dir for binary I/O, project copies and captured inputs (outside the
#: repo; kept between runs so captures are reused); override with AXENGINE_SCRATCH.
#:
#: NOT under $TMPDIR: macOS prunes files in /var/folders/.../T that have not been
#: accessed for a few days, file by file, leaving the directories. The project
#: copies were made with `shutil.copytree` (copy2), which carries the originals'
#: access and modification times (months old), so every copied file looked stale
#: to that cleaner the moment it was made: the copies were found emptied, the
#: directories left, and the old `copy_project` skipped re-copying because the
#: directory existed. ~/Library/Caches is not pruned by age.
_OLD_SCRATCH = P(tempfile.gettempdir()) / "axengine-parity"
SCRATCH = P(os.environ.get("AXENGINE_SCRATCH") or P.home() / "Library" / "Caches" / "axengine-parity")
SCRATCH.mkdir(parents=True, exist_ok=True)
if not os.environ.get("AXENGINE_SCRATCH") and _OLD_SCRATCH.is_dir():
    # one-time move of reusable captures from the old $TMPDIR location
    for _f in _OLD_SCRATCH.glob("capture-*.pkl"):
        if not (SCRATCH / _f.name).exists():
            shutil.copyfile(_f, SCRATCH / _f.name)
PROJECTS_SRC = P.home() / "AxidrawProjects"


def load_modules() -> None:
    from axibridge.registry import load_builtin_modules
    load_builtin_modules()


# --- binary I/O (matches src/io.rs) ------------------------------------------
#
# request:  b"AXEN0001" | u8 kind (0 source, 1 effect, 2 transform)
#           | u32 len + module id | u32 len + params JSON
#           | ctx: u32 len + ctx JSON (effects only, else len 0)
#           | doc
# doc:      u32 n_layers, per layer: i64 id, u32 len + name, u32 len + color, paths
#           (an effect's input is ONE layer: id 0, its paths)
#           then f64 width, f64 height (NaN = None), u32 len + source
# paths:    u64 count, per path u8 filled, u64 n, n * (f64 x, f64 y)  (little endian)
#           then optionally u32 len + assets dir (image modules: the folder whose
#           files are the asset store, as a project's assets/ on load)
# reply:    the same doc encoding.

def _str(s: str) -> bytes:
    b = s.encode()
    return struct.pack("<I", len(b)) + b


def encode_paths(paths) -> bytes:
    import numpy as np
    parts = [struct.pack("<Q", len(paths))]
    for p in paths:
        pts = p.points if hasattr(p, "points") else p[0]
        filled = p.filled if hasattr(p, "filled") else p[1]
        parts.append(struct.pack("<BQ", 1 if filled else 0, len(pts)))
        if len(pts):
            parts.append(np.asarray(pts, dtype="<f8").reshape(-1, 2).tobytes())
    return b"".join(parts)


def encode_doc(layers, width=None, height=None, source="") -> bytes:
    """layers: list of (id, name, color, paths)"""
    parts = [struct.pack("<I", len(layers))]
    for lid, name, color, paths in layers:
        parts.append(struct.pack("<q", int(lid)) + _str(name) + _str(color) + encode_paths(paths))
    nan = float("nan")
    parts.append(struct.pack("<dd", nan if width is None else float(width),
                             nan if height is None else float(height)))
    parts.append(_str(source))
    return b"".join(parts)


KIND = {"source": 0, "effect": 1, "transform": 2}


def encode_request(kind: str, module_id: str, params: dict, ctx: dict | None,
                   paths=None, doc_layers=None, width=None, height=None, assets_dir: str = "") -> bytes:
    if kind == "effect":
        doc = encode_doc([(0, "", "", paths)])
    elif kind == "transform":
        doc = encode_doc(doc_layers, width, height)
    else:
        doc = encode_doc([])
    return (b"AXEN0001" + struct.pack("<B", KIND[kind]) + _str(module_id)
            + _str(json.dumps(params)) + _str(json.dumps(ctx) if ctx is not None else "")
            + doc + (_str(assets_dir) if assets_dir else b""))


def decode_doc(buf: bytes):
    """-> (layers: [(id, name, color, [(ndarray (n,2), filled)])], width, height, source)"""
    import numpy as np
    pos = 0

    def take_str():
        nonlocal pos
        (n,) = struct.unpack_from("<I", buf, pos)
        pos += 4
        s = buf[pos:pos + n].decode()
        pos += n
        return s

    (nl,) = struct.unpack_from("<I", buf, pos)
    pos += 4
    layers = []
    for _ in range(nl):
        (lid,) = struct.unpack_from("<q", buf, pos)
        pos += 8
        name = take_str()
        color = take_str()
        (n,) = struct.unpack_from("<Q", buf, pos)
        pos += 8
        paths = []
        for _ in range(n):
            filled, m = struct.unpack_from("<BQ", buf, pos)
            pos += 9
            arr = np.frombuffer(buf, dtype="<f8", count=2 * m, offset=pos).reshape(m, 2)
            pos += 16 * m
            paths.append((arr, bool(filled)))
        layers.append((lid, name, color, paths))
    w, h = struct.unpack_from("<dd", buf, pos)
    pos += 16
    source = take_str()
    return layers, (None if w != w else w), (None if h != h else h), source


def project_files():
    """Every non-snapshot project.json under ~/AxidrawProjects (read-only)."""
    import re
    out = []
    if not PROJECTS_SRC.is_dir():
        return out
    for f in sorted(PROJECTS_SRC.rglob("project.json")):
        rel = f.relative_to(PROJECTS_SRC)
        # recovery snapshots carry a date suffix on their folder name
        if any(re.search(r"\d{4}-?\d{2}-?\d{2}", part) for part in rel.parts[:-1]):
            continue
        out.append(f)
    return out


_MANIFEST = ".axengine-manifest.json"


def _manifest(src_dir: P) -> list:
    """(relative path, size, mtime_ns) of every file in the original, sorted."""
    out = []
    for f in sorted(src_dir.rglob("*")):
        if f.is_file():
            st = f.stat()
            out.append([str(f.relative_to(src_dir)), st.st_size, st.st_mtime_ns])
    return out


def _copy_complete(dst: P, manifest: list) -> bool:
    try:
        if json.loads((dst / _MANIFEST).read_text()) != manifest:
            return False   # the original changed since the copy
    except (OSError, ValueError):
        return False
    for rel, size, _mt in manifest:
        try:
            if (dst / rel).stat().st_size != size:
                return False
        except OSError:
            return False   # a file was deleted from the copy
    return (dst / "project.json").is_file()


def copy_project(src_dir: P) -> P:
    """A scratch copy of a real project folder (the original is never opened
    for write). The copy is verified against the original's file manifest
    (paths, sizes, mtimes) on every call and redone when it is incomplete or
    stale. Files are copied with fresh timestamps (`copyfile`, not `copy2`)."""
    dst = SCRATCH / "projects" / src_dir.name
    manifest = _manifest(src_dir)
    if _copy_complete(dst, manifest):
        return dst
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_dir, dst, copy_function=shutil.copyfile)
    (dst / _MANIFEST).write_text(json.dumps(manifest))
    if not _copy_complete(dst, manifest):
        raise RuntimeError(f"scratch copy of {src_dir} is incomplete after copying")
    return dst


_assets_loaded: list = [None]


def use_assets(assets_dir: str) -> None:
    """Point the Python asset_store at a folder (every file, as load_project
    does), only when it changes: replace_all also clears the decode caches."""
    if _assets_loaded[0] == assets_dir:
        return
    from axibridge.assets import asset_store
    d = P(assets_dir) if assets_dir else None
    asset_store.replace_all({f.name: f.read_bytes() for f in sorted(d.iterdir()) if f.is_file()} if d else {})
    _assets_loaded[0] = assets_dir
