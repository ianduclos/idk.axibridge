"""Does PEGS do what it says? Known stretch factors, there and back, and a dumb independent simulation."""
import numpy as np, sys
from r13_open_pegs import *
from shapely.geometry import LineString, Polygon, Point
F = (-50, -50, 60, 50)
def word(n, w, reps, inside, row=None):
    p0 = np.c_[np.arange(n) * 3., np.random.default_rng(0).normal(0, .02, n)]; P = Pegs(p0, F); P.loop(inside); slots = list(range(n)); h = [P.total()]; p = p0.copy(); hist = []
    for _ in range(reps):
        for g in w:
            i, j = slots[abs(g) - 1], slots[abs(g)]; st = half(p, i, j, np.sign(g)); hist += [p] + st[:-1]; P.path(st); p = st[-1]; slots[abs(g) - 1], slots[abs(g)] = j, i
        h.append(P.total())
    return P, h, hist
print("figure eight, 3 pegs: expect 2.618034 (Nitz 1918):", end=" "); P, h, _ = word(3, [1, -2], 14, {0, 1}); print(h[-1] / h[-2], h[:6])
print("two half-steps doubled: expect 5.828427 (Robinson & Deiter 1908):", end=" "); P, h, _ = word(3, [1, 1, -2, -2], 9, {0, 1}); print(h[-1] / h[-2])
print("all one way: expect no exponential growth:", end=" "); P, h, _ = word(3, [1, 2], 12, {0, 1}); print(h)
print("4 rods, s1 s3 s2^-1: expect 3.732051 = 2+sqrt3:", end=" "); P, h, _ = word(4, [1, 3, -2], 10, {0, 1}); print(h[-1] / h[-2])
# there and back
r = np.random.default_rng(3); n = 14; q = r.uniform(0, 100, (n, 2)); P = Pegs(q, (-60, -60, 160, 160)); near = list(P.edges()); g = {next(a for a, b in near if b < n)}
for a, b in near:
    if (a in g) != (b in g) and max(a, b) < n and len(g) < 6: g |= {a, b}
P.loop(g); e0 = {k: list(v) for k, v in P.w.items()}; steps = [q]
for _ in range(25): steps.append(100 - np.abs(100 - np.abs(steps[-1] + r.normal(0, 14, (n, 2)))))
P.path(steps[1:]); print("wandered: crossings", P.total(), "flips", P.flips, "upside-down triangles", P.bad(), end=" "); 
way, W = P.trace(); print("one closed line:", len(way) == 1); L = lay(P, .001, .05, 4000); out = L[0][1]
poly = LineString(out); print("never crosses itself:", poly.is_simple, end=" "); g2 = Polygon(out); print("pegs inside before/after:", sorted(g), [i for i in range(n) if g2.contains(Point(P.p[i]))])
P.path(steps[-2::-1]); print("back again: crossings", P.total(), "was", sum(sum(v) for v in e0.values())); print("same pegs, edge 0-1.. weights equal on shared edges:", all(P.w[k] == e0[k] for k in P.w if k in e0))
# independent: an elastic made of many little points pushed by the pegs, small steps
def push(steps, inside_poly, rad=.45, sub=60):
    c = np.vstack([inside_poly, inside_poly[:1]])
    p = steps[0]
    for q in steps[1:]:
        for t in np.linspace(0, 1, sub + 1)[1:]:
            z = p + (q - p) * t; z0 = p + (q - p) * (t - 1 / sub); v = z - z0
            d = c[:, None] - z0[None]; r2 = (d ** 2).sum(2); w = np.clip(1.6 - np.sqrt(r2) / rad / 1.0, 0, 1); w = np.where(np.sqrt(r2) < rad * .6, 1, w); c = c + (w[..., None] * v[None]).sum(1)
            g = np.hypot(*np.diff(c, axis=0).T); i = np.flatnonzero(g > .06); c = np.insert(c, i + 1, (c[i] + c[i + 1]) / 2, axis=0)   # only add points: resampling would shorten the line through a resting peg
        p = q
    return c
def tight(c, P):
    "Which edges the fine line crosses, in order, with every there-and-straight-back taken out: the tight word."
    from collections import Counter
    X = []
    for (i, j) in P.w:
        a, b = P.p[i], P.p[j]; g = (b[0] - a[0]) * (c[:, 1] - a[1]) - (b[1] - a[1]) * (c[:, 0] - a[0]); u = ((c - a) @ (b - a)) / ((b - a) @ (b - a)); k = np.flatnonzero((g[:-1] > 0) != (g[1:] > 0)); f = g[k] / (g[k] - g[k + 1]); v = u[k] + f * (u[k + 1] - u[k])
        X += [(x + y, (int(i), int(j))) for x, y, z in zip(k, f, v) if 0 < z < 1]
    st = []
    for _, e in sorted(X):
        if st and st[-1] == e: st.pop()
        else: st.append(e)
    while len(st) > 1 and st[0] == st[-1]: st = st[1:-1]
    return Counter(st)
P, h, hist = word(3, [1, -2], 3, {0, 1}); hist.append(P.p[:3]); p0 = hist[0]
start = np.array(LineString(p0[:2]).buffer(.9).exterior.coords); c = push(hist, start); T = tight(c, P); print("a dumb elastic pushed about by 3 figure eights: points", len(c), "| same crossings on every edge as the exact numbers:", all(T.get((int(e[0]), int(e[1])), 0) == P.w[e][0] for e in P.w), dict(T))
