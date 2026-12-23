"Three hands go in behind a plain black slab. What comes out on the other side is only how much of each was hidden, row by row."
from r17_cover_seep import *
K = "#100F0F"
def weigh(g, ys, x0=0, x1=600): return shapely.length(shapely.intersection(shapely.linestrings([[(x0, y), (x1, y)] for y in ys]), g))
def a(cols=("#5E2748", "#D4566C", "#DDBE62"), seed=3):
    L0 = curve([(214, 18), (206, 130), (216, 270), (204, 402)]); R0 = curve([(300, 18), (312, 120), (288, 250), (306, 402)]); slab = Polygon(np.vstack([L0, R0[::-1]])).buffer(0)
    spec = [("matisse", 14, (60, 30, 330, 300), 14, (6, 26)), ("dance_thrusting", 9, (40, 110, 280, 270), 12, (3, 17)), ("marden", 14, (90, 40, 230, 340), 16, (3, 12))]
    ys = np.arange(20, 400, 1.); S = []; r = np.random.default_rng(seed); xr = np.interp(ys, R0[:, 1], R0[:, 0])
    for i, (n, sd, box, sk, (lo, hi)) in enumerate(spec):
        q = silk(hand(n, sd, 4., box)[0], sk); g = body(q, swell(q, lo, hi, "bend", 30, 50)).intersection(slab); w = weigh(g, ys) * 1.9
        for j, y in enumerate(ys):
            if w[j] < 1: continue
            x = xr[j] + .9; left = w[j]; tail = min(26., left * .45); full = left - tail; c = 1.; a0 = x; x += full + r.uniform(0, 7)
            S.append(dict(p=A([(a0, y), (x, y)]), w=.7, c=cols[i]))
            while tail > .8:                                   # the last of it: strokes shorter, lifts longer
                gap = r.uniform(.8, 2.2) * c; d = min(tail, r.uniform(.5, 1.2) * 7 / c); x += gap + .7; S.append(dict(p=A([(x, y), (x + d, y)]), w=.7, c=cols[i])); x += d; tail -= d + .5; c *= 1.35
        S += [dict(line(p["p"], .7, cols[i])) for p in cutline(q, Polygon([(206, 0), (700, 0), (700, 420), (206, 420)]).union(slab), .7, cols[i], gap=.2)]
    S = [s for s in S if s["p"][:, 0].max() < 582]
    return S + fat(slab, 3., .7, K, 1.5)
if __name__ == "__main__" and "a" in sys.argv[1:]: go("5a", a(), L.A2, [(300, 60, 130, 100), (300, 250, 130, 100)])
def out(ys, x0, w, c, seed, tail=9., pen=.7, every=None):
    "Rows as long as w from x0. Each runs dry on its own over the last mm: a miss or two, then nothing."
    r = np.random.default_rng(seed); S = []; m = gaussian_filter1d(r.normal(size=len(ys)), 3); m /= m.std()
    for j, y in enumerate(ys):
        if w[j] < 2.5: continue
        t = min(tail * (1 + .4 * m[j]), .6 * w[j]); x = x0[j]; full = x + w[j] - t + r.uniform(-1, 1) * t * .5; S.append(dict(p=A([(x, y), (full, y)]), w=pen, c=c)); x = full; d = t * r.uniform(.3, .7)
        while d > .7 and r.random() < .8: x += pen + r.uniform(.5, 1.6) * t * .18; S.append(dict(p=A([(x, y), (x + d, y)]), w=pen, c=c)); x += d; d *= r.uniform(.25, .6)
    return S
def b(cols=("#D4566C", "#5E2748", "#DDBE62")):
    ys = np.arange(16, 405, 1.); slab = Polygon([(92, 15), (214, 15), (226, 405), (104, 405)]); xr = 214 + (ys - 15) * 12 / 390 + .9
    q = silk(hand("matisse", 14, 4., (14, 24, 250, 372))[0], 12); g = body(q, swell(q, 5, 38, "bend", 34, 50)); q2 = silk(hand("river_oxbow", 14, 4., (70, 60, 190, 330))[0], 12); g2 = body(q2, swell(q2, 3, 26, "run", 40, 60))
    w = gaussian_filter1d(weigh(g.intersection(slab), ys), 5) * 2.7; w2 = gaussian_filter1d(weigh(g2.intersection(slab), ys), 5) * 1.9; print(w.max(), w2.max()); w, w2 = np.minimum(w, 335), np.minimum(w2, 335)
    S = out(ys, xr, w, cols[0], 1, 12) + out(ys, xr, w2, cols[1], 2, 7) + cutline(q, Polygon([(92, 0), (700, 0), (700, 420), (105, 420)]), 1., cols[0], gap=.3)
    return S + fat(slab, 3., .7, K, 1.54)
if __name__ == "__main__" and "b" in sys.argv[1:]: go("5b", b(), L.A2, [(300, 60, 130, 100), (300, 250, 130, 100)])
def c(cols=("#D4566C", "#5E2748"), hands=(("shikasta", 3, 3., 244), ("river_bend", 3, 3., 138))):
    "The black closes slowly where the lines go in, so they can be followed a little way, and is cut hard where they come out."
    ys = np.arange(15.5, 405, 1.); slab = Polygon([(192, 15), (300, 15), (312, 405), (204, 405)]); xr = 300 + (ys - 15) * 12 / 390 + 1.1; S = []; r = np.random.default_rng(5)
    for i, (n, sd, l, top) in enumerate(hands):
        q = silk(hand(n, sd, l, (16, 20, 300, 376))[0], 14); g = body(q, swell(q, 3, 34, "bend", 36, 50)).intersection(slab); w = gaussian_filter1d(weigh(g, ys), 9); w = w / w.max() * top
        S += out(ys, xr, w, cols[i], i + 1, (12, 7)[i]) + cutline(q, Polygon([(252, 0), (700, 0), (700, 420), (264, 420)]), 1., cols[i])
    x = 107.5; k = 0
    while x > 0:                                    # upright rows from the cut edge towards the soft one
        t = max(0, (62 - x) / 62); e = 26 * t ** 1.5; a, b = 15.5 + abs(r.normal(0, e)) , 404.5 - abs(r.normal(0, e)); f = lambda y: A([192 + x + (y - 15) * 12 / 390, y])
        S.append(dict(p=A([f(a), f(b)]), w=1., c=K)); x -= .94 + 3.4 * t ** 1.6; k += 1
    return S
if __name__ == "__main__" and "c" in sys.argv[1:]: go("5c", c(), L.A2, [(150, 60, 130, 100), (290, 250, 130, 100)])
