"""a, Q3 (until it fails): a debt on the debt, on the debt. Third-order sigma-delta is known to run away when too much is asked; the strokes then grow without end."""
from r15_debt_lib import *
@nb.njit(cache=True)
def loop(u, n, g, x0, order):
    "u[j, i] demand from -1 to 1, one decision per column. g the gains. Pen down where +1."
    out = np.zeros((n, u.shape[1]), np.int8)
    for j in range(n):
        x = x0[j].copy()
        for i in range(u.shape[1]):
            s = 0.
            for k in range(order): s += g[k] * x[k]
            y = 1. if s >= 0 else -1.
            x[0] += u[j, i] - y
            for k in range(1, order): x[k] += x[k - 1]
            out[j, i] = y
    return out
def a03(q=1.5, pitch=1.8, g=(1., .32, .035), lo=.05, hi=.62, w=.7, x1=0.):
    box = (32, 34, 530, 352); P = rows(box, pitch, q); J, I = P.shape[:2]; t = np.linspace(0, 1, J)[:, None]
    u = np.broadcast_to(lo + (hi - lo) * t, (J, I)).copy(); x = np.zeros((J, 3)); x[:, 0] = x1 * t[:, 0]
    o = loop(u, J, A(g, float), x, 3) > 0; S = []
    for j in range(J):
        k = np.flatnonzero(np.diff(np.r_[0, o[j].astype(int), 0]))
        for a, b in zip(k[::2], k[1::2]):
            z = P[j, 0, 0]; S.append(dict(p=A([[z + a * q + w / 2 + .05, P[j, 0, 1]], [z + b * q - w / 2 - .05, P[j, 0, 1]]]), w=w, c="#100F0F"))
    n = [np.diff(np.flatnonzero(np.diff(o[j].astype(int)))).max(initial=0) * q for j in range(0, J, 14)]; print("longest runs", np.round(n))
    return S
if __name__ == "__main__":
    show("a3", a03(), boxes=[(60, 60, 120, 85), (300, 270, 120, 85)])
