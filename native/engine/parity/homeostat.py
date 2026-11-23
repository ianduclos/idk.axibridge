"""The homeostat port measured: Python against Rust (native/engine/RESULTS-rshomeo.md).

    .venv/bin/python native/engine/parity/homeostat.py [--quick]

(a) time over a spread of parameters, (b) how different (stroke count, total length,
bounding box, point distance) over every (parameter set x seed) case, (c) contact sheets of
8 seeds x 4 parameter sets, Python beside Rust, under `parity/sheets-rshomeo/`, and (d) the
step report the bench's trace chart reads (`door.py`'s `extra.process`), compared value for
value. `parity.py homeostat` is the bit-for-bit proof over the params grid; this is the
evidence a person reads.

Python times `inst.generate(p)` with the trajectory cache cleared (a fresh params set, as a
new try or a reseed in the bench costs), then again with it warm (a scrub along `steps`, which
Python serves from the cached run). Rust has no trajectory cache and runs `steps + 1` steps
every call. Both min of N, single thread.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import time

import common  # noqa: F401  (isolates config first)
import numpy as np
from PIL import Image, ImageDraw

import parity as P

OUT = common.ENGINE / "parity" / "sheets-rshomeo"
PAPER = (0xFF, 0xFC, 0xF0)   # Flexoki paper
INK = (0x10, 0x0F, 0x0F)     # Flexoki black
RED = (0xD1, 0x4D, 0x41)     # Flexoki red 400: a cell whose drawings are not bit-identical
MUTED = (0x6F, 0x6E, 0x69)   # Flexoki base 600

SEEDS = [0, 1, 7, 42, 123, 999, 4242, 99999]

#: the four sheets: a name, what it shows, the params
SHEETS = [
    ("A-defaults", "defaults: crowding, 300 steps", {}),
    ("B-three-pens-coverage", "3 pens, coverage 0.05, 1200 steps",
     {"pens": 3, "measure": "coverage", "target": 0.05, "tolerance": 0.03, "steps": 1200}),
    ("C-surprise-escalation", "surprise 0.30, variety 0.35, escalation 0.6, 800 steps",
     {"measure": "surprise", "target": 0.3, "tolerance": 0.1, "variety": 0.35, "escalation": 0.6, "steps": 800}),
    ("D-tangle-lift-memory", "tangle 0.27, lift on reroll, memory 0.5, step 3 mm, 1200 steps",
     {"measure": "tangle", "target": 0.27, "tolerance": 0.06, "lift_on_reroll": True, "memory": 0.5,
      "step_len": 3.0, "steps": 1200}),
]

#: the timing spread (defaults at seed 0 under each)
TIMING = [
    ("defaults (300 steps)", {}),
    ("steps 1200", {"steps": 1200}),
    ("steps 50", {"steps": 50}),
    ("coverage, 1200", {"measure": "coverage", "target": 0.05, "steps": 1200}),
    ("tangle, 1200", {"measure": "tangle", "target": 0.27, "steps": 1200}),
    ("surprise, 1200", {"measure": "surprise", "target": 0.3, "steps": 1200}),
    ("6 pens, 1200", {"pens": 6, "steps": 1200}),
    ("step 8 mm, 1200", {"step_len": 8.0, "steps": 1200}),
    ("step 0.3 mm, 1200", {"step_len": 0.3, "steps": 1200}),
    ("lift + memory + escalation, 1200", {"lift_on_reroll": True, "memory": 0.7, "escalation": 0.5,
                                          "variety": 0.35, "steps": 1200}),
    ("small sheet 20x20, 1200", {"width": 20.0, "height": 20.0, "steps": 1200}),
]


def py_inst():
    from axibridge.registry import get_source
    return get_source("homeostat")


def py_generate(params):
    st, doc = P.run_python("source", py_inst(), params)
    return doc if st == "ok" else None


def rs_generate(params, iters=1):
    st, doc, t = P.run_rust("source", "homeostat", params, iters=iters, tag="homeo")
    return (doc, t["min_s"]) if st == "ok" else (None, None)


def strokes(doc):
    return [a for L in doc[0] for a, _ in L[3]]


def stats(paths):
    n = len(paths)
    length = sum(float(np.hypot(*np.diff(a, axis=0).T).sum()) for a in paths if len(a) > 1)
    if paths:
        allp = np.concatenate(paths)
        bbox = (float(allp[:, 0].min()), float(allp[:, 1].min()), float(allp[:, 0].max()), float(allp[:, 1].max()))
    else:
        bbox = (0.0, 0.0, 0.0, 0.0)
    return n, length, bbox


def point_distance(a_paths, b_paths) -> float:
    """Max distance between corresponding points when the shapes line up; else the symmetric
    nearest-point (Hausdorff) distance over the vertices."""
    if len(a_paths) == len(b_paths) and all(len(x) == len(y) for x, y in zip(a_paths, b_paths)):
        if not a_paths:
            return 0.0
        return float(max(np.hypot(*(x - y).T).max() for x, y in zip(a_paths, b_paths)))
    A, B = np.concatenate(a_paths), np.concatenate(b_paths)

    def one_way(X, Y):
        best = 0.0
        for i in range(0, len(X), 2048):
            d = np.hypot(X[i:i + 2048, None, 0] - Y[None, :, 0], X[i:i + 2048, None, 1] - Y[None, :, 1])
            best = max(best, float(d.min(axis=1).max()))
        return best
    return max(one_way(A, B), one_way(B, A))


def bit_identical(a, b) -> bool:
    return len(a) == len(b) and all(x.shape == y.shape and np.array_equal(x.view(np.uint64), y.view(np.uint64))
                                    for x, y in zip(a, b))


# --- (a) time ---------------------------------------------------------------------

def timing(reps):
    from axibridge import trajectory
    from axibridge.sources.homeostat import HomeostatParams
    inst = py_inst()
    rows = []
    for label, params in TIMING:
        p = HomeostatParams(**params)
        cold, warm = [], []
        for _ in range(reps):
            trajectory.clear_cache()
            t = time.perf_counter()
            inst.generate(p)
            cold.append(time.perf_counter() - t)
            t = time.perf_counter()
            inst.generate(p)
            warm.append(time.perf_counter() - t)
        _, rs = rs_generate(params, iters=max(reps, 20))
        rows.append((label, min(cold), min(warm), rs))
    return rows


# --- (b) difference over the sheets' cases ------------------------------------------

def cases():
    for name, _, params in SHEETS:
        for s in SEEDS:
            yield name, s, {**params, "seed": s}


def differences():
    rows, drawn = [], {}
    for name, seed, params in cases():
        py, (rs, _) = py_generate(params), rs_generate(params)
        a, b = strokes(py), strokes(rs)
        drawn[(name, seed)] = (a, b, bit_identical(a, b))
        rows.append((name, seed, stats(a), stats(b), point_distance(a, b), bit_identical(a, b)))
    return rows, drawn


# --- (c) contact sheets ----------------------------------------------------------------

def sheet(name, caption, drawn, width, height):
    px = 2.4                         # px per mm
    pad, gap, head = 14, 10, 34
    cw, ch = int((width + 4) * px), int((height + 4) * px)
    cols = 4                         # pairs per row
    W = pad * 2 + cols * (2 * cw + gap) + (cols - 1) * gap * 2
    H = head + pad + 2 * (ch + 22) + gap
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.text((pad, 8), f"homeostat  {name}: {caption}.  Each pair: Python left, Rust right.", fill=INK)
    for k, seed in enumerate(SEEDS):
        r, c = divmod(k, cols)
        x0 = pad + c * (2 * cw + gap * 3)
        y0 = head + r * (ch + 22 + gap)
        a, b, same = drawn[(name, seed)]
        for j, paths in enumerate((a, b)):
            ox = x0 + j * (cw + gap // 2)
            d.rectangle([ox, y0, ox + cw - 1, y0 + ch - 1], outline=(0xCE, 0xCD, 0xC3))
            for q in paths:
                pts = [(ox + float(x) * px, y0 + float(y) * px) for x, y in q]
                if len(pts) > 1:
                    d.line(pts, fill=INK, width=1)
        tag = f"seed {seed}  " + ("bit-identical" if same else "DIFFERS")
        d.text((x0, y0 + ch + 4), tag, fill=MUTED if same else RED)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.png"
    img.save(path)
    return path


# --- (d) the step report -----------------------------------------------------------------

def py_report(params):
    """`door.py`'s `extra.process` for a time-axis process, computed as it computes it."""
    from axibridge.sources.homeostat import HomeostatParams
    inst = py_inst()
    pp = HomeostatParams(**params)
    run = inst.trajectory(pp)
    turn = min(int(pp.steps), len(run.steps) - 1)
    meta = run.metadata[turn] if run.metadata else {}
    keys = [k for k, v in run.telemetry[turn].items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    trace = {k: [float(t.get(k)) if isinstance(t.get(k), (int, float)) else None for t in run.telemetry[:turn + 1]]
             for k in keys}
    return json.loads(json.dumps({**meta, "turn": turn, "telemetry": run.telemetry[turn], "trace": trace}))


def rs_report(params, iters=1):
    f = common.SCRATCH / "homeo-params.json"
    f.write_text(json.dumps(params))
    out = subprocess.run([str(common.BIN), "process", "homeostat", str(f), str(iters)],
                         capture_output=True, text=True, check=True).stdout
    r = json.loads(out)
    return r["report"], r["min_s"]


def reports():
    rows = []
    for name, seed, params in cases():
        a = py_report(params)
        b, _ = rs_report(params)
        same = a == b and all(
            np.array_equal(np.asarray(a["trace"][k], dtype=float).view(np.uint64),
                           np.asarray(b["trace"][k], dtype=float).view(np.uint64)) for k in a["trace"])
        rows.append((name, seed, same, sorted(a["trace"]) == sorted(b["trace"]), len(a["trace"]["strain"])))
    from axibridge import trajectory
    from axibridge.sources.homeostat import HomeostatParams
    t_py = []
    for _ in range(3):
        trajectory.clear_cache()
        t = time.perf_counter()
        py_report({"steps": 1200, "pens": 3})
        t_py.append(time.perf_counter() - t)
    _, t_rs = rs_report({"steps": 1200, "pens": 3}, iters=20)
    return rows, min(t_py), t_rs


def main():
    quick = "--quick" in sys.argv
    P.build()
    print("(a) time, min of N, single thread")
    print(f"{'case':36} {'Python cold':>12} {'Python warm':>12} {'Rust':>10} {'cold/Rust':>10}")
    for label, cold, warm, rs in timing(3 if quick else 5):
        print(f"{label:36} {cold*1e3:10.2f}ms {warm*1e3:10.3f}ms {rs*1e3:8.3f}ms {cold/rs:9.0f}x")
    print("\n(b) difference, Python vs Rust: strokes, length mm, bbox, max point distance mm")
    rows, drawn = differences()
    worst = 0.0
    for name, seed, sa, sb, dist, same in rows:
        worst = max(worst, dist)
        flag = "identical" if same else "DIFFERS"
        print(f"{name:24} seed {seed:5}  strokes {sa[0]:4}/{sb[0]:<4} length {sa[1]:9.2f}/{sb[1]:<9.2f} "
              f"bbox {'same' if sa[2] == sb[2] else str(sa[2]) + ' / ' + str(sb[2])}  dist {dist:.3g}  {flag}")
    print(f"{sum(r[5] for r in rows)} of {len(rows)} cases bit-identical; worst point distance {worst:.3g} mm")
    print("\n(c) contact sheets")
    for name, caption, params in SHEETS:
        w, h = params.get("width", 200.0), params.get("height", 160.0)
        print("  ", sheet(name, caption, drawn, w, h).relative_to(common.ENGINE.parent.parent))
    print("\n(d) the step report (door extra.process: turn, telemetry, trace)")
    rrows, t_py, t_rs = reports()
    print(f"{sum(r[2] for r in rrows)} of {len(rrows)} reports equal value for value (same keys: "
          f"{sum(r[3] for r in rrows)}); report at 1200 steps, 3 pens: Python {t_py*1e3:.1f} ms, Rust {t_rs*1e3:.2f} ms")
    bad = [r for r in rows if not r[5]] + [r for r in rrows if not r[2]]
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
