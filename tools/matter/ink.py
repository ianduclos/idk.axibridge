"""Matter: the one shared file. Draws strokes to an image and logs every render.

    from ink import save, sheet
    save("rope", "drop-03", strokes, size=(300, 218), seed=3, params={...})

strokes: list of (N,2) arrays in mm (y down), or dicts
{"p": array, "w": pen width mm, "c": colour}. Each path is one pen-down line.
save() writes .local/matter/out/<thread>/all/<name>.jpg and <name>.json
(seed, params, geometry). It refuses to overwrite: every image is kept.
sheet() tiles everything a thread made into numbered contact sheets.
"""
import json
import math
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2] / ".local/matter/out"
PAPER = "#FFFCF0"
INK = "#100F0F"


def _norm(s, pen):
    d = dict(s) if isinstance(s, dict) else {"p": s}
    p = np.asarray(d["p"], float).reshape(-1, 2)
    if not np.isfinite(p).all():
        raise ValueError("non-finite point in a stroke")
    return p, float(d.get("w", pen)), d.get("c", INK)


def draw(strokes, size=(300, 218), px=1600, pen=0.4, bg=PAPER, ss=3):
    k = px * ss / max(size)
    im = Image.new("RGB", (round(size[0] * k), round(size[1] * k)), bg)
    d = ImageDraw.Draw(im)
    for s in strokes:
        p, w, c = _norm(s, pen)
        if len(p) < 2:
            continue
        q = [tuple(v) for v in p * k]
        d.line(q, fill=c, width=max(1, round(w * k)), joint="curve")
        r = w * k / 2
        for x, y in (q[0], q[-1]):
            d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    return im.resize((im.width // ss, im.height // ss), Image.LANCZOS)


def save(thread, name, strokes, size=(300, 218), seed=None, params=None, pen=0.4, px=1600, bg=PAPER):
    out = ROOT / thread / "all"
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"{name}.jpg"
    if f.exists():
        raise FileExistsError(f"{f}: every image is kept, pick a new name")
    draw(strokes, size, px, pen, bg).save(f, quality=88)
    geo = [{"p": np.round(p, 3).tolist(), "w": w, "c": c} for p, w, c in (_norm(s, pen) for s in strokes)]
    f.with_suffix(".json").write_text(json.dumps(
        {"thread": thread, "name": name, "seed": seed, "size": size, "params": params,
         "t": time.time(), "strokes": geo}, default=str))
    return f


def sheet(thread, cols=4, cell=480, per=20):
    """Contact sheets of every image, in the order they were made."""
    fs = sorted((ROOT / thread / "all").glob("*.jpg"), key=lambda f: f.stat().st_mtime)
    font = ImageFont.load_default(size=16)
    made = []
    for n in range(0, len(fs), per):
        part = fs[n:n + per]
        rows = math.ceil(len(part) / cols)
        im = Image.new("RGB", (cols * cell, rows * (cell + 26)), "#E6E4D9")
        d = ImageDraw.Draw(im)
        for i, f in enumerate(part):
            t = Image.open(f)
            t.thumbnail((cell - 12, cell - 12))
            x, y = (i % cols) * cell, (i // cols) * (cell + 26)
            im.paste(t, (x + 6, y + 6))
            d.text((x + 8, y + cell), f"{n + i + 1}  {f.stem}", fill=INK, font=font)
        g = ROOT / thread / f"everything-{n // per + 1}.jpg"
        im.save(g, quality=84)
        made.append(g)
    return made
