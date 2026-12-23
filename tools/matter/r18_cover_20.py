"A ball rolling in trays: arcs, bounces, four throws nearly alike."
from r18_cover_14 import *
from r18_cover_8 import crowded, CNT
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
import numba as nb
@nb.njit(cache=True)
def roll(D, gx, gy, h, x, y, a, bend, n, st, loss):
    "D = distance to the rim (mm, positive inside). Returns the path; the bend tightens slowly as the ball slows."
    P = np.empty((n, 2)); J, I = D.shape
    for k in range(n):
        P[k, 0] = x; P[k, 1] = y; a += st * bend * (1 + loss * k / n); X = x + st * np.cos(a); Y = y + st * np.sin(a); j = min(max(int(Y / h), 0), J - 1); i = min(max(int(X / h), 0), I - 1)
        if D[j, i] <= 0:
            j = min(max(int(y / h), 0), J - 1); i = min(max(int(x / h), 0), I - 1); u, v = gx[j, i], gy[j, i]; m = np.hypot(u, v) + 1e-9; u /= m; v /= m; c, s = np.cos(a), np.sin(a); d = c * u + s * v
            if d < 0: c -= 2 * d * u; s -= 2 * d * v
            else: c, s = u, v
            a = np.arctan2(s, c); X = x + st * c; Y = y + st * s
            j = min(max(int(Y / h), 0), J - 1); i = min(max(int(X / h), 0), I - 1)
            if D[j, i] <= 0: X = x + .8 * u; Y = y + .8 * v
        x, y = X, Y
    return P
TR = [(2293, 390, 24, (160, 160), 1, (1.3, 30.)), (2300, 330, 160, (300, 318), -1, (.4, 24.)), (2533, 330, -112, (470, 140), 1, (2.0, 26.)), (2576, 230, 200, (506, 344), -1, (2.4, 13.)), (2465, 190, 60, (70, 352), 1, (.9, 6.))]
RAD = (78., 45., 25., 12.)                                              # how tightly each throw curls, mm
def a(size=(594, 420), PENS=(("#D9A77F", .7), ("#8AA08A", .7), ("#6E4468", .5), ("#23495A", .4)), long=1.0, most=7):
    M = Mat(size, 10.); S = []; CNT[:] = 0; box_ = rect(10, 10, 584, 410); lifts = 0; taken = None
    for q, (sd, sz, dg, at, bend, (a0, metres)) in enumerate(TR):
        g = cut(sd, sz, dg, at).intersection(box_); g = g if taken is None else g.difference(taken.buffer(2.2)); g = max(shapely.get_parts(g), key=lambda e: e.area); taken = g if taken is None else taken.union(g); shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y)
        D = (_edt(on) - _edt(~on)) * H - .6; gy, gx = np.gradient(_gf0(D, 1.5)); d_ = D.copy(); j, i = np.unravel_index(d_.argmax(), D.shape); x0, y0 = M.x[j, i], M.y[j, i]; rim = np.argwhere(np.abs(D - 1.5) < .4)
        for p, (c, w) in enumerate(PENS):
            r_ = np.random.default_rng(10 * q + p); jj, ii = rim[r_.integers(len(rim))]; x0, y0 = M.x[jj, ii], M.y[jj, ii]; a0 = np.arctan2(gy[jj, ii], gx[jj, ii]) + r_.uniform(-.5, .5); n = int(metres * long * (.8, 1., 1.05, .95)[p] * 1000 / .5); P = roll(D, gx, gy, H, x0, y0, a0, bend / (RAD[p] * (sz / 330) ** .6), n, .5, .35); L_ = 60; run = []                                                    # the pen lifts only where the paper has had enough
            for k in range(0, n - L_, L_):
                seg = P[k:k + L_ + 1]
                if crowded(seg, w, most): 
                    if len(run) > 1: S.append(dict(p=np.vstack(run), w=w, c=c))
                    run = []
                else: run.append(seg[:-1] if len(run) else seg[:-1])
            if len(run): S.append(dict(p=np.vstack(run), w=w, c=c))
    return S, size
if __name__ == "__main__" and "h" in sys.argv: S, z = a(); print(len(S), "lines"); look("20a", S, z, [(120, 120), (380, 100), (270, 290)])
