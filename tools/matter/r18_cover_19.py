"Pouches with three liquids; everything levels along one direction."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
SETS = {"a": [(1997, 300, 30, (128, 150)), (2440, 270, -70, (330, 120)), (1640, 250, 150, (270, 316)), (2665, 250, 80, (490, 280)), (1801, 200, -20, (520, 82))],
        "b": [(2201, 330, 80, (150, 170)), (2295, 290, -35, (372, 148)), (2014, 290, 200, (300, 336)), (1996, 230, 60, (520, 270)), (2648, 170, 130, (80, 372))]}
def a(name="a", size=(594, 420), PENS=(("#CDB4B2", 1.5), ("#98934F", 1.), ("#2F6E78", .7), ("#402A46", .5)), down=1.93, swing=1):
    M = Mat(size, 10.); g_ = A([np.cos(down), np.sin(down)]); h = M.x * g_[0] + M.y * g_[1]; l_ = -M.x * g_[1] + M.y * g_[0]; am = np.zeros((4,) + M.x.shape); ang = np.zeros((4,) + M.x.shape); taken = np.zeros(M.x.shape, bool)
    for q, (sd, sz, dg, at) in enumerate(SETS[name]):
        g = cut(sd, sz, dg, at); shapely.prepare(g); full = shapely.contains_xy(g, M.x, M.y); on = full & ~taken; taken |= _edt(~full) * H < 1.8; de = _edt(on) * H
        c = shapely.get_coordinates(g); X, Y_ = np.meshgrid(np.arange(-150, 750, 2.), np.arange(-150, 570, 2.)); ins = shapely.contains_xy(g, X, Y_); hh = np.sort((X * g_[0] + Y_ * g_[1])[ins])[::-1]; lev = [hh[int(len(hh) * f)] for f in A([.24, .5, .72]) + (0, .05, -.06, .03, .08)[q]]         # equal shares, so each form has its own heights
        w_ = (26. if q == swing else 2.2); wav = w_ * (.55 * M.fract(90, 200 + q, 3) + .5 * np.sin(l_ / 34 + q)) + 1.2 * M.fract(20, 210 + q, 3); y = h + wav; s1, s2, s3 = [sig((y - v) / b) for v, b in zip(lev, (9., 13., 1.0))]
        heavy, mid, light, air = s1, s2 * (1 - s1), s3 * (1 - s2), 1 - s3; run = sig((M.noise(2.4, 220 + q, across=120, angle=down + np.pi / 2) - .55) / .3); fine = M.fract(26, 230 + q, 4); gy, gx = np.gradient(gaussian_filter(y, 5)); lv = np.arctan2(gy, gx) + np.pi / 2; near = np.exp(-(de / 3.2) ** 2)
        x = (.35 * heavy + .5 * mid + .85 * light, .3 * heavy + .92 * mid + .2 * light * sig((fine - .2) / .3), .92 * heavy + .5 * mid * sig((s1 - .02) / .05) + .34 * mid * sig((fine - .5) / .3), .95 * heavy * sig((y - lev[0] - 16 + 9 * fine) / 9))
        for i in range(4): am[i] = np.where(on & (de > .52 * PENS[i][1] + .3), np.clip(x[i] * (1 + .1 * fine), 0, 1.1), am[i]); ang[i] = np.where(on, np.where(air > .5, down + .05 * fine, lv + .1 * M.fract(60, 240 + q, 2) + (0, .1, -.08, .5)[i]), ang[i])
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((16, 110), (14, 100), (12, 80), (7, 44)))): S += lay(np.where(am[i] > .06, dith(am[i], M, down + np.pi / 2, 50 + i), 0) * M.on, ang[i], w, c, 300000, lg, .08, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "g" in sys.argv: n_ = sys.argv[-1]; S, z = a('b', down=float(n_)); look("19-" + n_, S, z, [(110, 130), (320, 110), (260, 290)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("b", down=float(sys.argv[-1])); L18.save("a15-finding-their-level", S, "Five closed pouches hold the same three liquids. However a pouch lies, its liquids settle the same way, the heavy one lowest, mixing at the borders; down is towards one side of the sheet.", T8, z)
