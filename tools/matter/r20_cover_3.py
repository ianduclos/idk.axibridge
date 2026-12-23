"c03. The skin that grows in from every edge (r19 b02), in a new composition: three pieces only, the largest cut by the paper on two sides, the white between them one long unequal gap. Far fewer marks."
from r20_cover_forms import *
from r20_cover_forms import _gf0, _edt, _g1
LAY = {
 "a": ((594, 420), [soft((-20, -20, 0, 4), (396, -20, .10, 4), (372, 176, .24, 60), (210, 268, -.10, 50), (150, 440, 0, 4), (-20, 440, 0, 4)), soft((226, 296, -.10, 3), (452, 176, .06, 16), (614, 210, 0, 4), (614, 440, 0, 4), (196, 440, .04, 4)), soft((446, 60, .22, 16), (536, 34, -.12, 3), (512, 118, -.16, 3))]),
 "b": ((594, 420), [soft((-20, 120, -.06, 4), (300, 86, .30, 70), (420, 250, -.14, 40), (614, 300, 0, 4), (614, 440, 0, 4), (-20, 440, 0, 4)), soft((330, -20, -.10, 4), (440, 196, .10, 3), (614, 250, 0, 4), (614, -20, 0, 4)), soft((90, 26, .14, 12), (214, 44, -.10, 3), (140, 78, -.12, 3))]),
 "c": ((420, 594), [soft((-20, -20, 0, 4), (440, -20, 0, 4), (440, 150, -.10, 4), (268, 230, .14, 60), (250, 420, .30, 60), (80, 452, -.16, 40), (-20, 330, 0, 4)), soft((440, 190, 0, 4), (440, 614, 0, 4), (250, 614, -.06, 4), (300, 440, -.24, 3)), soft((60, 520, .2, 12), (128, 500, -.14, 3), (104, 560, -.14, 3))]),
}
if __name__ == "__main__" and "plan" in sys.argv: plainset(LAY, "3-plan.png", 3)
def a(key="a", PENS=(("#D9D5C4", 1.5), ("#DDC684", 1.5), ("#6E94AE", 1.), ("#4C3149", .7)), full=(1, 118., 92., 17.), sd=3, long=((10, 60), (6, 30), (4, 20), (3, 15))):
    size, P = LAY[key]; M = Mat(size, 10.); own = np.zeros(M.x.shape, int)
    for q, g in enumerate(P): shapely.prepare(g); own = np.where(shapely.contains_xy(g, M.x, M.y) & (own == 0), q + 1, own)
    d = np.min([np.where(own == q, _edt(np.pad(own == q, 30, mode="edge"))[30:-30, 30:-30] * H, 1e3) for q in range(1, len(P) + 1)], 0); d = np.where(own > 0, d, 0); big, mid, fine = M.fract(130, sd, 2), M.fract(34, sd + 2, 3), M.fract(6, sd + 5, 3)
    f0 = seep(own, A(full)[own] * np.exp(.55 * M.fract(120, sd + 11, 2) + .16 * mid)); f = np.minimum(map_coordinates(np.where(own[2::4, 2::4] > 0, f0, 0), [M.y / 2 - .5, M.x / 2 - .5], order=1, mode="nearest"), d / 4) + .07 * mid * np.clip(d / 20, 0, 1) * np.exp(-(d / 70) ** 2)
    b = lambda c, w: np.exp(-((f - c) / w) ** 2); gy, gx = np.gradient(_gf0(f, 5)); nrm = np.arctan2(gy, gx); calm = np.clip((d - 14) / 70, 0, 1) ** 1.2; bl_ = lambda F: _gf0(F * (own > 0), 18) / np.maximum(_gf0((own > 0).astype(float), 18), .02); nrm = .5 * np.arctan2(bl_((1 - calm) * np.sin(2 * nrm) + 1.2 * calm * np.sin(2 * 1.9)), bl_((1 - calm) * np.cos(2 * nrm) + 1.2 * calm * np.cos(2 * 1.9))); end = sig((1.25 - f + .06 * fine) / .1); spot = sig((fine + .4 * mid - 1.2) / .25)
    x = [.85 * sig((f - .5) / .12) * end, .95 * b(.74, .26) * end * (1 + .12 * mid), (.95 * b(.36, .2) + .16 * b(.8, .14) * np.clip(.4 + .9 * mid, 0, 2)) * (1 + .12 * fine) * end, 1.02 * np.exp(-(np.clip(f, 0, 9) / .15) ** 1.5) * (1 + .12 * fine) + .38 * b(.46, .035) * np.clip(.5 + .7 * mid, 0, 1.4) + .5 * spot * b(.4, .26)]
    quiet = 1 - np.exp(-(((M.x - 338) / 46) ** 2 + ((M.y - 132) / 34) ** 2) ** 2); x[3] = np.where(d > 26, x[3] * quiet, x[3]); rim = np.arctan2(*np.gradient(_gf0(np.minimum(d, 12), 2))) + np.pi / 2; sw = .6 * M.fract(60, sd + 21, 2); ang = [nrm + .5 + sw, nrm + .3 + sw, nrm + sw, np.where(d < 1.7, rim, nrm + .8 * sw + .15 * fine)]; S = []
    for i, ((c_, w), lg) in enumerate(zip(PENS, long)): S += long_(np.where((own > 0) & (d > .52 * w + .25), x[i], 0).clip(0, 1.05) * M.on, ang[i], w, c_, (300000, 400000, 600000, 900000)[i], lg, .1, 3 + i, (2.2, 2., 1.6, 1.3)[i])
    return stand(crop(S, (10, 10, size[0] - 20, size[1] - 20)), size, True)
if __name__ == "__main__" and "a_" in sys.argv: S, z = a(sys.argv[-1]); look10("3-" + sys.argv[-1], S, z, [(150, 200)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("a"); L18.save("c03-one-gap", S, "Three pieces, two of them larger than the paper, and one long gap between them that widens and tightens. A skin seeps in from every edge and changes with depth: aubergine, blue, green where blue lies on straw, straw, bone, then nothing.", T10, z)
