"""eigen_fill in Rust vs Python: NOT bit-identical (the eigensolve), judged on contact sheets.

The Rust `eigen_fill` (src/modules/eigen_fill.rs) replaces scipy's SuperLU + ARPACK with its own
shift-invert block Lanczos on Accelerate (src/modules/eigensolve.rs); everything around the solve
is Python's arithmetic. This script runs 8 shape / setting cases (plus two report-only ones)
through both, each Python call on a cleared basis cache (a fresh process's result, which is what
the port always gives), and writes:

* parity/sheets-rsfx2/eigen_fill.png: Python left, Rust right, per case;
* parity/sheets-rsfx2/results.json: strokes, ink length, nearest-vertex distances both ways,
  cold (first solve) and warm (cached basis) times, and the AXENGINE_RSFX2 switch check.

Run: .venv/bin/python native/engine/parity/rsfx2.py   (sets AXENGINE_RSFX2=1 for its own runs;
the bit-identical harnesses pin AXENGINE_RSFX2=exact, which keeps `hand` and drops eigen_fill)
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402  (before any axibridge import)
os.environ["AXENGINE_RSFX2"] = "1"
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import cases  # noqa: E402
import parity  # noqa: E402

OUT = common.ENGINE / "parity" / "sheets-rsfx2"
PAPER = (0xFF, 0xFC, 0xF0)
INK = (0x10, 0x0F, 0x0F)
TX2 = (0x6F, 0x6E, 0x69)
RED = (0xAF, 0x30, 0x29)
MID = "eigen_fill"


def circle(cx, cy, r, n=96):
    pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    return pts + [pts[0]]


def at_origin(pts, o=10.0, oy=None):
    """Translate so minx == o and miny == oy (default o). Until the raster fix of 2026-11-24 both engines only saw
    shapes placed with minx == miny; cases A to H keep that placement so their sheets compare with earlier runs."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    dx, dy = o - min(xs), (o if oy is None else oy) - min(ys)
    return [(x + dx, y + dy) for x, y in pts]


def rect_at(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]


#: The off-origin case that drew nothing before the raster fix: it must draw contours in both engines.
MUST_DRAW = "K rect 100x50 at x 100, y 10 (drew nothing before the fix)"


def shapes():
    nested = cases.nested_shapes()
    spiral = cases.spiral_shapes()
    star = at_origin(nested[3][0])
    c_shape = at_origin(spiral[1][0])
    bell = at_origin(spiral[5][0])
    sq = [(10.0, 10.0), (100.0, 10.0), (100.0, 100.0), (10.0, 100.0), (10.0, 10.0)]
    rect = [(10.0, 10.0), (210.0, 10.0), (210.0, 130.0), (10.0, 130.0), (10.0, 10.0)]
    adir = cases.synthetic_assets()
    return [
        ("A circle r40, defaults", [(circle(50, 50, 40), True)], {}, ""),
        ("B square, mode 7, mix 0.6 (degenerate pair)", [(sq, True)], {"mode": 7, "mix": 0.6}, ""),
        ("C rect 200x120, mode 30, sand, 7 levels", [(rect, True)], {"mode": 30, "field": "sand", "levels": 7}, ""),
        ("D annulus, mode 12, spread 4", [(circle(60, 60, 50), True), (circle(60, 60, 18), True)],
         {"mode": 12, "spread": 4}, ""),
        ("E star, mode 20, 15 levels, bias 0", [(star, True)], {"mode": 20, "levels": 15, "level_bias": 0.0}, ""),
        ("F C shape, mode 60, detail 1", [(c_shape, True)], {"mode": 60, "detail": 1.0}, ""),
        ("G dumbbell, mode 120, detail 0.8, 5 levels", [(bell, True)], {"mode": 120, "detail": 0.8, "levels": 5}, ""),
        ("H circle, image density 0.8, mode 25", [(circle(50, 50, 40), True)],
         {"mode": 25, "density": 0.8, "image": "photo.jpg"}, adir),
        # Off-origin shapes (minx != miny): the scanline raster's origin fix (2026-11-24, both engines).
        ("I rect 200x120 at x 100, y 10, defaults", [([(x + 90, y) for x, y in rect], True)], {}, ""),
        (MUST_DRAW, [(rect_at(100.0, 10.0, 100.0, 50.0), True)], {}, ""),
        ("L star at x 150, y 40, mode 20", [(at_origin(nested[3][0], 150.0, 40.0), True)], {"mode": 20}, ""),
        ("M circle r40 at (220, 60), mode 9", [(circle(220, 60, 40), True)], {"mode": 9}, ""),
    ], [
        ("J bed rect 280x190, mode 200, spread 24, detail 0.5 (node cap, k 224)",
         [([(5.0, 5.0), (285.0, 5.0), (285.0, 195.0), (5.0, 195.0), (5.0, 5.0)], True)],
         {"mode": 200, "spread": 24, "detail": 0.5}, ""),
    ]


def run_py(inst, params, paths, adir):
    from axibridge.effects import _eigenmode
    _eigenmode.clear_cache()
    t0 = time.perf_counter()
    st, py = parity.run_python("effect", inst, params, paths, cases.CTX_SYN, assets=adir)
    cold = time.perf_counter() - t0
    t0 = time.perf_counter()
    parity.run_python("effect", inst, params, paths, cases.CTX_SYN, assets=adir)
    warm = time.perf_counter() - t0
    return st, py, cold, warm


def lines(doc):
    return [np.asarray(p, dtype=float) for _, _, _, ps in doc[0] for p, f in ps if not f]


def stats(paths):
    pts = [p for p in paths if len(p) >= 2]
    length = float(sum(np.hypot(*np.diff(p, axis=0).T).sum() for p in pts))
    return {"strokes": len(pts), "points": int(sum(len(p) for p in pts)), "length_mm": round(length, 2)}


def distance(a, b):
    from scipy.spatial import cKDTree
    if not a and not b:
        return {"max_mm": 0.0, "p99_mm": 0.0, "mean_mm": 0.0, "coords_differ": 0}
    if not a or not b:
        return {"max_mm": float("inf"), "p99_mm": float("inf"), "mean_mm": float("inf"), "coords_differ": None}
    pa, pb = np.concatenate(a), np.concatenate(b)
    differ = None
    if len(a) == len(b) and all(p.shape == q.shape for p, q in zip(a, b)):
        differ = int((np.ascontiguousarray(pa).view(np.uint64) != np.ascontiguousarray(pb).view(np.uint64)).sum())
    da, _ = cKDTree(pb).query(pa)
    db, _ = cKDTree(pa).query(pb)
    d = np.concatenate([da, db])
    return {"max_mm": float(d.max()), "p99_mm": float(np.percentile(d, 99)), "mean_mm": float(d.mean()),
            "coords_differ": differ}


def font(size):
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def draw(doc, bbox, px_w, ss=2):
    x0, y0, x1, y1 = bbox
    s = px_w / (x1 - x0)
    W, H = int(round((x1 - x0) * s)), int(round((y1 - y0) * s))
    im = Image.new("RGB", (W * ss, H * ss), PAPER)
    d = ImageDraw.Draw(im)
    for _, _, _, ps in doc[0]:
        for p, f in ps:
            if len(p) >= 2:
                d.line([((float(x) - x0) * s * ss, (float(y) - y0) * s * ss) for x, y in p],
                       fill=TX2 if f else INK, width=ss)
    return im.resize((W, H), Image.LANCZOS)


def sheet(rows, cell_w=420):
    pad, label_h, head = 14, 52, 60
    cell_h = cell_w
    cols, nrows = 4, (len(rows) + 1) // 2
    W = pad + cols * (cell_w + pad)
    H = head + nrows * (cell_h + label_h + pad) + pad
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    d.text((pad, 12), "eigen_fill: Python (scipy ARPACK) left, Rust (block Lanczos) right", fill=INK, font=font(22))
    d.text((pad, 38), "outline in grey; times are the first solve (cold) of a fresh cache", fill=TX2, font=font(15))
    for k, c in enumerate(rows):
        r, pair = divmod(k, 2)
        y = head + r * (cell_h + label_h + pad)
        for side, who in enumerate(("Python", "Rust")):
            x = pad + (pair * 2 + side) * (cell_w + pad)
            pic = draw(c["py_doc"] if side == 0 else c["rs_doc"], c["bbox"], cell_w)
            im.paste(pic, (x, y))
            d.rectangle([x, y, x + pic.width - 1, y + pic.height - 1], outline=TX2)
            st = c["py"] if side == 0 else c["rs"]
            t = c["py_cold_s"] if side == 0 else c["rs_cold_s"]
            d.text((x, y + pic.height + 4), f"{c['label'][:44]}" if side == 0 else f"{who}  {t * 1000:.0f} ms",
                   fill=INK if side == 0 else RED, font=font(13))
            d.text((x, y + pic.height + 19),
                   (f"Python {t * 1000:.0f} ms, " if side == 0 else "") + f"{st['strokes']} strokes, {st['length_mm'] / 1000:.2f} m",
                   fill=TX2, font=font(13))
            if side == 1:
                dd = c["distance"]
                same = ("identical bits" if dd.get("coords_differ") == 0 else
                        f"max {dd['max_mm']:.2g} mm, p99 {dd['p99_mm']:.2g}, mean {dd['mean_mm']:.2g}")
                d.text((x, y + pic.height + 34), f"vs Python: {same}", fill=TX2, font=font(13))
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "eigen_fill.png"
    im.save(f, optimize=True)
    return f


def main(argv):
    parity.build()
    common.load_modules()
    inst = parity.py_module("effect", MID)
    shown, extra = shapes()
    results = {"load": subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip(), "cases": []}
    rows = []
    for label, paths, params, adir in shown + extra:
        st_py, py, py_cold, py_warm = run_py(inst, params, paths, adir)
        st_rs, rs, timing = parity.run_rust("effect", MID, params, paths, cases.CTX_SYN, iters=3, assets=adir)
        if st_py != "ok" or st_rs != "ok":
            print(label, "python", st_py, py if st_py != "ok" else "", "rust", st_rs, rs if st_rs != "ok" else "")
            continue
        a, b = lines(py), lines(rs)
        allp = np.concatenate([np.asarray(p) for p, _ in paths])
        m = 4.0
        bbox = (allp[:, 0].min() - m, allp[:, 1].min() - m, allp[:, 0].max() + m, allp[:, 1].max() + m)
        side = max(bbox[2] - bbox[0], bbox[3] - bbox[1])
        bbox = (bbox[0], bbox[1], bbox[0] + side, bbox[1] + side)
        row = {"label": label, "params": params, "py": stats(a), "rs": stats(b), "distance": distance(a, b),
               "py_cold_s": py_cold, "py_warm_s": py_warm, "rs_cold_s": timing["times_s"][0],
               "rs_warm_s": min(timing["times_s"][1:]), "bbox": bbox}
        print(f"{label[:60]:60s} py {row['py']['strokes']:4d} / {row['py']['length_mm']:9.1f} mm  "
              f"rs {row['rs']['strokes']:4d} / {row['rs']['length_mm']:9.1f} mm  "
              f"max {row['distance']['max_mm']:.3g} p99 {row['distance']['p99_mm']:.3g}  "
              f"cold {py_cold * 1e3:7.1f} / {row['rs_cold_s'] * 1e3:7.1f} ms  "
              f"warm {py_warm * 1e3:6.1f} / {row['rs_warm_s'] * 1e3:6.1f} ms", flush=True)
        results["cases"].append({k: v for k, v in row.items() if k != "bbox"})
        if (label, paths, params, adir) in shown:
            rows.append({**row, "py_doc": py, "rs_doc": rs})
    print("sheet:", sheet(rows))
    on = subprocess.run([str(common.BIN), "list"], capture_output=True, text=True, check=True).stdout.splitlines()
    sw = {}
    for v in ("1", "0", "exact"):
        lst = subprocess.run([str(common.BIN), "list"], capture_output=True, text=True, check=True,
                             env=dict(os.environ, AXENGINE_RSFX2=v)).stdout.splitlines()
        sw[v] = {m: f"effect {m}" in lst for m in ("hand", "eigen_fill")}
    del on
    results["switch"] = sw
    print("switch:", sw)
    (OUT / "results.json").write_text(json.dumps(results, indent=1))
    # The rectangle that drew nothing (only its outline) before the fix must now fill in both engines.
    must = next((c for c in results["cases"] if c["label"] == MUST_DRAW), None)
    ok = must is not None and must["py"]["strokes"] > 1 and must["rs"]["strokes"] > 1
    print(f"{'PASS' if ok else 'FAIL'} {MUST_DRAW}: python {must and must['py']}, rust {must and must['rs']}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
