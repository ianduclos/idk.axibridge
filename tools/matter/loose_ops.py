"""uncross: undo every self-crossing of one line, keeping it one line.  frame: struts with false lengths."""
from loose_lib import *
from numba import njit
from scipy.optimize import minimize

@njit(cache=True)
def _cross(p, out):
    n = len(p) - 1; c = 0
    for i in range(n):
        ax, ay = p[i]; bx, by = p[i + 1]; lx, hx, ly, hy = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
        for j in range(i + 2, n):
            cx, cy = p[j]; dx, dy = p[j + 1]
            if max(cx, dx) < lx or min(cx, dx) > hx or max(cy, dy) < ly or min(cy, dy) > hy: continue
            d = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
            if abs(d) < 1e-12: continue
            u = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / d; v = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / d
            if 0 <= u < 1 and 0 <= v < 1:
                if c < len(out): out[c, 0] = i + u; out[c, 1] = j + v
                c += 1
    return c
def crossings(p):
    p = np.ascontiguousarray(p); o = np.zeros((200000, 2)); c = _cross(p, o); return o[:min(c, len(o))]

def uncross(p, gap=.5, keep=None, rng=None, split=0.):
    """keep(xy)->bool leaves that crossing alone. split: share of crossings that shed a loop instead."""
    X = crossings(p); at = lambda s: p[int(s)] + (s % 1) * (p[min(int(s) + 1, len(p) - 1)] - p[int(s)])
    if keep is not None: X = np.array([x for x in X if not keep(at(x[0]))]).reshape(-1, 2)
    ev = sorted([(a, k) for k, (a, b) in enumerate(X)] + [(b, k) for k, (a, b) in enumerate(X)])
    arcs, last = [], 0.
    for s, k in ev + [(len(p) - 1., -1)]:
        a = np.vstack([at(last), p[int(last) + 1:int(np.ceil(s))], at(s)]); arcs.append(a); last = s
    # tour: arc ids with sign; vertex between consecutive arcs
    tours = [([(i, 1) for i in range(len(arcs))], [k for _, k in ev])]
    order = np.arange(len(X)) if rng is None else rng.permutation(len(X))
    for k in order:
        w = [(ti, i) for ti, (_, vs) in enumerate(tours) for i, v in enumerate(vs) if v == k]
        (t1, i), (t2, j) = w
        if t1 != t2: continue
        ar, vs = tours[t1]
        if len(tours) < 400 and rng is not None and rng.random() < split:
            tours[t1] = (ar[:i + 1] + ar[j + 1:], vs[:i] + [-k - 2] + vs[j + 1:]); tours.append((ar[i + 1:j + 1], vs[i + 1:j]))
        else:
            tours[t1] = (ar[:i + 1] + [(a, -s) for a, s in ar[i + 1:j + 1][::-1]] + ar[j + 1:], vs[:i] + [k] + vs[i + 1:j][::-1] + [k] + vs[j + 1:])
    out = []
    for ti, (ar, vs) in enumerate(tours):
        q = []
        for m, (a, s) in enumerate(ar):
            z = arcs[a][::s]; L = np.r_[0, np.cumsum(np.hypot(*np.diff(z, axis=0).T))]; T = L[-1]
            if T < 1e-9: continue
            g = min(gap, T * .33); lo = g if m or ti else 0; hi = T - (g if m < len(ar) - 1 or ti else 0)
            t = np.r_[lo, L[(L > lo) & (L < hi)], hi]; q.append(np.c_[np.interp(t, L, z[:, 0]), np.interp(t, L, z[:, 1])])
        if q:
            q = np.vstack(q); out.append(np.vstack([q, q[:1]]) if ti else q)
    return out

def frame(nodes, rods, len_of, m=8, kb=.02, ks=1., it=1500, noise=.05, seed=0, pin=None):
    """rods: list of node-index lists (each a continuous springy strip). len_of(i,j,mid)->factor on the true distance."""
    r = np.random.default_rng(seed); P = [np.array(n, float) for n in nodes]; path, bars, l0 = [], [], []
    for rd in rods:
        idx = [rd[0]]
        for a, b in zip(rd[:-1], rd[1:]):
            A, Bb = np.array(nodes[a], float), np.array(nodes[b], float); f = len_of(a, b, (A + Bb) / 2); D = np.hypot(*(Bb - A))
            nrm = np.array([-(Bb - A)[1], (Bb - A)[0]]) / D; s = r.normal() * noise * D
            pr = a
            for q in range(1, m):
                P.append(A + (Bb - A) * q / m + nrm * s * np.sin(np.pi * q / m)); c = len(P) - 1; bars.append((pr, c)); l0.append(D * f / m); idx.append(c); pr = c
            bars.append((pr, b)); l0.append(D * f / m); idx.append(b)
        path.append(idx)
    P = np.array(P); bars = np.array(bars); l0 = np.array(l0); tr = np.array([t for i in path for t in zip(i[:-2], i[1:-1], i[2:])])
    h = l0.mean(); free = np.ones(len(P), bool)
    if pin is not None: free[pin] = False
    def E(x):
        q = P.copy(); q[free] = x.reshape(-1, 2); g = np.zeros_like(q)
        d = q[bars[:, 1]] - q[bars[:, 0]]; L = np.hypot(*d.T) + 1e-12; e = (L - l0) / h; u = (2 * ks * e / h / L)[:, None] * d
        np.add.at(g, bars[:, 1], u); np.add.at(g, bars[:, 0], -u)
        c = (q[tr[:, 0]] - 2 * q[tr[:, 1]] + q[tr[:, 2]]) / h; w = 2 * kb * c / h
        np.add.at(g, tr[:, 0], w); np.add.at(g, tr[:, 1], -2 * w); np.add.at(g, tr[:, 2], w)
        return ks * (e ** 2).sum() + kb * (c ** 2).sum(), g[free].ravel()
    x = minimize(E, P[free].ravel(), jac=True, method="L-BFGS-B", options=dict(maxiter=it, maxfun=it * 2, maxcor=20)).x
    P[free] = x.reshape(-1, 2); return P, path

@njit(cache=True)
def _bubble(a, ix, k):
    n = len(a)
    for t in range(k):
        for i in range(t % 2, n - 1, 2):
            if a[i] > a[i + 1]:
                x = a[i]; a[i] = a[i + 1]; a[i + 1] = x; y = ix[i]; ix[i] = ix[i + 1]; ix[i + 1] = y
def patience(p, k, cut=np.pi, sense=1):
    """sort the steps, but give up after k passes (a step can travel at most k places)."""
    d = steps(p); a = sense * ((np.arctan2(d[:, 1], d[:, 0]) - cut) % (2 * np.pi)); ix = np.arange(len(d)); _bubble(a, ix, int(k)); return lay(d[ix], p[0])
def meet_sort(p, sense=1, least=8, most=1e9, ds=None):
    """sort each stretch between one meeting of the line with itself and the next."""
    X = crossings(p); c = np.unique(np.sort(X.ravel()).astype(int)); w = np.diff(np.r_[0, c, len(p) - 1]); o, acc = [], 0
    for x in w:
        acc += x
        if acc >= least:
            while acc > most: o.append(int(most)); acc -= int(most)
            if acc: o.append(int(acc))
            acc = 0
    if acc: o.append(int(acc))
    return sort_steps(p, [x for x in o if x > 0], sense)
def loops_sort(p, least=20, most=3000):
    """every loop the line closes is put in order where it stands (inner first): it becomes a convex cell hung from the crossing."""
    X = crossings(p); X = X[np.argsort(X[:, 1] - X[:, 0])]; q = p.copy()
    for a, b in X.astype(int):
        if least < b - a < most: q[a:b + 1] = sort_steps(q[a:b + 1], b - a, 1 if (a // 7) % 2 else -1)
    return q
def slip(p, lag):
    """y runs late by lag steps; lag may be an array, one per point"""
    n = len(p); i = np.arange(n); return np.c_[p[:, 0], np.interp(np.clip(i - lag, 0, n - 1), i, p[:, 1])]
def chain(ps, jump=1e9):
    """one tour through many strokes, nearest end next"""
    ps = [np.asarray(p) for p in ps if len(p) > 1]; cur = ps.pop(int(np.argmin([p[:, 0].min() for p in ps]))); out = [cur]
    while ps:
        e = out[-1][-1]; A = np.array([p[0] for p in ps]); Z = np.array([p[-1] for p in ps]); da, dz = np.hypot(*(A - e).T), np.hypot(*(Z - e).T)
        i = int(np.argmin(np.minimum(da, dz))); q = ps.pop(i); out.append(q if da[i] <= dz[i] else q[::-1])
    return np.vstack(out)
def sheetfit(ps, size, m=14): return fit(ps, (m, m, size[0] - m, size[1] - m))

from shapely.geometry import LineString
def thin(p, e=.015): return np.array(LineString(p).simplify(e, False).coords)
def out(n, ps, size, pen=.35, m=14, w=None, **k):
    ps = sheetfit([np.asarray(p) for p in ps], size, m); ps = [thin(p) for p in ps]
    zz(n, ps if w is None else [{"p": p, "w": a} for p, a in zip(ps, w)], size=size, pen=pen, **k)
one = lambda t, n: max(logged(t, n)[0], key=len)
H, V, Q, W = (300, 218), (218, 300), (240, 240), (420, 170)
def sort_turns(p, w, sense=1):
    d = steps(p); L = np.hypot(*d.T); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); k = np.diff(a); 
    for i in range(0, len(k), w): k[i:i + w] = np.sort(k[i:i + w])[::sense]
    a = np.r_[a[0], a[0] + np.cumsum(k)]; return lay(L[:, None] * np.c_[np.cos(a), np.sin(a)], p[0])
def borrow(b, a, w=None):
    """draw b again with only the steps of a: in every stretch, the step of a whose direction has the same rank."""
    n = min(len(a), len(b)) - 1; da, db = steps(a)[:n], steps(b)[:n]; ang = lambda d: np.arctan2(d[:, 1], d[:, 0]); o = np.empty_like(db); w = w or n
    for i in range(0, n, w):
        A, Bb = da[i:i + w], db[i:i + w]; r = np.argsort(np.argsort(ang(Bb), kind="stable")); o[i:i + w] = A[np.argsort(ang(A), kind="stable")][r]
    return lay(o, b[0])
def nsteps(p, n): L = np.hypot(*steps(p).T).sum(); return rs(p, L / n)
def clip3(who, a, b, pen, paper, sm=3):
    from loose_body import bvh, rel; from scipy.ndimage import gaussian_filter1d as gf
    f = ROOT / "loose" / f"clip-{who}-{a}-{b}-{pen}-{paper}.npy"
    if not f.exists(): np.save(f, rel(bvh(next(C.glob(f"dance/*/{who}*.bvh")), 1, a, b), pen, paper))
    return gf(np.load(f), sm, axis=0)
