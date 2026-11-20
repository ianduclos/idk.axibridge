"""Shared setup for the effects-port spike.

Import BEFORE anything from axibridge: points AXIBRIDGE_CONFIG_DIR at a fresh
temp dir (with a COPY of the machine pen library so line widths match the
app), and only ever loads projects from a scratch COPY of ~/AxidrawProjects.
"""
from __future__ import annotations

import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path as P

SPIKE = P(__file__).resolve().parent
REPO = SPIKE.parents[2]
BIN = SPIKE / "target" / "release" / "effects-port"

_cfg = tempfile.mkdtemp(prefix="axb-effects-port-cfg-")
_real = P.home() / ".axibridge"
if (_real / "pens.json").is_file():
    shutil.copy2(_real / "pens.json", P(_cfg) / "pens.json")  # copy only
os.environ["AXIBRIDGE_CONFIG_DIR"] = _cfg
os.environ["AXIBRIDGE_NO_AUTOCONNECT"] = "1"
sys.path.insert(0, str(REPO))

#: scratch dir; override with EFFECTS_PORT_SCRATCH
SCRATCH = P(os.environ.get(
    "EFFECTS_PORT_SCRATCH",
    "/private/tmp/claude-501/-Users-ianduclos--SecondBrain-02-Areas--Coding-idk-axibridge/"
    "ffc53489-7a7e-4aee-b4e7-12c66b9ce0ad/scratchpad/port"))
PROJECTS_SRC = P.home() / "AxidrawProjects"


def project_copy(name: str) -> P:
    """A scratch copy of a real project (the original is never opened for write)."""
    dst = SCRATCH / "projects" / name
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(PROJECTS_SRC / name, dst)
    return dst


def load_session(name: str):
    from axibridge import project_io
    from axibridge.assets import asset_store
    from axibridge.registry import load_builtin_modules
    load_builtin_modules()
    from axibridge.session import Session

    project, geometry, svg, assets, staging, _h = project_io.load_project(project_copy(name))
    s = Session()
    s.project = project
    s.project_dir = None          # never let anything save back
    s.source_geometry = geometry
    s.svg_files = svg
    s.staging_documents = staging
    asset_store.replace_all(assets)
    return s


def clear_caches(s) -> None:
    from axibridge import gencache
    s._shaped_cache.clear()
    s._tween_cache.clear()
    s._clip_cache.clear()
    s._occlusion_cache.clear()
    s._frame_lru.clear()
    s._frame_bbox.clear()
    gencache.clear()
    try:
        from axibridge import trajectory
        trajectory.clear_cache()
    except Exception:
        pass


# --- binary I/O (matches src/lib.rs `io`) -----------------------------------

def encode_paths(paths) -> bytes:
    import numpy as np
    parts = [struct.pack("<Q", len(paths))]
    for p in paths:
        pts = p.points if hasattr(p, "points") else p[0]
        filled = p.filled if hasattr(p, "filled") else p[1]
        parts.append(struct.pack("<BQ", 1 if filled else 0, len(pts)))
        parts.append(np.asarray(pts, dtype="<f8").reshape(-1, 2).tobytes())
    return b"".join(parts)


def encode_input(paths, params: dict, ctx_seed: int, translation) -> bytes:
    import json
    pj = json.dumps(params).encode()
    head = b"AXEP0001" + struct.pack("<I", len(pj)) + pj + struct.pack(
        "<qdd", int(ctx_seed), float(translation[0]), float(translation[1]))
    return head + encode_paths(paths)


def decode_paths(buf: bytes):
    """-> list of (np.ndarray (n,2), filled)"""
    import numpy as np
    (n,) = struct.unpack_from("<Q", buf, 0)
    pos = 8
    out = []
    for _ in range(n):
        filled, m = struct.unpack_from("<BQ", buf, pos)
        pos += 9
        arr = np.frombuffer(buf, dtype="<f8", count=2 * m, offset=pos).reshape(m, 2)
        pos += 16 * m
        out.append((arr, bool(filled)))
    return out
