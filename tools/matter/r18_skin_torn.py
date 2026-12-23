"""Torn off. Layers of printed paper, torn one way. On the side the tear came from, the print stops short and the white core of the paper shows; the other sides are the sheet's own clean cut."""
from r18_skin_gauze import *
from r18_skin_wad import wind
def rip(g, th, seed, rough=2.4, core=7.):
    "The sheet with its torn side ragged, and the part of it that still has print."
    r = np.random.default_rng(seed); p = res(shapely.get_coordinates(g.exterior.simplify(.3)), .8); n = len(p); t = np.roll(p, -3, 0) - np.roll(p, 3, 0); nrm = np.c_[t[:, 1], -t[:, 0]]; nrm /= np.hypot(*nrm.T)[:, None] + 1e-9; sg = 1 if shapely.Polygon(p).exterior.is_ccw else -1; nrm *= sg; f = np.clip(nrm @ A([np.cos(th), np.sin(th)]) * 1.5 - .25, 0, 1); f = gaussian_filter1d(f, 4, mode="wrap")
    nz = lambda s: (lambda z: z / z.std())(gaussian_filter1d(r.normal(size=n), s, mode="wrap")); a = rough * (.9 * nz(26) + .45 * nz(6) + .22 * nz(1.4)); b = core * np.clip(.55 + .5 * nz(18) + .25 * nz(5) + .12 * nz(1.5), .06, 2.2); fix = lambda q: max(shapely.get_parts(shapely.make_valid(shapely.Polygon(q))), key=lambda z: z.area if z.geom_type == "Polygon" else 0)
    return fix(p + nrm * (a * f)[:, None]), fix(p + nrm * ((a - b) * f)[:, None])
BLADE = [0]; T4 = ("#BFCFE4", "#E3B53F", "#B8394C", "#232C4A")
def prints(kind, g, M, seed, C=T4):
    "One kind of mark per layer, always the same four pens."
    if g.is_empty: return []
    r = np.random.default_rng(seed); on = M.inside(g); mid, low, fine = M.fract(30, 11 + seed, 4), M.fract(120, 1 + seed, 3), M.fract(5, 21 + seed, 3); W = (1.5, .7, .5, .3); S = []; put = lambda t, a, k, l, turn=.2: clip(lay(np.clip(t, 0, 1.05) * on, a, W[k], C[k], 400000, l, turn, 60 + k + seed), g.buffer(-W[k] * .4)); parts = [q for q in shapely.get_parts(g) if q.geom_type == "Polygon" and q.area > 30]
    if kind == "nap": return put(.62 + .12 * low, .5 + .2 * low, 0, (20, 90)) + put(sig((low + .5 * mid - .1) / .25) * .85, .7 + .2 * low, 3, (6, 30)) + put(sig((-low + .4 * mid - 1.) / .2) * .8, .5, 2, (6, 30))
    if kind == "solid": return put(.78 + .1 * mid, 2.2 + .1 * mid, 2, (10, 60)) + put(.45 + .3 * sig(low / .3) + .1 * fine, .9, 3, (4, 26)) + put(.3 + .1 * fine, 1.6, 1, (10, 50))
    if kind == "thread": return [z for q in parts for z in clip(cloth(q.buffer(1), 1.15, 1.25, [(W[3], C[3]), (W[1], C[1])], [], seed, sway=(9, 58, 1.), slub=.10), q.buffer(-.4))]
    if kind == "loop": return [z for q in parts for z in wind(q, 2.4, W[3], C[3], 1.0, 3.6, 170, seed) + wind(q, 2.4, W[2], C[2], 1.6, 5., 200, seed + 1)]
    if kind == "blade":
        c = A(g.centroid.coords[0]) + [-330, 210]; out = []; f_ = gaussian_filter(np.random.default_rng(seed + BLADE[0]).normal(size=(900, 900)), (5, 26)); f_ /= f_.std(); z_ = gaussian_filter1d(np.random.default_rng(seed + BLADE[0] + 9).normal(size=900), 26); z_ /= z_.std()
        for k, gap in ((0, 1.75), (3, .95), (1, 1.05)):
            for R in np.arange(40, 900, gap):
                R += r.normal() * .12; t = np.arange(-np.pi, np.pi, 1. / R); p = c + R * np.c_[np.cos(t), np.sin(t)]; j = int(R) % 900; v = f_[j, (t * R).astype(int) % 900] * .5 + {0: 1.4, 3: 1.5 * z_[j] - .2, 1: -1.6 * z_[j] - .5}[k]; q = shapely.contains_xy(g, *p.T) & (v > 0); e = np.flatnonzero(np.diff(np.r_[0, q.astype(int), 0]))
                for a, b in zip(e[::2], e[1::2]):
                    if b - a > 5: out += clip([line(p[a:b], W[k], C[k], .02)], g.buffer(-W[k] * .4))
        return out
def torn(sheets, size, th, seed=1, boxes=(), C=T4):
    M = Mat(size, 9.); pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); R = [(rip(whole(g), th + d, seed + 5 * k, ro, co), kind) for k, (g, kind, d, ro, co) in enumerate(sheets)]; S = []; over = shapely.Polygon()
    for k in range(len(R) - 1, -1, -1):
        (al, pr), kind = R[k]; v = pr.difference(over.buffer(.9)).intersection(pa); v = unary_union([q for q in shapely.get_parts(v) if q.area > 260 and q.geom_type == "Polygon"]); print(kind, round(v.area)); S += prints(kind, v, M, seed + 7 * k, C); over = over.union(al)
    S = [q for q in L.crop(S, (9, 9, size[0] - 18, size[1] - 18)) if along(q["p"])[-1] > 1.2 * q["w"]]; S.sort(key=lambda q: -q["w"]); return ease_off(S, size, 5, .18), size, boxes
def t1():
    z = (420., 594.); return torn([(wax(1640, 600, 35, 185, 205), "nap", 0, 2.6, 8.), (wax(1079, 460, 215, 285, 400), "thread", .3, 2.4, 9.), (wax(552, 380, 60, 120, 430), "solid", -.2, 2.6, 7.), (wax(717, 270, 20, 305, 190), "blade", .1, 2.2, 8.), (wax(583, 190, 100, 215, 335), "loop", 0, 2., 6.)], z, -.6, boxes=((190, 190), (270, 330), (120, 400)))
def t2():
    z = (420., 594.); return torn([(wax(1640, 600, 35, 185, 205), "nap", 0, 2.6, 8.), (wax(1079, 480, 215, 270, 365), "thread", .3, 2.6, 9.), (wax(552, 420, 48, 165, 420), "solid", -.2, 2.6, 8.), (wax(717, 290, 200, 270, 455), "blade", .1, 2.2, 8.), (wax(583, 190, 130, 262, 250), "loop", 0, 2., 7.)], z, -.6, boxes=((200, 260), (200, 380), (240, 420)))
def t3():
    z = L.A2; return torn([(wax(1640, 640, 100, 190, 215), "nap", 0, 2.8, 9.), (wax(813, 560, 150, 370, 200), "thread", .3, 2.6, 9.), (wax(687, 330, 250, 460, 270), "solid", -.2, 2.6, 8.), (wax(552, 420, 5, 300, 330), "blade", .1, 2.2, 8.), (wax(1079, 170, 100, 330, 110), "loop", 0, 2., 7.)], z, -.9, seed=3, boxes=((200, 260), (400, 200), (300, 90)))
def t4():
    z = (420., 594.); return torn([(wax(1640, 600, 35, 185, 205), "nap", 0, 2.6, 8.), (wax(1079, 480, 215, 270, 365), "thread", .3, 2.6, 9.), (wax(683, 430, 118, 118, 440), "solid", -.2, 2.6, 8.), (wax(717, 300, 200, 262, 462), "blade", .1, 2.2, 8.), (wax(687, 185, 75, 228, 268), "loop", 0, 2., 8.)], z, -.6, boxes=((190, 240), (150, 380), (240, 420)))
def t5():
    z = (420., 594.); return torn([(wax(813, 640, 200, 215, 170), "nap", 0, 2.8, 9.), (wax(1640, 470, 200, 280, 380), "thread", .3, 2.6, 9.), (wax(989, 380, 60, 110, 400), "solid", -.2, 2.6, 8.), (wax(687, 260, 250, 290, 480), "blade", .1, 2.2, 8.), (wax(556, 150, 200, 200, 285), "loop", 0, 2., 7.)], z, -.6, seed=6, boxes=((190, 240), (150, 380), (240, 420)))
def t6(): BLADE[0] = 40; return t5()
def t7(): BLADE[0] = 71; return t5()
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
