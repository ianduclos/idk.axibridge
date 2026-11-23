"""Realistic inputs for the offset fills (rsoff): what Ian actually fills.

A closed drawn shape, a generated star, shapes with holes, several shapes,
text outlines, a bed-sized blob, the effect stacked after freehand, and the
stored `stone` call. Every input is (label, [(points, filled)], ctx).
Deterministic: no RNG without a seed.
"""
from __future__ import annotations

import math
import random

CTX = {"layer_id": "rsoff", "translation": (0.0, 0.0), "seed": 7,
       "page": (0.0, 0.0, 297.0, 210.0), "line_diameter_mm": 0.4}


def _close(pts):
    pts = [(float(x), float(y)) for x, y in pts]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    return pts


def blob(cx, cy, r, n=600, seed=1, wob=0.25):
    """A drawn-looking closed shape: a circle with low-frequency wobble and a
    little hand noise (many vertices, like a traced or drawn outline)."""
    rng = random.Random(seed)
    harm = [(k, rng.uniform(-wob, wob) / k, rng.uniform(0, 2 * math.pi)) for k in range(2, 7)]
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = r * (1 + sum(amp * math.cos(k * a + ph) for k, amp, ph in harm)) + rng.uniform(-0.05, 0.05)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return _close(pts)


def star(cx, cy, ro, ri, k=7):
    pts = []
    for i in range(2 * k):
        r = ro if i % 2 == 0 else ri
        a = math.pi * i / k - math.pi / 2
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return _close(pts)


def circle(cx, cy, r, n=128):
    return _close([(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
                   for i in range(n)])


def text_outlines(s="Bang8", x=20.0, y=150.0, size=90.0):
    """Glyph outlines (matplotlib's DejaVu Sans), flattened, y down; every
    contour a filled closed path, so counters are holes by even-odd."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    tp = TextPath((0, 0), s, size=size, prop=FontProperties(family="DejaVu Sans", weight="bold"))
    out = []
    for poly in tp.to_polygons(closed_only=True):
        pts = [(x + px, y - py) for px, py in poly]
        if len(pts) >= 4:
            out.append((_close(pts), True))
    return out


def inputs():
    """[(label, paths, ctx)] — the realistic set."""
    out = []
    out.append(("blob 100mm (600 pts)", [(blob(150, 109, 50), True)], CTX))
    out.append(("star 7pt 90mm", [(star(150, 109, 45, 20), True)], CTX))
    holes = [(blob(150, 109, 70, seed=3), True), (circle(120, 95, 14), True), (circle(175, 90, 10), True),
             (blob(160, 135, 12, n=200, seed=4, wob=0.15), True)]
    out.append(("blob with 3 holes", holes, CTX))
    several = [(blob(50 + 65 * (i % 4), 55 + 100 * (i // 4), 18 + 6 * (i % 3), n=300, seed=10 + i), True)
               for i in range(8)]
    out.append(("8 separate shapes", several, CTX))
    out.append(("text outlines 'Bang8'", text_outlines(), CTX))
    out.append(("bed blob 280x200 (2000 pts)", [(blob(150, 109, 100, n=2000, seed=5), True)], CTX))
    return out


def stacked_after_freehand(paths, ctx):
    """The same paths run through freehand first (the effect stacked after
    another): a jittery, vertex-heavy outline."""
    from axibridge.model import Path
    from axibridge.registry import EffectContext, effects
    fh = effects()["freehand"]
    res = fh.apply([Path(points=p, filled=f) for p, f in paths], fh.Params(), EffectContext(**ctx))
    return [([(float(x), float(y)) for x, y in q.points], q.filled) for q in res]
