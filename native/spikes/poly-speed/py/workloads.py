"""Capture the real polygon workloads from scratch COPIES of the owner's projects.

    POLY_SCRATCH=<dir> .venv/bin/python native/spikes/poly-speed/py/workloads.py

Writes into $POLY_SCRATCH/work/:
  eff-<id>-<k>.req   one per captured effect call (engine request format)
  syn-<id>[-solid].req  the 200k synthetic input bench.py uses
  cmp-<project>.req  the compositor call (parity/compose.py's AXCP0001 request)
  python.json        Python times and cProfile breakdown of shapely calls
"""
from __future__ import annotations

import os
import sys
from pathlib import Path as P

SC = P(os.environ["POLY_SCRATCH"])
os.environ.setdefault("AXENGINE_SCRATCH", str(SC / "pyscratch"))
sys.path.insert(0, str(P(__file__).resolve().parent))

import common  # noqa: E402  (isolates config first)
import capture  # noqa: E402
import cases  # noqa: E402
import compose as pcompose  # noqa: E402

import cProfile  # noqa: E402
import json  # noqa: E402
import pstats  # noqa: E402
import time  # noqa: E402

W = SC / "work"
W.mkdir(parents=True, exist_ok=True)
EFFECTS = ["invert", "offset_fill", "fat_tube", "hatch_fill", "ribbon"]


def shapely_profile(fn):
    """cProfile one call; tottime of functions in shapely's own files (the
    ufunc's C time lands in its Python wrapper's tottime)."""
    pr = cProfile.Profile()
    t0 = time.perf_counter()
    pr.enable()
    fn()
    pr.disable()
    wall = time.perf_counter() - t0
    st = pstats.Stats(pr)
    ops = {}
    for (f, _line, name), (_cc, nc, tt, _ct, _callers) in st.stats.items():
        if "/shapely/" in f and "decorators" not in f:
            key = f"{P(f).stem}.{name}"
            c, t = ops.get(key, (0, 0.0))
            ops[key] = (c + nc, t + tt)
    top = sorted(ops.items(), key=lambda kv: -kv[1][1])[:8]
    return {"profiled_wall_s": wall, "ops": [(k, c, round(t * 1000, 2)) for k, (c, t) in top]}


def best(fn, reps):
    b = float("inf")
    for _ in range(reps):
        t0 = time.perf_counter()
        fn()
        b = min(b, time.perf_counter() - t0)
    return b


def main():
    common.load_modules()
    from axibridge.registry import EffectContext
    from axibridge.model import Path
    from axibridge.registry import get_effect
    out = {"effects": {}, "compose": {}}

    calls = {e: capture.load(e) for e in EFFECTS}
    for eid in EFFECTS:
        inst = get_effect(eid)
        rows = []
        items = [(f"eff-{eid}-{k}", c["label"], c["params"], c["ctx"], c["paths"]) for k, c in enumerate(calls[eid])]
        if eid in ("invert", "offset_fill", "fat_tube"):
            syn = cases.synthetic(200_000)
            items.append((f"syn-{eid}", "synthetic 200k", {}, dict(cases.CTX_SYN), syn))
            if eid == "fat_tube":
                items.append((f"syn-{eid}-solid", "synthetic 200k solid", {"solid": True}, dict(cases.CTX_SYN), syn))
        for name, label, params, ctx, paths in items:
            (W / f"{name}.req").write_bytes(common.encode_request("effect", eid, params, ctx, paths=paths))
            prm = inst.Params(**params)
            cx = EffectContext(**ctx)
            pp = [Path(points=list(pts), filled=f) for pts, f in paths]
            nv = sum(len(p.points) for p in pp)
            t = best(lambda: inst.apply(pp, prm, cx), 1 if nv > 50_000 else 5)
            prof = shapely_profile(lambda: inst.apply(pp, prm, cx))
            rows.append({"file": name, "label": label, "vertices": nv, "py_ms": round(t * 1000, 2), **prof})
            print(f"{name:28s} {label:40s} {nv:8d} v {t*1000:9.1f} ms", flush=True)
        out["effects"][eid] = rows

    for pj in common.project_files():
        name = pj.parent.name
        try:
            s, res, seen = pcompose.record(pj.parent)
        except Exception as e:
            print(f"  skip {name}: {type(e).__name__}: {e}")
            continue
        copy = common.copy_project(pj.parent)
        assets = copy / "assets"
        req = pcompose.request(seen, str(assets) if assets.is_dir() else "")
        safe = name.replace(" ", "_")
        (W / f"cmp-{safe}.req").write_bytes(req)
        from axibridge import compose
        t = pcompose.py_time(seen, reps=3)
        prof = shapely_profile(lambda: compose.resolve_project(seen["project"], seen["geo"], seen["pens"]))
        out["compose"][safe] = {"py_ms": round(t * 1000, 2), **prof}
        print(f"cmp {safe:30s} {t*1000:9.1f} ms  shapely-top {prof['ops'][:3]}", flush=True)

    (W / "python.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
