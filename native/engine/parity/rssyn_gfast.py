"""Synthesis with Gesture Studies' fast mode on (`AXENGINE_GFAST=1`, the app's default) against the exact path.

    .venv/bin/python native/engine/parity/rssyn_gfast.py [--group NAME] [--sheets]

`parity/rssyn.py` proves the exact path (`AXENGINE_GFAST=0`) bit-identical to Python, so the exact drawing
IS Python's. This draws every rssyn case both ways in Rust, reports per case whether the fast drawing is
still identical and, where not, how far its ink moved (gspeed's measures: median / p95 / max distance to the
other drawing's ink, stroke count, ink length), and the time both ways. `--sheets` writes, for each score
family that moved, the case and 7 more seeds as a contact sheet under `parity/sheets-rssyn/` (Python, left,
beside Rust fast, right; a green square where identical, red where not).
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys

import common
import gspeed_compare as C
import rssyn as R
from PIL import Image, ImageDraw

OUT = common.ENGINE / "parity" / "sheets-rssyn"
PAPER = (0xFF, 0xFC, 0xF0)
INK = (0x10, 0x0F, 0x0F)
GUTTER = (0xE6, 0xE4, 0xD9)
RED = (0xAF, 0x30, 0x29)
GREEN = (0x66, 0x80, 0x0B)
PX_MM = 2.5


def run(cases, fast: bool, tag: str):
    p_in = common.SCRATCH / f"rssyn-gf-{tag}.json"
    p_out = common.SCRATCH / f"rssyn-gf-{tag}.bin"
    p_in.write_text(json.dumps([p for _, p in cases]))
    env = {**os.environ, "AXENGINE_GFAST": "1" if fast else "0"}
    proc = subprocess.run([str(R.BIN), str(p_in), str(p_out)], env=env, check=True, capture_output=True, text=True)
    info = [json.loads(x) for x in proc.stdout.splitlines()]
    return C.read_bin(p_out, len(cases)), info


def draw(paths, frame):
    w, h = frame
    im = Image.new("RGB", (int(w * PX_MM) + 1, int(h * PX_MM) + 1), PAPER)
    d = ImageDraw.Draw(im)
    for p in paths:
        pts = [(float(x) * PX_MM, float(y) * PX_MM) for x, y in p]
        if len(pts) >= 2:
            d.line(pts, fill=INK, width=1)
    return im


def sheet(pairs, path):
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


def seeds_of(params, n=8):
    """The case and n - 1 more sheet seeds (the bench's Seed + steps)."""
    out = []
    sd = int((params.get("score") or {}).get("seed", 0))
    for k in range(n):
        p = copy.deepcopy(params)
        if "score" in p:
            p["score"]["seed"] = sd + k
            for L in p["score"].get("layers") or []:
                if L.get("composer") is not None and "seed" in L:
                    L["seed"] = int(L["seed"]) + k
        out.append(p)
    return out


def main(argv) -> int:
    group = argv[argv.index("--group") + 1] if "--group" in argv else None
    R.build()
    cases = R.all_cases(False, group)
    exact, ie = run(cases, False, "exact")
    fast, if_ = run(cases, True, "fast")
    moved = []
    n_same = n_drawn = 0
    te = tf = 0.0
    for (label, params), a, b, x, y in zip(cases, exact, fast, ie, if_):
        if a is None or b is None:
            continue
        n_drawn += 1
        te += x["ms"]
        tf += y["ms"]
        if C.identical(a, b):
            n_same += 1
            continue
        d = C.point_distance(a[0], b[0])
        ma, mb = C.measures(a[0]), C.measures(b[0])
        moved.append((label, params, d, ma, mb, x["ms"], y["ms"]))
        print(f"  moved  {label:50s} median {d['median']:.3f} p95 {d['p95']:.3f} max {d['max']:.2f} mm  strokes "
              f"{ma['strokes']}->{mb['strokes']}  ink {ma['ink_mm']:.0f}->{mb['ink_mm']:.0f} mm  {x['ms']:.0f} -> {y['ms']:.0f} ms")
    print(f"fast mode: {n_same} of {n_drawn} drawn cases identical to the exact path (= Python), {len(moved)} moved; "
          f"time exact {te / 1000:.2f} s, fast {tf / 1000:.2f} s")
    if "--sheets" in argv and moved:
        OUT.mkdir(parents=True, exist_ok=True)
        done = set()
        for label, params, *_ in moved:
            fam = label.split(" seed ")[0].replace(" ", "_").replace("/", "_")[:60]
            if fam in done:
                continue
            done.add(fam)
            ps = [(f"{label} +{k}", p) for k, p in enumerate(seeds_of(params))]
            ea, _ = run(ps, False, "sheet-e")
            fb, _ = run(ps, True, "sheet-f")
            path = OUT / f"{fam}.png"
            sheet(list(zip(ea, fb)), path)
            print(f"  sheet {path.relative_to(common.REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
