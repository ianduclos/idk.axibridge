"""Step 3 of the gspeed experiment (RESULTS-gspeed.md): exact against fast, per study.

    .venv/bin/python native/engine/parity/gspeed_sheets.py [--seeds 8] [--only TEXT] [--reuse]

Builds `target/release/gspeed`, writes the cases (`gspeed_cases.py`), draws every case twice in
separate processes, the exact path (`AXENGINE_GFAST=0`) and the fast mode (`=1`, the default), timing each case once (memos warm from
seed 1 only, as `gspeed.rs` explains), then per study:

- time: median wall and CPU, exact and fast;
- stroke count, total ink length, bounding box, each as exact -> fast;
- a point-distance measure: both drawings' ink resampled every 0.25 mm, each point's distance to
  the other drawing's nearest ink (both directions pooled): median, 95th percentile, Hausdorff;
- a contact sheet `parity/sheets-gspeed/<study>.png`: the same seeds, one row each, exact left and
  fast right, thin black lines on the paper colour in the study's frame (a red corner: the two are
  not bit-identical; a green one: identical).

and `parity/sheets-gspeed/README.md` (also `index.json`), the studies ordered by how much they
changed. `--reuse` skips the drawing and reads the last run's outputs from the scratch folder.
"""
from __future__ import annotations

import json
import os
import statistics as S
import subprocess
import sys

import common
import gspeed_cases
import gspeed_compare as C
from PIL import Image, ImageDraw

OUT = common.ENGINE / "parity" / "sheets-gspeed"
BIN = common.ENGINE / "target" / "release" / "gspeed"
PAPER = (0xFF, 0xFC, 0xF0)        # Flexoki paper
INK = (0x10, 0x0F, 0x0F)          # Flexoki black
GUTTER = (0xE6, 0xE4, 0xD9)       # Flexoki base-100
RED = (0xAF, 0x30, 0x29)          # Flexoki red-600
GREEN = (0x66, 0x80, 0x0B)        # Flexoki green-600
PX_MM = 2.5


def run(mode: str, cases_path, out_bin):
    env = {**os.environ, "AXENGINE_GFAST": "1" if mode == "fast" else "0"}
    proc = subprocess.run([str(BIN), str(cases_path), str(out_bin)], env=env, check=True, capture_output=True, text=True)
    return [json.loads(x) for x in proc.stdout.splitlines()]


def draw(paths, frame):
    w, h = frame
    im = Image.new("RGB", (int(w * PX_MM) + 1, int(h * PX_MM) + 1), PAPER)
    d = ImageDraw.Draw(im)
    for p in paths:
        pts = [(float(x) * PX_MM, float(y) * PX_MM) for x, y in p]
        if len(pts) >= 2:
            d.line(pts, fill=INK, width=1)
    return im


def sheet(name, pairs, path):
    rows = []
    for a, b in pairs:
        if a is None or b is None:
            continue
        ia, ib = draw(*a), draw(*b)
        row = Image.new("RGB", (ia.width + ib.width + 12, max(ia.height, ib.height)), GUTTER)
        row.paste(ia, (0, 0))
        row.paste(ib, (ia.width + 12, 0))
        ImageDraw.Draw(row).rectangle([row.width - 14, 2, row.width - 4, 12], fill=GREEN if C.identical(a, b) else RED)
        rows.append(row)
    if not rows:
        return
    im = Image.new("RGB", (rows[0].width, sum(r.height + 12 for r in rows)), GUTTER)
    y = 0
    for r in rows:
        im.paste(r, (0, y))
        y += r.height + 12
    im.save(path, optimize=True)


def main(argv) -> int:
    n_seeds = int(argv[argv.index("--seeds") + 1]) if "--seeds" in argv else 8
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    reuse = "--reuse" in argv
    if not reuse:
        subprocess.run(["cargo", "build", "--release", "--bin", "gspeed"], cwd=common.ENGINE, check=True,
                       env={**os.environ, "PATH": "/opt/homebrew/opt/rustup/bin:" + os.environ["PATH"]})
    cs = gspeed_cases.cases(n_seeds)
    if only:
        cs = [c for c in cs if only in c["study"]]
    timed = [c for c in cs if not c.get("warm")]
    p_cases = common.SCRATCH / "gspeed-cases.json"
    p_ex, p_fa = common.SCRATCH / "gspeed-exact.bin", common.SCRATCH / "gspeed-fast.bin"
    p_t = common.SCRATCH / "gspeed-times.json"
    if reuse:
        t_ex, t_fa = json.loads(p_t.read_text())
    else:
        p_cases.write_text(json.dumps(cs))
        t_ex = run("exact", p_cases, p_ex)
        t_fa = run("fast", p_cases, p_fa)
        p_t.write_text(json.dumps([t_ex, t_fa]))
    ex, fa = C.read_bin(p_ex, len(timed)), C.read_bin(p_fa, len(timed))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ".gitignore").write_text("*.png\n")
    studies = []
    for sid in dict.fromkeys(c["study"] for c in timed):
        idx = [i for i, c in enumerate(timed) if c["study"] == sid]
        rows = []
        for i in idx:
            a, b = ex[i], fa[i]
            if a is None or b is None:
                rows.append({"seed": timed[i]["seed"], "status": [t_ex[i]["status"], t_fa[i]["status"]]})
                continue
            ma, mb = C.measures(a[0]), C.measures(b[0])
            rows.append({"seed": timed[i]["seed"], "identical": C.identical(a, b), "exact": ma, "fast": mb,
                         "dist": C.point_distance(a[0], b[0]) if not C.identical(a, b) else {"median": 0.0, "p95": 0.0, "max": 0.0}})
        ok = [r for r in rows if "exact" in r]
        med = lambda xs: S.median(xs) if xs else float("nan")  # noqa: E731
        rel = lambda k: med([(r["fast"][k] - r["exact"][k]) / max(abs(r["exact"][k]), 1e-9) for r in ok])  # noqa: E731
        st = {
            "study": sid,
            "seeds": len(idx),
            "identical": sum(1 for r in ok if r["identical"]),
            "exact_ms": med([t_ex[i]["ms"] for i in idx]), "fast_ms": med([t_fa[i]["ms"] for i in idx]),
            "exact_cpu_ms": med([t_ex[i]["cpu_ms"] for i in idx]), "fast_cpu_ms": med([t_fa[i]["cpu_ms"] for i in idx]),
            "strokes": [med([r["exact"]["strokes"] for r in ok]), med([r["fast"]["strokes"] for r in ok])],
            "strokes_rel": rel("strokes"), "ink_rel": rel("ink_mm"),
            "ink_mm": [med([r["exact"]["ink_mm"] for r in ok]), med([r["fast"]["ink_mm"] for r in ok])],
            "bbox_shift": med([max(abs(x - y) for x, y in zip(r["exact"]["bbox"], r["fast"]["bbox"])) for r in ok]),
            "d_median": med([r["dist"]["median"] for r in ok]), "d_p95": med([r["dist"]["p95"] for r in ok]),
            "d_max": max([r["dist"]["max"] for r in ok], default=float("nan")),
            "rows": rows,
        }
        studies.append(st)
        sheet(sid, [(ex[i], fa[i]) for i in idx], OUT / f"{sid}.png")
        print(f"{sid:24s} exact {st['exact_ms']:9.1f} ms  fast {st['fast_ms']:8.1f} ms  x{st['exact_ms'] / max(st['fast_ms'], 1e-9):5.1f}  "
              f"identical {st['identical']}/{len(idx)}  strokes {st['strokes'][0]:.0f}->{st['strokes'][1]:.0f}  "
              f"ink {100 * st['ink_rel']:+.2f}%  d50 {st['d_median']:.3f} d95 {st['d_p95']:.3f} dmax {st['d_max']:.3f} mm", flush=True)
    # how much it changed: the median 95th-percentile point distance, then the stroke count change
    studies.sort(key=lambda s: (s["d_p95"], abs(s["strokes_rel"]), abs(s["ink_rel"])), reverse=True)
    (OUT / "index.json").write_text(json.dumps(studies, indent=1))
    lines = ["# Gesture Studies, exact (`AXENGINE_GFAST=0`) against fast (the default)", "",
             f"Each sheet: {n_seeds} seeds (7000 + 101 i), one row each, the exact drawing left and the fast one "
             "right; a green corner means bit-identical, a red one not. Ordered by how much the fast drawing moved "
             "(the median over seeds of the 95th percentile of the point distance, then the stroke count change). "
             "Written by `parity/gspeed_sheets.py`; the numbers are explained in `../../RESULTS-gspeed.md`.", "",
             "| # | study | identical | exact ms | fast ms | x | strokes exact -> fast | ink change | point distance median / p95 / max (mm) | sheet |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for i, s in enumerate(studies, 1):
        lines.append(f"| {i} | {s['study']} | {s['identical']} / {s['seeds']} | {s['exact_ms']:.0f} | {s['fast_ms']:.0f} | "
                     f"{s['exact_ms'] / max(s['fast_ms'], 1e-9):.1f} | {s['strokes'][0]:.0f} -> {s['strokes'][1]:.0f} | "
                     f"{100 * s['ink_rel']:+.2f} % | {s['d_median']:.3f} / {s['d_p95']:.3f} / {s['d_max']:.3f} | "
                     f"[{s['study']}.png]({s['study']}.png) |")
    (OUT / "README.md").write_text("\n".join(lines) + "\n")
    print("index:", OUT / "README.md")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
