"""Round 17, cover: ink that seeps out of a shape. Solved on a grid, then drawn as pen lifts that are owed.
    c = seep(src, run, wide, slip, T, wall, thread, m)     amount of one dye after T: carried along the rows at `run` mm (whole way), spread by `wide` mm along and `slip` across,
                                                          moving only as fast as there is dye (m > 0: a real front that stops), never into `wall`
    S = draw(P, [(field, colour, width, least stroke), ...])   each dye gets its own pen; a pen lands when enough is owed
"""
from r17_cover_lib import *
import numba as nb
from r15_debt_lib import strokes, rows as grid
@nb.njit(cache=True, fastmath=True)
def _seep(c, open_, vx, vy, dx, dy, ax, ay, m, n):
    J, I = c.shape
    for _ in range(n):
        q = np.zeros_like(c)
        for j in range(J):
            for i in range(I - 1):
                o = open_[j, i] * open_[j, i + 1]
                if o == 0: continue
                a, b = c[j, i], c[j, i + 1]; g = min(1., .5 * (a + b)) ** m if a + b > 1e-12 else 0.; v = vx[j, i] * o; f = (v * a if v > 0 else v * b) * min(1., a if v > 0 else b) ** (.5 * m) + dx * ax[j, i] * g * (a - b) * o; q[j, i] -= f; q[j, i + 1] += f
        for j in range(J - 1):
            for i in range(I):
                o = open_[j, i] * open_[j + 1, i]
                if o == 0: continue
                a, b = c[j, i], c[j + 1, i]; g = min(1., .5 * (a + b)) ** m if a + b > 1e-12 else 0.; v = vy[j, i] * o; f = (v * a if v > 0 else v * b) + dy * ay[j, i] * g * (a - b) * o; q[j, i] -= f; q[j + 1, i] += f
        c += q
    return c
def seep(src, h, run=100., wide=20., slip=3., wall=None, thread=None, m=1., drop=0.):
    "src [j, i] on square cells of h mm. thread: how fast each row runs (about 1). wall: True where nothing passes."
    J, I = src.shape; v = np.broadcast_to(np.ones(J) if thread is None else thread, (J,))[:, None] * np.ones((1, I)) if np.ndim(thread) < 2 else thread
    n = int(max(run * max(1., float(v.max())) / h / .4, wide ** 2 * max(1., float(v.max())) / 2 / h ** 2 / .18, 8)); o = np.ones((J, I)) if wall is None else 1. - np.asarray(wall, float)
    return _seep(src.astype(float).copy(), o, v * run / h / n, np.full((J, I), drop / h / n), wide ** 2 / 2 / h ** 2 / n, slip ** 2 / 2 / h ** 2 / n, np.maximum(v, 0), np.ones((J, I)), float(m), n)
@nb.njit(cache=True)
def _down(D, may, h, cap, e0, ds, long_):
    "One pen over its rows: down while something is owed. The least stroke grows with the amount: long where it is thick, dots where it is thin."
    J, I = D.shape; out = np.zeros((J, I), np.bool_)
    for j in range(J):
        e = e0[j]; on = False
        for i in range(I):
            d = D[j, i]; e = min(e + d * ds, 12.); need = h * (1 + long_ * d)
            if on and (e <= 0 or not may[j, i]): on = False
            elif not on and e > need and d > .012 and may[j, i]: on = True; e -= cap
            if on: e -= ds; out[j, i] = True
    return out
def down(D, may, w, h, seed=0, loose=1., long_=2.): return _down(np.clip(D, 0, 1.02), may, h, .8 * w, np.random.default_rng(seed).uniform(0, 1, len(D)) * h * loose + (99 if loose == 0 else 0), .1, long_)
def at(f, P, o, h):
    from scipy.ndimage import map_coordinates
    return map_coordinates(f, [(P[..., 1] - o[1]) / h - .5, (P[..., 0] - o[0]) / h - .5], order=1, mode="nearest")
def cells(o, W, H, h): x, y = np.arange(o[0] + h / 2, o[0] + W, h), np.arange(o[1] + h / 2, o[1] + H, h); return np.meshgrid(x, y)
def has(g, X, Y): return shapely.contains_xy(g, X, Y)
def threads(J, seed, how=.35, soft=1.2, slow=14.):
    "Uneven cloth: every row runs at its own speed, and neighbours a little alike."
    r = np.random.default_rng(seed); a, b = gaussian_filter1d(r.normal(size=J), soft), gaussian_filter1d(r.normal(size=J), slow); return np.clip(1 + how * (.6 * a / a.std() + .7 * b / b.std()), .12, 2.4)
