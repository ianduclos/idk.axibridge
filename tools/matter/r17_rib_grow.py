"""Strokes that grow one by one along a direction field, as long as the matter wants ink there, and stop when it doesn't.
    grow(G, want, angle, pen, colour, seed, long)      want: coverage asked for, 0..1.5, a grid. angle: radians, a grid."""
from r17_rib_rub import *
import numba as nb
@nb.njit(cache=True)
def _grow(want, ca, sa, d, w, sy, sx, L_, keep, turnnoise):
    H, W = want.shape; occ = np.zeros((H, W), np.float32); R = w / 2 / d; n = int(np.ceil(R)); off = [(j, i) for j in range(-n, n + 1) for i in range(-n, n + 1) if j * j + i * i <= R * R + .3]; P = []; buf = np.empty((4000, 2), np.float32)
    for k in range(len(sy)):
        y0, x0 = sy[k], sx[k]; a, b = int(y0), int(x0)
        if want[a, b] <= .05 or occ[a, b] >= want[a, b]: continue
        lo = 2000; hi = 2000
        for s in (1., -1.):
            y, x = y0, x0; t = 0.; px, py = ca[a, b] * s, sa[a, b] * s; miss = 0; wob = turnnoise[k]
            while t < L_[k] / 2:
                i, j = int(y), int(x)
                if i < 1 or j < 1 or i >= H - 1 or j >= W - 1: break
                g = want[i, j]
                if g < .08 or occ[i, j] >= g + .12: miss += 1
                else: miss = 0
                if miss > 3: break
                if s > 0: buf[hi] = (y, x); hi += 1
                else: lo -= 1; buf[lo] = (y, x)
                cx, cy = ca[i, j], sa[i, j]
                if cx * px + cy * py < 0: cx, cy = -cx, -cy
                cx, cy = cx - wob * cy, cy + wob * cx; px, py = .6 * px + .4 * cx, .6 * py + .4 * cy; q = np.sqrt(px * px + py * py) + 1e-9; px /= q; py /= q
                x += px * 1.; y += py * 1.; t += d
        if (hi - lo) * d < keep: continue
        ly, lx = -99, -99
        for z in range(lo, hi):
            i, j = int(buf[z, 0]), int(buf[z, 1])
            if i == ly and j == lx: continue
            ly, lx = i, j
            for (u, v) in off:
                if 0 <= i + u < H and 0 <= j + v < W: occ[i + u, j + v] += 1. / max(1., 2 * R)
        P.append(buf[lo:hi].copy())
    return P
def grow(G, want, angle, pen, c, seed, long=(5, 40), keep=2., tries=8., wob=.05):
    r = np.random.default_rng(seed); area = G.W * G.H; mean = float(np.clip(want, 0, 1).mean()); n = int(tries * area * mean / (pen * np.mean(long))) + 100; w = np.clip(want, 0, None).ravel(); cdf = np.cumsum(w); k = np.searchsorted(cdf, r.random(n) * cdf[-1]); k = np.minimum(k, len(w) - 1); sy, sx = np.divmod(k, G.n[1]); L_ = long[0] + (long[1] - long[0]) * r.beta(1.1, 2.4, n)
    q = _grow(want.astype(np.float32), np.cos(angle).astype(np.float32), np.sin(angle).astype(np.float32), G.d, pen, sy + r.random(n) * .99, sx + r.random(n) * .99, L_, keep, r.normal(0, wob, n))
    return [dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(gaussian_filter1d(p[:, ::-1].astype(float), 1.5, axis=0) * G.d), .02)), w=pen, c=c) for p in q if len(p) > 3]
def kneaded(G, base, seed, folds):
    "Straight grain, pushed about like dough: matter slides past itself, folds and pinches, never closes into an eye. -> across-coordinate, direction, squeeze"
    X, Y = G.x.copy(), G.y.copy()
    for k, (mm, amp) in enumerate(folds):
        q = gaussian_filter(G.smooth(mm, seed + k), mm * .16 / G.d, truncate=3); q = (q - q.mean()) / q.std(); gy, gx = np.gradient(q, G.d); U, V = gy * amp * mm * .5, -gx * amp * mm * .5; n = 6
        for _ in range(n): c = [Y / G.d, X / G.d]; X, Y = X + map_coordinates(U, c, order=1, mode="nearest") / n, Y + map_coordinates(V, c, order=1, mode="nearest") / n
    v = -X * np.sin(base) + Y * np.cos(base); gy, gx = np.gradient(gaussian_filter(v, 5), G.d); return v, np.arctan2(gx, -gy), np.hypot(gx, gy)
def turn(a, b, w):
    "Mix two directions (lines, not arrows) by weight w."
    c, s = np.cos(2 * a) * (1 - w) + np.cos(2 * b) * w, np.sin(2 * a) * (1 - w) + np.sin(2 * b) * w; return np.arctan2(s, c) / 2
