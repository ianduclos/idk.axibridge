"""Black is moved, not added. It leaves a hard hole, goes through a neck at the edge of its block, and the same strands spread on the other side until they are only lines."""
from r17_rib_kit import *
rng = np.random.default_rng(8); H = .7; PALE = "#C3B5DE"; E = 268.; W = 3.
P, r, _ = limb([(70, 262, 20), (90, 252, 44), (134, 220, 58), (200, 162, 33), (250, 128, 13), (276, 122, 11), (312, 124, 16), (372, 142, 44), (430, 196, 80), (450, 280, 96), (436, 360, 84), (400, 430, 54), (380, 460, 36)])
t = np.gradient(P, axis=0); t /= np.hypot(*t.T)[:, None]; N = np.c_[-t[:, 1], t[:, 0]]; s = along(P); e = np.argmax(P[:, 0] >= E)
hole = body(P[: e + 30], r[: e + 30]).union(shapely.Point(P[0]).buffer(r[0])); hole = smooth(hole, 6).intersection(shapely.box(0, 0, E + .4, 420))
S = []
for x0, x1, y0, y1, c in [(10, E, 9, 366, INK), (E + .4, 520, 9, 411, PALE)]:
    X = np.arange(x1 - W / 2, x0 + 1, -W * 1.04) if c == INK else x0 + W / 2 + np.cumsum(np.r_[0, W * (1.035 + .55 * np.linspace(0, 1, 78) ** 7)]); q = [seg(0, x, y0 + 1.5, y1 - 1.5, W, c) for x in X]; S += [k for k in outside(q, hole) if np.ptp(k["p"][:, 1]) > 6] if c == INK else q
n = 190; K = np.linspace(-1, 1, n); jump = np.zeros(n); i = 0
while i < n: m = int(rng.integers(2, 11)); jump[i:i + m] = rng.uniform(.2, 1) * (np.arange(m) / m)[:n - i]; i += m
paths = []
for i, k in enumerate(K):
    a = np.argmax(P[:, 0] >= E); g = 1 + 1.9 * ease((s - s[a]) / 190); q = 1 - 2 * ((1 - k) / 2) ** g; p = P + N * (r * q)[:, None]; a = np.argmax(p[:, 0] >= E + .3)
    o = (1 - k) / 2; L_ = np.interp(o, [0, .12, .5, .85, 1], [290, 322, 330, 290, 236]) * (1 - .34 * jump[i] * ease(o / .25)) * (1 + rng.normal(0, .02)); z = min(len(p) - 1, a + int(L_ / .4)); p = res(p[a:], .4); z -= a; a = 0
    paths.append(p[a:z])
from scipy.spatial import cKDTree
order = [n - 1, 0] + [i for st in (8, 4, 2, 1) for i in range(n - 1, 0, -st)]; seen = set(); laid = []; total = 0
for i in order:                                    # a strand is only drawn where there is room for it
    if i in seen: continue
    seen.add(i); p = paths[i]; ok = cKDTree(np.vstack(laid)).query(p)[0] > .355 if laid else np.ones(len(p), bool)
    ok = gaussian_filter1d(ok.astype(float), 6) > .5; e_ = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
    for a, z in zip(e_[::2], e_[1::2]):
        if z - a > 20: S.append(line(p[a:z], H, INK)); laid.append(p[a:z]); total += along(p[a:z])[-1] * H
print("hole", round(hole.area), "mm2, ink moved", round(total), "mm2")
S = L.crop(S, (9, 9, 576, 402))
if sys.argv[1] == 'save': L.save('a04-black-moved-not-added', S, 'A limb is missing from the black; the same amount of black goes through a neck at the edge and opens on the lilac until it is only lines.', T)
else: show(sys.argv[1], S, T, boxes=[(215, 90, 120, 80), (340, 210, 120, 90)])
