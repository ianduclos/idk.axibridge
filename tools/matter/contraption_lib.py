"""contraption: two small engines. Flat: soft and stiff bodies that push on each other (position-based
dynamics), drawn with things in front hiding things behind. Round: soft solids, hoses, straps with hidden lines."""
import sys
from pathlib import Path
import numpy as np
from numba import njit
from shapely.geometry import LineString, Polygon, MultiLineString
from shapely.ops import unary_union, linemerge
from shapely import prepare
sys.path.insert(0, str(Path(__file__).parent))
import ink
pi = np.pi
T = "contraption"
RED, BLUE, GREEN, OCH = "#AF3029", "#205EA6", "#66800B", "#AD8301"


def rs(p, d=.8, closed=False):
    p = np.asarray(p, float)
    if closed: p = np.r_[p, p[:1]]
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    n = max(3 if closed else 2, int(round(s[-1] / d)) + 1)
    u = np.linspace(0, s[-1], n)
    q = np.c_[np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])]
    return q[:-1] if closed else q
def rot(p, a): c, s = np.cos(a), np.sin(a); return np.asarray(p, float) @ np.array([[c, s], [-s, c]])
def close(p): return np.r_[p, p[:1]]
def smooth(p, k=2, closed=False):
    """Catmull-Rom through the points."""
    p = np.asarray(p, float); n = len(p)
    g = (lambda i: p[i % n]) if closed else (lambda i: p[min(max(i, 0), n - 1)])
    t = np.linspace(0, 1, k, endpoint=False)[:, None]; o = []
    for i in range(n if closed else n - 1):
        a, b, c, d = g(i - 1), g(i), g(i + 1), g(i + 2)
        o.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    o = np.concatenate(o); return o if closed else np.r_[o, p[-1:]]
def normals(p, closed=False):
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
    d /= np.hypot(*d.T)[:, None] + 1e-9; return np.c_[-d[:, 1], d[:, 0]]
def ribbon(p, w):
    n = normals(p); w = np.broadcast_to(w, len(p))[:, None] / 2; return np.r_[p + n * w, (p - n * w)[::-1]]
def lines(g):
    if g.is_empty: return []
    if g.geom_type == "LineString": return [np.array(g.coords)]
    if hasattr(g, "geoms"): return [q for h in g.geoms for q in lines(h)]
    return []
def poly(p):
    q = Polygon(p); return q if q.is_valid else q.buffer(0)


class Board:
    """Strokes at depths; bodies hide what lies under them."""
    def __init__(s): s.st, s.bo = [], []
    def line(s, p, z=0, w=.35, c=None): s.st.append((np.asarray(p, float), z, w, c)); return s
    def body(s, p, z=0, w=.35, c=None, ink_=True, hide=True):
        if hide: s.bo.append((poly(p), z))
        if ink_: s.line(close(np.asarray(p, float)), z, w, c)
        return s
    def flat(s, frame=None):
        out = []
        for p, z, w, c in s.st:
            g = LineString(p); ab = [b for b, zz in s.bo if zz > z and b.intersects(g)]
            if ab: g = g.difference(unary_union(ab))
            if frame is not None: g = g.intersection(frame)
            if g.geom_type == "MultiLineString": g = linemerge(g)
            for q in lines(g):
                if len(q) > 1 and np.hypot(*np.diff(q, axis=0).T).sum() > .25:
                    out.append({"p": q, "w": w} | ({"c": c} if c else {}))
        return out


def hatch(shape, ang, gap, wob=0, r=None):
    """Parallel lines clipped to a shape."""
    g = poly(shape) if not hasattr(shape, "area") else shape
    if g.is_empty: return []
    cx, cy = g.centroid.coords[0]; x0, y0, x1, y1 = g.bounds; R = np.hypot(x1 - x0, y1 - y0) / 2 + 2; o = []
    for v in np.arange(-R, R, gap):
        t = np.linspace(-R, R, 30); y = np.full(30, v)
        if wob: y = y + wob * np.interp(t, np.linspace(-R, R, 7), r.normal(0, 1, 7))
        o += lines(LineString(rot(np.c_[t, y], ang) + [cx, cy]).intersection(g))
    return o


# ---------------- flat physics --------------------------------------------------------------
@njit(cache=True, fastmath=True)
def _run(x, w, dc, dl, dk, dt, ar, at, ak, rg, rx, bs, be, bc, bt, grav, steps, sub, damp, fr, sf, sg, pv):
    n = len(x); v = np.zeros((n, 2)); h = 1. / sub; nb = len(bs); bb = np.zeros((nb, 4)); bid = np.zeros(n, np.int64)
    c0 = np.zeros(nb + 1, np.int64)
    for b in range(nb):
        c0[b + 1] = c0[b] + (be[b] - bs[b] + 11) // 12
        for i in range(bs[b], be[b]): bid[i] = b
    cb = np.zeros((c0[nb], 4))
    for st in range(steps):
        for _ in range(sub):
            px = x.copy()
            for i in range(n):
                if w[i] > 0:
                    v[i, 1] += grav[i] * h
                    for k in range(2):
                        v[i, k] *= damp; x[i, k] += max(-.6, min(.6, v[i, k] * h))
            for it in range(2):
                for c in range(len(dc)):
                    i, j = dc[c]; a, b = x[j, 0] - x[i, 0], x[j, 1] - x[i, 1]; L = np.sqrt(a * a + b * b) + 1e-9; e = L - dl[c]
                    if dt[c] == 1 and e < 0: continue
                    if dt[c] == 2 and e > 0: continue
                    W = w[i] + w[j]
                    if W == 0: continue
                    f = e / L / W * dk[c]
                    x[i, 0] += a * f * w[i]; x[i, 1] += b * f * w[i]; x[j, 0] -= a * f * w[j]; x[j, 1] -= b * f * w[j]
                for q in range(len(ar)):
                    s, e = ar[q]; A = 0.; m = e - s
                    for i in range(m):
                        a, b = s + i, s + (i + 1) % m; A += x[a, 0] * x[b, 1] - x[b, 0] * x[a, 1]
                    A *= .5; g2 = 1e-9
                    for i in range(m):
                        a, b = s + (i - 1) % m, s + (i + 1) % m
                        g2 += w[s + i] * ((x[b, 1] - x[a, 1])**2 + (x[a, 0] - x[b, 0])**2) * .25
                    lam = -(A - at[q]) / g2 * ak[q]; g = np.zeros((m, 2))
                    for i in range(m):
                        a, b = s + (i - 1) % m, s + (i + 1) % m
                        g[i, 0] = .5 * (x[b, 1] - x[a, 1]); g[i, 1] = .5 * (x[a, 0] - x[b, 0])
                    for i in range(m):
                        for k in range(2): x[s + i, k] += lam * w[s + i] * g[i, k]
            for b in range(nb):
                bb[b, 0] = bb[b, 1] = 1e9; bb[b, 2] = bb[b, 3] = -1e9
                for i in range(bs[b], be[b]):
                    bb[b, 0] = min(bb[b, 0], x[i, 0]); bb[b, 1] = min(bb[b, 1], x[i, 1]); bb[b, 2] = max(bb[b, 2], x[i, 0]); bb[b, 3] = max(bb[b, 3], x[i, 1])
            for b in range(nb):
                m = be[b] - bs[b]
                for z in range(c0[b], c0[b + 1]):
                    cb[z, 0] = cb[z, 1] = 1e9; cb[z, 2] = cb[z, 3] = -1e9
                    for q in range((z - c0[b]) * 12, min(m, (z - c0[b]) * 12 + 12) + 1):
                        i = bs[b] + q % m
                        cb[z, 0] = min(cb[z, 0], x[i, 0]); cb[z, 1] = min(cb[z, 1], x[i, 1]); cb[z, 2] = max(cb[z, 2], x[i, 0]); cb[z, 3] = max(cb[z, 3], x[i, 1])
            for i in range(n):
                bi = bid[i]
                if bt[bi] < 0: continue
                for b in range(nb):
                    if bt[b] < 0 or (b == bi and sf[b] <= 0): continue
                    t = bt[b] + bt[bi] if b != bi else sf[b]; X, Y = x[i, 0], x[i, 1]
                    if X < bb[b, 0] - t or X > bb[b, 2] + t or Y < bb[b, 1] - t or Y > bb[b, 3] + t: continue
                    s, e = bs[b], be[b]; m = e - s; best = 1e18 if b != bi else t * t; ba = bbj = 0; bu = 0.; ins = False; ns = m if bc[b] else m - 1
                    if b != bi and bc[b]:
                        for z in range(c0[b], c0[b + 1]):
                            if Y < cb[z, 1] or Y > cb[z, 3] or X > cb[z, 2]: continue
                            for q in range((z - c0[b]) * 12, min(ns, (z - c0[b]) * 12 + 12)):
                                a, c = s + q, s + (q + 1) % m; ax, ay, cx, cy = x[a, 0], x[a, 1], x[c, 0], x[c, 1]
                                if ((ay > Y) != (cy > Y)) and X < (cx - ax) * (Y - ay) / (cy - ay + 1e-12) + ax: ins = not ins
                    if not ins: best = t * t
                    for z in range(c0[b], c0[b + 1]):
                        ox = max(0., cb[z, 0] - X, X - cb[z, 2]); oy = max(0., cb[z, 1] - Y, Y - cb[z, 3])
                        if ox * ox + oy * oy >= best: continue
                        for q in range((z - c0[b]) * 12, min(ns, (z - c0[b]) * 12 + 12)):
                            if b == bi:
                                gap = abs(s + q - i)
                                if bc[b]: gap = min(gap, m - gap)
                                if gap <= sg: continue
                            a, c = s + q, s + (q + 1) % m; ax, ay, cx, cy = x[a, 0], x[a, 1], x[c, 0], x[c, 1]
                            dx, dy = cx - ax, cy - ay; u = ((X - ax) * dx + (Y - ay) * dy) / (dx * dx + dy * dy + 1e-12); u = max(0., min(1., u))
                            d = (ax + u * dx - X)**2 + (ay + u * dy - Y)**2
                            if d < best: best = d; ba = a; bbj = c; bu = u
                    d = np.sqrt(best)
                    if not ins and d >= t: continue
                    qx = x[ba, 0] + bu * (x[bbj, 0] - x[ba, 0]); qy = x[ba, 1] + bu * (x[bbj, 1] - x[ba, 1])
                    nx, ny = X - qx, Y - qy; L = d + 1e-9
                    if ins: nx, ny = -nx / L, -ny / L; dep = t + d
                    else: nx, ny = nx / L, ny / L; dep = t - d
                    dep = min(dep, 1.); wa, wc = w[ba] * (1 - bu)**2, w[bbj] * bu * bu; W = w[i] + wa + wc
                    if W <= 0: continue
                    f = dep / W * .8
                    x[i, 0] += nx * f * w[i]; x[i, 1] += ny * f * w[i]
                    for (a, uu) in ((ba, 1 - bu), (bbj, bu)):
                        x[a, 0] -= nx * f * w[a] * uu; x[a, 1] -= ny * f * w[a] * uu
                    # friction
                    tx, ty = -ny, nx; vt = (x[i, 0] - px[i, 0]) * tx + (x[i, 1] - px[i, 1]) * ty
                    x[i, 0] -= tx * vt * fr * (w[i] > 0); x[i, 1] -= ty * vt * fr * (w[i] > 0)
            for q in range(len(rg)):
                s, e = rg[q]; m = e - s; cx = cy = rx0 = ry0 = 0.
                for i in range(s, e): cx += x[i, 0]; cy += x[i, 1]; rx0 += rx[i, 0]; ry0 += rx[i, 1]
                cx /= m; cy /= m; rx0 /= m; ry0 /= m; a = b = 0.
                if pv[q, 0] > 0: cx, cy, rx0, ry0 = pv[q, 1], pv[q, 2], pv[q, 3], pv[q, 4]
                for i in range(s, e):
                    p, r = x[i, 0] - cx, x[i, 1] - cy; o, l = rx[i, 0] - rx0, rx[i, 1] - ry0
                    a += p * o + r * l; b += r * o - p * l
                L = np.sqrt(a * a + b * b) + 1e-12; a /= L; b /= L
                for i in range(s, e):
                    if w[i] == 0: continue
                    o, l = rx[i, 0] - rx0, rx[i, 1] - ry0
                    x[i, 0] = cx + a * o - b * l; x[i, 1] = cy + b * o + a * l
            for i in range(n):
                for k in range(2): v[i, k] = (x[i, k] - px[i, k]) / h
    return x


class World:
    sg = 4
    def grow(s, q, f):
        for i, t in enumerate(s.d):
            if q.start <= t[0] < q.stop and q.start <= t[1] < q.stop: s.d[i] = (t[0], t[1], t[2] * (f[t[0] - q.start] if np.ndim(f) else f), t[3], t[4])
    def __init__(s, g=.02): s.x, s.w, s.G, s.d, s.a, s.r, s.b, s.g, s.n = [], [], [], [], [], [], [], g, 0; s.selfs, s.piv = {}, {}
    def _add(s, p, m, closed, th, g):
        i = s.n; p = np.asarray(p, float); s.x.append(p); s.w.append(np.full(len(p), 1. / m if m else 0.)); s.G.append(np.full(len(p), s.g * g))
        s.n += len(p); s.b.append((i, s.n, closed, th)); return slice(i, s.n)
    def tie(s, i, j, L, k=1., kind=0): s.d.append((i, j, L, k, kind))
    def soft(s, p, d=1.6, fill=1., stretch=1., bend=.05, m=1., th=.3, k=.9, g=1.):
        """A skin holding a fixed volume. stretch<1 lets the skin give."""
        p = rs(p, d, True); q = s._add(p, m, True, th, g); n = len(p); A = .5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
        L = np.hypot(*(np.roll(p, -1, 0) - p).T); L2 = np.hypot(*(np.roll(p, -3, 0) - p).T)
        for i in range(n):
            s.tie(q.start + i, q.start + (i + 1) % n, L[i], stretch)
            if bend: s.tie(q.start + i, q.start + (i + 3) % n, L2[i], bend)
        s.a.append((q.start, q.stop, A * fill, k)); return q
    def stiff(s, p, d=2., m=3., th=.3, fixed=False, g=1.):
        q = s._add(rs(p, d, True), 0 if fixed else m, True, th, g)
        if not fixed: s.r.append((q.start, q.stop))
        return q
    def rope(s, p, d=1.6, m=.5, bend=0., th=.3, slack=1., g=1., k=1.):
        p = rs(p, d); q = s._add(p, m, False, th, g); L = np.hypot(*np.diff(p, axis=0).T) * slack
        for i in range(len(p) - 1): s.tie(q.start + i, q.start + i + 1, L[i], k)
        if bend:
            for i in range(len(p) - 4): s.tie(q.start + i, q.start + i + 4, np.hypot(*(p[i + 4] - p[i])) * slack, bend)
        return q
    def pin(s, i):
        for q in range(len(s.b)):
            a, b = s.b[q][:2]
            if a <= i < b: s.w[q][i - a] = 0
    def pivot(s, q, pt): s.piv[q.start] = (*pt, *pt)
    def near(s, q, pt):
        X = np.concatenate(s.x)[q]; return q.start + int(np.argmin(np.hypot(*(X - pt).T)))
    def run(s, steps=300, sub=8, damp=.985, fr=.3):
        x = np.concatenate(s.x).copy(); d = s.d or [(0, 0, 0, 0, 0)]; a = s.a or [(0, 3, 0, 0)]
        rx = getattr(s, "rx", None); s.rx = rx = x.copy() if rx is None or len(rx) != len(x) else rx
        b = np.array([q[:2] for q in s.b]); r = np.array(s.r, int).reshape(-1, 2)
        x = _run(x, np.concatenate(s.w), np.array([q[:2] for q in d], int), np.array([q[2] for q in d], float), np.array([q[3] for q in d], float), np.array([q[4] for q in d], int),
                 np.array([q[:2] for q in a], int), np.array([q[2] for q in a], float), np.array([q[3] for q in a], float), r, rx, b[:, 0], b[:, 1],
                 np.array([q[2] for q in s.b], bool), np.array([q[3] for q in s.b], float), np.concatenate(s.G), steps, sub, damp, fr, np.array([s.selfs.get(i, 0.) for i in range(len(s.b))], float), s.sg, np.array([(1, *s.piv[t[0]]) if t[0] in s.piv else (0, 0, 0, 0, 0) for t in s.r], float).reshape(-1, 5))
        s.x = [x[q[0]:q[1]] for q in s.b]; s.X = x; return x


# ---------------- round things ---------------------------------------------------------------
@njit(cache=True, fastmath=True)
def _rast(P, T_, Z, k):
    H, W = Z.shape
    for t in range(len(T_)):
        a, b, c = P[T_[t, 0]], P[T_[t, 1]], P[T_[t, 2]]
        x0 = max(0, int(min(a[0], b[0], c[0]) * k)); x1 = min(W - 1, int(max(a[0], b[0], c[0]) * k) + 1)
        y0 = max(0, int(min(a[1], b[1], c[1]) * k)); y1 = min(H - 1, int(max(a[1], b[1], c[1]) * k) + 1)
        D = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(D) < 1e-12: continue
        for i in range(y0, y1 + 1):
            for j in range(x0, x1 + 1):
                X, Y = (j + .5) / k, (i + .5) / k
                u = ((X - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (Y - a[1])) / D; v = ((b[0] - a[0]) * (Y - a[1]) - (X - a[0]) * (b[1] - a[1])) / D
                if u < -1e-6 or v < -1e-6 or u + v > 1 + 1e-6: continue
                z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
                if z > Z[i, j]: Z[i, j] = z


def view(yaw, pitch, roll=0):
    cy, sy, cp, sp, cr, sr = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch), np.cos(roll), np.sin(roll)
    A = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]); B = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]]); C = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    return C @ B @ A


class Scene:
    """World: x right, y DOWN, z towards you before the view turns. Surfaces are grids (nu,nv,3)."""
    def __init__(s, R, size=(300, 218), at=None, k=6):
        s.R, s.size, s.k = R, size, k; s.at = np.array([size[0] / 2, size[1] / 2] if at is None else at, float); s.S, s.C = [], []
    def pr(s, p): q = np.asarray(p, float) @ s.R.T; q[..., 0] += s.at[0]; q[..., 1] += s.at[1]; return q
    def surf(s, G, cu=False, cv=False, sil=True, hide=True, w=.35, c=None, iso_u=(), iso_v=(), rim=(), iw=None):
        """iso_u: rows (index in u) to draw as lines; iso_v: columns; rim: 'u0','u1','v0','v1'."""
        G = np.asarray(G, float)
        if cu: G = np.concatenate([G, G[:1]], 0)
        if cv: G = np.concatenate([G, G[:, :1]], 1)
        s.S.append((G, hide))
        iw = iw or w
        for i in iso_u: s.curve(G[int(i)], iw, c)
        for j in iso_v: s.curve(G[:, int(j)], iw, c)
        for r in rim: s.curve({"u0": G[0], "u1": G[-1], "v0": G[:, 0], "v1": G[:, -1]}[r], w, c)
        if sil:
            from skimage.measure import find_contours
            Q = s.pr(G); a = np.gradient(Q, axis=0); b = np.gradient(Q, axis=1)
            if cu: a[0] = a[-1] = (Q[1] - Q[-2]) / 2
            if cv: b[:, 0] = b[:, -1] = (Q[:, 1] - Q[:, -2]) / 2
            nz = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
            for l in find_contours(nz, 0):
                i = np.clip(l[:, 0].astype(int), 0, G.shape[0] - 2); j = np.clip(l[:, 1].astype(int), 0, G.shape[1] - 2); u, v = (l[:, 0] - i)[:, None], (l[:, 1] - j)[:, None]
                s.curve((1 - u) * (1 - v) * G[i, j] + u * (1 - v) * G[i + 1, j] + (1 - u) * v * G[i, j + 1] + u * v * G[i + 1, j + 1], w, c, .9)
        return s
    def curve(s, p, w=.35, c=None, eps=.45): s.C.append((np.asarray(p, float), w, c, eps))
    def flat(s, ghost=None, gw=.18, gc=None, mingap=.5):
        W, H = s.size; Z = np.full((int(H * s.k), int(W * s.k)), -1e9)
        for G, hide in s.S:
            if not hide: continue
            Q = s.pr(G); nu, nv = Q.shape[:2]; I = np.arange(nu * nv).reshape(nu, nv); a, b, c, d = I[:-1, :-1].ravel(), I[1:, :-1].ravel(), I[1:, 1:].ravel(), I[:-1, 1:].ravel()
            _rast(Q.reshape(-1, 3), np.r_[np.c_[a, b, c], np.c_[a, c, d]], Z, s.k)
        from scipy.ndimage import minimum_filter
        M = minimum_filter(Z, 3); s.Z = Z; o = []
        for p, w, c, eps in s.C:
            q = s.pr(p); L = np.r_[0, np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))]
            if L[-1] < .3: continue
            u = np.linspace(0, L[-1], max(3, int(L[-1] / .25))); q = np.c_[[np.interp(u, L, q[:, i]) for i in range(3)]].T
            i = (q[:, 1] * s.k).astype(int); j = (q[:, 0] * s.k).astype(int); ok = (i >= 0) & (j >= 0) & (i < M.shape[0]) & (j < M.shape[1])
            vis = np.zeros(len(q), bool); vis[ok] = q[ok, 2] > M[i[ok], j[ok]] - eps
            cut = np.flatnonzero(np.diff(vis.astype(int))) + 1; seg = np.split(np.arange(len(q)), cut)
            # swallow tiny flickers
            for g in seg:
                if len(g) * .25 < mingap: vis[g] = not vis[g][0] if 0 < g[0] and g[-1] < len(q) - 1 else vis[g]
            vis &= ok; cut = np.flatnonzero(np.diff(vis.astype(int))) + 1
            for g in np.split(np.arange(len(q)), cut):
                if not ok[g[0]]: continue
                g2 = np.r_[g, g[-1] + 1] if g[-1] + 1 < len(q) and ok[g[-1] + 1] else g
                if len(g2) < 2: continue
                if vis[g[0]]: o.append({"p": q[g2, :2], "w": w} | ({"c": c} if c else {}))
                elif ghost:
                    on, off = ghost; m = int((on + off) / .25)
                    for a in range(0, len(g2) - 1, m):
                        t = g2[a:a + max(2, int(on / .25))]
                        if len(t) > 1: o.append({"p": q[t, :2], "w": gw} | ({"c": gc or c} if (gc or c) else {}))
        return o


def frame3(p):
    """Rotation-minimising frames along a space curve."""
    t = np.gradient(p, axis=0); t /= np.linalg.norm(t, axis=1)[:, None] + 1e-9; n = np.zeros_like(p)
    a = np.array([.3, .2, .93]); a = a - t[0] * (a @ t[0]); n[0] = a / np.linalg.norm(a)
    for i in range(1, len(p)): a = n[i - 1] - t[i] * (n[i - 1] @ t[i]); n[i] = a / np.linalg.norm(a)
    return t, n, np.cross(t, n)
def rs3(p, n):
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; u = np.linspace(0, s[-1], n); return np.c_[[np.interp(u, s, p[:, i]) for i in range(3)]].T
def bez3(a, da, b, db, n=80):
    a, b = np.asarray(a, float), np.asarray(b, float); t = np.linspace(0, 1, n)[:, None]; c, d = a + np.asarray(da), b + np.asarray(db)
    return rs3((1 - t)**3 * a + 3 * (1 - t)**2 * t * c + 3 * (1 - t) * t * t * d + t**3 * b, n)
def tube(p, r, nv=48, sq=1., tw=0.):
    t, n, b = frame3(p); a = np.linspace(0, 2 * pi, nv, endpoint=False); r = np.broadcast_to(r, len(p)); c, s = np.cos(a), np.sin(a)
    return p[:, None] + r[:, None, None] * (c[None, :, None] * n[:, None] + sq * s[None, :, None] * b[:, None])
def basis(d):
    d = np.asarray(d, float) / np.linalg.norm(d); a = np.array([0, 1, 0.]) if abs(d[1]) < .9 else np.array([1., 0, 0]); u = np.cross(a, d); u /= np.linalg.norm(u); return u, np.cross(d, u), d
def lathe(o, d, prof, nv=64):
    """prof: (radius, height) pairs along direction d from o."""
    u, v, d = basis(d); a = np.linspace(0, 2 * pi, nv, endpoint=False); prof = np.asarray(prof, float)
    return np.asarray(o, float) + prof[:, 0, None, None] * (np.cos(a)[None, :, None] * u + np.sin(a)[None, :, None] * v) + prof[:, 1, None, None] * d


class Lump:
    """A soft star-shaped solid; tight straps really dent it."""
    def __init__(s, r, R=45, o=(0, 0, 0), sq=(1, 1, 1), amp=.22, n=9):
        s.o, s.R, s.sq = np.array(o, float), R, np.array(sq, float); s.f = r.normal(0, 1, (n, 3)) * 1.25; s.ph = r.uniform(0, 2 * pi, n); s.am = r.normal(0, 1, n) * amp / np.sqrt(n) * 1.4; s.st = []
    def rad(s, d, dent=True):
        d = np.asarray(d, float); d = d / np.linalg.norm(d, axis=-1, keepdims=True); q = s.R * (1 + np.sin(d @ s.f.T + s.ph) @ s.am) / np.linalg.norm(d / s.sq, axis=-1)
        if dent:
            for n, h, wd, dp in s.st:
                e = (d * q[..., None]) @ n - h; q = q * (1 - dp * np.exp(-(e / wd)**2) + .35 * dp * np.exp(-((np.abs(e) - 2.2 * wd) / wd)**2))
        return q
    def at(s, d, up=0): d = np.asarray(d, float); d = d / np.linalg.norm(d, axis=-1, keepdims=True); return s.o + d * (s.rad(d) + up)[..., None]
    def nrm(s, d, e=.02):
        u, v, d = basis(d); a = s.at(d + e * u) - s.at(d - e * u); b = s.at(d + e * v) - s.at(d - e * v); n = np.cross(a, b); return n / np.linalg.norm(n)
    def grid(s, nu=90, nv=160, axis=(0, 1, 0)):
        u, v, a = basis(axis); th = np.linspace(.001, pi - .001, nu); f = np.linspace(0, 2 * pi, nv, endpoint=False)
        return s.at(np.sin(th)[:, None, None] * (np.cos(f)[None, :, None] * u + np.sin(f)[None, :, None] * v) + np.cos(th)[:, None, None] * a)
    def strap(s, n, h, w=6, tight=.12): n = np.asarray(n, float) / np.linalg.norm(n); s.st.append((n, h, w * .55, tight)); return len(s.st) - 1
    def band(s, i, w=6, up=.7, nv=200, rows=5):
        """The strap itself: a belt lying on the dented skin."""
        n, h, _, _ = s.st[i]; u, v, n = basis(n); f = np.linspace(0, 2 * pi, nv, endpoint=False); G = []
        for q in np.linspace(-w / 2, w / 2, rows):
            H = h + q; t = np.full(nv, .0); r = np.full(nv, s.R)
            for _ in range(90):  # find polar angle so that the skin sits at height H
                d = np.cos(t)[:, None] * (np.cos(f)[:, None] * u + np.sin(f)[:, None] * v) + np.sin(t)[:, None] * n; r = s.rad(d); t = .8 * t + .2 * np.arcsin(np.clip(H / r, -.98, .98))
            G.append(s.o + d * (r + up)[:, None])
        return np.array(G)


def growpart(S, void, solid, fix, loads, vol=.22, cell=2., it=28, rad=1.7, seed=0):
    """Grow the stiffest part that joins the loads to the fixings and keeps out of `void` (minimum compliance)."""
    from scipy.sparse import coo_matrix; from scipy.sparse.linalg import splu; from scipy.ndimage import gaussian_filter as gf; from shapely import contains_xy
    H, W = int(S[1] / cell), int(S[0] / cell); Y, X = np.mgrid[:H, :W]; cx, cy = (X + .5) * cell, (Y + .5) * cell
    V = contains_xy(void, cx, cy) if void is not None and not void.is_empty else np.zeros((H, W), bool); Sd = contains_xy(solid, cx, cy) if solid is not None else np.zeros((H, W), bool); V &= ~Sd
    nu = .3; a, b, c, d = 1 / 2 - nu / 6, 1 / 8 + nu / 8, -1 / 4 - nu / 12, -1 / 8 + 3 * nu / 8; e, q, o, l = -1 / 4 + nu / 12, -1 / 8 - nu / 8, nu / 6, 1 / 8 - 3 * nu / 8
    K = np.array([[a, b, c, d, e, q, o, l], [b, a, l, o, q, e, d, c], [c, l, a, q, o, d, e, b], [d, o, q, a, l, c, b, e], [e, q, o, l, a, b, c, d], [q, e, d, c, b, a, l, o], [o, d, e, b, c, l, a, q], [l, c, b, e, d, o, q, a]]) / (1 - nu * nu)
    N = lambda i, j: (i * (W + 1) + j).ravel(); n4 = np.c_[N(Y, X), N(Y, X + 1), N(Y + 1, X + 1), N(Y + 1, X)]; D = np.empty((H * W, 8), int); D[:, ::2] = 2 * n4; D[:, 1::2] = 2 * n4 + 1
    nd = 2 * (H + 1) * (W + 1); I, J = np.repeat(D, 8, 1).ravel(), np.tile(D, (1, 8)).ravel(); F = np.zeros(nd); nid = lambda p: int(round(p[1] / cell)) * (W + 1) + int(round(p[0] / cell)); fx = []
    for p in fix:
        for u in (-1, 0, 1): m = nid(np.clip([p[0] + u * cell, p[1]], 0, [W * cell, H * cell])); fx += [2 * m, 2 * m + 1]
    for p, v in loads: m = nid(p); F[2 * m] += v[0]; F[2 * m + 1] += v[1]
    free = np.setdiff1d(np.unique(D[~V.ravel()]), fx); x = np.where(V, 1e-3, np.where(Sd, 1., vol)); act = ~V & ~Sd
    f = lambda z: gf(z, rad * .6)
    for k in range(it):
        E = 1e-5 + np.clip(x, 0, 1)**(1.5 + min(1.5, k * .12)); A = coo_matrix((np.outer(E.ravel(), K.ravel()).ravel(), (I, J)), (nd, nd)).tocsc()[free][:, free]; u = np.zeros(nd); u[free] = splu(A, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True)).solve(F[free])
        U = u[D]; ce = np.einsum("ij,jk,ik->i", U, K, U).reshape(H, W); g = f(x**2 * ce); l1, l2 = 0, 1e12; g = g / g[act].max()
        for _ in range(60):
            m = (l1 + l2) / 2 if l2 < 1e3 else np.sqrt(max(l1, 1e-9) * l2); y = np.clip(x * np.sqrt(np.maximum(g, 1e-12) / m), np.maximum(x - .2, 1e-3), np.minimum(x + .2, 1)); 
            if y[act].mean() > vol: l1 = m
            else: l2 = m
        x = np.where(act, y, x)
    from skimage.measure import find_contours; from scipy.ndimage import zoom
    z = np.pad(gf(zoom(np.where(V, 0, x), 3, order=1), 1.6), 3); P = []
    for c in find_contours(z, .36):
        c = (c[:, ::-1] - 3 + .5) / 3 * cell
        if len(c) > 12: P.append(Polygon(c).buffer(0))
    P.sort(key=lambda h: -h.area); g = Polygon()
    for h in P: g = g.symmetric_difference(h)
    return g
