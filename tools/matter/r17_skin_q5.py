"A stiff core and the skins on it. Skin k is a mix of the core's outline and a soft one; where all lie on each other it is dark."
from r17_skin_lib import *
import sys, shapely.affinity as F
def closed(pts, n=1600, soft=0.):
    q = np.vstack([pts, pts[:1]]).astype(float); d = np.linspace(0, len(q) - 1, n, endpoint=False); k = d.astype(int); p = q[k] + (d - k)[:, None] * (q[k + 1] - q[k]); return gaussian_filter1d(p, soft, axis=0, mode="wrap") if soft else p
def flat(g, w, c, ang, lap=.93, loose=0., seed=0):
    "Filled by side-by-side rows without a contour; loose: rows give up early by up to this many mm at their far end."
    r = np.random.default_rng(seed); x0, y0, x1, y1 = g.bounds; S = inside(rows((x0 - 5, y0 - 5, x1 - x0 + 10, y1 - y0 + 10), w * lap, w, c, ang), g)
    if loose:
        for s in S: 
            p = s["p"]; l = np.hypot(*(p[-1] - p[0])); u = (p[-1] - p[0]) / l; a = min(loose * r.random() ** 2, l * .4); s["p"] = A([p[0], p[-1] - u * a])
    return S
def t1():
    core = A([(150, 66), (330, 44), (346, 118), (468, 104), (482, 236), (330, 262), (336, 352), (178, 366)], float); loose = A([(110, 40), (330, 14), (400, 70), (520, 60), (566, 262), (420, 300), (380, 400), (140, 404)], float)
    a, b = closed(core), closed(loose, soft=70); C = ("#D0A215", "#DA702C", "#CE5D97", "#205EA6"); W = (3., 3., 2., 2.); cutoff = shapely.Polygon([(176, -9), (700, -9), (700, 430), (150, 430)])
    sk = [shapely.Polygon((1 - k) * closed(core, soft=60 * k) + k * b).buffer(0).intersection(cutoff) for k in (1., .7, .36, 0.)]
    hole = shapely.Polygon([(392, 138), (446, 131), (452, 196), (399, 203)]); S = []
    for i, g in enumerate(sk): S += flat(g.difference(F.translate(hole, -1.5 * (3 - i), 1.2 * (3 - i)).buffer(-7 + 4.5 * i + 0, join_style="mitre")), W[i], C[i], np.radians((8, 62, 118, 90)[i]), loose=(16, 9, 4, 0)[i], seed=i)
    S = L.crop(S, (12, 12, 570, 396)); return S, [(380, 110, 100, 100), (300, 230, 130, 120)]
def loop(*pts): q = curve(*pts, pts[0]); return shapely.Polygon(q).buffer(0)
def fan(c, n, L0, w0, a0, da, seed=0):
    "Narrow plates fanned about a point, each covering part of the last; one of them black."
    P = Pile(); g = np.random.default_rng(seed)
    for k in range(n):
        a = a0 + da * k + g.normal() * da * .12; u, m = A([np.cos(a), np.sin(a)]), A([-np.sin(a), np.cos(a)]); l = L0 * (1 + .35 * np.sin(k * .5)); w = w0 * (1 + .5 * (k % 5 == 2)); q = lambda s, t: A(c) + u * s + m * t
        b = shapely.Polygon([q(-l * .38, -w / 2), q(l * .62, -w / 2 * .72), q(l * .62, w / 2 * .72), q(-l * .38, w / 2)])
        P.put(b, flat(b, .7, K, a, .9) if k in (4, 10) else ring(b, .4, K) + ([line(res(A([q(-l * .3, w * .16), q(l * .5, w * .1)]), 1.), .3, K)] if k % 2 else []), .35)
    return P.S
def t2():
    form = shapely.Polygon(np.vstack([[(20, 24), (26, 398)], curve((26, 398), (200, 404), (330, 384), (430, 396), (540, 330), (572, 190), (530, 60), (400, 22), (250, 40), (20, 24))])).buffer(0)
    w = [loop((372, 104), (440, 78), (508, 112), (498, 190), (430, 214), (384, 176)), loop((352, 96), (430, 60), (520, 98), (528, 200), (440, 262), (372, 210), (330, 150)), loop((322, 120), (380, 44), (470, 52), (546, 110), (540, 230), (470, 306), (420, 268), (372, 236), (300, 214), (262, 150))]
    C = ("#F4A4C2", "#4385BE", "#24837B"); ang = np.radians((92, 14, 152)); S = []
    for i in range(3): S += flat(F.translate(form, (0, 1.2, -1.)[i], (0, -1., 1.4)[i]).intersection(sheet()).difference(w[i]), 1.5, C[i], ang[i], lap=1., loose=(3, 12, 22)[i], seed=i)
    S += inside(fan((436, 146), 17, 118, 11, np.radians(-62), np.radians(9.5), 3), w[0].buffer(-2.)); return L.crop(S, (10, 10, 574, 400)), [(380, 80, 110, 100), (270, 160, 130, 130)]
def t3():
    low = curve((24, 300), (90, 380), (220, 396), (330, 330), (400, 268), (500, 250), (590, 262)); top = A([(590, 96), (300, 82), (24, 30)], float); form = shapely.Polygon(np.vstack([low, top])).buffer(0)
    end = [curve((470, 60), (452, 110), (505, 160), (470, 205), (430, 280), (440, 300)), curve((418, 60), (392, 104), (356, 150), (420, 200), (404, 250), (330, 300), (336, 420)), curve((250, 40), (268, 92), (344, 130), (312, 196), (222, 230), (236, 300), (318, 330), (330, 420))]
    C = ("#F4A4C2", "#4385BE", "#24837B"); ang = np.radians((184, 100, 152)); S = []
    for i in range(3):
        cut = shapely.Polygon(np.vstack([end[i], [(0, 430), (0, 0)]])).buffer(0); S += flat(F.translate(form, (0, 1.2, -1.)[i], (0, -1., 1.4)[i]).intersection(sheet()).intersection(cut), 1.5, C[i], ang[i] + (np.pi if i == 0 else 0), lap=1., loose=(48, 0, 16)[i], seed=i)
    P = Pile(); g = np.random.default_rng(4); y = 104.
    for k, (h, x1, blk) in enumerate(((9, 552, 0), (13, 520, 0), (6, 571, 1), (20, 498, 0), (15, 560, 0), (30, 536, 0), (5, 512, 1), (17, 566, 0))):
        x0 = (300, 330, 262, 350, 290, 372, 330, 300)[k]; tilt = .045; b = shapely.Polygon([(x0, y + (x0 - 300) * tilt), (x1, y + (x1 - 300) * tilt), (x1 + 2 * (k % 3 - 1), y + h + (x1 - 300) * tilt), (x0, y + h + (x0 - 300) * tilt)]); y += h + (2.4, 2.4, 2.4, 5, 2.4, 2.4, 2.4, 0)[k]
        P.put(b, flat(b, 1., K, np.arctan(tilt), .92) if blk else ring(b, .7, K))
    S += P.S; return L.crop(S, (10, 10, 574, 400)), [(400, 90, 130, 110), (210, 180, 130, 130)]
def t4(a=-13.5, half=15.):
    low = curve((20, 292), (76, 382), (214, 400), (330, 340), (398, 286), (500, 262), (590, 250)); top = A([(590, 54), (300, 60), (20, 24)], float); form = shapely.Polygon(np.vstack([low, top])).buffer(0)
    end = [curve((420, -10), (424, 60), (462, 104), (440, 150), (486, 210), (420, 262), (430, 330)), curve((340, 20), (346, 76), (322, 130), (392, 186), (396, 240), (322, 300), (334, 430)), curve((214, 10), (232, 76), (300, 120), (268, 186), (172, 226), (186, 292), (286, 330), (300, 430))]
    C = ("#F4A4C2", "#4385BE", "#24837B"); t = np.radians(a); ang = (t, np.radians(100), np.radians(152)); S = []; u, m = A([np.cos(t), np.sin(t)]), A([-np.sin(t), np.cos(t)]); o = A([96, 296.]); q = lambda s, v: o + u * s + m * v
    bar = shapely.Polygon([q(0, -half), q(478, -half), q(478, half), q(0, half)]); g = np.random.default_rng(8)
    for i in range(3):
        cut = shapely.Polygon(np.vstack([end[i], [(0, 430), (0, -10)]])).buffer(0); k = form if i else F.translate(form, 0, 0); S += flat(F.translate(form, (0, 1.2, -1.)[i], (0, -1., 1.4)[i]).intersection(sheet()).intersection(cut).difference(bar.buffer((0, .5, .9)[i], join_style="mitre")), 1.5, C[i], ang[i], lap=1., loose=(52, 0, 14)[i], seed=i)
    pink = shapely.Polygon(np.vstack([end[0], [(0, 430), (0, -10)]])).buffer(0)
    for v in np.arange(-half + .5, half - .4, .92):
        r = shapely.LineString([q(0, v), q(478, v)]).difference(pink); r = shapely.get_parts(r)[-1]; l = r.length; k = max(0., l + 34 - 62 * g.random() ** 1.3); S.append(dict(p=A([q(478 - k, v), q(478, v)]), w=1., c=K))
    return L.crop(S, (10, 10, 574, 400)), [(400, 150, 130, 110), (90, 230, 130, 110)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(show("q5-" + n, r[0], T, *([r[2]] if len(r) > 2 else []), boxes=r[1]))
