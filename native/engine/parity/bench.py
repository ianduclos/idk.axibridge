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
    "fat_tube": [("synthetic 200k, defaults", {}, "syn200k"), ("synthetic 200k, solid", {"solid": True}, "syn200k"),
                 ("largest real call", None, "real")],
    "offset_fill": [("synthetic 200k, defaults", {}, "syn200k"), ("largest real call", None, "real")],
    "invert": [("synthetic 200k, defaults", {}, "syn200k"), ("largest real call", None, "real")],
    "hatch_fill": [("synthetic 200k, defaults", {}, "syn200k"),
                   ("synthetic 200k, cross + connect", {"cross": True, "connect_strokes": True}, "syn200k"),
                   ("largest real call", None, "real")],
    "glyphgram": [("soup, defaults", {}, None),
                  ("200 soup glyphs, size 5, 4 echoes", {"soup_glyphs": 200, "size": 5.0, "echoes": 4}, None)],
    "ribbon": [("synthetic 200k, steps 1 (defaults exceed 1M points)", {"steps": 1}, "syn200k"),
               ("largest real call", None, "real")],
    "contract_expand": [("synthetic 200k, defaults", {}, "syn200k"), ("synthetic 200k, -2 mm", {"offset": -2.0}, "syn200k")],
    "offset_fill_v2": [("synthetic 200k, defaults (spiral)", {}, "syn200k"),
                       ("synthetic 200k, rings", {"spiral": False}, "syn200k"),
                       ("synthetic 200k, arc engine", {"engine": "arc"}, "syn200k")],
    "bitmap": [("synthetic 200k, lines", {}, "syn200k"), ("synthetic 200k, blocks", {"style": "blocks"}, "syn200k"),
               ("synthetic 200k, blocks, cell 0.5", {"style": "blocks", "cell": 0.5}, "syn200k")],
    "hand": [("synthetic 200k, defaults", {}, "syn200k"),
             ("synthetic 200k, wander, stray 8", {"wander": True, "stray_mm": 8.0}, "syn200k")],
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
    "brush": [("25 strokes, paint + erase", None, "base:0"), ("stored (angels)", None, "stored")],
    "shape": [("13 ops, add + subtract", None, "base:0"), ("stored (earlobe)", None, "stored")],
    "drawing": [("20 strokes, centreline", None, "base:0"), ("20 strokes, velocity tube", None, "base:1")],
    # a ProcessModule: Python always runs the trajectory to the axis bound (600); steps=600 makes
    # the Rust side do the same work
    "venation": [("defaults at steps 600", {"steps": 600}, None),
                 ("3000 attractors, steps 600", {"steps": 600, "attractors": 3000}, None),
                 ("kill 0.5 (node cap), steps 600", {"steps": 600, "kill": 0.5}, None)],
    "text": [("300 chars, stick3", {"text": "The quick brown fox jumps over the lazy dog. " * 7}, None),
             ("300 chars, stick9, tol 0.02", {"text": "The quick brown fox jumps over the lazy dog. " * 7,
                                              "font": "stick9", "flatten_tol": 0.02}, None),
             ("300 chars, Hershey timesrb", {"text": "The quick brown fox jumps over the lazy dog. " * 7,
                                             "font": "timesrb"}, None)],
    "text_fill": [("300 chars, Recursive 400", {"text": "The quick brown fox jumps over the lazy dog. " * 7}, None),
                  ("300 chars, Arial", {"text": "The quick brown fox jumps over the lazy dog. " * 7,
                                        "font": "sys:/System/Library/Fonts/Supplemental/Arial.ttf#0"}, None)],
    "two_hands": [("60 rounds", {"rounds": 60}, None), ("largest stored", None, "stored")],
    "grammar": [("branching x8, budget 16", {"iterations": 8, "budget": 16}, None),
                ("radial x8, tol 0.05", {"grammar": "radial", "iterations": 8, "flatten_tol": 0.05}, None)],
    # image sources: "img:<project>" = that project's stored params on a copy of its assets.
    # Rows are warm (the asset store's decode cache hit, as min-of-N makes them on both
    # sides); a "cold" row follows each, timing the first call (decode + plate + blur).
    "image_threshold": [("flat: RGBA png 1018x622", None, "img:flat"),
                        ("anan: jpeg sequence frame", None, "img:anan"),
                        ("stone: 12 MP photo, r plate", None, "img:stone")],
    # "imgsyn": the synthetic assets folder (cases.synthetic_assets), an 800 px canvas
    "linescan": [("jpeg, both directions", {"image": "photo.jpg", "direction": "both", "spacing": 2}, "imgsyn")],
    "subline": [("jpeg, 100 lines x 5", {"image": "photo.jpg", "line_count": 100, "sublines": 5}, "imgsyn")],
    "margins": [("jpeg, 10000 squiggles", {"image": "photo.jpg", "squiggles": 10000}, "imgsyn")],
    "squiggle_lr": [("jpeg, 200 lines", {"image": "photo.jpg", "line_count": 200, "sampling": 0.5}, "imgsyn")],
    "longwave": [("jpeg, both, depth 4", {"image": "photo.jpg", "direction": "both", "depth": 4,
                                           "step_size": 2}, "imgsyn")],
    "polyspiral": [("jpeg, spacing 0.5", {"image": "photo.jpg", "spacing": 0.5}, "imgsyn")],
    "waves": [("jpeg, 30 deg, step 2", {"image": "photo.jpg", "angle": 30, "step_size": 2}, "imgsyn")],
    "halftone": [("jpeg, 100 divisions", {"image": "photo.jpg", "divisions": 100}, "imgsyn")],
    "dots": [("jpeg, resolution 1", {"image": "photo.jpg", "resolution": 1, "random_direction": True},
              "imgsyn")],
    "linedraw": [("jpeg, defaults", {"image": "photo.jpg"}, "imgsyn"),
                 ("rgba png, resolution 2", {"image": "shapes.png", "resolution": 2.0}, "imgsyn")],
    "misremembered": [("teste: stored", None, "img:teste"),
                      ("jpeg, budget 400, blob", {"image": "photo.jpg", "budget": 400, "mass_style": "blob"},
                       "imgsyn")],
    "lineart_hatch": [("mudra1: stored", None, "img:mudra1"),
                      ("jpeg, defaults", {"image": "photo.jpg"}, "imgsyn"),
                      ("jpeg, cross-hatch + dash, spacing 4", {"image": "photo.jpg", "cross_hatch": True, "dash": 0.4,
                                                               "spacing": 4.0, "band_from": 0.1}, "imgsyn")],
    "lineart_edges": [("jpeg, defaults", {"image": "photo.jpg"}, "imgsyn"),
                      ("jpeg, mass 0.7 + ink fill", {"image": "photo.jpg", "mass": 0.7, "ink_fill": True}, "imgsyn"),
                      ("rgba png, sobel, resolution 2", {"image": "shapes.png", "edge_mode": "sobel",
                                                         "resolution": 2.0}, "imgsyn")],
    "depth_displace": [("synthetic 200k, rgba map", {"image": "shapes.png", "x": 20.0, "y": 25.0,
                                                     "width": 220.0}, "syn200k+img"),
                       ("synthetic 200k, path normal", {"image": "photo.jpg", "x": 20.0, "y": 25.0,
                                                        "width": 220.0, "direction": "path normal"},
                        "syn200k+img")],
}


def _input(kind, mid, spec):
    if spec == "imgsyn":
        return None, None, None, cases.synthetic_assets()
    if spec == "syn200k+img":
        return cases.synthetic(200_000), cases.CTX_SYN, None, cases.synthetic_assets()
    if spec and spec.startswith("img:"):
        proj = spec[4:]
        for label, sname, params, adir in cases.stored_image_params(mid):
            if sname == "stored" and label.startswith(proj + " "):
                return None, None, params, adir
        return None, None, None, ""
    if spec and spec.startswith("base"):
        i = int(spec.split(":")[1]) if ":" in spec else 0
        return None, None, cases.bases(mid)[i][1], ""
    if spec == "stored":
        stored = cases.stored_source_params(mid)
        if not stored:
            return None, None, None, ""
        return None, None, max((p for _, p in stored), key=lambda p: len(json.dumps(p))), ""
    if spec == "syn200k":
        return cases.synthetic(200_000), cases.CTX_SYN, None, ""
    if spec == "real":
        import capture
        calls = capture.load(mid)
        if not calls:
            return None, None, None, ""
        c = max(calls, key=lambda c: sum(len(p[0]) for p in c["paths"]))
        return c["paths"], c["ctx"], c["params"], ""
    return None, None, None, ""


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
    from axibridge import trajectory
    best = float("inf")
    for _ in range(runs):
        trajectory.clear_cache()  # a ProcessModule would otherwise time its cached trajectory
        if inst.id == "hand":  # its stroke memo would time a cache hit (the port has no memo)
            from axibridge.effects._hand.engine import clear_heading_cache
            clear_heading_cache()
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
            paths, ctx, stored, adir = _input(kind, mid, spec)
            if (kind == "effect" and paths is None) or (params is None and stored is None):
                continue
            params = stored if params is None else params
            cold_py = None
            if adir:  # first call on a fresh store: decode, plate, blur
                common._assets_loaded[0] = None
                common.use_assets(adir)
                cold_py = time_python(kind, inst, params, paths, ctx, 1)
            st, py = parity.run_python(kind, inst, params, paths, ctx, assets=adir)
            st_r, rs, timing = parity.run_rust(kind, mid, params, paths, ctx, iters=runs, tag="b", assets=adir)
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
            if cold_py is not None and timing:
                c_rs = timing["times_s"][0]
                rows.append({**row, "case": label + " (cold)", "python_s": cold_py, "rust_s": c_rs,
                             "speedup": cold_py / c_rs})
                print(f"{mid:16s} {(label + ' (cold)'):30s} {n_in:8d} {n_out:9d} {cold_py * 1e3:8.2f}ms "
                      f"{c_rs * 1e3:8.3f}ms {cold_py / c_rs:7.0f}x  {'bit-identical' if ok else 'DIFFERS'}",
                      flush=True)
    bj = common.SCRATCH / "bench.json"
    if only and bj.exists():  # a subset run updates its rows, keeping the others
        done = {(r["kind"], r["id"]) for r in rows}
        rows = [r for r in json.loads(bj.read_text()) if (r["kind"], r["id"]) not in done] + rows
    bj.write_text(json.dumps(rows, indent=1))
    return 0 if all(r["bit_identical"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
