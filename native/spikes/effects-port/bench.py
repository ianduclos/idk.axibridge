"""Correctness + speed: Python effect (through the registry) vs the Rust port.

Needs: capture.py run first (real-project inputs), and a release build.

    .venv/bin/python native/spikes/effects-port/bench.py [--quick]

Writes SCRATCH/results.json and prints one row per (effect, input, setting).
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import math
import pickle
import subprocess
import sys
import time

import numpy as np

PY_RUNS = 5
RUST_ITERS = 7

FH_SETTINGS = {
    "default": {},
    "anand": {"confidence": 1.6, "correction": 0.072, "impulsiveness": 0.096, "tremor": 0.25,
              "fatigue": 0.2, "step": 0.4, "seed": 8181},
    "angels": {"confidence": 4.0, "correction": 0.5, "impulsiveness": 0.3, "tremor": 0.6,
               "fatigue": 0.707, "step": 0.4, "seed": 77164},
    "loose": {"confidence": 12.0, "correction": 0.1, "impulsiveness": 0.9, "tremor": 2.5,
              "fatigue": 0.8, "step": 1.0, "seed": 4242},
}
CJ_SETTINGS = {
    "default": {},
    "anand": {"amplitude": 2.42, "wavelength": 192.7, "detail": 2, "step": 1.0, "seed": 52307},
    "angels": {"amplitude": 7.76, "wavelength": 25.0, "detail": 2, "step": 1.0, "seed": 11109},
    "fine": {"amplitude": 5.0, "wavelength": 3.0, "detail": 4, "step": 0.25, "seed": 99},
}


# --- inputs -------------------------------------------------------------------

def synthetic(target_vertices: int) -> list[tuple[list, bool]]:
    """Smooth curves on the bed, ~0.5 mm vertex spacing: open Lissajous/spiral
    strokes and closed (some filled) ellipses — every closed one first==last."""
    rng = np.random.default_rng(target_vertices)
    paths, total, k = [], 0, 0
    while total < target_vertices:
        cx, cy = rng.uniform(30, 270), rng.uniform(30, 190)
        n = int(rng.integers(60, 400))
        t = np.linspace(0.0, 1.0, n)
        kind = k % 3
        if kind == 0:                      # closed ellipse
            a, b = rng.uniform(5, 25), rng.uniform(5, 25)
            th = 2 * math.pi * t
            xs, ys = cx + a * np.cos(th), cy + b * np.sin(th)
            pts = [(float(x), float(y)) for x, y in zip(xs, ys)]
            pts[-1] = pts[0]
            filled = bool(rng.random() < 0.5)
        elif kind == 1:                    # Lissajous stroke
            fa, fb, ph = rng.integers(1, 4), rng.integers(1, 4), rng.uniform(0, 3)
            xs = cx + 20 * np.sin(2 * math.pi * fa * t + ph)
            ys = cy + 15 * np.sin(2 * math.pi * fb * t)
            pts = [(float(x), float(y)) for x, y in zip(xs, ys)]
            filled = False
        else:                              # spiral stroke
            r = 2 + 18 * t
            th = 6 * math.pi * t
            pts = [(float(cx + rr * math.cos(a)), float(cy + rr * math.sin(a)))
                   for rr, a in zip(r, th)]
            filled = False
        paths.append((pts, filled))
        total += len(pts)
        k += 1
    return paths


def real_inputs() -> list[dict]:
    """Captured effect inputs (exactly what the engine passed), plus angels'
    hidden 'Territory' layer's coherent_jitter input, built the same way
    compose.shape_layer would if the layer were visible."""
    out = []
    for name in ("angels", "anand"):
        f = common.SCRATCH / f"capture-{name}.pkl"
        if not f.exists():
            sys.exit(f"missing {f}: run capture.py first")
        info = pickle.loads(f.read_bytes())
        for c in info["calls"]:
            out.append({"label": f"{name} (real)", "effect": c["effect"], "paths": c["paths"],
                        "ctx": c["ctx"], "stored": c["params"]})
    # angels: coherent_jitter sits on a hidden layer, so resolve never calls it
    from axibridge import compose
    s = common.load_session("angels")
    for layer in s.project.layers:
        if any(st.effect == "coherent_jitter" for st in layer.effects):
            idx = [st.effect for st in layer.effects].index("coherent_jitter")
            placed = compose.transform_paths(s.source_geometry.get(layer.id, []), layer.transform)
            pre = compose._apply_effect_stack(placed, layer.effects[:idx],
                                              compose._layer_ctx(layer))
            ctx = compose._layer_ctx(layer).model_dump()
            out.append({"label": "angels (real, hidden layer)", "effect": "coherent_jitter",
                        "paths": [(list(p.points), bool(p.filled)) for p in pre], "ctx": ctx,
                        "stored": layer.effects[idx].params})
    return out


# --- runners --------------------------------------------------------------------

def run_python(effect: str, paths, params: dict, ctx: dict, runs: int):
    from axibridge.model import Path
    from axibridge.registry import EffectContext, get_effect
    eff = get_effect(effect)
    in_paths = [Path(points=pts, filled=f) for pts, f in paths]
    c = EffectContext(**ctx)
    times, out = [], None
    for _ in range(runs):
        t0 = time.perf_counter()
        out = eff.apply(in_paths, eff.Params(**params), c)   # what compose does
        times.append(time.perf_counter() - t0)
    return out, times


def run_rust(effect: str, paths, params: dict, ctx: dict, iters: int, threads: int = 1, tag="x"):
    inp = common.SCRATCH / f"in-{tag}.bin"
    outp = common.SCRATCH / f"out-{tag}.bin"
    inp.write_bytes(common.encode_input(paths, params, ctx["seed"], ctx["translation"]))
    r = subprocess.run([str(common.BIN), "run", effect, str(inp), str(outp), str(iters),
                        str(threads)], capture_output=True, text=True, check=True)
    timing = json.loads(r.stdout)
    return common.decode_paths(outp.read_bytes()), timing


def compare(py_out, rs_out) -> dict:
    res = {"paths_equal": len(py_out) == len(rs_out), "py_paths": len(py_out),
           "rs_paths": len(rs_out)}
    vc_equal = filled_equal = True
    maxd, sumd, n, ident = 0.0, 0.0, 0, 0
    for p, (arr, filled) in zip(py_out, rs_out):
        a = np.asarray(p.points, dtype=float).reshape(-1, 2)
        if a.shape != arr.shape:
            vc_equal = False
            continue
        filled_equal &= (bool(p.filled) == filled)
        d = np.abs(a - arr)
        maxd = max(maxd, float(d.max()) if d.size else 0.0)
        sumd += float(d.sum())
        n += d.size
        ident += int((a == arr).sum())
    res.update(vertex_counts_equal=vc_equal, filled_equal=filled_equal, max_abs_mm=maxd,
               mean_abs_mm=sumd / n if n else 0.0, coords=n, bit_identical_coords=ident,
               py_vertices=sum(len(p.points) for p in py_out),
               rs_vertices=sum(len(a) for a, _ in rs_out))
    return res


def main() -> None:
    quick = "--quick" in sys.argv
    runs = 2 if quick else PY_RUNS
    from axibridge.registry import load_builtin_modules
    load_builtin_modules()

    syn_ctx = {"layer_id": "synthetic", "translation": (12.5, -7.25), "seed": 2_987_654_321}
    cases = []
    for label, nv in (("synthetic ~20k", 20_000), ("synthetic ~200k", 200_000)):
        p = synthetic(nv)
        for eff in ("freehand", "coherent_jitter"):
            cases.append({"label": label, "effect": eff, "paths": p, "ctx": syn_ctx})
    cases += real_inputs()

    rows = []
    for case in cases:
        settings = FH_SETTINGS if case["effect"] == "freehand" else CJ_SETTINGS
        nv = sum(len(p[0]) for p in case["paths"])
        for sname, params in settings.items():
            py_out, py_t = run_python(case["effect"], case["paths"], params, case["ctx"], runs)
            rs_out, rs_t = run_rust(case["effect"], case["paths"], params, case["ctx"], RUST_ITERS)
            cmp = compare(py_out, rs_out)
            row = {"effect": case["effect"], "input": case["label"], "setting": sname,
                   "params": params, "in_paths": len(case["paths"]), "in_vertices": nv,
                   "py_min_s": min(py_t), "py_times_s": py_t, "rs_min_s": rs_t["min_s"],
                   "rs_times_s": rs_t["times_s"], **cmp}
            row["ratio"] = row["py_min_s"] / row["rs_min_s"]
            rows.append(row)
            print(f"{len(rows):2d} {row['effect']:15s} {row['input']:28s} {sname:8s} "
                  f"in {nv:7d} out {cmp['py_vertices']:7d}  py {row['py_min_s']:.4f}s  "
                  f"rs {row['rs_min_s']:.5f}s  x{row['ratio']:6.1f}  "
                  f"max {cmp['max_abs_mm']:.2e} mean {cmp['mean_abs_mm']:.2e}  "
                  f"ident {cmp['bit_identical_coords']}/{cmp['coords']}  "
                  f"counts {'ok' if cmp['paths_equal'] and cmp['vertex_counts_equal'] else 'DIFF'}",
                  flush=True)
    (common.SCRATCH / "results.json").write_text(json.dumps(rows, indent=1, default=str))


if __name__ == "__main__":
    main()
