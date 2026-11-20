"""Benchmark every ported module: Python vs Rust, min of 5, single thread.

    .venv/bin/python native/engine/parity/bench.py [MODULE_ID ...] [--runs N]

Times the module body only on both sides (Python: `apply`/`generate` with
params already validated; Rust: the runner after params are parsed). Each
row also re-checks bit-identity of the benchmarked output, so a speedup is
never reported for a result that differs. Rust runs single-threaded (the
engine has no internal threading).
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import sys
import time

import cases
import parity

#: per module: [(label, params, input)] — input is "syn200k", "real" (largest
#: captured call, its stored params), or None for sources
BENCH: dict[str, list[tuple[str, dict | None, str | None]]] = {
    "freehand": [("synthetic 200k, defaults", {}, "syn200k"), ("largest real call", None, "real")],
    "coherent_jitter": [("synthetic 200k, defaults", {}, "syn200k"), ("largest real call", None, "real")],
    "multipass": [("synthetic 200k, count 4", {"count": 4}, "syn200k")],
    "perspective": [("synthetic 200k, defaults", {}, "syn200k"), ("largest real call", None, "real")],
    "smoothen": [("synthetic 200k, defaults", {}, "syn200k"), ("largest real call", None, "real")],
    "polygon": [("40 rings x 64-gon star", {"sides": 64, "rings": 40, "star_ratio": 0.5, "ring_gap": 0.2}, None)],
    "rectangle": [("defaults", {}, None)],
    "grid": [("200 x 200 cells", {"cells_x": 200, "cells_y": 200}, None)],
    "lissajous": [("60 turns x 4096 pts", {"turns": 60, "points_per_turn": 4096, "damping": 0.3}, None)],
    "flowfield": [("defaults", {}, None), ("400x400 sep 1", {"width": 400, "height": 400, "separation": 1.0}, None)],
    "continue_strokes": [("synthetic 200k, both ends", {"both_ends": True}, "syn200k"),
                         ("largest real call", None, "real")],
    "eyelets": [("synthetic 200k, defaults", {}, "syn200k")],
    "parasite_line": [("synthetic 200k, defaults", {}, "syn200k")],
    "pen": [("12 random subpaths", None, "base"), ("largest stored", None, "stored")],
    "territory": [("2 x 130k-point strokes", None, "base:1"), ("largest stored", None, "stored")],
    "mosca2": [("4 parts + history", None, "base"), ("largest stored", None, "stored")],
    # (the drawing layers stored in the owner's projects have no strokes)
    "drawing": [("20 strokes, centreline", None, "base:0"), ("20 strokes, velocity tube", None, "base:1")],
    "two_hands": [("60 rounds", {"rounds": 60}, None), ("largest stored", None, "stored")],
    "grammar": [("branching x8, budget 16", {"iterations": 8, "budget": 16}, None),
                ("radial x8, tol 0.05", {"grammar": "radial", "iterations": 8, "flatten_tol": 0.05}, None)],
}


def _input(kind, mid, spec):
    if spec and spec.startswith("base"):
        i = int(spec.split(":")[1]) if ":" in spec else 0
        return None, None, cases.bases(mid)[i][1]
    if spec == "stored":
        stored = cases.stored_source_params(mid)
        if not stored:
            return None, None, None
        return None, None, max((p for _, p in stored), key=lambda p: len(json.dumps(p)))
    if spec == "syn200k":
        return cases.synthetic(200_000), cases.CTX_SYN, None
    if spec == "real":
        import capture
        calls = capture.load(mid)
        if not calls:
            return None, None, None
        c = max(calls, key=lambda c: sum(len(p[0]) for p in c["paths"]))
        return c["paths"], c["ctx"], c["params"]
    return None, None, None


def time_python(kind, inst, params, paths, ctx, runs):
    from axibridge.model import Path
    from axibridge.registry import EffectContext
    p = inst.Params(**params)
    if kind == "effect":
        in_paths = [Path(points=pts, filled=f) for pts, f in paths]
        c = EffectContext(**ctx)
        call = lambda: inst.apply(in_paths, p, c)  # noqa: E731
    else:
        call = lambda: inst.generate(p)  # noqa: E731
    best = float("inf")
    for _ in range(runs):
        t0 = time.perf_counter()
        call()
        best = min(best, time.perf_counter() - t0)
    return best


def main(argv) -> int:
    runs = 5
    if "--runs" in argv:
        runs = int(argv[argv.index("--runs") + 1])
    only = [a for a in argv if not a.startswith("-") and not a.isdigit()]
    parity.build()
    common.load_modules()
    rows = []
    print(f"{'module':16s} {'case':30s} {'in pts':>8s} {'out pts':>9s} {'python':>10s} {'rust':>10s} "
          f"{'speedup':>8s}  parity")
    for kind, mid in parity.rust_modules():
        if only and mid not in only:
            continue
        inst = parity.py_module(kind, mid)
        for label, params, spec in BENCH.get(mid, [("defaults", {}, "syn200k" if kind == "effect" else None)]):
            paths, ctx, stored = _input(kind, mid, spec)
            if (kind == "effect" and paths is None) or (params is None and stored is None):
                continue
            params = stored if params is None else params
            st, py = parity.run_python(kind, inst, params, paths, ctx)
            st_r, rs, timing = parity.run_rust(kind, mid, params, paths, ctx, iters=runs, tag="b")
            ok = st == st_r == "ok" and parity.compare(py, rs)["ok"]
            t_py = time_python(kind, inst, params, paths, ctx, runs)
            t_rs = timing["min_s"] if timing else float("nan")
            n_in = sum(len(p[0]) for p in paths) if paths else 0
            n_out = sum(len(q[0]) for l in py[0] for q in l[3]) if st == "ok" else 0
            row = {"id": mid, "kind": kind, "case": label, "in_points": n_in, "out_points": n_out,
                   "python_s": t_py, "rust_s": t_rs, "speedup": t_py / t_rs if t_rs else None,
                   "bit_identical": ok}
            rows.append(row)
            print(f"{mid:16s} {label:30s} {n_in:8d} {n_out:9d} {t_py * 1e3:8.2f}ms {t_rs * 1e3:8.3f}ms "
                  f"{row['speedup']:7.0f}x  {'bit-identical' if ok else 'DIFFERS'}", flush=True)
    (common.SCRATCH / "bench.json").write_text(json.dumps(rows, indent=1))
    return 0 if all(r["bit_identical"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
