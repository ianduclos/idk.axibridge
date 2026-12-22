"""Flat-folding engine. A state is a list of facets, bottom to top.
Facet: convex polygon in sheet coordinates + the isometry that carries it to
where it lies in the packet. det<0 means its back is up. Ink goes to the top
facet under the pen and nowhere else."""
import numpy as np
from shapely.geometry import Polygon
from shapely import STRtree

EPS = 1e-6

def clip(P, n, d):
    """part of convex P with n.x >= d"""
    s = P @ n - d
    out = []
    for i in range(len(P)):
        a, b, sa, sb = P[i], P[(i+1) % len(P)], s[i], s[(i+1) % len(P)]
        if sa >= -EPS: out.append(a)
        if (sa > EPS and sb < -EPS) or (sa < -EPS and sb > EPS):
            out.append(a + (b-a)*sa/(sa-sb))
    if len(out) < 3: return None
    o = np.array(out)
    x, y = o.T
    return o if abs(np.dot(x, np.roll(y, -1))-np.dot(y, np.roll(x, -1))) > 1e-7 else None

class Facet:
    def __init__(s, P, A, t):
        s.P, s.A, s.t = P, A, t
        s.Q = P @ A.T + t
        s.up = A[0, 0]*A[1, 1]-A[0, 1]*A[1, 0] > 0
        s._h = None
    def _half(s):
        if s._h is None:
            c = s.Q.mean(0)
            e = np.concatenate([s.Q[1:], s.Q[:1]]) - s.Q
            n = np.stack([-e[:, 1], e[:, 0]], 1)
            n /= np.linalg.norm(n, axis=1)[:, None]+1e-12
            n *= np.sign(((c-s.Q)*n).sum(1))[:, None]
            s._h = n, (n*s.Q).sum(1)
        return s._h
    n = property(lambda s: s._half()[0])
    d = property(lambda s: s._half()[1])
    def has(s, X, e=1e-9):
        return ((X @ s.n.T - s.d) >= -e).all(1)
    def fwd(s, X): return X @ s.A.T + s.t
    def inv(s, X): return (X - s.t) @ s.A      # A orthogonal

class Packet:
    def __init__(s, W, H):
        s.W, s.H = W, H
        s.F = [Facet(np.array([[0, 0], [W, 0], [W, H], [0, H]], float), np.eye(2), np.zeros(2))]
        s.folds = []
    def copy(s):
        q = Packet(s.W, s.H); q.F = list(s.F); q.folds = list(s.folds); return q
    def box(s):
        Q = np.concatenate([f.Q for f in s.F]); return Q.min(0), Q.max(0)
    def top(s, X):
        r = np.full(len(X), -1)
        for i in range(len(s.F)-1, -1, -1):
            m = r < 0
            if not m.any(): break
            j = np.where(m)[0]
            r[j[s.F[i].has(X[j])]] = i
        return r
    def fold(s, p, ang, seed=None, under=False, only=None):
        """Fold the side n.x>=d over. seed=None moves every layer; seed=point
        lifts only the top flap there, with whatever is attached to or lying on it."""
        n = np.array([np.cos(ang), np.sin(ang)]); d = float(n @ np.asarray(p, float))
        R = np.eye(2) - 2*np.outer(n, n); r = 2*d*n
        pc = []                                  # (index, moving?, facet, was split)
        for i, f in enumerate(s.F):
            h = f.Q @ n - d
            if h.min() >= -EPS: pc.append((f, None)); continue
            if h.max() <= EPS: pc.append((None, f)); continue
            nf = f.A.T @ n; df = d - n @ f.t
            a, b = clip(f.P, nf, df), clip(f.P, -nf, -df)
            pc.append((Facet(a, f.A, f.t) if a is not None else None,
                       Facet(b, f.A, f.t) if b is not None else None))
        idx = [i for i, (a, b) in enumerate(pc) if a is not None]
        if not idx: return False
        if only is not None:                 # the caller knows which layers are free to move
            M = set(i for i in idx if i >= only)
            if not M: return False
        elif seed is None:
            M = set(idx)
        else:
            sd = np.asarray(seed, float)[None]
            c = [i for i in idx if pc[i][0].has(sd)[0]]
            if not c: return False
            M = set(); stack = [min(c) if under else max(c)]
            fp = {i: Polygon(pc[i][0].P) for i in idx}
            fq = {i: Polygon(pc[i][0].Q).buffer(-.02) for i in idx}
            fb = {i: fp[i].buffer(.01) for i in idx}
            while stack:
                m = stack.pop()
                if m in M: continue
                M.add(m)
                for q in idx:
                    if q in M: continue
                    if ((q < m) if under else (q > m)) and fq[q].intersects(fq[m]): stack.append(q); continue
                    if fb[q].intersects(fb[m]):
                        g = fb[m].intersection(fb[q])
                        if g.area < .01: continue
                        C = np.array(g.minimum_rotated_rectangle.exterior.coords) if g.geom_type == 'Polygon' else np.zeros((1, 2))
                        X = pc[m][0].fwd(C)
                        if (np.abs(X @ n - d) > .1).any(): stack.append(q)
        stay, mov = [], []
        for i, f in enumerate(s.F):
            a, b = pc[i]
            if i in M:
                mov.append(Facet(a.P, R @ a.A, R @ a.t + r))
                if b is not None: stay.append(b)
            else: stay.append(f)
        if not stay: return False
        mov.reverse(); s.nstay = len(stay)
        s.F = mov + stay if under else stay + mov
        s.folds.append((np.asarray(p, float), ang))
        return True
    # -- ink ------------------------------------------------------------
    def ink(s, stroke, step=.12):
        """-> list of (sheet polyline, front?, u0, u1); lost ink (off packet) is front=None in packet coords"""
        X = dens(stroke, step); t = s.top(X); L = len(X)
        out = []
        cut = np.where(np.diff(t) != 0)[0]+1
        for a, b in zip(np.r_[0, cut], np.r_[cut, L]):
            if b-a < 2: continue
            f = s.F[t[a]] if t[a] >= 0 else None
            p = X[a:b] if f is None else f.inv(X[a:b])
            fr = None if f is None else bool(f.up)
            if out and fr is not None and out[-1][1] == fr and np.hypot(*(out[-1][0][-1]-p[0])) < .4:
                o = out[-1]; out[-1] = (np.vstack([o[0], p]), fr, o[2], b/L)
            else: out.append((p, fr, a/L, b/L))
        return out
    def see(s, p, front=True, step=.4):
        """visible parts, in packet coords, of a line p that is on the sheet.
        -> list of (polyline, starts at a true end?, ends at a true end?)"""
        X = dens(p, step); out = []
        for i, f in enumerate(s.F):
            if f.up != front: continue
            nf = f.n @ f.A; df = f.d - f.n @ f.t
            m = ((X @ nf.T - df) >= -1e-6).all(1)
            if not m.any(): continue
            Y = f.fwd(X); j = np.where(m)[0]
            v = np.zeros(len(X), bool); v[j] = s.top(Y[j]) == i
            e = np.flatnonzero(np.diff(np.r_[0, v.astype(int), 0]))
            for a, b in zip(e[::2], e[1::2]):
                if b-a > 3: out.append((Y[a:b], a == 0, b == len(X)))
        return out
    def outline(s): return [np.vstack([f.Q, f.Q[:1]]) for f in s.F]

def dens(p, step):
    p = np.asarray(p, float); L = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    k = np.r_[True, np.diff(L) > 1e-9]; p, L = p[k], L[k]
    if len(p) < 2: return p
    u = np.linspace(0, L[-1], max(3, int(L[-1]/step)+1))
    return np.stack([np.interp(u, L, p[:, 0]), np.interp(u, L, p[:, 1])], 1)

def spline(K, n=400, closed=False):
    from scipy.interpolate import CubicSpline
    K = np.asarray(K, float)
    if closed: K = np.vstack([K, K[:1]])
    u = np.r_[0, np.cumsum(np.hypot(*np.diff(K, axis=0).T)**.5)]
    return CubicSpline(u, K, bc_type='periodic' if closed else 'natural')(np.linspace(0, u[-1], n))

def thin(p, tol=.02):
    from shapely.geometry import LineString
    return np.array(LineString(p).simplify(tol).coords) if len(p) > 2 else p

def rfold(pk, rng, lo=.2, hi=.8, axis=.4, part=.5, under=.2):
    """one plausible random fold through the packet"""
    a, b = pk.box(); c = a + (b-a)*rng.uniform(lo, hi, 2)
    ang = rng.integers(4)*np.pi/2 + (rng.normal(0, .06) if rng.random() < axis else rng.uniform(-.8, .8))
    n = np.array([np.cos(ang), np.sin(ang)])
    sd = None
    if rng.random() < part: sd = c + n*rng.uniform(2, 20) + np.array([-n[1], n[0]])*rng.uniform(-30, 30)
    return pk.fold(c, ang, sd, bool(rng.random() < under))
