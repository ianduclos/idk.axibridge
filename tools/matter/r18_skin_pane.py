"""Behind reeded glass. The picture is painted once as tone maps; the pane only changes where each point looks. A flute of width p shows m times its own width."""
from r18_skin_wax import *
def pane(shapes, size, glass, p, m, C, w, l, seed=1, tilt=0., boxes=(), nap=.5):
    "shapes: (area, tones per ink at its two ends, direction of the change, nap); later on top. glass: area of the pane."
    M = Mat(size, 9.); x, y = M.x, M.y; r = np.random.default_rng(seed); u = A([np.cos(tilt), np.sin(tilt)]); s = x * u[0] + y * u[1]; ed = np.cumsum(np.r_[s.min(), p * np.exp(r.normal(size=200) * .07)]); k = np.clip(np.searchsorted(ed, s) - 1, 0, 199); c = (ed[k] + ed[k + 1]) / 2; f = (s - c) / (ed[k + 1] - ed[k]) * 2; g = M.inside(glass) > .5; sh = np.where(g, (s - c) * (m - 1) * (1 + .35 * f ** 2), 0); X, Y = x + sh * u[0], y + sh * u[1]; n = len(C); T = np.zeros((n,) + x.shape); a = np.full(x.shape, nap)
    at = lambda Z: map_coordinates(Z, [np.clip(Y * 2, 0, Z.shape[0] - 1), np.clip(X * 2, 0, Z.shape[1] - 1)], order=1, mode="nearest"); mid, fine, low = at(M.fract(30, 11 + seed, 4)), M.fract(4.5, 21 + seed, 3), at(M.fract(120, 5 + seed, 3)); on = np.zeros(x.shape, bool)
    for q, t0, t1, d, an in shapes:
        i = shapely.contains_xy(q, X, Y); e = A([np.cos(d), np.sin(d)]); z = shapely.get_coordinates(q) @ e; v = np.clip((X * e[0] + Y * e[1] - z.min()) / (z.max() - z.min()) + .10 * mid + .12 * low, 0, 1); v = v * v * (3 - 2 * v); on |= i
        for j in range(n): T[j] = np.where(i, t0[j] + (t1[j] - t0[j]) * v + .08 * fine + .07 * mid, T[j])
        a = np.where(i, an + .18 * low + .10 * mid, a)
    rim = np.where(g, np.exp(-((1 - np.abs(f)) / .16) ** 2), 0); S = []; a = np.where(g, a * .45 + .55 * (tilt + np.pi / 2), a) if False else a
    for j in range(n): S += lay(np.clip(T[j] * (1 + (.28 if j == n - 1 else -.25) * rim), 0, 1.05) * on * M.on, a + (.0, .5, -.4, .9)[j], w[j], C[j], 500000, l[j], .18, 60 + j + seed)
    al = unary_union([shapely.box(9, 9, size[0] - 9, size[1] - 9)]); return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .18), size, boxes
R4 = ("#E8D9A0", "#D07A54", "#3F7F86", "#2B2440")
def r1():
    z = L.A2; sh = [(wax(1079, 430, 200, 210, 150), (.7, .1, .7, .0), (.5, .75, .1, .0), .4, .3), (wax(552, 420, 25, 390, 280), (.3, .05, .3, .95), (.7, .8, .1, .1), .2, 1.1), (wax(583, 170, 120, 130, 340), (.8, .5, .0, .2), (.3, .9, .3, .5), 1.2, -.4), (wax(1087, 190, 60, 480, 95), (.6, .0, .9, .5), (.8, .2, .3, .0), 2., .8)]
    return pane(sh, z, shapely.box(262, -9, 520, 500), 21., 2.6, R4, (1.5, .7, .5, .4), ((14, 60), (8, 40), (6, 34), (4, 24)), boxes=((240, 190), (400, 250), (110, 120)))
R5 = ("#CBDDC9", "#D9718A", "#3F5BB0", "#2B2738"); WL = ((1.5, .7, .5, .4), ((14, 60), (8, 40), (6, 34), (4, 24)))
def r2():
    z = L.A2; sh = [(wax(683, 520, 12, 235, 120), (.7, .0, .15, .0), (.45, .1, .85, .3), .2, .35), (wax(556, 330, 150, 420, 285), (.6, .85, .0, .0), (.7, .2, .0, .0), 1.2, 1.2), (wax(1640, 250, 60, 130, 330), (.4, .5, .7, .55), (.7, .2, .2, .0), -.6, -.5), (wax(552, 150, 100, 330, 215), (.0, .3, .5, .9), (.2, .5, .6, .5), .5, .8)]
    return pane(sh, z, shapely.box(208, -9, 700, 500), 31., 2.3, R5, *WL, seed=2, boxes=((200, 80), (400, 250), (110, 300)))
def r3():
    z = (420., 594.); sh = [(wax(1640, 560, 35, 200, 190), (.7, .0, .8, .4), (.5, .1, .15, .0), .9, .5), (wax(813, 420, 100, 300, 400), (.3, .85, .1, .0), (.75, .15, .0, .0), 1.4, 1.3), (wax(989, 280, -40, 130, 470), (.6, .3, .5, .7), (.6, .6, .0, .0), .3, -.4), (wax(717, 120, 80, 330, 120), (.2, .2, .6, .85), (.3, .6, .2, .3), 1., 1.)]
    return pane(sh, z, shapely.Polygon([(-9, 250), (430, 180), (430, 600), (-9, 600)]), 29., 2.4, R5, *WL, seed=5, tilt=-.16, boxes=((160, 230), (290, 380), (110, 450)))
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
