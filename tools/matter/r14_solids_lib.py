"""r14 solids: things (CSG solids, flat contour drawings) + fills (families of pen lines) + regions (signed distance in mm, + inside).

    sc = Scene([put(node, scale, (x, y), R), ...], order=f)   things on an A2 sheet; order(i, j, X, Y) > 0 where i covers j (may be a cycle)
    sc.lines(w, c)            visible edges;   sc.face(t, f) / sc.body(t)     Region of a visible face / silhouette;   sc.whole(t, f)  the face, covered or not
    region.cut(lines)         pieces of polylines inside;   region.grow(d), .moved(dx, dy), a & b, a - b, a | b
    marker(...), rows(...), honey(...), silt(...), echoes(...)    fills, all plain lists of polylines in mm
"""
import os, sys
os.environ.setdefault("NUMBA_NUM_THREADS", "2"); os.environ.setdefault("OMP_NUM_THREADS", "2")
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates, gaussian_filter, gaussian_filter1d, label as cc_label
from skimage.measure import find_contours
from xray_core import Node, leaf, faces, box, rbox, cyl, ell, torus, poly, tube, blend, union, rotm, rrot, twist, bend, Solid, Hits, resample, med, runs, thin
from solids_push import place3
from fill_core import ACTS, heavyf, kin, even, nz, rake
from fill_honey import coil
import r14_lib as L
A = np.array; TH = "r14-solids"; W, H = 594., 420.; PX = .3
K = "#100F0F"; rg = np.random.default_rng
def look(n, S, **k): return L.look(n, S, thread=TH, **k)
def save(n, S, why, **k): return L.save(n, S, why, thread=TH, **k)
def pen(ps, w, c): return [dict(p=np.asarray(p, float)[:, :2], w=w, c=c) for p in ps if len(p) > 1]

# ------------------------------------------------------------ regions
class Region:
    def __init__(s, d): s.d = d
    @staticmethod
    def of(mask, px=PX):
        m = np.asarray(mask, bool)
        if not m.any(): return Region(np.full(m.shape, -99.))
        if m.all(): return Region(np.full(m.shape, 99.))
        # distances only near the shape (45 mm around it): a sheet holds hundreds of small faces
        j = np.flatnonzero(m.any(1)); i = np.flatnonzero(m.any(0)); k = int(45 / px); w = np.s_[max(0, j[0] - k):j[-1] + k + 1, max(0, i[0] - k):i[-1] + k + 1]; d = np.full(m.shape, -99., np.float32); q = np.pad(m[w], 1)
        d[w] = ((distance_transform_edt(q) - distance_transform_edt(~q)) * px)[1:-1, 1:-1]; return Region(d)
    @staticmethod
    def shape(P, size=(W, H)):
        from PIL import Image, ImageDraw
        im = Image.new("L", (int(size[0] / PX), int(size[1] / PX))); ImageDraw.Draw(im).polygon([tuple(q) for q in np.asarray(P) / PX], fill=1); return Region.of(np.asarray(im))
    def __call__(s, p): return map_coordinates(s.d, [p[:, 1] / PX, p[:, 0] / PX], order=1, mode="constant", cval=-99.)
    def __and__(a, b): return Region(np.minimum(a.d, b.d))
    def __or__(a, b): return Region(np.maximum(a.d, b.d))
    def __sub__(a, b): return Region(np.minimum(a.d, -b.d))
    def grow(s, d): return Region(s.d + d)
    def moved(s, dx, dy):
        o = np.full_like(s.d, -99.); i, j = int(round(dx / PX)), int(round(dy / PX)); h, w = o.shape
        o[max(0, j):h + min(0, j), max(0, i):w + min(0, i)] = s.d[max(0, -j):h + min(0, -j), max(0, -i):w + min(0, -i)]; return Region(o)
    @property
    def area(s): return float((s.d > 0).sum() * PX * PX)
    def bbox(s):
        j, i = np.nonzero(s.d > 0); return (i.min() * PX, j.min() * PX, i.max() * PX, j.max() * PX) if len(i) else (0, 0, 0, 0)
    def cut(s, ps, step=.25, least=.5):
        o = []
        for p in ps:
            p = np.asarray(p, float)[:, :2]
            if len(p) < 2: continue
            q = resample(p, step); m = s(q) > 0
            if m.all(): o.append(p); continue
            o += [r for l, r in runs(q, m) if l and len(r) * step > least]
        return [thin(q, .012) for q in o]
    def out(s, ps, **k): return Region(-s.d).cut(ps, **k)
SHEET = Region.of(np.pad(np.ones((int(H / PX) - 60, int(W / PX) - 60), bool), 30))
def paper(size=(W, H), m=9.):
    k = int(m / PX); return Region.of(np.pad(np.ones((int(size[1] / PX) - 2 * k, int(size[0] / PX) - 2 * k), bool), k))

# ------------------------------------------------------------ things
def put(node, k, at, R=None, half=1.6, n=190):
    sol = node if isinstance(node, Solid) else Solid(node, half, n)
    if not hasattr(sol, "crz"): sol.crz = sol.creases()
    return place3(sol, np.eye(3) if R is None else R, k, [at[0], at[1], 0])
class Scene:
    def __init__(s, things, order=None, size=(W, H)):
        s.t = things; s.size = size; s.h = [Hits(q, size, PX, K=16) for q in things]; hh, ww = s.h[0].H, s.h[0].W; Y, X = np.mgrid[:hh, :ww] * PX
        cov = [h.mask for h in s.h]; n = len(things); beat = np.full((n, hh, ww), 1e9)
        for i in range(n):
            for j in range(n):
                if i != j: f = order(i, j, X, Y) if order else i - j; beat[i] = np.where(cov[j], np.minimum(beat[i], f), beat[i])
            beat[i][~cov[i]] = -1e9
        s.top = np.where(np.any(cov, 0), beat.argmax(0), -1); s.cov = cov
        s.lab = []
        for q, h in zip(things, s.h):
            tl = np.median(q.lab[q.t], axis=1).astype(int); s.lab.append(np.where(h.G >= 0, tl[h.G], -1))
        s.front = np.full((hh, ww), -1); s.z = np.full((hh, ww), np.nan)
        for i in range(n): m = s.top == i; s.front[m] = s.lab[i][..., 0][m] + 1000 * i; s.z[m] = s.h[i].Z[..., 0][m]
    def faces(s, least=60.):
        "visible faces (thing, face, mm2), biggest first"
        if least < 1: least = 1
        u, c = np.unique(s.front[s.front >= 0], return_counts=True); return sorted([(int(a // 1000), int(a % 1000), b * PX * PX) for a, b in zip(u, c) if b * PX * PX > least], key=lambda q: -q[2])
    def face(s, t, f): return Region.of(s.front == 1000 * t + f)
    def whole(s, t, f): return Region.of((s.lab[t] == f).any(-1))
    def body(s, t): return Region.of(s.top == t)
    def shape(s, t): return Region.of(s.cov[t])
    def all(s): return Region.of(s.top >= 0)
    def frame(s, t, f):
        "a flat face's own two directions on paper (2 x 2, columns), foreshortened as it is seen"
        q = s.t[t]; m = (q.lab[q.t] == f).all(1); n = np.median(q.fn[m], axis=0)
        if np.linalg.norm(q.fn[m].mean(0)) < .93: return np.eye(2)          # a curved face has no two directions of its own
        n /= np.linalg.norm(n); a = np.cross(n, [0, 0, 1.]); a = np.array([1., 0, 0]) if np.linalg.norm(a) < 1e-3 else a / np.linalg.norm(a); b = np.cross(n, a); return np.c_[a[:2], b[:2]]
    def edges(s, hidden=False, eps=1.1, step=.3, reach=1.8):
        """[(thing, polyline)] of visible (or covered) edges. The mesh is a little rounder than the thing: with reach=.6 outer edges
        break up and go missing, as they did on edge a-solids-6b"""
        o = []
        for i, q in enumerate(s.t):
            h = s.h[i]; T = s.top; near = np.zeros(T.shape, bool)
            near = ((Region.of(T == i).d > -reach) & ~h.mask) | (T == i) if (T == i).any() else near
            for c in list(q.crz) + q.silhouette([0, 0, 1]):
                c = resample(c, step)
                if len(c) < 5: continue
                p = c.copy(); w = min(2., len(c) / 12); 
                closed = np.hypot(*(c[0] - c[-1])[:2]) < .8
                p[:, :2] = gaussian_filter1d(c[:, :2], w, axis=0, mode="wrap" if closed else "nearest")
                if not closed: p[0], p[-1] = c[0], c[-1]
                v = (h.front(p, eps) == 0) & h.at(near[..., None], p, False)[:, 0]; v = med(v.astype(int), 4)
                for l, r in runs(p, v):
                    if bool(l) != hidden and len(r) > 6: o.append((i, r[:, :2]))
        return o
    def lines(s, w=.5, c=K, only=None, hidden=False, reach=1.8): return pen([thin(p, .015) for i, p in s.edges(hidden, reach=reach) if only is None or i in only], w, c)

# ------------------------------------------------------------ fills
def rot2(a): a = np.radians(a); return A([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
def marker(reg, w, ang=0., over=.0, inset=None, join=True):
    "flat ink: back and forth with a fat pen, rows w*(1-over) apart; turns stay inside the region"
    r = reg.grow(-(w / 2 if inset is None else inset)); x0, y0, x1, y1 = r.bbox(); c = A([(x0 + x1) / 2, (y0 + y1) / 2]); D = np.hypot(x1 - x0, y1 - y0) / 2 + w; M = rot2(ang); o = []; last = None
    for k, y in enumerate(np.arange(-D, D, w * (1 - over))):
        ps = r.cut([A([[-D, y], [D, y]]) @ M.T + c], least=.3)
        if k % 2: ps = [p[::-1] for p in ps][::-1]
        for p in ps:
            if join and last is not None and np.hypot(*(p[0] - last[-1])) < w * 3 and (r(resample(A([last[-1], p[0]]), .3)) > -.35).all(): last = o[-1] = np.vstack([o[-1], p])
            else: o.append(p); last = p
    return o
def rows(box, act, cw, ah, gap, ang=0., drift=None, shift=0.):
    "ruled rows of an invented mark over a box (x0,y0,x1,y1), turned by ang; drift(x, y) -> dy"
    x0, y0, x1, y1 = box; c = A([(x0 + x1) / 2, (y0 + y1) / 2]); D = np.hypot(x1 - x0, y1 - y0) / 2 + cw; M = rot2(ang); o = []
    for k, y in enumerate(np.arange(-D, D, gap)):
        p = np.vstack([act * [cw, ah] + [x + k * shift % cw, y] for x in np.arange(-D, D, cw)]); p = p @ M.T + c
        if drift is not None: p = resample(p, .4); p = p + drift(p[:, 0], p[:, 1])
        o.append(p)
    return o
def honey(p0, length, speed, Rc=1.2, ang=90., th=.4, ds=.03):
    "a thread falling on a moving sheet; speed(x, y) from about .2 (coils) to 1.1 (straight). One line from p0 in direction ang."
    a = np.radians(ang); d = A([np.cos(a), np.sin(a)]); n = int(length / ds / .4); V = np.empty(n); t = 0.; u = np.linspace(0, length, 1500); q = p0 + u[:, None] * d; sp = np.clip(speed(q[:, 0], q[:, 1]), .12, 1.2)
    for i in range(0, n, 20): v = np.interp(t, u, sp); V[i:i + 20] = v; t += v * ds * 20
    p = coil(V, Rc, ds, th)[::8]; p = np.c_[-p[:, 0], p[:, 1]]; p = p[:np.argmax(p[:, 0] > length) or None]; return gaussian_filter1d(p, 1., axis=0) @ A([d, [-d[1], d[0]]]) + p0
def silt(X0, X1, y0, y1, act, cw, ah, weight, late, gap=None, floor=None, still=.9, settle=True, fall_on=None):
    """rows written by a heavy hand that sees late, from y1 upwards, each settling on the one below. weight(x, y), late(x, y) 0..1.
    floor: start height per x (function). Returns the rows."""
    from scipy.ndimage import minimum_filter1d, maximum_filter1d
    N = int((X1 - X0) / .4); X = np.linspace(X0, X1, N); fl = np.full(N, y1) if floor is None else floor(X); o = []; k0 = cw / 5
    ix = lambda x: np.clip(((x - X0) / (X1 - X0) * (N - 1)).astype(int), 0, N - 1)
    for _ in range(400):
        if np.percentile(fl, 40) < y0: break
        P = np.vstack([act * [cw, ah] + [x, 0] for x in np.arange(X0 + 1, X1 - cw, cw)]); y = np.interp(P[:, 0], X, fl)
        M = (3 + 22 * weight(P[:, 0], y)) * k0; Lt = np.minimum(1 + 24 * late(P[:, 0], y) * k0 ** .7, .95 * M + 2); p = heavyf(P, M, Lt, np.full(len(P), .9 * max(1, k0 ** .5)), still=.9, give=130); p[:, 0] = np.clip(p[:, 0], X0, X1)
        k = ix(p[:, 0]); up, lo = np.full(N, 1e3), np.full(N, -1e3); np.minimum.at(up, k, p[:, 1]); np.maximum.at(lo, k, p[:, 1]); z = int(cw * 1.1 / .4) | 1; up = minimum_filter1d(np.where(up > 900, -ah, up), z); lo = maximum_filter1d(np.where(lo < -900, 0, lo), z)
        b = (gaussian_filter1d(minimum_filter1d(fl - lo, 9), 4 * k0) - .15) if settle else fl; o.append(p + np.c_[np.zeros(len(p)), np.interp(p[:, 0], X, b)]); fl = b + up if gap is None else fl - gap
    return o
def echoes(reg, ds, smooth=0.):
    "lines at the given distances inside (+) or outside (-) the region's edge"
    d = gaussian_filter(reg.d, smooth) if smooth else reg.d; o = []
    for v in ds: o += [thin(gaussian_filter1d(q[:, ::-1] * PX, 1.5, axis=0, mode="nearest"), .015) for q in find_contours(d, v) if len(q) > 12]
    return o
def levels(F, vals, least=12, s=1.5): return [thin(gaussian_filter1d(q[:, ::-1] * PX, s, axis=0, mode="nearest"), .015) for v in vals for q in find_contours(F, v) if len(q) > least]
def affine(ps, M, c): return [np.asarray(p) @ np.asarray(M).T + c for p in ps]

def relief(strokes, limit=4, cell=.25, least=.8):
    "paper's limit kept: a stroke rests wherever `limit` strokes already lie on that spot, and goes on after (strokes laid in the order given)"
    n = {}; o = []; C = np.zeros((int(600 / cell), int(600 / cell)), np.int16)
    for s in strokes:
        q = resample(s["p"], cell * .8); i = np.clip((q / cell).astype(int), 0, C.shape[0] - 1); r = max(0, int(round(s["w"] / 2 / cell - .5))); c = C[i[:, 1], i[:, 0]]
        for a, b in ((r, 0), (-r, 0), (0, r), (0, -r)): c = np.maximum(c, C[np.clip(i[:, 1] + a, 0, C.shape[0] - 1), np.clip(i[:, 0] + b, 0, C.shape[1] - 1)])
        ok = c < limit; ok = med(ok.astype(int), 2) > 0; J = []
        for l, p in runs(q, ok):
            if l and len(p) * cell * .8 > least: o.append({**s, "p": thin(p, .012)}); J.append(((p / cell).astype(int)))
        if J:
            J = np.vstack(J); m = set()
            for a in range(-r, r + 1):
                for b in range(-r, r + 1):
                    if a * a + b * b <= r * r + .5: m |= set(map(tuple, J + [a, b]))
            m = np.clip(np.array(list(m)), 0, C.shape[0] - 1); C[m[:, 1], m[:, 0]] += 1
    return o
