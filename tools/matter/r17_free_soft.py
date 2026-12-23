"""Round 17, free: a soft 2D body (almost incompressible) pulled in by threads. The lines on it are printed at rest and only carried along.
    B = Soft(outline polygon, mesh mm); B.solve(cinches=[(a, b, length)], ...); B.carry(points at rest) -> points now"""
from r17_lib import *
from r14_lib import crop, save, look
import numba as nb
from scipy.spatial import Delaunay
from scipy.optimize import minimize
from matplotlib.tri import Triangulation, LinearTriInterpolator, CubicTriInterpolator

@nb.njit(cache=True, fastmath=True)
def _energy(X, T, D, V, mu, la, G):
    G[:] = 0; E = 0.
    for i in range(len(T)):
        a, b, c = T[i]; d00, d01, d10, d11 = D[i]
        e0, e1 = X[b, 0] - X[a, 0], X[b, 1] - X[a, 1]; f0, f1 = X[c, 0] - X[a, 0], X[c, 1] - X[a, 1]
        F00 = e0 * d00 + f0 * d10; F01 = e0 * d01 + f0 * d11; F10 = e1 * d00 + f1 * d10; F11 = e1 * d01 + f1 * d11
        J = F00 * F11 - F01 * F10; al = 1 + mu / la
        E += V[i] * (mu / 2 * (F00**2 + F01**2 + F10**2 + F11**2 - 2) + la / 2 * (J - al)**2)
        q = la * (J - al); P00 = mu * F00 + q * F11; P01 = mu * F01 - q * F10; P10 = mu * F10 - q * F01; P11 = mu * F11 + q * F00
        v = V[i]; gb0 = v * (P00 * d00 + P01 * d01); gb1 = v * (P10 * d00 + P11 * d01); gc0 = v * (P00 * d10 + P01 * d11); gc1 = v * (P10 * d10 + P11 * d11)
        G[b, 0] += gb0; G[b, 1] += gb1; G[c, 0] += gc0; G[c, 1] += gc1; G[a, 0] -= gb0 + gc0; G[a, 1] -= gb1 + gc1
    return E

class Soft:
    def __init__(s, g, h=3.):
        x0, y0, x1, y1 = g.bounds; s.g = g; ring = [np.array([r.interpolate(t).coords[0] for t in np.arange(0, r.length, h)]) for r in (g.exterior, *g.interiors)]
        q = np.array([(x + (j % 2) * h / 2, y) for j, y in enumerate(np.arange(y0, y1, h * .866)) for x in np.arange(x0, x1, h)]); q = q[shapely.contains_xy(g.buffer(-h * .6), q[:, 0], q[:, 1])]
        s.R = np.vstack(ring + [q]); s.nb = sum(map(len, ring)); T = Delaunay(s.R).simplices; c = s.R[T].mean(1); T = T[shapely.contains_xy(g, c[:, 0], c[:, 1])]
        M = np.stack([s.R[T[:, 1]] - s.R[T[:, 0]], s.R[T[:, 2]] - s.R[T[:, 0]]], 2); d = np.linalg.det(M); T[d < 0] = T[d < 0][:, [0, 2, 1]]; ok = np.abs(d) > .02 * h * h; T = T[ok]
        M = np.stack([s.R[T[:, 1]] - s.R[T[:, 0]], s.R[T[:, 2]] - s.R[T[:, 0]]], 2); s.T = T.astype(np.int64); s.V = np.linalg.det(M) / 2; s.D = np.linalg.inv(M).reshape(-1, 4); s.X = s.R.copy()
    def nearest(s, p, edge=True): r = s.R[:s.nb] if edge else s.R; return int(np.argmin(np.hypot(*(r - p).T)))
    def solve(s, extra, mu=1., la=30., steps=1, it=400):
        "extra(X, k) -> energy, gradient, for k going 0..1 in `steps`"
        G = np.zeros_like(s.X)
        for n in range(steps):
            k = (n + 1) / steps
            def f(x):
                X = x.reshape(-1, 2); e = _energy(X, s.T, s.D, s.V, mu, la, G); e2, g2 = extra(X, k); return e + e2, (G + g2).ravel()
            r = minimize(f, s.X.ravel(), jac=True, method="L-BFGS-B", options=dict(maxiter=it, maxfun=it * 2, maxcor=20)); s.X = r.x.reshape(-1, 2)
        return s
    def carry(s, S, soft=1.2):
        "Strokes printed at rest, where they are now."
        tr = Triangulation(*s.R.T, s.T); fx, fy = LinearTriInterpolator(tr, s.X[:, 0]), LinearTriInterpolator(tr, s.X[:, 1]); out = []
        for q in S:
            p = res(q["p"], .8); a = np.c_[np.ma.filled(fx(*p.T), np.nan), np.ma.filled(fy(*p.T), np.nan)]; a = a[np.isfinite(a[:, 0])]
            if len(a) > 3: out.append({**q, "p": silk(a, soft)})
        return out
    def outline(s): r = s.X[:s.nb]; return shapely.Polygon(r).buffer(0)

def cinch(pairs, stiff=4000.):
    "pairs: (index a, index b, length at the end). A thread that only pulls."
    def f(X, k, L0={}):
        E = 0.; G = np.zeros_like(X)
        for a, b, l in pairs:
            d = X[a] - X[b]; r = np.hypot(*d); l0 = L0.setdefault((a, b), r); t = l0 + (l - l0) * k
            if r > t: E += stiff / 2 * (r - t) ** 2; g = stiff * (r - t) * d / r; G[a] += g; G[b] -= g
        return E, G
    return f

def noose(B, pairs, stiff=60., wide=5.):
    "Like cinch, but each end presses on a patch of the edge `wide` mm across, as a thread lying round it does. pairs: (point a at rest, point b, length)"
    W = []
    for a, b, l in pairs:
        w = []
        for p in (a, b): d = np.hypot(*(B.R[:B.nb] - p).T); i = np.where(d < 2.2 * wide)[0]; v = np.exp(-(d[i] / wide) ** 2); w.append((i, v / v.sum()))
        W.append((*w, l))
    start = []
    def f(X, k):
        E = 0.; G = np.zeros_like(X)
        for n, ((i, u), (j, v), l) in enumerate(W):
            a, b = u @ X[i], v @ X[j]; d = a - b; r = np.hypot(*d)
            if len(start) <= n: start.append(r)
            t = start[n] + (l - start[n]) * k
            if r > t: E += stiff * 100 / 2 * (r - t) ** 2; g = stiff * 100 * (r - t) * d / r; G[i] += u[:, None] * g; G[j] -= v[:, None] * g
            # the patch stays flat along the thread: spread across it costs little, along it much
            e = d / max(r, 1e-6)
            for q, w, m in ((i, u, a), (j, v, b)): s = (X[q] - m) @ e; E += stiff / 2 * (w * s * s).sum() * 6; G[q] += 6 * stiff * (w * s)[:, None] * e
        return E, G
    f.ends = lambda X: [(u @ X[i], v @ X[j]) for (i, u), (j, v), l in W]
    return f

def strain(B):
    "How far each node is from its rest, 0 none; log of the squared stretch, averaged from the triangles."
    M = np.stack([B.X[B.T[:, 1]] - B.X[B.T[:, 0]], B.X[B.T[:, 2]] - B.X[B.T[:, 0]]], 2); F = M @ B.D.reshape(-1, 2, 2); e = np.maximum(0, (F**2).sum((1, 2)) - 2)
    n = np.zeros(len(B.R)); w = np.zeros(len(B.R))
    for j in range(3): np.add.at(n, B.T[:, j], e * B.V); np.add.at(w, B.T[:, j], B.V)
    return n / np.maximum(w, 1e-9)
def thin(p, e, rng, w, longest=50., gap=9., least=.04):
    "Break a line where e (0..1 along it) is low: long strokes, then short ones with longer lifts, then dots, then nothing."
    s = along(p); out = []; t = rng.uniform(0, 4); L = s[-1]
    while t < L:
        k = np.interp(t, s, e)
        if k < least: t += 3; continue
        if k >= .98:
            j = np.where((s > t) & (e < .98))[0]; u = s[j[0]] if len(j) else L
        else: u = min(L, t + (.25 + longest * k**2.2) * rng.uniform(.6, 1.5))
        i = (s > t) & (s < u); out.append(np.vstack([[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], p[i], [np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])]]))
        t = u + w + .5 + gap * (1 - k) ** 1.6 * rng.uniform(.5, 1.6)
    return out

def push(B, at, path, wide=9., hold=None, stiff=60.):
    "A blunt thing sticks to the edge at `at` and goes along `path` (N x 2, starting at `at`). hold: mask of nodes that stay."
    d = np.hypot(*(B.R[:B.nb] - at).T); i = np.where(d < 2.2 * wide)[0]; w = np.exp(-(d[i] / wide) ** 2); w /= w.sum(); h = np.where(hold)[0]; s = along(path) / along(path)[-1]; m0 = w @ B.R[i]
    def f(X, k):
        G = np.zeros_like(X); t = A([np.interp(k, s, path[:, 0]), np.interp(k, s, path[:, 1])]) + m0 - at; m = w @ X[i]; E = stiff * 50 * ((m - t) ** 2).sum(); G[i] += stiff * 100 * w[:, None] * (m - t)
        e = X[h] - B.R[h]; E += 50 * (e**2).sum(); G[h] += 100 * e
        return E, G
    return f
def inked(B, S, a, b, rng, w, gone=.22, longest=50., gap=9., bias=None):
    "Break printed strokes by strain: none under 10**a, whole over 10**b. bias(points) shifts it."
    fe = LinearTriInterpolator(Triangulation(*B.R.T, B.T), np.log10(strain(B) + 1e-4)); out = []
    for q in S:
        p = res(q["p"], 1.)
        if len(p) < 8: continue
        v = np.ma.filled(fe(*p.T), -4) + rng.normal(0, gone) + (bias(p) if bias else 0); k = gaussian_filter1d(np.clip((v - a) / (b - a), 0, 1), 6); out += [{**q, "p": z} for z in thin(p, k, rng, w, longest, gap)]
    return [z for z in out if along(z["p"])[-1] > .1]
