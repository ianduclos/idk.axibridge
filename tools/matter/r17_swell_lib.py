"""swell's own small kit: curves drawn by hand as knots (x, y, half width), two-sided gaps, bent rows. Looks and saves go through r14_lib."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r17_lib import *
from scipy.interpolate import CubicSpline, PchipInterpolator
T = "r17-swell"; INK = "#100F0F"; UP = (420, 594)

def curve(K, step=.4, ease_=.55):
    "Knots (x, y, a[, b]) -> points, half width to the left of travel, half width to the right. Positions by a spline in centripetal time, widths without overshoot."
    K = A([list(k) + [k[2]] * (4 - len(k)) if len(k) < 4 else list(k) for k in K], float); t = np.r_[0, np.cumsum(np.hypot(*np.diff(K[:, :2], axis=0).T) ** ease_)]
    f = CubicSpline(t, K[:, :2]); g = PchipInterpolator(t, K[:, 2:]); u = np.linspace(0, t[-1], 6000); p = f(u); s = along(p); v = np.interp(np.arange(0, s[-1], step), s, u); return f(v), *g(v).T
def normal(p): d = np.gradient(p, axis=0); d /= np.maximum(1e-9, np.hypot(*d.T))[:, None]; return np.c_[d[:, 1], -d[:, 0]]      # left of travel, y down
def two(p, a, b, step=2):
    "Area between two edges at distance a (left) and b (right) from p."
    n = normal(p); l, r = p + n * A(a)[:, None], p - n * A(b)[:, None]; i = np.unique(np.r_[np.arange(0, len(p), step), len(p) - 1]); q = [shapely.Polygon([l[j], l[k], r[k], r[j]]).buffer(0) for j, k in zip(i[:-1], i[1:])]
    return unary_union([x.buffer(.02) for x in q])
def poly(P, step=.4):
    "Closed smooth outline through points."
    P = A(P, float); P = np.vstack([P, P[:1]]); t = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T) ** .55)]; return shapely.Polygon(CubicSpline(t, P, bc_type="periodic")(np.linspace(0, t[-1], 3000)[:-1])).buffer(0)
def field(L_, w, c): return [dict(p=A(l, float), w=w, c=c) for l in L_]
def between_(p, q, hair=.4, step=3):
    "Paper between two curves sampled alike (point i answers point i), never thinner than a hair."
    i = np.unique(np.r_[np.arange(0, len(p), step), len(p) - 1]); Q = []
    for j, k in zip(i[:-1], i[1:]): Q.append(shapely.MultiPoint([p[j], p[k], q[j], q[k]]).convex_hull.buffer(hair / 2))
    return unary_union(Q)
def calm(p, mm, step=.4):
    "silk, but point i still answers point i."
    k = mm / step; n = min(len(p) - 1, int(4 * k)); q = np.vstack([2 * p[0] - p[n:0:-1], p, 2 * p[-1] - p[-2:-n - 2:-1]]); return gaussian_filter1d(q, k, axis=0)[n:n + len(p)]
def side_(p, tail): return shapely.make_valid(shapely.Polygon(np.vstack([p, A(tail, float)])))      # even-odd, so loops change side too
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from scipy.ndimage import distance_transform_edt, map_coordinates
class Seep:
    """Ink that leaves its sources, runs `lx` mm along the rows (angle ang) and `ly` across before it is used up, and can't cross `wall` (an area).
    src: list of (points, amounts) held at that amount. at(xy) gives the amount."""
    def __init__(s, wall, src, size, ang=0., lx=60., ly=12., h=1., drift=0.):
        s.h = h; s.m = A(size) / 2; s.R = np.hypot(*size) / 2 + 4; s.u = A([np.cos(ang), np.sin(ang)]); s.v = A([-s.u[1], s.u[0]]); n = int(2 * s.R / h); s.n = n
        c = (np.arange(n) + .5) * h - s.R; X, Y = np.meshgrid(c, c); q = s.m + X[..., None] * s.u + Y[..., None] * s.v
        in_ = (q[..., 0] > -3) & (q[..., 1] > -3) & (q[..., 0] < size[0] + 3) & (q[..., 1] < size[1] + 3); w = wall.buffer(.6 * h); shapely.prepare(w); free = in_ & ~shapely.contains_xy(w, q[..., 0], q[..., 1])
        val = np.full((n, n), np.nan); near = distance_transform_edt(~free, return_distances=False, return_indices=True)
        for p, a in src:
            i = s.ij(A(p)); i = np.clip(i.round().astype(int), 0, n - 1); j = near[:, i[:, 0], i[:, 1]]; np.fmax.at(val, (j[0], j[1]), np.broadcast_to(np.asarray(a, float), len(p)))
        fix = ~np.isnan(val); id_ = np.full((n, n), -1); id_[free] = np.arange(free.sum()); N = free.sum(); I, J, V = [], [], []; D = np.ones(N)
        for ax, l, dr in ((1, lx, drift), (0, ly, 0.)):
            a = id_[:, :-1] if ax else id_[:-1]; b = id_[:, 1:] if ax else id_[1:]; ok = (a >= 0) & (b >= 0); a, b = a[ok], b[ok]; k = (l / h) ** 2; I += [a, b]; J += [b, a]; V += [np.full(len(a), -k * (1 - dr)), np.full(len(a), -k * (1 + dr))]; np.add.at(D, a, k * (1 - dr)); np.add.at(D, b, k * (1 + dr))
        M = sp.csr_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), (N, N)); f = fix[free]; M = sp.diags((~f).astype(float)) @ M + sp.diags(np.where(f, 1., D)); x = spsolve(M.tocsc(), np.where(f, np.nan_to_num(val[free]), 0.)); g = np.zeros((n, n)); g[free] = x; s.g = g[near[0], near[1]]
    def ij(s, q): d = q - s.m; return np.c_[(d @ s.v + s.R) / s.h - .5, (d @ s.u + s.R) / s.h - .5]
    def at(s, q): return map_coordinates(s.g, s.ij(A(q)).T, order=1, mode="nearest")
def bits(n):
    "0..1, every number as far as possible from its neighbours: half the rows give up first, then half of the rest."
    r = np.zeros(n); f = .5; k = np.arange(n)
    while k.any(): r += f * (k & 1); k = k >> 1; f /= 2
    return r
def give_up(box, pitch, w, c, ang, f, lo=.05, hi=1., wob=.03, seed=1, least=1., step=.3, off=0.):
    "Rows that last only while f(points) is above the row's own patience."
    r = np.random.default_rng(seed); x, y, W, H = box; m = A([x + W / 2, y + H / 2]); R = np.hypot(W, H) / 2 + pitch; u = A([np.cos(ang), np.sin(ang)]); n = A([-u[1], u[0]]); ks = np.arange(-R, R, pitch) + off; th = lo + (hi - lo) * bits(len(ks)) + r.normal(0, wob, len(ks)); t = np.arange(-R, R, step); out = []
    for k, h in zip(ks, th):
        q = m + n * k + t[:, None] * u; q = q[(q[:, 0] >= x) & (q[:, 0] <= x + W) & (q[:, 1] >= y) & (q[:, 1] <= y + H)]
        if len(q) < 2: continue
        on = np.r_[False, f(q) > max(lo * .5, h), False]; e = np.flatnonzero(np.diff(on.astype(int)))
        out += [dict(p=A([q[a], q[b - 1]]), w=w, c=c) for a, b in zip(e[::2], e[1::2]) if (b - 1 - a) * step > least]
    return out
def doubt(p, r, box, pitch, w, c, ang, m0, m1, n=16, off=0.):
    "Rows cut by a swelling line, each row by its own memory of it: calmed by m0..m1 mm, neighbours remember unlike amounts."
    m = np.linspace(m0, m1, n)[np.argsort(np.argsort(bits(n)))]; S = []; x, y, W, H = box; o = A([x + W / 2, y + H / 2]); v = A([-np.sin(ang), np.cos(ang)]); R = rows(box, pitch, w, c, ang, off); k = np.round([((s["p"][0] - o) @ v + np.hypot(W, H) / 2 + pitch - off) / pitch for s in R]).astype(int)
    for i in range(n): S += outside([s for s, j in zip(R, k) if j % n == i], body(calm(p, m[i]), r))
    return S
