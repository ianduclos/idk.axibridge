"""Two rubbings on one spot. Under the paper first a broken plate, its pieces tilted; then, instead of it, a bent wire. Two pens."""
from r17_rib_kit import *
from shapely.ops import split
from shapely import affinity
rng = np.random.default_rng(21)
def noise(n, mm, amp): return gaussian_filter1d(rng.normal(size=n), mm / .3) * amp * np.sqrt(2 * np.sqrt(np.pi) * mm / .3)
def rub(relief, c, w_, h, angle, force, pen, colour, step, bow, seed, rough=.07, edge=.45):
    global rng; rng = np.random.default_rng(seed); u = A([np.cos(angle), np.sin(angle)]); n = A([-u[1], u[0]]); y = -h / 2; l = r = 0.; out = []; heavy = noise(1200, 14, .06)
    k = 0
    while y < h / 2:
        v = 2 * y / h; l += .3 * (rng.normal(0, 8) - l); r += .3 * (rng.normal(0, 12) - r); half = w_ / 2 * (1 - abs(v) ** 4) ** .5; a, z = -half + l, half + r; y += step * rng.uniform(.88, 1.14); k += 1
        if z - a < 15: continue
        x = np.arange(a, z, .3); p = c + x[:, None] * u + (y + bow * (2 * x / w_) ** 2 + np.cumsum(rng.normal(0, .008, len(x))))[:, None] * n; t = (x - a) / (z - a)
        P = force * (edge + (1 - edge) * np.sin(np.pi * t) ** .7) * (1 - .4 * v * v) + heavy[k]; on = relief(p) + noise(len(x), 1.6, rough) + rng.normal(0, .035) > 1 - P; e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
        for i, j in zip(e[::2], e[1::2]):
            if (j - i) * .3 > 2.6: out.append(line(p[i:j], pen, colour))
    return out
# the plate, broken by a blow in one corner; rubbed once as it lies, once more after the pieces have slid and settled otherwise
plate = affinity.rotate(shapely.box(40, 36, 520, 392), -7); hit = A([398, 128]); cuts = []
for a in (.1, .95, 1.75, 2.35, 2.95, 3.9, 5.1):
    ray = [hit]
    for q in range(12): a += rng.normal(0, .075); ray.append(ray[-1] + 48 * A([np.cos(a), np.sin(a)]))
    cuts.append(np.vstack(ray))
cuts.append(np.vstack([cuts[2][3], cuts[3][3] + [4, 6], cuts[4][3]])); cuts.append(np.vstack([cuts[0][1], cuts[1][1] , cuts[2][1]])); cuts.append(np.vstack([cuts[4][5], cuts[3][6]]))
pieces = [g for g in shapely.get_parts(plate.difference(unary_union([shapely.LineString(c) for c in cuts]).buffer(.45))) if g.area > 40]
def settle(slide, turn, tilt, gone=()):
    out = []
    for i, g in enumerate(pieces):
        c = A(g.centroid.coords[0]); d = c - hit; h = max(1, np.hypot(*d)); g = affinity.rotate(affinity.translate(g, *(d / h * slide * rng.uniform(.5, 1.5) * (1 if h > 60 else .5) + A([-.35, .5]) * slide * rng.random())), rng.normal(0, turn)); shapely.prepare(g)
        size = np.sqrt(g.area); 
        if i not in gone: out.append((g, A(g.centroid.coords[0]), rng.uniform(0, 2 * np.pi), tilt * rng.uniform(.5, 1.3) / size, rng.uniform(.5, .74)))
    def z(p):
        q = shapely.points(p); z = np.full(len(p), -.3)
        for g, c, a, s, h in out: m = shapely.contains(g, q); z[m] = np.maximum(z[m], np.clip(h + s * ((p[m] - c) @ A([np.cos(a), np.sin(a)])), 0, 1.05))
        return z
    return z
big = np.argsort([-g.area for g in pieces]); ONE = settle(1.5, .3, .5); TWO = settle(15, 2.6, .62, gone=(big[2],))
S = rub(ONE, A([292, 204]), 600, 400, -.16, .66, 1., sys.argv[2] if len(sys.argv) > 2 else "#F0A36F", 1.08, 12, 2)
S += rub(TWO, A([280, 214]), 600, 420, .62, .64, 1., sys.argv[3] if len(sys.argv) > 3 else "#7FAEC0", 1.08, 9, 3)
S = L.crop(S, (9, 9, 576, 402))
if sys.argv[1] == 'save': L.save('b01-the-same-plate-a-moment-later', S, 'A broken plate was rubbed through the paper in orange; its pieces slid and settled; it was rubbed again in blue. One piece was gone the second time. The third shape is where both agree.', T)
else: show(sys.argv[1], S, T, boxes=[(330, 80, 120, 90), (200, 240, 120, 90)])
