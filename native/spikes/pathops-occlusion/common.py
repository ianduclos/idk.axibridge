"""Shared harness: isolated config, read-only project load, an in-process Session.

Import this BEFORE anything from axibridge: it points AXIBRIDGE_CONFIG_DIR at a
fresh temp dir (with a read-only COPY of the machine pen library, so pen line
widths match the real app) and never writes to ~/.axibridge or a project folder.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path as P

SPIKE = P(__file__).resolve().parent
REPO = SPIKE.parents[2]
OUT = SPIKE / "out"

_cfg = tempfile.mkdtemp(prefix="axb-spike-cfg-")
_real = P.home() / ".axibridge"
for name in ("pens.json",):
    if (_real / name).is_file():
        shutil.copy2(_real / name, P(_cfg) / name)   # copy only; source untouched
os.environ["AXIBRIDGE_CONFIG_DIR"] = _cfg
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(SPIKE))

PROJECTS_ROOT = P.home() / "AxidrawProjects"

#: projects chosen for the spike (occlusion in play, light -> dense);
#: "anim test" has no occluder and is the no-occlusion control.
PROJECTS = ["angels", "earlobe", "flat", "mudra1", "anan", "sentinel", "teste", "anim test"]


def load_session(name: str):
    """A Session holding the saved project, loaded in-process (no server)."""
    from axibridge import project_io
    from axibridge.assets import asset_store
    from axibridge.registry import load_builtin_modules
    load_builtin_modules()
    from axibridge.session import Session

    project, geometry, svg, assets, staging, _history = project_io.load_project(PROJECTS_ROOT / name)
    s = Session()
    s.project = project
    s.project_dir = None          # never let anything save back to the folder
    s.source_geometry = geometry
    s.svg_files = svg
    s.staging_documents = staging
    asset_store.replace_all(assets)
    return s


def clear_caches(s) -> None:
    """Cold resolve: drop every memo the session and module caches hold."""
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


def counts(paths) -> tuple[int, int]:
    return len(paths), sum(len(p.points) for p in paths)
