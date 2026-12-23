"""Rubbed out. One dark mass; shapes are where it was erased along a template, back and forth. What stays are ghosts of the old marks and a smudge lying in the direction of the rubbing."""
from r18_skin_wax import *
from r18_skin_gauze import whole
def rub(mass, gone, size, C=("#1D3B38", "#B4C6BE"), w=(.7, 1.5), sd=1, nap=1.0, boxes=()):
    "gone: (template, direction of rubbing, how much is left 0..1, width of the rubber, open end: 0 none, +1/-1 side along the rubbing where it runs out)"
    M = Mat(size, 9.); x, y = M.x, M.y; mid, low, fine, hair = M.fract(30, 11 + sd, 4), M.fract(130, 1 + sd, 3), M.fract(5, 21 + sd, 3), M.fract(2.2, 31 + sd, 2); on = M.inside(mass); dark = on * (.92 + .16 * low + .10 * mid + .06 * fine); sm = np.zeros_like(x); sa = np.zeros_like(x); r = np.random.default_rng(sd); bare = shapely.Polygon()
    for g, th, left, wd, op in gone:
        i = M.inside(g) > .5; u = A([np.cos(th), np.sin(th)]); v = A([-u[1], u[0]]); c = g.centroid; s, t = (x - c.x) * u[0] + (y - c.y) * u[1], (x - c.x) * v[0] + (y - c.y) * v[1]; wob = t + 1.6 * M.noise(60, 40 + sd); k = np.floor(wob / wd).astype(int); k -= k.min(); q = r.random(k.max() + 1); q2 = r.random(k.max() + 1); f = (wob / wd) % 1.; band = .55 + .45 * np.clip(np.minimum(f, 1 - f) * 4.5, 0, 1); press = band * (.72 + .35 * q[k]); S_ = np.where(i, s, np.nan); L0, L1 = np.nanmin(S_), np.nanmax(S_); z = (s - L0) / (L1 - L0)
        if op: e = z if op > 0 else 1 - z; press = press * sig((.92 - .38 * q2[k] - e) / .035)
        press = np.clip(press * 1.18, 0, 1) * i; dark = dark * (1 - press * (1 - left * (1 + .5 * mid + .5 * fine))); edge = np.exp(-(np.minimum(z, 1 - z) / .10) ** 2); sm = np.maximum(sm, i * np.clip(.30 + .45 * press * (1 - band) + .55 * edge * press + .22 * mid + .10 * q[k], 0, .95) * (press > .12) * on); sa = np.where(i, th, sa)
    a = nap + .22 * low + .10 * mid; S = lay(np.clip(sm, 0, 1) * M.on, sa + .05 * mid, w[1], C[1], 300000, (18, 120), .08, 91 + sd); D = np.clip(dark, 0, 1.6)
    S += lay(np.clip(D, 0, .82) * (D > .06) * M.on, a, w[0], C[0], 500000, (8, 46), .25, 60 + sd) + lay(np.clip((D - .42) * 1.0, 0, .62) * M.on, a + .9 + .2 * mid, w[0], C[0], 500000, (6, 34), .3, 75 + sd)
    al = mass.intersection(shapely.box(9, 9, size[0] - 9, size[1] - 9)); return ease_off(L.crop(clip(S, al.buffer(-.3)), (9, 9, size[0] - 18, size[1] - 18)), size, 5, .2), size, boxes
def u1():
    z = (420., 594.); m = whole(unary_union([wax(1640, 700, 35, 215, 250), wax(1079, 520, 215, 250, 420)]).buffer(1)); g = [(wax(687, 260, 40, 170, 180), .5, .10, 13., 1), (wax(583, 250, 95, 300, 330), -.9, .22, 11., 0), (wax(1613, 330, 10, 180, 400), .15, .05, 15., -1), (wax(552, 130, 200, 330, 130), 1.3, .3, 8., 0), (wax(1087, 90, 60, 330, 480), .6, .08, 9., 1)]
    return rub(m, g, z, boxes=((140, 160), (280, 300), (150, 380)))
def u2():
    z = L.A2; m = whole(wax(813, 820, 165, 320, 200)); g = [(wax(1079, 300, 20, 190, 210), .35, .08, 14., 1), (wax(717, 260, 160, 400, 130), -.7, .20, 11., 0), (wax(989, 260, 20, 430, 270), .1, .06, 13., -1), (wax(687, 110, 200, 300, 330), 1.1, .3, 8., 0)]
    return rub(m, g, z, ("#3A2230", "#D8BDB8"), sd=4, nap=.7, boxes=((190, 200), (400, 110), (400, 260)))
def u3(gs=None, C=("#1D3B38", "#B4C6BE"), sd=1):
    z = (420., 594.); m = whole(unary_union([wax(1640, 700, 35, 215, 250), wax(1079, 520, 215, 250, 420)]).buffer(1)); w_ = lambda *a: whole(wax(*a))
    g = gs or [(w_(687, 280, 40, 175, 170), .5, .08, 14., 1), (w_(683, 300, 62, 330, 235), -.95, .14, 12., -1), (w_(1079, 210, 100, 332, 480), .35, .06, 13., 1), (w_(1640, 130, 20, 95, 330), .5, .22, 10., 0)]
    return rub(m, g, z, C, sd=sd, boxes=((140, 160), (300, 230), (290, 470)))
def u4():
    w_ = lambda *a: whole(wax(*a)); return u3([(w_(556, 330, 128, 215, 165), .35, .07, 15., 1), (w_(552, 330, 78, 110, 300), -.8, .12, 11., 0), (w_(717, 230, 215, 335, 440), .6, .05, 13., -1), (w_(583, 84, 60, 368, 110), 1.0, .2, 8., 0)], ("#2B2440", "#C9BFD2"), 7)
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
