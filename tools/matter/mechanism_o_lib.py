"""mechanism (o): flat parts at depths, drawn edge by edge the way a ruler and a compass draw them."""
import sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Polygon, Point, MultiPolygon, box
from shapely.ops import unary_union, linemerge
from shapely import affinity as af
sys.path.insert(0, str(Path(__file__).parent))
import ink
pi = np.pi
T = "mechanism"
V = lambda *a: np.array(a, float)
def unit(v): return np.asarray(v, float) / (np.hypot(*v) + 1e-12)
def perp(v): return V(-v[1], v[0])
def ang(v): return np.arctan2(v[1], v[0])
def rotv(v, a): c, s = np.cos(a), np.sin(a); return V(v[0] * c - v[1] * s, v[0] * s + v[1] * c)
def place(g, at=(0, 0), a=0.): return af.translate(af.rotate(g, a, origin=(0, 0), use_radians=True), *at)
def lines(g):
    if g.is_empty: return []
    if g.geom_type in ("LineString", "LinearRing"): return [np.array(g.coords)]
    if hasattr(g, "geoms"): return [q for h in g.geoms for q in lines(h)]
    return []
def polys(g):
    if g.is_empty: return []
    if g.geom_type == "Polygon": return [g]
    if hasattr(g, "geoms"): return [q for h in g.geoms for q in polys(h)]
    return []
def disc(c, r): return Point(*c).buffer(r, 48)
def slot(a, b, w): return LineString([a, b]).buffer(w / 2, 32)
def bar(a, b, w):
    n = perp(unit(V(*b) - V(*a))) * w / 2; a, b = V(*a), V(*b)
    return Polygon([a + n, b + n, b - n, a - n])
def rnd(g, r): return g.buffer(-r, 24).buffer(2 * r, 24).buffer(-r, 24)      # round every corner
def fillet(g, r): return g.buffer(r, 24).buffer(-r, 24)                      # inner corners only
def ease(g, r): return g.buffer(-r, 24).buffer(r, 24)                        # outer corners only


def split(p, deg=20):
    """A ring or path -> its edges, parted at corners."""
    p = np.asarray(p, float); keep = np.r_[True, np.hypot(*np.diff(p, axis=0).T) > 1e-4]; p = p[keep]
    if len(p) < 3: return [p]
    closed = np.hypot(*(p[0] - p[-1])) < 1e-3
    d = np.diff(p, axis=0); a = np.arctan2(d[:, 1], d[:, 0])
    turn = np.abs((np.diff(a) + pi) % (2 * pi) - pi); k = [i + 1 for i in np.where(turn > np.radians(deg))[0]]
    if closed:
        t0 = abs((a[0] - a[-1] + pi) % (2 * pi) - pi)
        if t0 <= np.radians(deg) and k: p = np.r_[p[k[0]:-1], p[:k[0] + 1]]; k = [i - k[0] for i in k[1:]]
    k = [0] + k + [len(p) - 1]
    return [p[i:j + 1] for i, j in zip(k[:-1], k[1:]) if j > i]


class Hand:
    """over: how far a ruled edge runs past its corner; slip: how far a ruler sits off true (mm)."""
    def __init__(s, r, over=.35, slip=.06): s.r, s.over, s.slip = r, over, slip
    def __call__(s, p):
        p = np.asarray(p, float); d = np.hypot(*np.diff(p, axis=0).T); L = d.sum()
        if L < 1.2: return p
        straight = np.hypot(*(p[-1] - p[0])) > .9995 * L
        if straight:
            u = unit(p[-1] - p[0]); n = perp(u); o = s.r.normal(s.over * .6, s.over * .5, 2).clip(-.15, 1.2) if s.over else (0, 0); e = s.r.normal(0, s.slip, 2)
            return np.array([p[0] - u * o[0] + n * e[0], p[-1] + u * o[1] + n * e[1]])
        if np.hypot(*(p[-1] - p[0])) < 1e-3 and s.over:                            # compass: a closing that passes itself
            i = s.r.integers(len(p) - 1); q = np.r_[p[i:-1], p[:i + 1]]; k = 3
            return np.r_[q, q[1:k] + s.r.normal(0, s.slip, 2)]
        return p


def dash(p, on=2.4, off=1.2, pat=None):
    pat = pat or [on, off]; p = np.asarray(p, float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; o = []; t = 0; i = 0
    if s[-1] < pat[0] * .6: return [p] if s[-1] > .8 else []
    tot = sum(pat); L = s[-1]; k = max(1, round((L + pat[1]) / tot)) if len(pat) == 2 else max(1, round((L - pat[0]) / tot)); f = (L + pat[1]) / (k * tot) if len(pat) == 2 else L / (k * tot + pat[0])
    while t < L - 1e-6:
        l = pat[i % len(pat)] * f
        if i % 2 == 0:
            e = min(t + l, L); m = (s > t) & (s < e)
            g = lambda u: V(np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])); o.append(np.r_[[g(t)], p[m], [g(e)]])
        t += l; i += 1
    return o
CENTRE = [7, 1.3, 1.1, 1.3]


class Sheet:
    def __init__(s, seed=0, over=.35, slip=.05): s.r = np.random.default_rng(seed); s.h = Hand(s.r, over, slip); s.st = []; s.bo = []
    def part(s, g, z=0, w=.4, hid=None, solid=True, c=None):
        """Draw the outline of a shape at depth z. hid: None drop what is covered, 'dash' dash it, 'thin' keep it thin."""
        g = g if g.is_valid else g.buffer(0)
        for q in polys(g):
            for ring in [q.exterior, *q.interiors]:
                for e in split(np.array(ring.coords)): s.st.append((e, z, w, hid, c))
        if solid: s.bo.append((g, z))
        return g
    def line(s, p, z=0, w=.25, hid=None, c=None):
        for e in split(p): s.st.append((e, z, w, hid, c))
    def centre(s, a, b, z=99, w=.18, ext=4):
        a, b = V(*a), V(*b); u = unit(b - a)
        for d in dash(np.array([a - u * ext, b + u * ext]), pat=CENTRE): s.st.append((d, z, w, "raw", None))
    def cross(s, c, r, a=0, z=99, w=.18):
        for q in (0, pi / 2):
            u = rotv((1, 0), a + q)
            for d in dash(np.array([V(*c) - u * r, V(*c) + u * r]), pat=CENTRE if r > 9 else [r * .85, r * .15 + .2, r * .0 + .6, r * .15 + .2]): s.st.append((d, z, w, "raw", None))
    def out(s, frame=None):
        o = []; F = None if frame is None else box(*frame)
        def put(q, w, c, hand=True):
            q = s.h(q) if hand else q; o.append({"p": q, "w": w} | ({"c": c} if c else {}))
        for p, z, w, hid, c in s.st:
            g = LineString(p); g = g if F is None else g.intersection(F)
            ab = [b for b, zz in s.bo if zz > z and b.intersects(g)] if hid != "raw" else []
            U = unary_union(ab) if ab else None; vis = g.difference(U.buffer(1e-4)) if ab else g
            if vis.geom_type == "MultiLineString": vis = linemerge(vis)
            for q in lines(vis):
                if LineString(q).length > .25: put(q, w, c, hid != "raw")
            if ab and hid:
                h = g.intersection(U.buffer(-1e-4)); h = linemerge(h) if h.geom_type == "MultiLineString" else h
                for q in lines(h):
                    if hid == "thin": put(q, .18, c)
                    else:
                        for d in dash(q, 2., 1.1): put(d, .22, c, False)
        return o
    def save(s, name, size=(300, 218), seed=None, params=None, frame=True):
        ink.save(T, name, s.out((0, 0, *size) if frame else None), size, seed, params); print(name)


def turned(prof, bore=0):
    """prof: [(length, radius)...] along +x from 0. Returns outline polygon and the shoulder lines."""
    x = 0; up = []; sh = []
    for i, (l, r) in enumerate(prof):
        ra, rb = r if isinstance(r, tuple) else (r, r)
        up += [(x, ra), (x + l, rb)]
        x += l
        if i < len(prof) - 1: sh.append((x, min(rb, prof[i + 1][1][0] if isinstance(prof[i + 1][1], tuple) else prof[i + 1][1])))
    g = Polygon(up + [(a, -b) for a, b in up[::-1]]); return g if g.is_valid else g.buffer(0), sh, x
