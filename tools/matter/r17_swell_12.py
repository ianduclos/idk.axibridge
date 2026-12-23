"A line that swells in depth: how many rows notice it."
from r17_swell_lib import *
import sys
def runs(m): m = np.r_[False, m, False].astype(int); d = np.diff(m); return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))
def notice(p, r, depth, R, n=16):
    "row j stops at the line only where depth is above j's own threshold"
    b = bits(n) + .5 / n; S = []
    for j in range(n):
        g = [body(p[a:z], r[a:z]) for a, z in runs(depth > b[j]) if z - a > 4]; S += outside(R[j::n], unary_union(g)) if g else R[j::n]
    return S
if __name__ == "__main__":
    size = L.A2; p = silk(fit([hand("dance_fluidity", 3, 1.3, (0, 0, 100, 100))[0]], (30, -50, 560, 540), 1.2)[0], 4); s = np.linspace(0, 1, len(p)); print(p[0], p[-1])
    r = swell(calm(p, 8), 3, 30, "run", 40, 0); d = PchipInterpolator([0, .12, .3, .5, .72, .88, 1], [0, .05, .35, 1.1, 1.1, .3, .0])(s)
    S = notice(p, r, d, rows((11, 11, 572, 398), 1.4, 1., "#205EA6", .32)); show("q12a", S, T, size, [(60, 200, 90, 90), (300, 200, 90, 90)])
