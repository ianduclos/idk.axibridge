"""Gauzes. Each cloth is only its threads, two families of long lines. A tear pushes the threads aside (they crowd round its rim, none is lost), and the cut edge of the cloth moves with them."""
from r18_skin_wax import *
def tear(p, c, a, L, th, kink=.32):
    "Moves points away from c: at the centre by a (more along th), dying out over L."
    d = p - c; r = np.hypot(*d.T) + 1e-6; t = np.arctan2(d[:, 1], d[:, 0]); ar = a * (1 + .42 * np.cos(2 * (t - th)) + kink * .5 * np.cos(3 * (t - th) + .6)); return c + d / r[:, None] * (r + ar * np.exp(-r / L))[:, None]
def cloth(g, ang, sp, pens, tears, seed, wave=1.3, skew=1.45, thin=.0, slub=.14, sway=(0, 0, 1.), core=0.):
    "g: the cloth as cut, flat. pens: (width, colour) for warp and weft. thin: share of threads drawn out, in runs."
    r = np.random.default_rng(seed); c = A(g.centroid.coords[0]); R = 1.1 * np.hypot(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]); S = []; shapely.prepare(g); f = [(r.uniform(.006, .03), r.uniform(0, 6.3), r.uniform(-.02, .02)) for _ in range(5)]
    for k, (w, col) in enumerate(pens):
        a = ang + k * skew; u = A([np.cos(a), np.sin(a)]); m = A([-u[1], u[0]]); n = int(R / sp); off = np.cumsum(sp * np.exp(.30 * gaussian_filter1d(r.normal(size=n), 1.2) * 1.8 + slub * gaussian_filter1d(r.normal(size=n), 11) * 5)); off -= off.mean(); run = gaussian_filter1d(r.normal(size=n), 2.5) * 3; cut_ = np.quantile(run, thin) if thin else -9e9
        for i, o in enumerate(off):
            if run[i] < cut_: continue
            t = np.arange(-R / 2, R / 2, .8); w_ = sum(np.sin(q * t + p + z * o) for q, p, z in f) * wave * .45 + gaussian_filter1d(r.normal(size=len(t)), 9) * .8; p = c + t[:, None] * u + (o + w_)[:, None] * m; on = shapely.contains_xy(g, *p.T); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            for x, y in zip(e[::2], e[1::2]):
                if y - x < 6: continue
                q = p[x:y]
                if tears: q = q[np.hypot(*(q - tears[0][0]).T) > core] if core else q
                for T in tears: q = tear(q, *T)
                if len(q) < 5: continue
                if sway[0]: q = q + A([np.sin((q[:, 1] * .8 + q[:, 0] * .35) / sway[1] + sway[2]), .6 * np.sin((q[:, 0] - q[:, 1] * .4) / sway[1] * .8 + sway[2] * 2)]).T * sway[0]
                j = np.flatnonzero(np.hypot(*np.diff(q, axis=0).T) > 2.6); S += [line(z, w, col, .02) for z in np.split(q, j + 1) if len(z) > 5]
    return S
Z4 = {"v": (.4, "#2F6F5E"), "m": (.4, "#C0407A"), "u": (.4, "#34489A"), "o": (.7, "#DDAA35")}
def heap(parts, size, hole, slides, boxes, sp=1.35):
    "parts: (flat cloth, angle, two pens, spacing factor, share drawn out). hole: centre, size, reach, direction; slides: how far each cloth slid afterwards."
    S = []; c, a, L, th = hole; from r14_lib import crop
    for k, ((g, ang, pp, f, thin), sl) in enumerate(zip(parts, slides)):
        q = cloth(g, ang, sp * f, [Z4[x] for x in pp], [(A(c, float), a, L, th)], 11 + k, thin=thin); S += [dict(z, p=z["p"] + A(sl)) for z in q]
    S = [s for s in crop(S, (9, 9, size[0] - 18, size[1] - 18)) if along(s["p"])[-1] > 2]; return S, size, boxes
def g1():
    size = L.A2; c = (300, 205); P = [(wax(1640, 470, 95, 150, 150), .3, "vv", 1., .06), (wax(552, 420, 20, 330, 200), 1.0, "mo", 1.15, .1), (wax(687, 340, 200, 440, 260), -.5, "uu", .95, .05), (wax(1079, 260, 160, 250, 330), .75, "ov", 1.1, .12), (wax(583, 150, 60, 360, 170), .1, "mu", .9, .0)]
    return heap(P, size, (c, 24, 46, .9), ((-26, 4), (0, 0), (34, 22), (-8, 38), (12, -34)), ((240, 180), (330, 230), (120, 100)))
def whole(g): "Without its splinters."; q = max(shapely.get_parts(g.buffer(-5).buffer(5)), key=lambda z: z.area); return q
def heap2(parts, size, hole, boxes, sp=1.3, seed=11, slub=.14, core=0., Z=None):
    "parts: (flat cloth, angle, two pens, spacing factor, share drawn out, slid by, sway)"
    c, a, L, th = hole; from r14_lib import crop; S = []
    for k, (g, ang, pp, f, thin, sl, sw) in enumerate(parts): S += [dict(z, p=z["p"] + A(sl)) for z in cloth(whole(g), ang, sp * f, [(Z or Z4)[x] for x in pp], [(A(c, float), a, L, th)], seed + k, thin=thin, sway=sw, slub=slub, core=core)]
    return [s for s in crop(S, (9, 9, size[0] - 18, size[1] - 18)) if along(s["p"])[-1] > 2], size, boxes
def g2():
    c = (300, 215); P = [(wax(1640, 560, 80, 130, 150), .35, "vv", 1.05, .03, (-40, -12), (7, 60, .4)), (wax(813, 470, -30, 390, 250), 1.05, "mo", 1.25, .05, (18, 10), (6, 52, 2.)), (wax(1079, 330, 215, 440, 150), -.45, "uu", 1.0, .03, (56, -46), (6, 66, 4.)), (wax(687, 230, 160, 215, 330), .8, "ov", 1.15, .05, (-14, 62), (5, 50, 1.)), (wax(583, 120, 60, 385, 175), .1, "mu", .85, .0, (0, 0), (3, 40, 3.))]
    return heap2(P, L.A2, (c, 44, 84, .7), ((250, 170), (380, 230), (150, 300)))
def g3():
    c = (215, 270); P = [(wax(552, 640, 100, 150, 200), 1.25, "vv", 1.05, .03, (-22, -40), (8, 70, .4)), (wax(1087, 520, 30, 270, 380), .5, "mo", 1.25, .05, (20, 16), (7, 60, 2.)), (wax(982, 330, 250, 330, 150), -.3, "uu", 1., .03, (40, -34), (6, 66, 4.)), (wax(1337, 230, 10, 95, 470), .8, "ov", 1.1, .05, (-10, 40), (5, 50, 1.)), (wax(1613, 190, 80, 200, 300), .1, "um", .8, .0, (0, 0), (3, 40, 3.))]
    return heap2(P, (420., 594.), (c, 44, 84, 2.), ((150, 230), (260, 330), (60, 420)))
Z5 = {"v": (.4, "#1F5F58"), "m": (.4, "#A62F55"), "u": (.4, "#3B4290"), "o": (.7, "#CDBF86")}
def g4(slip=(552, 175, 118, 188, 322), seed=11, sl5=(0, 0)):
    c = (215, 270); P = [(wax(552, 640, 100, 150, 200), 1.25, "vv", 1.05, 0, (-22, -40), (8, 70, .4)), (wax(1087, 520, 30, 270, 380), .5, "mo", 1.1, 0, (20, 16), (7, 60, 2.)), (wax(982, 330, 250, 330, 150), -.3, "uu", 1., 0, (40, -34), (6, 66, 4.)), (wax(1337, 230, 10, 95, 470), .8, "ov", 1.1, 0, (-10, 40), (5, 50, 1.)), (wax(*slip), .1, "um", .8, 0, sl5, (3, 40, 3.))]
    return heap2(P, (420., 594.), (c, 44, 84, 2.), ((190, 215), (120, 330), (60, 420)), slub=.075, core=5., Z=Z5, seed=seed)
def g5(): return g4((717, 185, 40, 170, 330), 31)
def g6(pens=("mm", "uo", "vv", "ov", "mu"), Z=Z5, seed=31, slip=(717, 185, 40, 170, 330)):
    "g5 with two straight cuts of the scissors where a profile and a thumb stuck out."
    c = (215, 270); big = wax(1087, 520, 30, 270, 380).difference(shapely.Polygon([(121, 466), (78, 620), (260, 620), (260, 500)])); right = wax(982, 330, 250, 330, 150).difference(shapely.box(220, 140, 311, 260))
    P = [(wax(552, 640, 100, 150, 200), 1.25, pens[0], 1.05, 0, (-22, -40), (8, 70, .4)), (big, .5, pens[1], 1.1, 0, (20, 16), (7, 60, 2.)), (right, -.3, pens[2], 1., 0, (40, -34), (6, 66, 4.)), (wax(1337, 230, 10, 95, 470), .8, pens[3], 1.1, 0, (-10, 40), (5, 50, 1.)), (wax(*slip), .1, pens[4], .8, 0, (0, 0), (3, 40, 3.))]
    return heap2(P, (420., 594.), (c, 44, 84, 2.), ((190, 215), (180, 330), (60, 420)), slub=.075, core=5., Z=Z, seed=seed)
def g7(): return g6(("uu", "vo", "mm", "uo", "mv"), dict(Z5, v=(.4, "#2E7A6B"), o=(.7, "#C9C4DC")))
def g8(): return g6(slip=(717, 215, 128, 258, 190))
def g9(): return g6(slip=(552, 270, 62, 262, 215))
def g10():
    "g8 without the ends of thread that float free in the hole."
    S, z, _ = g8(); g = shapely.box(228, 262, 264.5, 288); T = [q for q in S if not (along(q["p"])[-1] < 40 and shapely.contains_xy(g, *q["p"].T).mean() > .5)]; print("floating", len(S) - len(T)); return T, z, ((225, 235), (160, 215), (60, 420))
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
