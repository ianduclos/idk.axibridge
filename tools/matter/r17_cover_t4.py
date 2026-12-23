"A skin of paint that dried, cracked, lifted and partly fell off."
from r17_cover_t3 import *
def cells(M, step, seed, warp, stretch=1.):
    "Nearest and second nearest of scattered points, with the ground bent first: distance to the crack (mm), which cell, offset from its middle."
    r = np.random.default_rng(seed); n = int(M.W * M.Hh / step ** 2); k = r.uniform([-30, -30], [M.W + 30, M.Hh + 30], (int(n * 1.25), 2)); q = np.stack([M.x + warp * M.noise(step * .55, seed + 1) + warp * .25 * M.noise(step * .12, seed + 3), (M.y + warp * M.noise(step * .55, seed + 2) + warp * .25 * M.noise(step * .12, seed + 4))], -1) * [1, stretch]
    d, i = cKDTree(k * [1, stretch]).query(q.reshape(-1, 2), k=2); a, b = (k * [1, stretch])[i[:, 0]], (k * [1, stretch])[i[:, 1]]; e = np.hypot(*(a - b).T); crack = (d[:, 1] ** 2 - d[:, 0] ** 2) / (2 * np.maximum(e, 1e-6)); o = q.reshape(-1, 2) - a
    return crack.reshape(M.x.shape), i[:, 0].reshape(M.x.shape), o.reshape(M.x.shape + (2,)), len(k)
def a(size=L.A2, C=("#D9C49C", "#CB8078", "#5F958A", "#573450")):
    M = Mat(size, 12.); x, y = M.x, M.y; low, mid, fine = M.fract(110, 3, 3), M.fract(24, 13, 4), M.fract(4, 23, 3); r = np.random.default_rng(4); W = Wall(M)
    M.on = sig((np.minimum(np.minimum(x, M.W - x), np.minimum(y, M.Hh - y)) - 12.5 + 1.1 * M.fract(3, 31, 3)) / .5)
    c1, id1, o1, n1 = cells(M, 58, 7, 11, 1.5); c2, id2, o2, n2 = cells(M, 17, 9, 4, 1.2); small = sig((x * .7 - y * .5 - 120 + 60 * low) / 40)      # towards one corner it breaks small
    w1 = (1.1 + 1.0 * M.fract(30, 41, 3)).clip(-1, 4); w2 = (-1.2 + 2.6 * small + .8 * M.fract(18, 43, 3)).clip(-3, 2.6); gap = np.minimum(c1 - w1, c2 - w2)
    th = r.uniform(0, np.pi, n1)[id1]; th2 = th + r.normal(0, .5, n2)[id2] * small; lost = (r.normal(size=n2)[id2] * .8 + 1.5 * low + 1.1 * (small - .5) + .35 * mid) > 1.75; lift = np.stack([np.cos(1.0 + .8 * low), np.sin(1.0 + .8 * low)], -1); side = np.where(small > .5, (o2 * lift).sum(-1) / 9, (o1 * lift).sum(-1) / 30)
    skin = sig(gap / .22) * ~lost; near = np.exp(-(np.maximum(gap, 0) / 3.2) ** 2)
    W.paint(.62 + .16 * mid, M.curl(60, 5), 1.5, C[0], (10, 46), .6)
    W.paint(.52 + .34 * low + .2 * fine + .3 * (1 - skin), M.curl(10, 7), .7, C[1], (4, 22), 1.)
    W.paint(skin * (.8 + .13 * mid - .5 * near * sig(-side * 3) + .12 * fine), mix(th2, th2, 0), .7, C[2], (4, 26), .22)
    W.paint(skin * (.75 * near * sig(side * 3 - .6) + .34 * sig((side - .55 + .4 * mid) / .2) + .1 * sig((low + mid) / .4)) + .5 * sig((.7 - np.abs(gap)) / .2) * sig((mid + .2) / .3), th2 + 1.1, .5, C[3], (2.5, 11), .4)
    return crop(W.draw(), (10, 10, M.W - 20, M.Hh - 20))
if __name__ == "__main__" and "a" in sys.argv: go("t4a", a(), L.A2, [(260, 170, 60, 45), (440, 60, 60, 45), (80, 280, 60, 45)])
def b(size=L.A2, C=("#DFCDA6", "#C98F84", "#6F8C9C", "#743F5E", "#B7633F"), sd=0):
    "Less stone, more skin: the colour under and over the cracks has its own way and doesn't care where the flakes end."
    M = Mat(size, 12.); x, y = M.x, M.y; low, mid, fine = M.fract(120, 3 + sd, 3), M.fract(26, 13 + sd, 4), M.fract(4, 23, 3); wide = M.fract(150, 63 + sd, 2); r = np.random.default_rng(4 + sd); W = Wall(M)
    M.on = sig((np.minimum(np.minimum(x, M.W - x), np.minimum(y, M.Hh - y)) - 12.5 + 1.1 * M.fract(3, 31, 3)) / .5)
    c1, id1, o1, n1 = cells(M, 76, 17 + sd, 17, 1.7); c2, id2, o2, n2 = cells(M, 20, 9 + sd, 5, 1.3); small = sig((x * .55 + y * .6 - 330 + 70 * low) / 38)
    w1 = (1.3 + 1.5 * M.fract(34, 41, 3)).clip(-1.5, 5); w2 = (-1.6 + 3.2 * small + 1. * M.fract(20, 43, 3)).clip(-3, 3.4); gap = np.minimum(c1 - w1, c2 - w2)
    th = r.uniform(0, np.pi, n1)[id1]; th2 = th + r.normal(0, .6, n2)[id2] * small; lost = (r.normal(size=n2)[id2] * .75 + 1.1 * low + 1.2 * (small - .5) + .35 * mid) > 1.65
    skin = sig(gap / .22) * ~lost; t = sig((.55 * (y - 210) / 60 + 1.5 * wide + .55 * mid) / .55); u = sig((-(x - 330) / 80 + 1.3 * low + .7 * mid) / .5); rub = sig((M.fract(9, 71, 4) + .4) / .35)
    W.paint(.66 + .12 * mid, M.curl(60, 5), 1.5, C[0], (12, 56), .6)
    W.paint((.2 + .26 * low + .16 * fine).clip(.0) * (1 - .5 * skin) + .12, M.curl(12, 7), .7, C[1], (12, 44), 1.)
    W.paint(skin * (.3 + .62 * (1 - t) + .1 * mid) * (1 - .35 * u), th2, 1., C[2], (9, 46), .22)
    W.paint(skin * ((.04 + .82 * t) * (.55 + .5 * rub)), th2 + .5, .7, C[3], (7, 30), .35)
    W.paint(skin * (.72 * u * (.35 + .75 * rub)) + .3 * u * (1 - skin) * rub, th2 - .55, .7, C[4], (5, 26), .4)
    W.paint(.62 * sig((.55 - np.abs(gap + .35)) / .2) * sig((mid + .5 * low) / .3), th1 := th2 + 1.2, .5, C[3], (2.5, 9), .5)
    return crop(W.draw(), (10, 10, M.W - 20, M.Hh - 20))
if __name__ == "__main__" and "b" in sys.argv: go("t4b", b(), L.A2, [(260, 170, 60, 45), (440, 60, 60, 45), (120, 280, 60, 45)])
if __name__ == "__main__" and "keep" in sys.argv: save("t02-a-skin-that-let-go", b(), "A skin of paint that dried too fast: it cracked, opened and fell off in places. The colours under and over the cracks go their own way and don't care where a flake ends.", T)
