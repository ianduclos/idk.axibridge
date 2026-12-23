"""lift(S, limit): the pen comes up wherever its own ink already lies `limit` deep. Fast."""
from r17_lib import *
import numba as nb
@nb.njit(cache=True)
def _lift(P, O, R, limit, H, W, cell):
    N = np.zeros((H, W), np.int16); on = np.ones(len(P), np.bool_); last = np.full((H, W), -1, np.int32)
    for k in range(len(O) - 1):
        a, b = O[k], O[k + 1]; r = R[k]
        for i in range(a, b):
            c, d = int(P[i, 1] / cell), int(P[i, 0] / cell); on[i] = N[c, d] < limit
        for i in range(a, b):
            if not on[i]: continue
            c, d = int(P[i, 1] / cell), int(P[i, 0] / cell); m = int(np.ceil(r / cell))
            for u in range(-m, m + 1):
                for v in range(-m, m + 1):
                    if (u * u + v * v) * cell * cell > r * r or c + u < 0 or d + v < 0 or c + u >= H or d + v >= W: continue
                    # one stroke counts once on a spot, unless it comes back much later
                    if last[c + u, d + v] < a or i - last[c + u, d + v] > 12: N[c + u, d + v] += 1
                    last[c + u, d + v] = i
    return on
def lift(S, limit=2, cell=.125, step=.15, least=1.5):
    Q = [res(s["p"], step) for s in S]; O = np.r_[0, np.cumsum([len(q) for q in Q])]; on = _lift(np.vstack(Q), O, A([s["w"] / 2 for s in S]), limit, int(600 / cell), int(600 / cell), cell); out = []
    for s, q, a in zip(S, Q, O[:-1]):
        m = gaussian_filter1d(on[a:a + len(q)].astype(float), 2, mode="nearest") > .5; e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0]))
        out += [{**s, "p": shapely.get_coordinates(shapely.simplify(shapely.LineString(q[i:j]), .015))} for i, j in zip(e[::2], e[1::2]) if (j - i) * step > least]
    return out
