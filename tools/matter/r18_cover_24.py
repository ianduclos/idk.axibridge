"Looking down through the holes of five sheets."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt, shift as _sh
WELL = {"a": [(2293, 560, 24, (300, 214)), (2455, 460, 8, (318, 196)), (2533, 390, -60, (296, 214)), (1996, 300, 40, (322, 226)), (2300, 150, 170, (330, 200))],
        "b": [(2576, 600, 6, (300, 214)), (2293, 480, 205, (330, 216)), (2648, 420, 30, (300, 220)), (2300, 300, -20, (352, 226)), (2455, 190, 100, (366, 230))],
        "c": [(2014, 580, 190, (300, 200)), (2533, 500, 30, (270, 220)), (2293, 400, -60, (280, 210)), (2440, 330, 20, (300, 220)), (1924, 190, 80, (296, 214))]}
def a(name="a", size=(594, 420), PENS=(("#DCC48A", 1.5), ("#B06A62", 1.), ("#3E6A60", .7), ("#2B2A48", .5)), sun=(.8, .55), cap=2.3):
    M = Mat(size, 10.); lev = np.zeros(M.x.shape, int); see = np.ones(M.x.shape, bool); sh = np.zeros(M.x.shape); rimd = np.full(M.x.shape, 99.); drop = (15, 24, 20, 30, 38)
    for q, (sd, sz, dg, at) in enumerate(WELL[name]):
        g = cut(sd, sz, dg, at); shapely.prepare(g); hole = shapely.contains_xy(g, M.x, M.y) & see; L = drop[q]; cov = np.zeros(M.x.shape)                                    # sheet q covers whatever is not hole: its shadow on the next one
        for t in np.linspace(.15, 1.25, 12): cov += 1 - _sh(hole.astype(float), (sun[1] * L * t / H, sun[0] * L * t / H), order=0, cval=0.)
        cov = _gf0(cov / 12, 1.2 + q); see = hole; lev = np.where(hole, q + 1, lev); sh = np.where(hole, np.maximum(cov, .55 * sh), sh); rimd = np.where(hole, _edt(hole) * H, rimd)
    n = len(WELL[name]); base = A([(0, 0, 0, 0), (.85, .1, .0, .0), (.55, .8, .1, .0), (.35, .3, .85, .1), (.2, .35, .7, .8), (.95, .0, .05, .0)])[:n + 1]; am = np.moveaxis(base[lev], -1, 0).copy(); dirs = A([0, .35, 1.75, -.55, 1.05, 2.6])[lev]; mid, big = M.fract(24, 4, 4), M.fract(90, 5, 3); scr = np.zeros(M.x.shape)
    for q in range(1, n + 1): scr = np.where(lev == q, M.noise(70, 20 + q, across=1.7, angle=[0, .35, 1.75, -.55, 1.05, 2.6][q]), scr)
    al = np.moveaxis(A([(0, 0, 0, 0), (.3, .5, .75, .0), (.6, .1, .8, .5), (.75, .85, .1, .2), (.1, .9, .2, .95), (.6, .75, .0, .1)])[:n + 1][lev], -1, 0); fld = np.zeros(M.x.shape); wear = np.zeros(M.x.shape)
    for q in range(1, n + 1): fld = np.where(lev == q, M.fract(80, 40 + q, 4) + .55 * M.noise(110, 50 + q, across=9, angle=[0, .35, 1.75, -.55, 1.05, 2.6][q]), fld); wear = np.where(lev == q, M.fract(40, 60 + q, 4) + .8 * M.noise(120, 70 + q, across=2.6, angle=[0, .35, 1.75, -.55, 1.05, 2.6][q]), wear)
    t = sig((fld - .25) / .3); am = am * (1 - t) + al * t; am *= 1 - .75 * sig((wear - 1.25) / .15) * A([0, .4, 1, 1, .8])[:, None, None][:4]
    am *= 1 + .2 * mid + .12 * scr; add = A([(0, 0, 0, 0), (.0, .55, .25, .5), (.0, .25, .6, .75), (0, .3, .2, .95), (0, .1, .3, .4), (.0, .75, .3, .55)])[:n + 1][lev]; dk = np.clip(sh, 0, 1) ** 1.25
    am = am * (1 - .25 * dk) + np.moveaxis(add, -1, 0) * dk * 1.25; low = np.minimum(1, cap / np.maximum(am.sum(0), .01)); S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((16, 110), (14, 90), (11, 74), (7, 50)))): x = am[i] * low; S += lay(np.where((lev > 0) & (rimd > .5 * w + .1) & (x > .1), x, 0).clip(0, 1.1) * M.on, dirs + (0, .08, -.08, .4)[i] + .12 * big, w, c, 300000, lg, .08, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "m" in sys.argv: n_ = sys.argv[-1]; S, z = a(n_); look("24-" + n_, S, z, [(150, 150), (300, 180), (400, 220)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("a"); L18.save("a18-down-through", S, "Five sheets lie on each other, each with one hole of another form, and one looks down through all of them. Every rim throws its shadow on the next sheet; the top one is the bare paper.", T8, z)
