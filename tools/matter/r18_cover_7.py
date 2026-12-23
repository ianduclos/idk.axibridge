"Four printings of the same six shapes; the paper shrank in between, pinned at one corner."
from r18_cover_5 import *
from scipy.ndimage import distance_transform_edt as _edt
BKF = lambda sd, size, deg, at, flip=False: Y.put(sd, size, deg, at, flip)["g"]
def a(size=(594, 420), PENS=(("#C9BD86", 1.5), ("#B8706F", 1.), ("#5C8580", 1.), ("#47446B", .7)), pin=(54, 372), sx=(1.0, .945, .87, .81), sy=(1., .97, .925, .87), tw=(0, .01, .035, .045)):
    P = [thing(687, 470, 128, (128, 250)), BKF(2032, 330, 40, (300, 330)), thing(765, 380, 196, (330, 120)), Polygon([(420, 60), (433, 56), (560, 398), (547, 402)]), thing(529, 230, 200, (520, 96)), thing(583, 42, 30, (498, 330))]
    M = Mat(size, 10.); S = []; z = M.P - A(pin)
    for i, (c, w) in enumerate(PENS):
        ct, st = np.cos(tw[i]), np.sin(tw[i]); K = np.array([[ct, -st], [st, ct]]) @ np.diag([sx[i], sy[i]]); T_ = np.zeros(M.x.shape); ang = np.zeros(M.x.shape); f = lambda m: m
        for q, g in enumerate(P):
            G = AFF.affine_transform(g, [*K.ravel(), *(A(pin) - K @ A(pin))]).buffer(0); shapely.prepare(G); on = shapely.contains_xy(G, M.x, M.y)
            if not on.any(): continue
            de = _edt(on) * H; gy, gx = np.gradient(gaussian_filter(de, 2)); tg = np.arctan2(gy, gx) + np.pi / 2; base = (.35, 1.1, -.5, 1.9)[i] + (0, .7, -.4, 1.22, .3, 1.6)[q] * .35; an = mix(base + .35 * M.fract(90, 40 + i * 7 + q, 2), tg, np.exp(-(de / 1.3) ** 2) * .9)
            press = .78 + .2 * M.fract(34, 11 + q * 5 + i, 4) + .1 * M.noise(60, 21 + i, across=1.6, angle=base); worn = sig((M.fract(13, 31 + q + 3 * i, 4) + 1.4 + .5 * M.fract(80, 51 + i, 2)) / .24); T_ = np.maximum(T_, np.where(on & (de > .52 * w + .15), (press * worn).clip(0, 1) * (.86, .72, .7, .62)[i], 0)); ang = np.where(on, an, ang)
        S += lay(T_ * M.on, ang, w, c, 260000, ((18, 110), (14, 80), (14, 80), (10, 60))[i], .16, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("7a", S, z, [(80, 260), (300, 90), (440, 90)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a06-the-paper-shrank", S, "Six shapes printed in four inks. The damp paper shrank between the printings, pinned at the lower left: there all four agree, far away every ink has its own version.", T8, z)
