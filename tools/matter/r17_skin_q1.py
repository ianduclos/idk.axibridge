from r17_skin_lib import *
import sys
def t1():
    P = Pile(); g = np.random.default_rng(3)
    # the stiff thing
    def plate(x, y, w, h, a, fill, r=5):
        b = shapely.affinity.rotate(shapely.box(x, y, x + w, y + h).buffer(-r).buffer(r), a, origin=(x, y)); return b
    import shapely.affinity
    for k in range(7):
        b = plate(80 + k * 27, 250 - k * 9, 19, 128, -14, 0); P.put(b, solid(b, 1., K, np.radians(76)) if k % 3 == 1 else ring(b, .7, K) + rows((40, 100, 400, 310), 3.2, .3, K, np.radians(-14)), .8)
    b = body(curve((40, 330), (180, 318), (420, 236)), np.full(len(curve((40, 330), (180, 318), (420, 236))), 7.)); P.put(b, ring(b, .7, K), .8)
    # the covering
    tip = [(66, 300), (120, 262), (150, 330), (215, 300), (236, 350), (300, 290), (330, 372), (392, 318), (450, 380), (500, 330)]
    for i, (x, y) in enumerate(tip):
        s = (585 - i * 14, 14 + i * 9); m = (430 - (9 - i) * 14, 70 + i * 13)
        p = curve(s, m, (x + 40 + g.uniform(-10, 40), y - 85 - g.uniform(0, 30)), (x, y)); u = along(p) / along(p)[-1]
        r = (12 + 26 * np.sin(np.pi * np.clip(u * 1.05, 0, 1)) ** 1.3) * ease(np.clip((1 - u) * 3.2, 0, 1)) + .3
        b = body(p, r); P.put(b, lock(p, r, .4, K, 40, .85, warp=lambda u: np.sign(u + 1e-9) * np.abs(u) ** .75, seed=i), .5, cut=False)
    return L.crop(P.S, (14, 14, 566, 392)), [(60, 230, 110, 90), (300, 100, 100, 80)]
def one(mid=True):
    p = curve((640, -60), (500, 60), (300, 95), (150, 170), (170, 300), (300, 350), (372, 306)); u = along(p) / along(p)[-1]
    r = np.interp(u, [0, .18, .36, .52, .66, .8, .93, 1], [120, 92, 78, 62, 58, 38, 9, .3]); r = gaussian_filter1d(r, 40); r[-60:] *= np.linspace(1, .1, 60); return p, r, u
def t2():
    p, r, u = one(); b = body(p, r); P = Pile(); N = normal(p); at = lambda a, v: p[np.searchsorted(u, a)] + N[np.searchsorted(u, a)] * v * r[np.searchsorted(u, a)]
    P.put(b, lock(p, r, .5, K, 129, 1.02, warp=lambda v: v + .16 * np.sin(np.pi * v + .6) - .16 * np.sin(.6) * (1 - v * v) * 0, seed=1), 0, cut=False)
    c = shapely.Polygon([at(.30, -1.3), at(.37, 1.3), at(.50, 1.3), at(.475, -1.3)]); P.hole(c)
    f = np.searchsorted(u, [.27, .53])
    for v, w, blk in ((-.62, 5, 1), (-.2, 2.2, 0), (.12, 11, 1), (.66, 3.2, 0), (.74, 1.2, 0)):
        q = np.array([at(.25, v), at(.55, v * .8 + .1)]); q = res(q, .5); g, S = rod(q, w, .5, K, blk); g2 = g.intersection(c); P.S += inside(S, c)
    return L.crop(P.S, (14, 14, 566, 392)), [(150, 60, 150, 110), (300, 270, 90, 80)]
def t3():
    p = curve((650, -40), (520, 70), (330, 88), (150, 150), (120, 285), (240, 368), (372, 338), (420, 262)); p = silk(p, 14); u = along(p) / along(p)[-1]
    from scipy.interpolate import PchipInterpolator as PI
    r = PI([0, .12, .25, .36, .47, .6, .72, .84, .94, 1], [150, 118, 70, 74, 104, 74, 50, 30, 9, .4])(u); r = gaussian_filter1d(r, 30)
    b = body(p, r); P = Pile(); N = normal(p); i = lambda a: np.searchsorted(u, a); at = lambda a, v: p[i(a)] + N[i(a)] * v * r[i(a)]
    P.put(b, lock(p, r, .5, K, 257, .78, warp=lambda v: v + .13 * np.sin(np.pi * v + .6), seed=1), 0, cut=False)
    for v0, v1, a0, a1, w in ((.35, .62, .42, .93, 5.5), (-.55, -.2, .02, .30, 7), (-.1, -.42, .5, .80, 2.6), (.05, .3, .05, .25, 2.2), (.8, .72, .55, .75, 1.6)):      # partings
        a = np.linspace(a0, a1, 500); q = A([at(z, v0 + (v1 - v0) * ease(k)) for z, k in zip(a, np.linspace(0, 1, 500))]); q = silk(q, 3); k = np.linspace(0, 1, len(q)); P.hole(body(q, .12 + w * np.sin(np.pi * k ** 1.7) ** 2))
    c = shapely.Polygon([at(.245, -1.25), at(.30, 1.3), at(.415, 1.35), at(.405, -1.35)])
    piece = inside(P.S, c); P.hole(c)
    for a, z, w, blk in ((at(.2, -.66), at(.45, -.52), 3.4, 0), (at(.2, -.05), at(.46, -.1), 10, 1), (at(.2, .30), at(.46, .12), .9, 0), (at(.2, .62), at(.46, .5), 4.6, 1)):
        g, S = rod(res(A([a, z]), .5), w, .5, K, blk); P.S += inside(S, c)
    import shapely.affinity as F
    o = A(c.centroid.coords[0]); th = np.radians(68); R = A([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]); to = A([505, 312])
    P.S += [dict(s, p=(s["p"] - o) @ R.T * 1. + to) for s in piece]
    return L.crop(P.S, (14, 14, 566, 392)), [(180, 60, 150, 110), (330, 250, 110, 90)]
def t4():
    from scipy.interpolate import PchipInterpolator as PI
    import shapely.affinity as F
    p = curve((690, -30), (560, 66), (350, 92), (150, 140), (104, 280), (230, 366), (400, 340), (476, 250), (470, 205)); p = silk(p, 14); u = along(p) / along(p)[-1]
    r = PI([0, .12, .25, .36, .46, .58, .70, .82, .93, 1], [170, 128, 72, 78, 88, 66, 44, 27, 9, .5])(u); r = gaussian_filter1d(r, 30)
    P = Pile(); N = normal(p); i = lambda a: np.searchsorted(u, a); at = lambda a, v: p[i(a)] + N[i(a)] * v * r[i(a)]
    P.put(body(p, r), lock(p, r, .7, K, 257, .86, warp=lambda v: v + .11 * np.sin(np.pi * v + .6), seed=4), 0, cut=False)
    for v0, v1, a0, a1, w in ((.35, .66, .40, .95, 6.5), (-.6, -.15, .0, .29, 9), (-.1, -.42, .5, .86, 3), (.2, .3, .02, .26, 2.4), (.86, .78, .5, .74, 1.8), (-.75, -.72, .385, .56, 3.)):
        k = np.linspace(0, 1, 500); q = silk(A([at(a0 + (a1 - a0) * z, v0 + (v1 - v0) * ease(z)) for z in k]), 3); k = np.linspace(0, 1, len(q)); P.hole(body(q, .15 + w * np.sin(np.pi * k ** 1.7) ** 2))
    c = shapely.Polygon([at(.235, -1.25), at(.29, 1.3), at(.395, 1.35), at(.375, -1.35)]); piece = inside(P.S, c); P.hole(c)
    for a, z, w, blk in ((at(.2, -.66), at(.45, -.52), 3.0, 0), (at(.2, -.05), at(.46, -.1), 9, 1), (at(.2, .30), at(.46, .12), .8, 0), (at(.2, .62), at(.46, .5), 2.4, 1)):
        g, S = rod(res(A([a, z]), .5), w, .5, K, blk); P.S += inside(S, c)
    body0 = body(p, r).intersection(c); o = A(body0.centroid.coords[0]); th = np.radians(100); R = A([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]); to = A([306, 262]); m = lambda q: (q - o) @ R.T + to
    g = shapely.transform(body0, m); print("hits itself", g.intersection(body(p, r).difference(c)).area)
    P.S = outside(P.S, g.buffer(2.2)) + [dict(s, p=m(s["p"])) for s in piece]
    return L.crop(P.S, (14, 14, 566, 392)), [(180, 60, 150, 110), (380, 190, 110, 110)]
def t5():
    from scipy.interpolate import PchipInterpolator as PI
    import shapely.affinity as F
    p = curve((720, 60), (560, 92), (350, 98), (150, 140), (104, 280), (230, 366), (400, 340), (476, 250), (470, 205)); p = silk(p, 14); u = along(p) / along(p)[-1]
    r = PI([0, .12, .25, .36, .46, .58, .70, .82, .93, 1], [96, 80, 66, 78, 88, 66, 44, 27, 9, .5])(u); r = gaussian_filter1d(r, 30)
    P = Pile(); N = normal(p); i = lambda a: np.searchsorted(u, a); at = lambda a, v: p[i(a)] + N[i(a)] * v * r[i(a)]
    P.put(body(p, r), lock(p, r, .7, K, 257, .86, warp=lambda v: v + .11 * np.sin(np.pi * v + .6), seed=4), 0, cut=False)
    for v0, v1, a0, a1, w in ((.35, .66, .40, .95, 6.5), (-.6, -.15, .0, .29, 9), (-.1, -.42, .5, .86, 3), (.2, .3, .02, .26, 2.4), (.86, .78, .5, .74, 1.8), (-.75, -.72, .385, .56, 3.)):
        k = np.linspace(0, 1, 500); q = silk(A([at(a0 + (a1 - a0) * z, v0 + (v1 - v0) * ease(z)) for z in k]), 3); k = np.linspace(0, 1, len(q)); P.hole(body(q, .15 + w * np.sin(np.pi * k ** 1.7) ** 2))
    c = shapely.Polygon([at(.235, -1.25), at(.29, 1.3), at(.395, 1.35), at(.375, -1.35)]); piece = inside(P.S, c); P.hole(c)
    for a, z, w, blk in ((at(.2, -.66), at(.45, -.52), 3.0, 0), (at(.2, -.05), at(.46, -.1), 9, 1), (at(.2, .30), at(.46, .12), .8, 0), (at(.2, .62), at(.46, .5), 2.4, 1)):
        g, S = rod(res(A([a, z]), .5), w, .5, K, blk); P.S += inside(S, c)
    body0 = body(p, r).intersection(c); o = A(body0.centroid.coords[0]); th = np.radians(100); R = A([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]); to = A([306, 262]); m = lambda q: (q - o) @ R.T + to
    g = shapely.transform(body0, m); print("hits itself", g.intersection(body(p, r).difference(c)).area)
    P.S = outside(P.S, g.buffer(3.4)) + [dict(s, p=m(s["p"])) for s in piece]
    P.S = outside(P.S, shapely.Polygon([(528, 0), (594, 0), (594, 420), (572, 420)]))
    return L.crop(P.S, (9, 9, 576, 402)), [(180, 60, 150, 110), (380, 190, 110, 110)]
if __name__ == "__main__":
    for n in sys.argv[1:]: S, b = globals()[n](); print(show("q1-" + n, S, T, boxes=b))
