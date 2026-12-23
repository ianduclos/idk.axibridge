"""e14, e15. Mould again (r21 d04, its growth and its dabs): papers that nearly meet, a small one far off, and much more clean paper; the colony sits where the papers meet.
python r22_cover_2.py plan | name | keep name"""
import r21_cover_3 as D
from r21_cover_3 import *
from r21_cover_3 import _gf0, _edt, _g1
from r22_cover_1 import look12, T12
WK = L18.OUT / T12 / "work"
D.LAY.update({
 # standing: three papers round one narrow place; the tiny one at the far lower left
 "s": (St, [cad((-20, -20, 0), (188, -20, -.09), (206, 262, .14), (-20, 330, 0)), cad((236, -20, -.11), (440, -20, 0), (440, 396, -.12), (214, 270, .03)), cad((204, 284, -.13), (440, 452, 0), (440, 610, 0), (232, 610, -.06)), cad((54, 500, .2), (112, 484, -.15), (92, 548, -.14))], [(246, 224, 0), (84, 510, 44)]),
 "t": (St, [cad((-20, 90, -.1), (236, 214, .1), (150, 440, -.12), (-20, 470, 0)), cad((60, -20, 0), (440, -20, 0), (440, 170, -.13), (250, 204, -.17)), cad((246, 226, -.10), (440, 204, 0), (440, 610, 0), (190, 610, .13)), cad((330, 560, 0), (330, 561, 0), (331, 561, 0))], [(214, 226, 0), (270, 182, 16), (268, 262, 12)]),
 # lying: one paper holds two thirds, two slivers lean in from the left; the tiny one upper left
 "v": (Lz, [cad((256, -20, .05), (640, -20, 0), (640, 440, 0), (214, 440, -.10), (238, 214, .0)), cad((-20, 104, -.05), (233, 186, 0), (231, 222, -.05), (-20, 262, 0)), cad((-20, 300, -.09), (229, 236, 0), (222, 262, -.14), (146, 440, 0), (-20, 440, 0)), cad((66, 34, .18), (128, 46, -.14), (84, 88, -.16))], [(256, 206, 0), (92, 54, 40)]),
 "w": (Lz, [cad((-20, -20, 0), (404, -20, .08), (372, 188, -.14), (-20, 246, 0)), cad((432, -20, -.05), (620, -20, 0), (620, 330, -.11), (384, 200, .10)), cad((-20, 276, -.12), (364, 210, -.10), (470, 440, 0), (-20, 440, 0)), cad((540, 372, .2), (578, 362, -.15), (566, 404, -.12))], [(350, 160, 0), (404, 206, 12), (366, 236, 20), (560, 376, 56)]),
})
INKS = {"cool": (("#E2DDC6", 3.), ("#B9B1CF", 2.), ("#86A595", 1.5), ("#4B6A72", .7)), "warm": (("#D3DEDD", 3.), ("#E3C063", 2.), ("#C67C45", 1.5), ("#3D3B52", .7)), "blue": (("#E9DDD0", 3.), ("#8FB6D8", 2.), ("#D0793F", 1.5), ("#3A3550", .7))}
# no loose spores by chance: these are the only later spots; DRY: papers where everything goes slower
SPOTS = {"v": [(430, 318, 66), (446, 304, 74)], "s": [(372, 60, 70), (404, 250, 66), (52, 92, 73)]}; DRY = {"v": {2: .36, 3: .36}, "s": {1: .42, 3: .6}}; NOW = [None]; _grow = D.grow
def slow_grow(M, seeds, v):
    k = NOW[0]
    if k not in SPOTS: return _grow(M, seeds, v)
    f = np.ones(v.shape)
    for q, z in DRY[k].items(): f = np.where(shapely.contains_xy(D.LAY[k][1][q - 1].buffer(1.), M.x, M.y), z, f)
    return _grow(M, list(D.LAY[k][2]) + SPOTS[k], v * f)
D.grow = slow_grow
def a(key, sd, stop, ink, rings=(18, 42), old=60, amount=1.):
    "r21 d04's a(), with the ink, the length of the growth and the dry days given"
    NOW[0] = key; PENS = INKS[ink]; size, M, own, on, de, t, c, stop = D.field(key, sd, stop); age = stop - t; gy, gx = np.gradient(_gf0(np.minimum(t, stop + 60), 2)); out = np.arctan2(gy, gx); fine, mid, big = M.fract(7, 31, 3), M.fract(26, 33, 3), M.fract(90, 35, 2); inn = sig(age / 1.4); first = _gf0((c < 3).astype(float), 6)
    ring = sum(w_ * np.exp(-((t - d + 1.6 * mid) / s) ** 2) for d, s, w_ in zip(rings, (2.2, 2.8), (.85, 1.))) * inn * first; dead = sig((age - old - 12 * mid) / 7); bare = np.exp(-((age + 2.5) / 2.2) ** 2); gr = sig((age - 27 - 9 * mid) / 7) * (1 - .8 * dead) * np.clip(.8 + .45 * fine, 0, 1.3)
    x = [np.maximum((.56 + .14 * big + .1 * mid) * (1 - .3 * dead) - .5 * bare, .26 * (1 - bare)) * (1 - .45 * inn * (1 - dead)), amount * inn * (.58 * np.exp(-((age - 11) / 17) ** 2) + .16) * (1 + .2 * mid) * (1 - .5 * gr) * (1 - .5 * dead), .55 * amount * inn * gr * (1 - .3 * np.clip(ring, 0, 1)), .55 * ring * np.clip(.72 + .5 * M.fract(34, 51, 2), .12, 1.25) + .14 * inn * gr * sig((fine + .5 * mid - .95) / .3)]
    rim = np.arctan2(*np.gradient(_gf0(np.minimum(de, 14), 2))) + np.pi / 2; k = np.clip(ring, 0, 1) * .85; base = .5 + .5 * M.fract(120, 8, 2) + A([0, .3, 1.7, -.4, 1.1])[own]; b2 = base + .7 * M.fract(22, 41, 2); turn = .5 * np.arctan2(k * np.sin(2 * out + np.pi) + (1 - k) * np.sin(2 * b2), k * np.cos(2 * out + np.pi) + (1 - k) * np.cos(2 * b2)); S = []
    for i, ((c_, w), lg, tr, rc) in enumerate(zip(PENS, ((9, 40), (3.5, 11), (3, 9), (2, 8)), (.08, .22, .25, .2), (3., 2.3, 1.9, 1.3))):
        y = np.where(on & (de > .52 * w + .15), x[i], 0).clip(0, 1.05); S += long_(np.where(y > .08, y, 0) * M.on, np.where(de < .9 * w + .6, rim, base if i == 0 else turn), w, c_, (250000, 400000, 500000, 900000)[i], lg, tr, 3 + i, rc)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and sys.argv[1] == "plan":
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    f, ax = plt.subplots(4, 5, figsize=(22, 19)); stop = 78.
    for a_, k in zip(ax, "stvw"):
        for x, sd in zip(a_, (45, 12, 23, 71, 88)): z, M, own, on, de, t, c, _ = D.field(k, sd, stop); x.imshow(np.where(on, np.where(t < stop, 1.6 + .9 * (np.abs(t - 18) < 3) + .9 * (np.abs(t - 42) < 3), .7), 0)[::3, ::3], cmap="Greys", vmin=0, vmax=3); x.set_title(f"{k} {sd}"); x.axis("off")
    f.tight_layout(); f.savefig(WK / "2-plan.png", dpi=48)
RUN = {"e14": lambda: a("v", 12, 78., "cool"), "e15": lambda: a("s", 23, 78., "warm")}
WHY = {"e14": ("e14-along-one-edge", "Four papers. The largest is almost clean; the mould has only crept along the edge that nearly touches its neighbours. The smallest, far off, is overgrown."),
 "e15": ("e15-across-the-slit", "Three papers round one narrow place, a small one far off. The colony sits on one side of the slit and has only just got across; everything else stayed clean. Straw, copper and slate on a cool paper.")}
if __name__ == "__main__" and sys.argv[1] in RUN: S, z = RUN[sys.argv[1]](); look12(sys.argv[1], S, z, [(200, 180)])
if __name__ == "__main__" and sys.argv[1] == "keep": S, z = RUN[sys.argv[2]](); L18.save(WHY[sys.argv[2]][0], S, WHY[sys.argv[2]][1], T12, z)
