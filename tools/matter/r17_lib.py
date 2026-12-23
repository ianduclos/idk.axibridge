"""Round 17: shapes with a contour worth following, made with pens of one width. Look and save still go through r14_lib.

    from r17_lib import *
    p = silk(hand("matisse", 14, 4., (60, 30, 470, 350))[0], 6)     a Gesture Studies hand, its corners eased over 6 mm (0 = as it is)
    r = swell(p, .4, 9, "bend")                                    half-widths along it: thick where it turns, a hair where it runs
    b = body(p, r)                                                 the area of a stroke that swells and tapers (shapely)
    S = rows(box, pitch, w, c, angle)                              ruled rows, any angle
    S = outside(S, b)   S = inside(S, b)                           cut exactly: the round end of the pen touches the contour, it doesn't cross it
    S = solid(b, w, c, angle)                                      a full, closed area drawn with one nib (contour first, then rows that just overlap)
A pen can't swell, but the paper between strokes can, and so can an area that is filled. That is the whole trick.
    smooth(g, mm)    melts the inner corners of an area (joins become webs, thin parts stay)      show(name, S, thread, boxes=...)  whole sheet and close-ups in one picture
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, shapely
from scipy.ndimage import gaussian_filter1d
from shapely.ops import unary_union
import r14_lib as L
from between import hand, res, fit, ease, Wire
A = np.array

def silk(p, mm=5., step=.4):
    "Ease a line's corners over `mm`, ends kept in place."
    p = res(p, step)
    if mm <= 0 or len(p) < 8: return p
    k = mm / step; n = min(len(p) - 1, int(4 * k)); q = np.vstack([2 * p[0] - p[n:0:-1], p, 2 * p[-1] - p[-2:-n - 2:-1]]); return res(gaussian_filter1d(q, k, axis=0)[n:n + len(p)], step)
def along(p): return np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
def swell(p, lo=.4, hi=8., how="bend", soft=12., ends=30., seed=0):
    """Half-width at every point of p, mm. how: 'bend' thick in turns, 'run' thick in long runs, 'lean' by direction like a flat nib,
    'breath' slow waves, or an array (0..1) of your own. soft: mm over which it changes; ends: mm of taper at both ends (0 none)."""
    s = along(p); d = max(1e-6, s[-1] / max(1, len(p) - 1)); t = np.unwrap(np.arctan2(*np.gradient(p, axis=0).T[::-1]))
    if isinstance(how, str):
        k = gaussian_filter1d(np.abs(np.gradient(t)) / d, max(1., soft / d)); k = np.clip(k / max(1e-9, np.quantile(k, .92)), 0, 1)
        v = dict(bend=lambda: k, run=lambda: 1 - k, lean=lambda: np.abs(np.sin(t - .7)), breath=lambda: (lambda g: (g - g.min()) / max(1e-9, np.ptp(g)))(gaussian_filter1d(np.random.default_rng(seed).normal(size=len(p)), 4 * soft / d)))[how]()
    else: v = np.asarray(how, float)
    v = gaussian_filter1d(ease(v), max(1., soft / 2 / d)); r = lo + (hi - lo) * v
    if ends: r = lo * .5 + (r - lo * .5) * ease(np.minimum(s, s[-1] - s) / ends)
    return np.maximum(r, .05)
def body(p, r, step=.8):
    "Area swept by a disc whose radius changes along p."
    k = max(1, int(step / max(1e-6, along(p)[-1] / (len(p) - 1)))); i = np.unique(np.r_[np.arange(0, len(p), k), len(p) - 1]); d = shapely.buffer(shapely.points(p[i]), A(r)[i], quad_segs=12)
    return unary_union(shapely.convex_hull(shapely.multipolygons(np.c_[d[:-1], d[1:]])))
def smooth(g, mm): return g.buffer(mm).buffer(-mm)
def rows(box, pitch, w, c, angle=0., off=0.):
    x, y, W, H = box; m = A([x + W / 2, y + H / 2]); R = np.hypot(W, H) / 2 + pitch; u = A([np.cos(angle), np.sin(angle)]); n = A([-u[1], u[0]])
    q = shapely.linestrings([[m + n * k - u * R, m + n * k + u * R] for k in np.arange(-R, R, pitch) + off]); return _back([dict(w=w, c=c)] * len(q), shapely.intersection(q, shapely.box(x, y, x + W, y + H)))
def _back(S, G, least=.05):
    out = []
    for s, g in zip(S, G):
        for q in shapely.get_parts(shapely.line_merge(g) if g.geom_type == "MultiLineString" else g):
            if q.geom_type == "LineString" and q.length > least: out.append({**s, "p": shapely.get_coordinates(q)})
    return out
def _cut(S, g, op, grow):
    if not S: return []
    out = []
    for w in sorted({s["w"] for s in S}):
        q = [s for s in S if s["w"] == w]; a = g.buffer(grow * w / 2); shapely.prepare(a); l = shapely.linestrings([s["p"] for s in q]) if len({len(s["p"]) for s in q}) == 1 else A([shapely.LineString(s["p"]) for s in q]); out += _back(q, op(l, a))
    return out
def outside(S, g): return _cut(S, g, shapely.difference, 1)
def inside(S, g): return _cut(S, g, shapely.intersection, -1)
def ring(g, w, c): return [dict(p=shapely.get_coordinates(shapely.simplify(r, .01)), w=w, c=c) for f in shapely.get_parts(g.buffer(-w / 2)) if f.geom_type == "Polygon" and not f.is_empty for r in (f.exterior, *f.interiors)]
def solid(g, w, c, angle=0., lap=.94, edge=True):
    x0, y0, x1, y1 = g.bounds; return (ring(g, w, c) if edge else []) + inside(rows((x0 - 1, y0 - 1, x1 - x0 + 2, y1 - y0 + 2), w * lap, w, c, angle), g.buffer(-w * .4) if edge else g)
def line(p, w, c, tol=.01): return dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(p), tol)), w=w, c=c)
def sheet(size=L.A2, m=L.EDGE + 3): return shapely.box(m, m, size[0] - m, size[1] - m)
def show(name, S, thread, size=L.A2, boxes=()):
    "work/<name>-all.jpg: the whole sheet with close-ups beside it."
    from PIL import Image
    f = L.look(name, S, thread, size); ims = [Image.open(f)]; ims[0].thumbnail((1500, 1500), Image.LANCZOS)
    for b in boxes:
        near = [s for s in S if (s["p"].max(0) > [b[0] - 4, b[1] - 4]).all() and (s["p"].min(0) < [b[0] + b[2] + 4, b[1] + b[3] + 4]).all()]
        if near: g = L.paint(near, size, 14, b); g.thumbnail((900, 900), Image.LANCZOS); ims.append(g)
    a = ims[0]; Z = Image.new("RGB", (a.width + (max(i.width for i in ims[1:]) + 10 if ims[1:] else 0), max(a.height, sum(i.height + 10 for i in ims[1:]))), "#888"); Z.paste(a, (0, 0)); y = 0
    for i in ims[1:]: Z.paste(i, (a.width + 10, y)); y += i.height + 10
    o = f.with_name(name + "-all.jpg"); Z.save(o, quality=88); return o
