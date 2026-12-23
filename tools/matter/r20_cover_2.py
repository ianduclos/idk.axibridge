"c02. One drop through a stack of papers, the finish of r18 a08 (its fields and its marks), in the kind of composition of r19 b01: papers that almost touch, one cut by the sheet on two sides, a very small one. The corners are soft here and there."
from r20_cover_forms import *
from r20_cover_forms import _gf0, _edt, _g1
Z = (420, 594)
LAY = {
 "s": [soft((104, -20, 0, 4), (440, -20, 0, 4), (440, 226, -.12, 4), (268, 284, .22, 40), (150, 122, -.15, 3)), soft((-20, 36, -.08, 4), (142, 128, .20, 3), (200, 322, -.15, 26), (-20, 408, 0, 4)), soft((206, 330, -.12, 3), (330, 268, .26, 26), (326, 440, -.20, 3), (244, 470, -.06, 10)), soft((332, 446, -.14, 3), (440, 330, 0, 4), (440, 610, 0, 4), (150, 610, -.13, 4)), soft((66, 462, .16, 10), (122, 440, -.13, 2), (108, 520, -.16, 3))],
 "t": [soft((-20, -20, 0, 4), (300, -20, -.12, 4), (226, 178, .16, 4), (92, 330, -.10, 44), (-20, 300, 0, 4)), soft((330, 30, -.13, 3), (440, 60, 0, 4), (440, 330, -.12, 4), (236, 186, .06, 3)), soft((240, 196, -.13, 3), (404, 306, .16, 34), (330, 452, -.17, 3), (196, 306, -.05, 14)), soft((-20, 350, -.10, 4), (182, 314, -.16, 3), (246, 446, .10, 4), (300, 610, 0, 4), (-20, 610, 0, 4)), soft((330, 500, .22, 9), (396, 470, -.14, 2), (372, 552, -.12, 3))],
 "u": [soft((180, -20, 0, 4), (440, -20, 0, 4), (440, 300, -.10, 4), (330, 330, .24, 46), (188, 210, -.18, 3)), soft((-20, 90, -.14, 4), (182, 216, .24, 3), (150, 400, -.14, 40), (-20, 420, 0, 4)), soft((196, 232, -.10, 3), (324, 338, -.16, 3), (300, 512, .10, 22), (206, 470, -.16, 3)), soft((-20, 452, -.08, 4), (200, 478, .20, 3), (270, 610, 0, 4), (-20, 610, 0, 4)), soft((352, 420, .2, 10), (404, 400, -.14, 2), (392, 476, -.18, 3))],
}
if __name__ == "__main__" and "plan" in sys.argv: plainset({k: (Z, P) for k, P in LAY.items()}, "2-plan.png", 3)
def a(key="t", PENS=(("#DDD8BE", 1.5), ("#A9A0C6", 1.), ("#41716F", .5)), D=(((222, 118), 4.41, 96), ((318, 214), .9, 50), ((246, 246), -.6, 56), ((222, 392), .63, 78), ((392, 486), 2.4, 30))):
    "r18_cover_9.a with other papers; D: where the drop sits on each, how the stack had turned, how far the wet got"
    M = Mat(Z, 10.); taken = np.zeros(M.x.shape, bool); am = [np.zeros(M.x.shape) for _ in PENS]; ang = np.zeros(M.x.shape); r0 = M.fract(60, 3, 3); r1 = M.noise(2.2, 5, across=26, angle=.5); base = .5 + .5 * M.fract(120, 8, 2)
    for k, (g, (at, turn, reach)) in enumerate(zip(LAY[key], D)):
        shapely.prepare(g); full = shapely.contains_xy(g, M.x, M.y); on = full & ~taken; de = _edt(np.pad(on, 20, mode="edge"))[20:-20, 20:-20] * H; taken |= _edt(~full) * H < 1.6
        dx, dy = M.x - at[0], M.y - at[1]; c, s = np.cos(turn), np.sin(turn); u, v = c * dx + s * dy + 210, -s * dx + c * dy + 297; S_ = lambda F: map_coordinates(F, [v / H - .5, u / H - .5], order=1, mode="grid-wrap")
        n = S_(r0); d = np.hypot((u - 210) * .86, v - 297) * (1 + .2 * n) + 1.5 * S_(r1); lb, _ = label((d < reach) & on); ar = np.bincount(lb.ravel()) * H * H; ar[0] = 0; bad = (lb > 0) & (ar[lb] < 900) & (k < 4); d = np.where(_edt(~bad) * H < 9, np.maximum(d, 1.25 * reach), d) if bad.any() else d; q = d / reach
        tide = lambda at_, w: np.exp(-((d - at_ * reach) / w) ** 2) * (d < at_ * reach + .5 * w); inside = sig((1 - q) / .012); side = .62 + .38 * np.tanh(1.5 * S_(M.fract(70, 17, 2)))
        pink = inside * (.34 + .44 * np.exp(-((q - .78) / .3) ** 2) * side) + .55 * tide(1., 2.6) * side; blue = inside * (.86 * np.exp(-(np.clip(q - .06, 0, 9) / .46) ** 2) * (1.05 - .25 * k / 4) * (.8 + .25 * S_(M.fract(24, 37, 4))) + .1) + .34 * tide(.66, 3.) * (1.3 - side) + .3 * tide(1., 1.3); paper = .6 + .16 * S_(M.fract(60, 27, 3)) - .16 * inside * side * sig((.9 - q) / .1)
        gy, gx = np.gradient(gaussian_filter(d, 3)); ring = np.arctan2(gy, gx) + np.pi / 2; fib = base + turn + .15 * n; near = np.exp(-(np.abs(q - 1) / .06) ** 2) + np.exp(-(np.abs(q - .66) / .05) ** 2); an = mix(fib, ring, np.clip(.25 + near, 0, 1) * (q < 1.1)); ang = np.where(on, an, ang)
        rim = np.arctan2(*np.gradient(gaussian_filter(np.minimum(de, 12), 2))) + np.pi / 2; paper = np.maximum(paper, np.where(de < 5, .5, .4)); ang = np.where(on & (de < 1.7), rim + np.pi * np.round((ang - rim) / np.pi), ang)
        for i, (x, (_, w)) in enumerate(zip((paper, pink, blue), PENS)): am[i] = np.where(on & (de > .52 * w + .3), np.clip(x, 0, 1.3), am[i])
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((16, 90), (9, 60), (5, 34)))): S += lay(am[i] * M.on, ang, w, c, 260000, lg, .16, 3 + i)
    return crop(S, (10, 10, Z[0] - 20, Z[1] - 20)), Z
if __name__ == "__main__" and "turns" in sys.argv:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    M = Mat(Z, 10.); r0 = M.fract(60, 3, 3); r1 = M.noise(2.2, 5, across=26, angle=.5); f, ax = plt.subplots(5, 10, figsize=(24, 15)); D_ = a.__defaults__[2]
    for k, g in enumerate(LAY["t"]):
        on = shapely.contains_xy(g, M.x, M.y); (at, _, reach) = D_[k]
        for j in range(10):
            t = j * .63; dx, dy = M.x - at[0], M.y - at[1]; u, v = np.cos(t) * dx + np.sin(t) * dy + 210, -np.sin(t) * dx + np.cos(t) * dy + 297; S_ = lambda F: map_coordinates(F, [v / H - .5, u / H - .5], order=1, mode="grid-wrap"); q = (np.hypot((u - 210) * .86, v - 297) * (1 + .2 * S_(r0)) + 1.5 * S_(r1)) / reach
            ax[k, j].imshow(np.where(on, 1. + (q < 1) + (q < .66), 0)[::4, ::4], cmap="Greys", vmax=4); ax[k, j].axis("off"); ax[k, j].set_title(f"{t:.2f}")
    f.tight_layout(); f.savefig(WK / "2-turns.png", dpi=50)
if __name__ == "__main__" and "a" in sys.argv: S, z = a(sys.argv[-1]); look10("2-" + sys.argv[-1], S, z, [(190, 150)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("t"); L18.save("c02-soaked-through", S, "Five papers lay in a stack, one drop soaked down through them and its colours came apart on the way out. Now they lie side by side and almost touch; each has its own stain, cut where its paper ends.", T10, z)
