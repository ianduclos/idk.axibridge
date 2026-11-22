"""Evidence for a study whose Rust drawing can part from Python's (Ian's rule, GESTURE-PORT.md):
the same seeds drawn by Python and by Rust side by side, and statistics over many seeds that
should agree in distribution.

    .venv/bin/python native/engine/parity/gesture_sheets.py NAME VALUES_JSON [--seeds 8] [--stats 50]

    e.g. gesture_sheets.py timing-mass30 '{"regimes": "timing", "mass_width": 30.0}'

Writes `parity/gesture-sheets/NAME.png` (rows = seeds; Python left, Rust right; thin black lines
on the paper colour, the study's frame, same framing; a seed whose drawings are not bit-identical
gets a small mark in the corner) and prints, and writes as `NAME.md`, the statistics over
`--stats` seeds: stroke count, total ink length, bounding box, and a histogram of turning
angles per mm (curvature). The images are for judging by eye; the numbers say whether the two
engines draw the same kind of drawing.
"""
from __future__ import annotations

import json
import math
import struct
import subprocess
import sys

import common  # noqa: F401  (before any axibridge import)
import gesture as G
import numpy as np
from PIL import Image, ImageDraw

OUT = common.ENGINE / "parity" / "gesture-sheets"
PAPER = (0xFF, 0xFC, 0xF0)        # kit/core.py: Flexoki paper
INK = (0x10, 0x0F, 0x0F)          # Flexoki black
PX_MM = 3.0


def run_both(values_list):
    st = G.hand_drift_study()
    params = [{"study": st, "values": v} for v in values_list]
    p_in, p_out = common.SCRATCH / "sheets.json", common.SCRATCH / "sheets.bin"
    p_in.write_text(json.dumps(params))
    proc = subprocess.run([str(G.BIN), str(p_in), str(p_out)], check=True, capture_output=True, text=True)
    buf, pos, rust = p_out.read_bytes(), 0, []
    for _ in params:
        status = buf[pos]
        pos += 1
        if status != 0:
            rust.append(None)
            continue
        (n,) = struct.unpack_from("<Q", buf, pos)
        pos += 8
        layers, w, h, _ = common.decode_doc(buf[pos:pos + n])
        pos += n
        rust.append(([np.asarray(a) for L in layers for a, _ in L[3]], (w, h)))
    py = []
    for p in params:
        doc, err, _ = G.python_run(p)
        py.append(None if err else ([np.asarray(q.points) for L in doc.layers for q in L.paths], (doc.width, doc.height)))
    return py, rust


def same(a, b) -> bool:
    return a is not None and b is not None and len(a[0]) == len(b[0]) and all(
        x.shape == y.shape and x.tobytes() == np.ascontiguousarray(y).tobytes() for x, y in zip(a[0], b[0]))


def draw(paths, frame):
    w, h = frame
    im = Image.new("RGB", (int(w * PX_MM) + 1, int(h * PX_MM) + 1), PAPER)
    d = ImageDraw.Draw(im)
    for p in paths:
        pts = [(float(x) * PX_MM, float(y) * PX_MM) for x, y in p]
        if len(pts) >= 2:
            d.line(pts, fill=INK, width=1)
    return im


def stats(paths) -> dict:
    lens = [float(np.sum(np.hypot(*np.diff(p, axis=0).T))) for p in paths if len(p) >= 2]
    allp = np.vstack(paths)
    turn = []
    for p in paths:
        if len(p) < 3:
            continue
        d = np.diff(p, axis=0)
        a = np.arctan2(d[:, 1], d[:, 0])
        da = np.abs((np.diff(a) + np.pi) % (2 * np.pi) - np.pi)
        seg = np.hypot(d[1:, 0], d[1:, 1])
        turn.append(da / np.maximum(seg, 1e-9))
    k = np.concatenate(turn) if turn else np.zeros(1)
    hist, _ = np.histogram(np.clip(k, 0, 4), bins=[0, 0.05, 0.1, 0.2, 0.5, 1, 2, 4.01])
    return {"strokes": len(paths), "ink_mm": sum(lens), "bbox_w": float(np.ptp(allp[:, 0])),
            "bbox_h": float(np.ptp(allp[:, 1])), "curv_hist": (hist / max(hist.sum(), 1)).tolist()}


def main(argv) -> int:
    G.build()
    name, values = argv[0], json.loads(argv[1])
    n_seeds = int(argv[argv.index("--seeds") + 1]) if "--seeds" in argv else 8
    n_stats = int(argv[argv.index("--stats") + 1]) if "--stats" in argv else 50
    seeds = [7000 + 101 * i for i in range(max(n_seeds, n_stats))]
    py, rs = run_both([dict(values, seed=s) for s in seeds])
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(n_seeds):
        a, b = draw(*py[i]), draw(*rs[i])
        row = Image.new("RGB", (a.width + b.width + 12, max(a.height, b.height)), (0xE6, 0xE4, 0xD9))
        row.paste(a, (0, 0))
        row.paste(b, (a.width + 12, 0))
        if not same(py[i], rs[i]):
            ImageDraw.Draw(row).rectangle([row.width - 14, 2, row.width - 4, 12], fill=(0xAF, 0x30, 0x29))
        rows.append(row)
    sheet = Image.new("RGB", (rows[0].width, sum(r.height + 12 for r in rows)), (0xE6, 0xE4, 0xD9))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height + 12
    sheet.save(OUT / f"{name}.png", optimize=True)
    ident = sum(same(a, b) for a, b in zip(py, rs))
    sp = [stats(a[0]) for a in py[:n_stats]]
    sr = [stats(b[0]) for b in rs[:n_stats]]

    def summ(xs, k):
        v = np.array([x[k] for x in xs], float)
        return f"{v.mean():.2f} ± {v.std():.2f}"
    lines = [f"# {name}: {json.dumps(values)}", "",
             f"{ident} of {len(seeds)} seeds bit-identical; the sheet shows seeds {seeds[:n_seeds]} "
             "(Python left, Rust right; a red corner = not identical).", "",
             f"Over {n_stats} seeds (mean ± sd):", "", "| statistic | Python | Rust |", "|---|---|---|"]
    for k in ("strokes", "ink_mm", "bbox_w", "bbox_h"):
        lines.append(f"| {k} | {summ(sp, k)} | {summ(sr, k)} |")
    hp = np.mean([x["curv_hist"] for x in sp], axis=0)
    hr = np.mean([x["curv_hist"] for x in sr], axis=0)
    lines.append("| turning per mm, share in bins 0-.05-.1-.2-.5-1-2-4 rad/mm | "
                 + " ".join(f"{v:.3f}" for v in hp) + " | " + " ".join(f"{v:.3f}" for v in hr) + " |")
    text = "\n".join(lines) + "\n"
    (OUT / f"{name}.md").write_text(text)
    print(text)
    print("sheet:", OUT / f"{name}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
