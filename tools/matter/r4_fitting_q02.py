"""q02: one hide, its lines of tightness, pairs cut out of it tight to toe and stood up beside it. No line is drawn twice."""
from r4_fitting_lib import *
from skimage.measure import find_contours
r = np.random.default_rng(12); HX, HY = 175, 250
back = lambda y: HX + 14 * np.sin(y / 95 + .6) + 5 * np.sin(y / 31)
def psi(x, y):
    u = np.abs(x - back(y)); return y - .58 * u + .0012 * u ** 2 * np.sin((y - 250) / 130) * 1.6 + 7 * np.sin(u / 40 + y / 70) + 3 * np.sin(u / 13 - y / 23) * (u / 170)      # out from the backbone at about sixty degrees, looser and wavier to the belly
g, res = 1.0, 1.0; X, Y = np.meshgrid(np.arange(-20, 380, g), np.arange(-40, 560, g)); Z = psi(X, Y)
lv = [np.c_[c[:, 1] * g - 20, c[:, 0] * g - 40] for v in np.arange(Z.min(), Z.max(), 3.1) for c in find_contours(Z, v)]
a = np.linspace(0, 2 * np.pi, 300, endpoint=False); q = 1 + .10 * np.cos(4 * a + .7) + .05 * np.cos(7 * a) + .13 * np.exp(-((a - 1.1) / .16) ** 2) + .16 * np.exp(-((a - 2.1) / .14) ** 2) + .12 * np.exp(-((a - 4.1) / .15) ** 2) + .15 * np.exp(-((a - 5.2) / .17) ** 2)
hide = Polygon(np.c_[HX + 145 * q * np.cos(a), HY + 208 * q * np.sin(a)]).buffer(0)
flaws = [Point(HX - 70, 330).buffer(9), Point(HX + 82, 190).buffer(6), Point(HX + 20, 400).buffer(4)]; hide = hide.difference(unary_union([affinity.scale(f, 1, .5) for f in flaws]))
def ang(x, y):
    e = .5; gx, gy = (psi(x + e, y) - psi(x - e, y)), (psi(x, y + e) - psi(x, y - e)); d = np.array([-gy, gx]); d = d if d[0] * (x - back(y)) > 0 else -d; return math.atan2(d[1], d[0])      # outward along the lines
def axis(g):
    P = np.vstack(rings(g)); c = P - P.mean(0); w, V = np.linalg.eigh(c.T @ c); return math.atan2(V[1, 1], V[0, 1])
t = things(); pick = [4, 13, 16, 22, 46, 53, 63, 77, 19, 58, 9, 66]; free = hide.buffer(-2); cut = []
for n, i in enumerate(pick):
    k = float(np.linspace(1.05, .5, len(pick))[n]); g0 = affinity.rotate(affinity.scale(t[i]["poly"], k, k, origin=(0, 0)), -axis(t[i]["poly"]), origin=(0, 0), use_radians=True).buffer(0)
    pair = []
    for side in (-1, 1):
        best = None; shapely.prepare(free); gm = g0 if side > 0 else affinity.scale(g0, 1, -1, origin=(0, 0))
        for _ in range(6000):
            x, y = r.uniform(20, 330), r.uniform(20, 480)
            if (x - back(y)) * side < 6: continue
            h = ang(x, y) + r.normal() * .05; z = put(gm, x, y, h)
            if not free.contains(z): continue
            s = z.buffer(4).difference(free).area / z.length + .001 * (240 - abs(y - 250))      # touching what is already gone
            if best is None or s > best[0]: best = (s, x, y, h, z)
        if best: pair.append((side, gm, best)); free = free.difference(best[4].buffer(1.2))
    print(i, round(k, 2), len(pair), flush=True); cut.append((i, pair))
gone = unary_union([b[4] for _, p in cut for _, _, b in p]); o = []; skel = hide.difference(gone)
o += [dict(p=q, w=.32) for l in lv for q in clip(l, skel) if len(q) > 2] + [dict(p=c, w=.45) for c in rings(hide)]
# the pairs stood up, toe down, mirrored as shoes are
x, y0 = 410., [235, 455]; row = 0; xr = [418., 470.]
for n, (i, pair) in enumerate(cut):
    row = n % 2; pos = []; wd = 0
    for side, gm, b in pair:
        _, bx, by, h, z = b; rr = lambda p: (np.asarray(p) - [bx, by]) @ rot(-h).T @ rot(np.pi / 2).T; m = np.vstack([rr(c) for c in rings(z)]); L = [rr(q) for l in lv for q in clip(l, z) if len(q) > 2]; pos.append((m, [rr(c) for c in rings(z)], L))
    for m, R, L in pos:
        d = np.array([xr[row] - m[:, 0].min(), y0[row] - m[:, 1].max()]); o += [dict(p=c + d, w=.45) for c in R] + [dict(p=q + d, w=.32) for q in L]; xr[row] += np.ptp(m[:, 0]) + 2.5
    xr[row] += 16
print(xr, "left on the hide", round(skel.area / hide.area, 2)); size = (int(max(xr)) + 20, 500)
save(T, "q02-hide-and-pairs", o, size, 12, dict(pick=pick), px=3200)
