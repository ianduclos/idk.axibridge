"""Twelve consecutive seeds nobody chose, from any generators, each drawing saved with its seed and one sheet per generator.
    python tools/matter/unpicked.py OUTDIR FIRSTSEED fill_gen fill_silt_gen ...
"""
import importlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

import ink

N, COLS, CELL = 12, 4, 620


def one(job):
    out, m, s = job
    t = time.time()
    try:
        strokes, size = importlib.import_module(m).generate(s)
    except Exception as e:
        return m, s, None, f"ERROR {e!r}"
    f = Path(out) / f"{m}-{s}.jpg"
    ink.draw(strokes, size, px=1500, ss=2).convert("RGB").save(f, quality=90)
    return m, s, str(f), f"{time.time() - t:.0f}s"


def main(out, first, *mods):
    Path(out).mkdir(parents=True, exist_ok=True)
    knobs = {m: [[k, next((v[w] for w in ("help", "text", "says", "say", "doc") if v.get(w)), "")] for k, v in importlib.import_module(m).PARAMS.items()] for m in mods}
    (Path(out) / "knobs.json").write_text(json.dumps(knobs, indent=1, ensure_ascii=False))
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(one, [(out, m, s) for m in mods for s in range(int(first), int(first) + N)]))
    for m in mods:
        ims = [Image.open(r[2]) if r[2] else Image.new("RGB", (600, 400), "#D14D41") for r in res if r[0] == m]
        for a in ims:
            a.thumbnail((CELL - 24, CELL - 24), Image.LANCZOS)
        rows = [ims[i:i + COLS] for i in range(0, N, COLS)]
        hs = [max(a.height for a in r) + 24 for r in rows]
        sheet, y = Image.new("RGB", (COLS * CELL, sum(hs)), "#CECDC3"), 0
        for r, h in zip(rows, hs):
            for i, a in enumerate(r):
                sheet.paste(a, (i * CELL + (CELL - a.width) // 2, y + (h - a.height) // 2))
            y += h
        sheet.save(Path(out) / f"sheet-{m}.jpg", quality=90)
        print(m, *[f"{r[1]}:{r[3]}" for r in res if r[0] == m])


if __name__ == "__main__":
    main(*sys.argv[1:])
