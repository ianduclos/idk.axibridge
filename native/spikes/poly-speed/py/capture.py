"""Capture real effect inputs from scratch COPIES of the owner's projects.

For every non-snapshot project that uses one of the requested effects, a copy
is loaded into a private Session (never saved), and each layer whose stack
holds such an effect is shaped once through `compose.shape_layer` — the
engine's own path — with every step enabled (hidden layers and switched-off
steps are still real data). The effect calls are recorded exactly as the
engine makes them: (input paths, stored params, ctx). Results are pickled to
SCRATCH/capture-<effect>.pkl and reused until deleted.

    .venv/bin/python native/engine/parity/capture.py freehand coherent_jitter ...
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import pickle
import sys
import time

#: per-effect cap on recorded calls, and on input vertices per call
MAX_CALLS = 12
MAX_VERTICES = 400_000


def capture_file(eid: str):
    return common.SCRATCH / f"capture-{eid}.pkl"


def projects_using(eids: set[str]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for f in common.project_files():
        d = json.loads(f.read_text())
        for layer in d.get("layers", []):
            for st in layer.get("effects") or []:
                if st.get("effect") in eids:
                    out.setdefault(str(f.parent), set()).add(st["effect"])
    return out


def load_session(project_dir):
    from axibridge import project_io
    from axibridge.assets import asset_store
    from axibridge.session import Session
    copy = common.copy_project(project_dir)
    project, geometry, svg, assets, staging, _h = project_io.load_project(copy)
    s = Session()
    s.project = project
    s.project_dir = None          # never let anything save back
    s.source_geometry = geometry
    s.svg_files = svg
    s.staging_documents = staging
    asset_store.replace_all(assets)
    return s


def capture(eids: list[str]) -> dict[str, list[dict]]:
    common.load_modules()
    from pathlib import Path as P
    from axibridge import compose
    from axibridge.registry import get_effect

    want = set(eids)
    calls: dict[str, list[dict]] = {e: [] for e in eids}
    current = {"project": ""}
    for eid in eids:
        inst = get_effect(eid)
        orig = type(inst).apply

        def wrapped(self, paths, params, ctx, _orig=orig, _id=eid):
            out = _orig(self, paths, params, ctx)
            nv = sum(len(p.points) for p in paths)
            if len(calls[_id]) < MAX_CALLS and 0 < nv <= MAX_VERTICES:
                calls[_id].append({
                    "label": f"{current['project']} (real)",
                    "params": params.model_dump(mode="json"),
                    "ctx": ctx.model_dump(mode="json"),
                    "paths": [(list(p.points), bool(p.filled)) for p in paths],
                })
            return out
        inst.apply = wrapped.__get__(inst)      # instance attribute: registry entry only

    for pdir, used in sorted(projects_using(want).items()):
        name = P(pdir).name
        current["project"] = name
        t0 = time.perf_counter()
        try:
            s = load_session(P(pdir))
        except Exception as e:  # a project that no longer loads is not a parity input
            print(f"  skip {name}: {type(e).__name__}: {e}")
            continue
        page = compose.guide_page(s.project)
        for layer in s.project.layers:
            if not any(st.effect in want for st in layer.effects):
                continue
            src = s.source_geometry.get(layer.id) or []
            if not src:
                continue
            steps = [st.model_copy(update={"enabled": True}) for st in layer.effects]
            # stop after the last wanted step: later steps are not needed
            last = max(i for i, st in enumerate(steps) if st.effect in want)
            lay = layer.model_copy(update={"effects": steps[:last + 1]})
            try:
                compose.shape_layer(lay, src, page, compose.line_diameter_for(layer, s.pens()))
            except Exception as e:
                print(f"  {name}/{layer.name}: shaping failed ({type(e).__name__}: {e})")
        print(f"  {name}: {sorted(used)} in {time.perf_counter() - t0:.1f}s")
    for eid in eids:
        capture_file(eid).write_bytes(pickle.dumps(calls[eid]))
        print(f"{eid}: {len(calls[eid])} real calls")
    return calls


def load(eid: str) -> list[dict]:
    """Captured calls for one effect (capturing on first use)."""
    f = capture_file(eid)
    if not f.exists():
        capture([eid])
    return pickle.loads(f.read_bytes())


if __name__ == "__main__":
    capture(sys.argv[1:])
