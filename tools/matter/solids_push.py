"""solids / push (started by Fable): a thing is what is common to two or three flat outlines pushed through
each other from different sides. Each outline is sure of itself; the thing they agree on was never drawn by anybody.

Parts: outlines (shapely) -> Sdf2 (raster distance, spline) -> ext() nodes for xray_core -> Solid -> curves on the
solid (ridges where two pushes meet, corner ridges of each outline, silhouettes) -> hidden line by ray hits.
"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from xray_core import *
from scipy.ndimage import distance_transform_edt, spline_filter
from shapely.geometry import Polygon, Point, LineString, box as sbox
from shapely import affinity
from shapely.ops import unary_union
from PIL import Image, ImageDraw

L2 = 1.5          # outlines live in [-L2, L2]^2
U = lambda r, a, b: float(r.uniform(a, b))

# ------------------------------------------------------------------ outlines
def _fit(g, size=1.0):
    """centre on the bounding box, biggest side = 2*size"""
    g = g.buffer(0)
    if g.geom_type != "Polygon": g = max(g.geoms, key=lambda q: q.area)
    x0, y0, x1, y1 = g.bounds; k = 2 * size / max(x1 - x0, y1 - y0)
    return affinity.scale(affinity.translate(g, -(x0 + x1) / 2, -(y0 + y1) / 2), k, k, origin=(0, 0))
def soft(r):
    """one closed bumpy line with a bay or two"""
    t = np.linspace(0, 2 * np.pi, 400, endpoint=False); rad = np.ones_like(t)
    for k in range(2, 6): rad += U(r, 0, .5) / k * np.cos(k * t + U(r, 0, 6.28))
    for _ in range(int(r.integers(1, 3))):
        a = U(r, 0, 6.28); w = U(r, .15, .45); d = np.angle(np.exp(1j * (t - a))); rad -= U(r, .3, .7) * np.exp(-(d / w) ** 2)
    rad = np.maximum(rad, .22); return _fit(Polygon(np.c_[rad * np.cos(t) * U(r, .5, 1), rad * np.sin(t)]))
def cut(r):
    """a sheet-metal blank: straight sides, a notch, sometimes a rounded end"""
    n = int(r.integers(4, 8)); t = np.sort(r.uniform(0, 6.283, n)) + np.arange(n) * 1e-3; a = r.uniform(.45, 1, n)
    g = Polygon(np.c_[a * np.cos(t) * U(r, .45, 1), a * np.sin(t)]).buffer(0)
    for _ in range(int(r.integers(1, 4))):
        w, h = U(r, .08, .35), U(r, .3, 1.2); b = affinity.rotate(sbox(-w, 0, w, h), r.choice([0, 90, 180, 270]) + r.normal() * 8, origin=(0, 0))
        g = g.difference(affinity.translate(b, U(r, -.5, .5), U(r, -.5, .5)))
    if r.random() < .5: g = g.union(Point(U(r, -.4, .4), U(r, -.6, .6)).buffer(U(r, .2, .45)))
    if r.random() < .5: q = U(r, .04, .12); g = g.buffer(-q).buffer(q)
    return _fit(g)
def tool(r):
    """discs and bars on a bent spine, drilled and slotted: the outline of some implement"""
    n = int(r.integers(2, 5)); P = np.cumsum(np.c_[r.normal(size=n) * .25, r.uniform(.35, .8, n)], 0); P = np.vstack([[0, 0], P]); w = r.uniform(.07, .2); parts = [LineString(P).buffer(w, cap_style=int(r.choice([1, 2, 3])), join_style=int(r.choice([1, 2])))]; holes = []
    for i in r.choice(len(P), int(r.integers(1, len(P) + 1)), replace=False):
        rad = U(r, .16, .42); k = int(r.choice([0, 0, 4, 6, 3])); d = Point(P[i]).buffer(rad, resolution=32)
        if k: a = np.arange(k) * 2 * np.pi / k + U(r, 0, 3); d = Polygon(P[i] + rad * np.c_[np.cos(a), np.sin(a)])
        parts.append(d)
        if r.random() < .7: holes.append(Point(P[i]).buffer(rad * U(r, .3, .6)) if r.random() < .6 else affinity.rotate(sbox(P[i][0] - rad * .28, P[i][1] - rad * 1.3, P[i][0] + rad * .28, P[i][1] + rad * .2), r.choice([0, 90, 180, 35]), origin=tuple(P[i])))
    if r.random() < .5: i = int(r.integers(len(P) - 1)); m = (P[i] + P[i + 1]) / 2; parts.append(LineString([m, m + [r.choice([-1, 1]) * U(r, .3, .7), U(r, -.3, .3)]]).buffer(w * U(r, .6, 1.2), cap_style=int(r.choice([1, 2]))))
    g = unary_union(parts).buffer(.03).buffer(-.06).buffer(.03)
    for h in holes: g = g.difference(h)
    return _fit(g)
def arch(r):
    """a thick bent strip: hook, horseshoe, bracket"""
    a0, a1 = U(r, 0, 1.5), U(r, 3.2, 6.0); t = np.linspace(a0, a1, 60); rad = 1 + U(r, 0, .5) * np.sin(t * U(r, .5, 2) + U(r, 0, 6)); c = np.c_[rad * np.cos(t), rad * np.sin(t) * U(r, .6, 1.3)]
    w = U(r, .12, .3); g = LineString(c).buffer(w, cap_style=int(r.choice([1, 2])), join_style=1)
    if r.random() < .6: g = g.union(Point(c[0]).buffer(w * U(r, 1.5, 2.6)))
    if r.random() < .5: g = g.union(sbox(c[-1][0] - w * 2.2, c[-1][1] - w * .8, c[-1][0] + w * 2.2, c[-1][1] + w * .8))
    return _fit(g)
KINDS = dict(soft=soft, cut=cut, tool=tool, arch=arch)

def corners(g, ang=32):
    """outline points where the line really turns"""
    out = []
    for ring in [g.exterior, *g.interiors]:
        p = np.array(ring.simplify(.006).coords)[:-1]
        if len(p) < 3: continue
        a, b = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p; t = np.degrees(np.abs(np.angle((b[:, 0] + 1j * b[:, 1]) / (a[:, 0] + 1j * a[:, 1] + 1e-12))))
        ok = (t > ang) & (np.linalg.norm(a, axis=1) > .05) & (np.linalg.norm(b, axis=1) > .05); out += list(p[ok])
    return np.array(out).reshape(-1, 2)

class Sdf2:
    def __init__(s, g, N=560, blur=1.2):
        s.g, s.N = g, N; im = Image.new("L", (N, N), 0); d = ImageDraw.Draw(im); px = lambda c: [tuple(v) for v in (np.asarray(c) + L2) / (2 * L2) * (N - 1)]
        for q in getattr(g, "geoms", [g]):
            d.polygon(px(q.exterior.coords), fill=255)
            for h in q.interiors: d.polygon(px(h.coords), fill=0)
        m = np.array(im) > 127; F = (distance_transform_edt(~m) - distance_transform_edt(m)) * (2 * L2 / (N - 1)); s.F = spline_filter(gaussian_filter(F, blur), 3).astype(np.float32)
    def __call__(s, x, y):
        k = (s.N - 1) / (2 * L2); return map_coordinates(s.F, [(y + L2) * k, (x + L2) * k], order=3, prefilter=False, mode="nearest").astype(np.float32)
def outline(r, kind=None):
    kind = kind or "|".join(KINDS)
    for _ in range(20):   # a grammar may cut its own outline away; then it is drawn again
        try: g = KINDS[str(r.choice(kind.split("|")))](r)
        except Exception: continue
        if g.geom_type == "Polygon" and not g.is_empty and g.area > .25: return Sdf2(g)
    return Sdf2(soft(r))

# ------------------------------------------------------------------ nodes
def ext(sdf, R):
    """the outline pushed through all space along the third column of R"""
    R = np.asarray(R, np.float32)
    def f(p): q = p @ R; return sdf(q[:, 0], q[:, 1])
    return leaf(f)
AX = [np.eye(3), np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0.]]), np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0.]])]   # push along z, x, y
def spin(outs, r, skew=0.):
    """[(outline, R)]: the three square directions, each outline turned in its own plane by quarter turns, optionally skewed"""
    out = []
    for i, a in enumerate(outs):
        R = AX[i] @ rotm(r.choice([0, np.pi / 2, np.pi, -np.pi / 2]))
        if skew > 0 and i: R = rotm(r.normal() * skew, r.normal() * skew) @ R
        out.append((a, R))
    return out
def unit(r): n = r.normal(size=3); return n / np.linalg.norm(n)
def grow(nd, t): return Node([lambda p, f=f: f(p) - t for f in nd.fs], lambda p: (lambda q: (q[0] - t, q[1]))(nd.ev(p)))
def half(n, d=0.):
    """everything behind the plane p.n = d"""
    n = np.asarray(n, np.float32); return faces(lambda p: p @ n - np.float32(d))
def slab(t): return faces(lambda p: p[:, 2] - t, lambda p: -p[:, 2] - t)
def loft(a, b, h=1.0, s0=1., s1=.6):
    """outline a at the bottom becomes outline b at the top"""
    def side(p):
        t = np.clip((p[:, 2] / h + 1) / 2, 0, 1); t = t * t * (3 - 2 * t); s = s0 + (s1 - s0) * t; x, y = p[:, 0] / s, p[:, 1] / s
        return ((1 - t) * a(x, y) + t * b(x, y)) * s * .7
    return faces(side, lambda p: p[:, 2] - h, lambda p: -p[:, 2] - h)

class Thing:
    """a node meshed, + the 3D corner ridges of the outlines that were pushed (pushes: [(Sdf2, R)])"""
    def __init__(s, pushes, extra=None, n=150, half=1.55, node=None):
        s.pushes = pushes
        if node is None:
            nodes = [ext(a, R) for a, R in pushes]; node = nodes[0]
            for m in nodes[1:]: node = node & m
        if extra is not None: node = extra(node)
        s.node = node; s.sol = Solid(node, half, n); s.sol.crz = s.sol.creases() + s.ridges()
    def ridges(s, step=.012):
        t = np.arange(-1.7, 1.7, step); out = []
        for a, R in s.pushes:
            for c in corners(a.g):
                p = (np.c_[np.full(len(t), c[0]), np.full(len(t), c[1]), t] @ np.asarray(R).T).astype(np.float32); d = s.node.d(p)
                out += [q for l, q in runs(p.astype(float), np.abs(d) < .012) if l and len(q) > 6]
        return out
    def templates(s, d=2.0):
        """each outline as a 3D curve, taken off the thing along its own push"""
        out = []
        for a, R in s.pushes:
            for ring in [a.g.exterior, *a.g.interiors]:
                c = np.array(ring.coords); out.append(np.c_[c, np.full(len(c), d)] @ np.asarray(R).T)
        return out

# ------------------------------------------------------------------ placing and seeing
def place3(sol, M, k, c3, extra=()):
    """rigid + scale, any position in space (mm); z towards the eye"""
    import copy
    q = copy.copy(sol); M = np.asarray(M); c3 = np.asarray(c3, float); q.v = sol.v @ M.T * k + c3; q.n = sol.n @ M.T; q.fn = sol.fn @ M.T; q.crz = [x @ M.T * k + c3 for x in list(sol.crz) + list(extra)]; return q
def fit(sol, R, size, fill=.72, at=None, extra=()):
    v = sol.v @ np.asarray(R).T; lo, hi = v[:, :2].min(0), v[:, :2].max(0); k = fill * min(size[0] / (hi[0] - lo[0]), size[1] / (hi[1] - lo[1]))
    c = np.array(at if at is not None else (size[0] / 2, size[1] / 2)) - (lo + hi) / 2 * k; return place3(sol, R, k, [c[0], c[1], 0], extra)
def joined(qs):
    """several placed solids as one mesh for the rays (curves stay per solid)"""
    class A: pass
    a = A(); nv = 0; V, T, F = [], [], []
    for q in qs: V.append(q.v); T.append(q.t + nv); F.append(q.fn); nv += len(q.v)
    a.v, a.t, a.fn = np.vstack(V), np.vstack(T), np.vstack(F); return a
def see(qs, size, w=.4, hidden=None, eps=1.0, keep=None, step=.4, sil=True, crz=True):
    """visible lines of one or several placed solids; hidden=(width, on, off) draws the covered ones (off=0: plain thin)"""
    qs = qs if isinstance(qs, (list, tuple)) else [qs]; h = Hits(joined(qs), size); o = []
    for q in qs:
        cs = (q.crz if crz else []) + (q.silhouette([0, 0, 1]) if sil else [])
        for c in [resample(c, step) for c in cs]:
            if len(c) < 4: continue
            f = (med(h.front(c, eps), 3) > 0).astype(int)
            if keep is not None: f = np.where(keep(q, c), f, 2)
            for l, p in runs(c, f):
                if l == 0 and len(p) > 2: o += st([p], w)
                elif l == 1 and hidden and len(p) > 4: o += st(dash(p, hidden[1], hidden[2]) if hidden[2] else [p], hidden[0])
    return o
def cam(r, a=None): return rotm(*(a if a is not None else (U(r, 0, 6.283), U(r, .7, 1.3), U(r, -.5, .5))))
