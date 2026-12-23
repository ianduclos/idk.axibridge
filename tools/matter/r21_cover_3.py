"""d04. The mould of r19 b01 damp (its growth: from a few spores, faster along damp edges, a ring for every dry day, a stop where the paper is dry, death in the oldest middle), in dabs, quieter, on other papers.
python r21_cover_3.py plan | L key seed | keep"""
from r20_cover_forms import *
from r20_cover_forms import _gf0, _edt, _g1
from r18_cover_10 import grow
from r21_cover_1 import look11, T11
WK = L18.OUT / T11 / "work"; Lz, St = (594, 420), (420, 594)
LAY = {
 "p": (Lz, [cad((304, -20, 0), (620, -20, 0), (620, 440, 0), (428, 440, -.13), (354, 216, -.12)), cad((-20, -20, 0), (262, -20, -.12), (342, 208, .11), (-20, 150, 0)), cad((-20, 178, -.06), (338, 226, -.17), (236, 440, 0), (-20, 440, 0)), cad((318, 372, .24), (356, 356, -.16), (340, 404, -.1))], [(396, 176, 0), (60, 70, 30), (268, 262, 22), (336, 378, 40), (560, 330, 62)]),
 "q": (Lz, [cad((-20, -20, 0), (356, -20, -.14), (300, 236, .16), (-20, 262, 0)), cad((392, 24, -.12), (620, 70, 0), (620, 300, .05), (310, 242, -.16)), cad((-20, 292, -.08), (304, 252, -.05), (420, 440, 0), (-20, 440, 0)), cad((470, 330, .2), (556, 322, -.13), (520, 404, -.17))], [(196, 120, 0), (346, 232, 34), (330, 330, 40), (530, 340, 34), (40, 420, 52)]),
 "r": (St, [cad((-20, -20, 0), (232, -20, .14), (250, 236, -.13), (-20, 372, 0)), cad((266, -20, -.12), (440, -20, 0), (440, 330, -.09), (258, 244, .04)), cad((254, 256, -.12), (440, 366, 0), (440, 610, 0), (300, 610, .06)), cad((-20, 402, -.1), (246, 262, -.1), (268, 610, 0), (-20, 610, 0)), ], [(150, 160, 0), (300, 226, 20), (330, 420, 34), (90, 560, 44), (246, 290, 26)]),
}
def field(key, sd, stop=96.):
    size, P, seeds = LAY[key]; M = Mat(size, 10.); own = np.zeros(M.x.shape, int)
    for q, g in enumerate(P): shapely.prepare(g); own = np.where(shapely.contains_xy(g, M.x, M.y) & (own == 0), q + 1, own)
    on = own > 0; de = np.min([np.where(own == q, _edt(np.pad(own == q, 30, mode="edge"))[30:-30, 30:-30] * H, 1e3) for q in range(1, len(P) + 1)], 0); de = np.where(on, de, 0); wet = M.fract(150, sd, 2); wet = (wet - wet[on].mean()) / wet[on].std(); lobes = M.fract(17, sd + 3, 3); dry = sig((wet + .25 * M.fract(40, sd + 9, 3) + .7) / .1)
    v = .8 * np.exp(.5 * wet + .42 * lobes + .95 * np.exp(-(de / 7) ** 2)); v = np.where(_edt(~on) * H < .6, v * (.1 + .9 * dry), .004); r = np.random.default_rng(sd); j, i = np.nonzero(on & (de > 4) & (dry > .5) & (M.on > 0)); k = r.permutation(len(j))[:9]; s = list(seeds) + [(i[q] * H, j[q] * H, stop - 4 - 16 * r.random()) for q in k]
    t, c = grow(M, s, v); return size, M, own, on, de, np.where(on, t, 999), c, stop
def a(key, sd, PENS=(("#E2DDC6", 3.), ("#B9B1CF", 2.), ("#86A595", 1.5), ("#4B6A72", .7))):
    size, M, own, on, de, t, c, stop = field(key, sd); age = stop - t; gy, gx = np.gradient(_gf0(np.minimum(t, stop + 60), 2)); out = np.arctan2(gy, gx); fine, mid, big = M.fract(7, 31, 3), M.fract(26, 33, 3), M.fract(90, 35, 2); inn = sig(age / 1.4); days = ((21, 2.3, .85), (52, 3., 1.)); ring = sum(w_ * np.exp(-((t - d + 1.6 * mid) / s) ** 2) for d, s, w_ in days) * inn * _gf0((c == 0).astype(float), 8); dead = sig((age - 72 - 12 * mid) / 7); bare = np.exp(-((age + 2.5) / 2.2) ** 2); e_ = np.zeros(on.shape, bool); e_[:, 1:] |= c[:, 1:] != c[:, :-1]; e_[1:] |= c[1:] != c[:-1]; seam = np.exp(-(_edt(~e_) * H / 1.6) ** 2) * inn * sig((age - 8) / 2)
    gr = sig((age - 27 - 9 * mid) / 7) * (1 - .8 * dead) * np.clip(.8 + .45 * fine, 0, 1.3)
    x = [np.maximum((.56 + .14 * big + .1 * mid) * (1 - .3 * dead) - .5 * bare, .26 * (1 - bare)) * (1 - .45 * inn * (1 - dead)), inn * (.58 * np.exp(-((age - 11) / 17) ** 2) + .16) * (1 + .2 * mid) * (1 - .5 * gr) * (1 - .5 * dead), .55 * inn * gr * (1 - .3 * np.clip(ring, 0, 1)), .58 * ring * np.clip(.72 + .5 * M.fract(34, 51, 2), .12, 1.25) + .16 * inn * gr * sig((fine + .5 * mid - .95) / .3)]
    rim = np.arctan2(*np.gradient(_gf0(np.minimum(de, 14), 2))) + np.pi / 2; k = np.clip(ring, 0, 1) * .85; base = .5 + .5 * M.fract(120, 8, 2) + A([0, .3, 1.7, -.4, 1.1])[own]; turn = .5 * np.arctan2(k * np.sin(2 * out + np.pi) + (1 - k) * np.sin(2 * (base + .7 * M.fract(22, 41, 2))), k * np.cos(2 * out + np.pi) + (1 - k) * np.cos(2 * (base + .7 * M.fract(22, 41, 2)))); S = []
    for i, ((c_, w), lg, tr, rc) in enumerate(zip(PENS, ((9, 40), (3.5, 11), (3, 9), (2, 8)), (.08, .22, .25, .2), (3., 2.3, 1.9, 1.3))):
        y = np.where(on & (de > .52 * w + .15), x[i], 0).clip(0, 1.05); S += long_(np.where(y > .08, y, 0) * M.on, np.where(de < .9 * w + .6, rim, base if i == 0 else turn), w, c_, (250000, 400000, 500000, 900000)[i], lg, tr, 3 + i, rc)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and sys.argv[1] == "plan":
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    f, ax = plt.subplots(3, 4, figsize=(20, 16))
    for a_, k in zip(ax, LAY):
        for x, sd in zip(a_, (45, 12, 23, 71)): z, M, own, on, de, t, c, stop = field(k, sd); x.imshow(np.where(on, np.where(t < stop, 1.6 + .9 * (np.abs(t - 24) < 3) + .9 * (np.abs(t - 50) < 2) + .9 * (np.abs(t - 78) < 3) - .9 * (t < 38), .7), 0)[::3, ::3], cmap="Greys", vmin=0, vmax=3); x.set_title(f"{k} {sd}"); x.axis("off")
    f.tight_layout(); f.savefig(WK / "3-plan.png", dpi=52)
if __name__ == "__main__" and sys.argv[1] == "L": S, z = a(sys.argv[2], int(sys.argv[3])); look11("3-" + sys.argv[2] + sys.argv[3], S, z, [(z[0] * .5 - 45, z[1] * .45 - 34)])
if __name__ == "__main__" and sys.argv[1] == "keep": S, z = a("q", 23); L18.save("d04-damp-again", S, "Mould on four papers that almost meet in one point. One large colony, cut by the edge of its paper, has got across to its neighbours; everywhere else the paper is clean apart from a few first spots. Laid in dabs.", T11, z)
