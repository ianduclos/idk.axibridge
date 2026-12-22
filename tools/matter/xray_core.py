"""xray: solids as CSG trees -> mesh -> curves that live ON the solid (creases, silhouettes, sections) + every ray hit.

A Node evaluates to (distance, id of the face that owns the point). Lines are zero sets on the mesh, kept in 3D,
so that any camera, wrong or moving, can be applied to them afterwards.
"""
import os
os.environ.setdefault("NUMBA_NUM_THREADS", "2"); os.environ.setdefault("OMP_NUM_THREADS", "2")
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from numba import njit
from skimage.measure import marching_cubes, find_contours
from scipy.ndimage import gaussian_filter1d, gaussian_filter, map_coordinates
from ink import save, sheet, INK, PAPER

RED, BLUE, GREEN, OCH, PUR = "#AF3029", "#205EA6", "#66800B", "#AD8301", "#5E409D"

# ------------------------------------------------------------------ solids
class Node:
    """fs: list of face functions; ev(p) -> d, id"""
    def __init__(s, fs, ev): s.fs, s.ev = fs, ev
    def __or__(a, b): return _comb(a, b, 1, 1)
    def __and__(a, b): return _comb(a, b, -1, 1)
    def __sub__(a, b): return _comb(a, b, -1, -1)
    def warp(s, w):
        return Node([lambda p, f=f: f(w(p)) for f in s.fs], lambda p: s.ev(w(p)))
    def at(s, c, R=None):
        c = np.asarray(c, np.float32)
        if R is None: return s.warp(lambda p: p - c)
        R = np.asarray(R, np.float32); return s.warp(lambda p: (p - c) @ R)
    def scale(s, k):
        k = np.asarray(k, np.float32) * np.ones(3, np.float32); m = float(k.min())
        return Node([lambda p, f=f: f(p / k) * m for f in s.fs], lambda p: (lambda q: (q[0] * m, q[1]))(s.ev(p / k)))
    def shell(s, t):   # hollow: wall of thickness t inwards
        inner = Node([lambda p, f=f: f(p) + t for f in s.fs], lambda p: (lambda q: (q[0] + t, q[1]))(s.ev(p)))
        return s - inner
    def d(s, p): return s.ev(p)[0]

def _comb(a, b, mm, sb):
    na = len(a.fs)
    def ev(p):
        da, ia = a.ev(p); db, ib = b.ev(p); db = db * sb
        m = da < db if mm == 1 else da > db
        return np.where(m, da, db), np.where(m, ia, ib + na)
    return Node(a.fs + [(lambda p, f=f: f(p) * sb) for f in b.fs], ev)

def leaf(f): return Node([f], lambda p: (f(p), np.zeros(len(p), np.int32)))
def faces(*fs):    # intersection of half spaces / surfaces, every one its own face
    def ev(p):
        v = np.stack([f(p) for f in fs]); i = v.argmax(0); return v.max(0), i.astype(np.int32)
    return Node(list(fs), ev)
def box(a, b, c):
    q = [(k, sg, h) for k, h in enumerate((a, b, c)) for sg in (1, -1)]
    return faces(*[lambda p, k=k, sg=sg, h=h: sg * p[:, k] - h for k, sg, h in q])
def rbox(a, b, c, r):
    h = np.array([a, b, c], np.float32) - r
    def f(p):
        q = np.abs(p) - h; return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - r
    return leaf(f)
def cyl(r, h, r2=None):
    r2 = r if r2 is None else r2; k = (r2 - r) / (2 * h); s = np.sqrt(1 + k * k)
    return faces(lambda p: (np.hypot(p[:, 0], p[:, 1]) - (r + r2) / 2 - k * p[:, 2]) / s, lambda p: p[:, 2] - h, lambda p: -p[:, 2] - h)
def ell(a, b, c):
    k = np.array([a, b, c], np.float32)
    def f(p):
        k0 = np.linalg.norm(p / k, axis=1); k1 = np.linalg.norm(p / k ** 2, axis=1); return k0 * (k0 - 1) / (k1 + 1e-6)
    return leaf(f)
def torus(R, r): return leaf(lambda p: np.hypot(np.hypot(p[:, 0], p[:, 1]) - R, p[:, 2]) - r)
def poly(V, h):    # extruded polygon, any outline
    V = np.asarray(V, np.float32); W = np.roll(V, -1, 0); E = W - V; n = len(V)
    a = np.sign((V[:, 0] * W[:, 1] - W[:, 0] * V[:, 1]).sum()); nr = a * np.c_[E[:, 1], -E[:, 0]] / np.linalg.norm(E, axis=1)[:, None]
    fs = [lambda p, i=i: (p[:, :2] - V[i]) @ nr[i] for i in range(n)] + [lambda p: p[:, 2] - h, lambda p: -p[:, 2] - h]
    def ev(p):
        d = np.full(len(p), 1e18, np.float32); ix = np.zeros(len(p), np.int32); ins = np.zeros(len(p), bool)
        for i in range(n):
            w = p[:, :2] - V[i]; t = np.clip(w @ E[i] / (E[i] @ E[i]), 0, 1); q = w - t[:, None] * E[i]; dd = (q * q).sum(1)
            m = dd < d; d = np.where(m, dd, d); ix[m] = i
            c = (V[i, 1] > p[:, 1]) != (W[i, 1] > p[:, 1])
            with np.errstate(all="ignore"): ins ^= c & (p[:, 0] < V[i, 0] + (p[:, 1] - V[i, 1]) * E[i, 0] / (E[i, 1] + 1e-12))
        d = np.where(ins, -1, 1) * np.sqrt(d); z = np.abs(p[:, 2]) - h
        return np.maximum(d, z), np.where(d > z, ix, np.where(p[:, 2] > 0, n, n + 1)).astype(np.int32)
    return Node(fs, ev)
def tube(P, r):    # P (n,3); r scalar or per point
    P = np.asarray(P, np.float32); r = np.broadcast_to(np.asarray(r, np.float32), len(P))
    def f(p):
        d = np.full(len(p), 1e9, np.float32)
        for i in range(len(P) - 1):
            e = P[i + 1] - P[i]; w = p - P[i]; t = np.clip(w @ e / (e @ e + 1e-9), 0, 1)
            d = np.minimum(d, np.linalg.norm(w - t[:, None] * e, axis=1) - (r[i] + t * (r[i + 1] - r[i])))
        return d
    return leaf(f)
def blend(k, *ns):   # soft union, becomes one face
    def f(p):
        d = ns[0].d(p)
        for m in ns[1:]:
            e = m.d(p); h = np.maximum(k - np.abs(d - e), 0) / k; d = np.minimum(d, e) - h * h * k / 4
        return d
    return leaf(f)
def union(*ns):
    o = ns[0]
    for m in ns[1:]: o = o | m
    return o

def rotm(a, b=0, c=0):
    ca, sa, cb, sb, cc, sc = np.cos(a), np.sin(a), np.cos(b), np.sin(b), np.cos(c), np.sin(c)
    return np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]]) @ np.array([[1, 0, 0], [0, cb, -sb], [0, sb, cb]]) @ np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]])
def rrot(rng): return rotm(rng.uniform(0, 6.283), np.arccos(rng.uniform(-1, 1)), rng.uniform(0, 6.283))
def twist(k):
    def w(p):
        c, s = np.cos(k * p[:, 2]), np.sin(k * p[:, 2]); return np.stack([c * p[:, 0] - s * p[:, 1], s * p[:, 0] + c * p[:, 1], p[:, 2]], 1)
    return w
def bend(k):   # z axis bent towards x
    def w(p):
        R = 1 / k; x = p[:, 0] - R; r = np.hypot(x, p[:, 2]); a = np.arctan2(p[:, 2], -x * np.sign(R)) ; return np.stack([(R - np.sign(R) * r), p[:, 1], a * abs(R)], 1)
    return w

# ------------------------------------------------------------------ mesh
class Solid:
    def __init__(s, node, half, n=150):
        s.node = node; half = np.asarray(half, float) * np.ones(3); h = 2 * half.max() / n; s.h = h
        dims = [int(np.ceil(2 * a / h)) + 4 for a in half]; o = np.array([-d * h / 2 for d in dims]) + h * .0137
        q = 4; cd = [d // q + 2 for d in dims]
        g = np.stack(np.meshgrid(*[o[k] + np.arange(cd[k]) * h * q for k in range(3)], indexing="ij"), -1).reshape(-1, 3).astype(np.float32)
        C = node.d(g).reshape(cd).astype(np.float32)
        near = np.abs(C) < h * q * 2.6
        F = C.repeat(q, 0).repeat(q, 1).repeat(q, 2); M = near.repeat(q, 0).repeat(q, 1).repeat(q, 2)
        ix = np.argwhere(M)
        for k in range(0, len(ix), 400000):
            b = ix[k:k + 400000]; F[b[:, 0], b[:, 1], b[:, 2]] = node.d((o + b * h).astype(np.float32))
        F = np.pad(F, 1, constant_values=h)
        v, t, _, _ = marching_cubes(F, 0.0); v = (o + (v - 1) * h)
        for _ in range(2):
            d, g = s.grad(v); v = v - np.clip(d / (np.einsum("ij,ij->i", g, g) + 1e-6), -h, h)[:, None] * g
        s.v, s.t = v, t
        s.lab = node.ev(v.astype(np.float32))[1]; s.n = s.normals(v, s.lab)
        e = np.sort(t[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1); s.e, inv = np.unique(e, axis=0, return_inverse=True); s.te = inv.reshape(-1, 3)
        fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        if (np.einsum("ij,ij->i", fn, s.n[t[:, 0]]) > 0).mean() < .5: fn = -fn
        s.fn = fn / (np.linalg.norm(fn, axis=1)[:, None] + 1e-12)
    def grad(s, p, f=None):
        f = f or s.node.d; e = s.h * .05; g = np.empty((len(p), 3)); q = p.astype(np.float32)
        for k in range(3):
            u = np.zeros(3, np.float32); u[k] = e; g[:, k] = (f(q + u) - f(q - u)) / (2 * e)
        return f(q).astype(float), g
    def normals(s, v, lab):
        N = np.zeros((len(v), 3))
        for i in np.unique(lab):
            m = lab == i; N[m] = s.grad(v[m], s.node.fs[i])[1]
        return N / (np.linalg.norm(N, axis=1)[:, None] + 1e-9)
    def level(s, g, val=0.0, tmask=None, same=False):
        """curves on the solid where the per-vertex value g equals val"""
        g = g - val; a, b = g[s.e[:, 0]], g[s.e[:, 1]]; cr = (a > 0) != (b > 0)
        m = cr[s.te].sum(1) == 2
        if tmask is not None: m &= tmask
        if same: l = s.lab[s.t]; m &= (l[:, 0] == l[:, 1]) & (l[:, 1] == l[:, 2])
        if not m.any(): return []
        w = (a / (a - b + 1e-15))[:, None]; P = s.v[s.e[:, 0]] * (1 - w) + s.v[s.e[:, 1]] * w
        k = s.te[m]; c = cr[k]; o = np.argsort(~c, 1, kind="stable")[:, :2]; return [P[c] for c in chain(np.take_along_axis(k, o, 1))]
    def plane(s, n, d): return s.level(s.v @ np.asarray(n, float), d)
    def silhouette(s, v): return s.level(s.n @ np.asarray(v, float) if np.ndim(v) == 1 else np.einsum("ij,ij->i", s.n, v), 0, same=True)
    def creases(s, mina=12):
        la, lb = s.lab[s.e[:, 0]], s.lab[s.e[:, 1]]; cr = la != lb
        ce = np.flatnonzero(cr); idx = np.full(len(s.e), -1); idx[ce] = np.arange(len(ce))
        P = s.v[s.e[ce]].mean(1); L = np.sort(np.c_[la[ce], lb[ce]], 1); keep = np.ones(len(ce), bool)
        for q in np.unique(L, axis=0):
            m = np.flatnonzero((L == q).all(1)); x = P[m]
            for _ in range(5):
                f0, g0 = s.grad(x, s.node.fs[q[0]]); f1, g1 = s.grad(x, s.node.fs[q[1]])
                x = x - np.clip(_solve(np.stack([g0, g1], 1), np.stack([f0, f1], 1)), -s.h, s.h)
            ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", g0, g1) / (np.linalg.norm(g0, axis=1) * np.linalg.norm(g1, axis=1) + 1e-9), -1, 1)))
            ok = np.linalg.norm(x - P[m], axis=1) < 3.5 * s.h; P[m[ok]] = x[ok]; keep[m] = ang > mina
        l = s.lab[s.t]; nd = (l[:, 0] != l[:, 1]).astype(int) + (l[:, 1] != l[:, 2]) + (l[:, 0] != l[:, 2])
        two = s.te[nd == 2]; c = cr[two]; o = np.argsort(~c, 1, kind="stable")[:, :2]; seg = idx[np.take_along_axis(two, o, 1)]
        t3 = np.flatnonzero(nd == 3); X = s.v[s.t[t3]].mean(1) if len(t3) else np.zeros((0, 3))
        if len(t3):
            for i, tt in enumerate(t3):
                x = X[i:i + 1].copy(); x0 = x.copy()
                for _ in range(5):
                    q = [s.grad(x, s.node.fs[j]) for j in l[tt]]
                    x = x - np.clip(_solve(np.stack([a[1] for a in q], 1), np.stack([a[0] for a in q], 1)), -s.h, s.h)
                if np.linalg.norm(x - x0) < 4 * s.h: X[i] = x[0]
            s3 = np.stack([idx[s.te[t3]].reshape(-1), np.repeat(np.arange(len(t3)), 3) + len(P)], 1); seg = np.vstack([seg, s3]); keep = np.r_[keep, np.ones(len(t3), bool)]
        P = np.vstack([P, X]); seg = seg[keep[seg].all(1)]
        return [P[c] for c in chain(seg)]
    def moved(s, R, c=(0, 0, 0)):   # rigid copy of the mesh only
        import copy
        o = copy.copy(s); R = np.asarray(R); o.v = s.v @ R.T + np.asarray(c); o.n = s.n @ R.T; o.fn = s.fn @ R.T; return o

def _solve(A, b):
    return np.einsum("nij,nj->ni", np.linalg.pinv(A, rcond=1e-2), b)

def chain(seg):
    adj = {}
    for a, b in np.asarray(seg).tolist():
        if a != b: adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    used = set(); out = []
    def walk(a, b):
        c = [a, b]; used.add((a, b)); used.add((b, a))
        while True:
            n = [q for q in adj[c[-1]] if (c[-1], q) not in used]
            if len(adj[c[-1]]) != 2 or not n: return c
            used.add((c[-1], n[0])); used.add((n[0], c[-1])); c.append(n[0])
    for ends in (True, False):
        for a in adj:
            if (len(adj[a]) != 2) == ends or not ends:
                for b in adj[a]:
                    if (a, b) not in used: out.append(walk(a, b))
    return out

# ------------------------------------------------------------------ rays
@njit(cache=True)
def _rast(X, T, S, W, H, K):
    Z = np.full((H, W, K), -1e9, np.float32); G = np.zeros((H, W, K), np.int32) - 1; C = np.zeros((H, W), np.int32)
    for t in range(len(T)):
        a, b, c = X[T[t, 0]], X[T[t, 1]], X[T[t, 2]]
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12: continue
        x0 = max(0, int(np.ceil(min(a[0], b[0], c[0])))); x1 = min(W - 1, int(np.floor(max(a[0], b[0], c[0]))))
        y0 = max(0, int(np.ceil(min(a[1], b[1], c[1])))); y1 = min(H - 1, int(np.floor(max(a[1], b[1], c[1]))))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / den
                v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / den
                if u < 0 or v < 0 or u + v > 1: continue
                z = u * a[2] + v * b[2] + (1 - u - v) * c[2]; n = C[y, x]
                if n >= K: continue
                k = n
                while k > 0 and Z[y, x, k - 1] < z:
                    Z[y, x, k] = Z[y, x, k - 1]; G[y, x, k] = G[y, x, k - 1]; k -= 1
                Z[y, x, k] = z; G[y, x, k] = t; C[y, x] = n + 1
    return Z, G, C

class Hits:
    """all surfaces met by each vertical ray, nearest (big z) first. px = mm per pixel"""
    def __init__(s, sol, size, px=.3, K=24):
        s.px = px; s.W, s.H = int(size[0] / px), int(size[1] / px); X = sol.v.copy(); X[:, :2] = X[:, :2] / px + 1.7e-4; s.sol = sol
        s.Z, s.G, s.C = _rast(X, sol.t.astype(np.int64), sol.fn, s.W, s.H, K)
        s.mask = s.C > 0
    def thick(s):
        sg = np.where(s.G >= 0, np.sign(s.sol.fn[s.G, 2]), 0); return np.maximum((sg * np.where(s.G >= 0, s.Z, 0)).sum(-1), 0) * s.mask
    def at(s, A, p, fill=0):
        i = (p[:, 0] / s.px).round().astype(int); j = (p[:, 1] / s.px).round().astype(int); ok = (i >= 0) & (j >= 0) & (i < s.W) & (j < s.H)
        r = np.full((len(p),) + A.shape[2:], fill, A.dtype); r[ok] = A[j[ok], i[ok]]; return r
    def front(s, p, eps=.6):
        """how many surfaces lie in front of the 3D points p"""
        return (s.at(s.Z, p, -1e9) > p[:, 2:3] + eps).sum(1)

# ------------------------------------------------------------------ strokes
def resample(p, step=.5):
    p = np.asarray(p, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))]
    if d[-1] < 1e-6: return p[:1]
    t = np.linspace(0, d[-1], max(2, int(d[-1] / step) + 1)); return np.stack([np.interp(t, d, p[:, k]) for k in range(p.shape[1])], 1)
def runs(p, lab, minn=2):
    """split a polyline into (label, piece); neighbours share the joint point"""
    lab = np.asarray(lab); c = np.flatnonzero(lab[1:] != lab[:-1]) + 1; b = [0, *c, len(p)]
    return [(lab[i], p[i:min(j + 1, len(p))]) for i, j in zip(b, b[1:]) if min(j + 1, len(p)) - i >= minn]
def med(lab, k=3):
    from scipy.ndimage import median_filter
    return median_filter(np.asarray(lab), 2 * k + 1, mode="nearest")
def dash(p, on, off, ph=0.0):
    p = np.asarray(p)[:, :2]; d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; out = []; t = -ph
    while t < d[-1]:
        a, b = max(t, 0), min(t + on, d[-1])
        if b - a > .05:
            q = np.r_[a, d[(d > a) & (d < b)], b]; out.append(np.stack([np.interp(q, d, p[:, 0]), np.interp(q, d, p[:, 1])], 1))
        t += on + off
    return out
def clip(p, mask, px, step=.35, minlen=.6):
    """pieces of polyline p where the raster mask is true"""
    q = resample(p, step); i = (q[:, 0] / px).round().astype(int); j = (q[:, 1] / px).round().astype(int); H, W = mask.shape
    ok = (i >= 0) & (j >= 0) & (i < W) & (j < H); m = np.zeros(len(q), bool); m[ok] = mask[j[ok], i[ok]]
    return [r[:, :2] for l, r in runs(q, m) if l and len(r) * step > minlen]
def thin(p, tol=.015):
    from shapely.geometry import LineString
    p = np.asarray(p)[:, :2]; return np.array(LineString(p).simplify(tol).coords) if len(p) > 2 else p
def st(ps, w=.35, c=INK): return [{"p": thin(p), "w": w, "c": c} for p in ps if len(p) > 1]
def crop(strokes, size, m=0):
    from shapely.geometry import LineString, box as B
    b = B(m, m, size[0] - m, size[1] - m); out = []
    for s in strokes:
        if len(s["p"]) < 2: continue
        g = LineString(s["p"]).intersection(b)
        for q in getattr(g, "geoms", [g]):
            if q.geom_type == "LineString" and q.length > .1: out.append({**s, "p": np.array(q.coords)})
    return out
