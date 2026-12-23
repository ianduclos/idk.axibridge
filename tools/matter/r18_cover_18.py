"One lump sawn into slices."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
class Lump:
    "A solid in its own millimetres, about 260 x 200 x 150: broken faces on a rough round body."
    def __init__(s, seed):
        r = np.random.default_rng(seed); n = 72; mk = lambda sc, k: (lambda a_: a_ / a_.std())(_gf0(np.random.default_rng(seed + k).normal(size=(n, n, n)), sc, mode="wrap")); s.n, s.a, s.b, s.c, s.d = n, mk(11, 1), mk(8, 2), mk(3.2, 3), mk(9, 4)
        v = r.normal(size=(7, 3)); v /= np.linalg.norm(v, axis=1)[:, None]; s.f = [(q, r.uniform(48, 92)) for q in v]; h = r.normal(size=(4, 3)) * [1, 1, .45]; h /= np.linalg.norm(h, axis=1)[:, None]; R_ = r.uniform(62, 135, 4); s.h = [(q * (R + r.uniform(18, 46)), R) for q, R in zip(h, R_)]; s.ax = A([.35, .8, .5]); s.ax /= np.linalg.norm(s.ax)
    def at(s, F, x, y, z, k=4.2): return map_coordinates(F, [z / k, y / k, x / k], order=1, mode="grid-wrap")
    def __call__(s, x, y, z):
        q = np.sqrt((x / 142) ** 2 + (y / 112) ** 2 + (z / 96) ** 2); body = (1 - q) * 100 + 13 * s.at(s.a, x, y, z)
        for v, d in s.f: body = np.minimum(body, d * 1.25 - (v[0] * x + v[1] * y + v[2] * z) + 1.3 * s.at(s.c, x, y, z))
        for q, R in s.h: body = np.minimum(body, np.sqrt((x - q[0]) ** 2 + (y - q[1]) ** 2 + ((z - q[2]) * .75) ** 2) - R + .8 * s.at(s.c, x, y, z))
        lay_ = (x * s.ax[0] + y * s.ax[1] + z * s.ax[2]) / 58 + .8 * s.at(s.b, x, y, z, 5.5); alien = 1.25 - np.sqrt(((x - 34) / 62) ** 2 + ((y + 10) / 34) ** 2 + ((z - 6) / 60) ** 2) + .16 * s.at(s.d, x, y, z)
        return body, lay_, alien, s.at(s.c, x, y, z), s.at(s.a, x, y, z, 1.4)
SL = [(-46, (150, 150), 24), (-14, (396, 118), -52), (12, (262, 322), 118), (34, (520, 300), 200), (-30, (72, 352), 100)]
def a(size=(594, 420), PENS=(("#C3CDB4", 1.5), ("#9C8AA0", 1.), ("#B0733C", .7), ("#24363C", .5)), seed=5, sl=SL, k=1.5, only=False):
    M = Mat(size, 10.); L = Lump(seed); sh = M.x.shape; am = np.zeros((4,) + sh); ang = np.zeros(sh); used = np.zeros(sh, bool); who = np.zeros(sh, int)
    for q, (z, at, dg) in enumerate(sl):
        c, s = np.cos(np.radians(dg)), np.sin(np.radians(dg)); X, Y_ = (M.x - at[0]) / k, (M.y - at[1]) / k; u, v = c * X + s * Y_, -s * X + c * Y_; near = np.hypot(X, Y_) < 190; b, f, al, fine, mid = L(u, v, np.full(sh, float(z))); on = near & (b > 0) & ~used; used |= near & (b > -3); who = np.where(on, q + 1, who)
        if only: continue
        de = _edt(on) * H; gy, gx = np.gradient(gaussian_filter(f, 3)); t = np.arctan2(gy, gx) + np.pi / 2; gy, gx = np.gradient(gaussian_filter(al, 3)); ta = np.arctan2(gy, gx); ins = sig(al / .035); ang = np.where(on, np.where(ins > .5, np.radians(dg) + .9 + .5 * (mid > .2) + .12 * fine, t), ang); g = f - np.floor(f); bump = lambda m, w: np.exp(-((g - m + .5) % 1 - .5) ** 2 / w ** 2); rim = np.exp(-(al / .07) ** 2)
        o = 1 - ins; x = (.55 + .35 * bump(.2, .25) * o + .1 * fine, (.95 * bump(.5, .2) + .12) * o + .85 * ins, .95 * bump(.76, .13) * o * (1 + .2 * fine) + .5 * ins * sig((-mid - .3) / .15), .95 * bump(.9, .075) * o + .9 * rim * (al < 0) + ins * (.3 + .6 * sig((mid - .2) / .1)) + .16 * o * (fine > 1.1))
        for i in range(4): am[i] = np.where(on & (de > .52 * PENS[i][1] + .3), np.clip(x[i], 0, 1.15), am[i])
    if only: return who
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((12, 80), (10, 70), (8, 54), (6, 40)))): S += lay(np.where(am[i] > .1, am[i], 0) * M.on, ang, w, c, 300000, lg, (.08, .1, .12, .14)[i], 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "forms" in sys.argv:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    f, ax = plt.subplots(3, 5, figsize=(22, 10))
    for j, x in enumerate(ax.flat): x.imshow(a(seed=5 + 10 * j, only=True)[::4, ::4] > 0, cmap="gray_r"); x.set_title(5 + 10 * j); x.axis("off")
    f.tight_layout(); f.savefig(".local/matter/out/r18-cover/work/lumps.png", dpi=55)
if __name__ == "__main__" and "f" in sys.argv: n_ = sys.argv[-1]; S, z = a(seed=int(n_)); look("18-" + n_, S, z, [(80, 90), (380, 60), (430, 280)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(seed=15); L18.save("a14-sawn", S, "One lump with folded layers and a foreign mass inside was sawn into slices and the slices laid out. Every shape is another height in the same solid.", T8, z)
