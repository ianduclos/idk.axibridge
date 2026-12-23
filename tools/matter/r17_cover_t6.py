"One film of paint, broken. A piece stayed, its neighbour slid. The colours were there before the break and still know each other."
from r17_cover_t4 import *
from r17_cover_crack import film, pick
from shapely.affinity import affine_transform
def neighbours(cells, g): return sorted([c for c in cells if c.area > 900 and c.intersection(g).area < 1 and c.distance(g) < .1], key=lambda c: -c.boundary.intersection(g.boundary).length)
class Piece:
    "A piece of the film laid on the sheet: turned, moved, and able to say where on the film each place of the sheet was."
    def __init__(s, g, k, turn, at, pivot):
        s.c, s.s, s.k, s.p, s.at = np.cos(turn), np.sin(turn), k, A(pivot, float), A(at, float); s.g = affine_transform(g, [k * s.c, -k * s.s, k * s.s, k * s.c, at[0] - k * (s.c * pivot[0] - s.s * pivot[1]), at[1] - k * (s.s * pivot[0] + s.c * pivot[1])]).buffer(0); s.turn = turn
    def film(s, M): d = (M.P - s.at) / s.k; return np.stack([d[..., 0] * s.c + d[..., 1] * s.s + s.p[0], -d[..., 0] * s.s + d[..., 1] * s.c + s.p[1]], -1)
def compose(M, pieces, cuts, stalls, C, sd, small_r=26., heat=(0., 0.)):
    "Fields live on the film, pieces look them up."
    F = Mat(M_SIZE, 0.); f = dict(low=F.fract(120, 3 + sd, 3), mid=F.fract(26, 13 + sd, 4), wide=F.fract(170, 63 + sd, 2), rub=F.fract(9, 71 + sd, 4), warp=F.noise(60, 81 + sd)); u, v, ba = F.path([(-40, 330), (150, 230), (360, 240), (640, 120)]); g = streaks(u, v, 91 + sd, 110, 1.1); f["bl"] = sig((v + 74 + 6 * g) / 5) * sig((52 - v) / .8) * np.clip(.62 + .3 * g + .012 * v, 0, 1.6); f["ridge"] = np.exp(-((v - 53.5) / 1.5) ** 2); r = np.random.default_rng(sd)
    c2, id2, o2, n2 = cells(F, 11, 19 + sd, 3, 1.2); ds = np.full(F.x.shape, 1e9)
    for p in stalls: ds = np.minimum(ds, np.hypot(F.x - p[0], F.y - p[1]))
    shatter = c2 - (3.0 * np.exp(-(ds / small_r) ** 2) - .9); gone = (r.random(n2)[id2] < .75 * np.exp(-(ds / (small_r * .8)) ** 2)); f["sh"] = np.where(gone, 0, sig(shatter / .25)); f["tw"] = r.normal(0, 1., n2)[id2] * np.exp(-(ds / (small_r * 1.5)) ** 2)
    f["ax"], f["ay"] = np.cos(2 * F.curl(120, 95 + sd)), np.sin(2 * F.curl(120, 95 + sd)); f["bx"], f["by"] = np.cos(2 * ba), np.sin(2 * ba); f["fx"], f["fy"] = F.x, F.y
    J = {k: np.zeros(M.x.shape) for k in ("a", "b", "c", "d", "e")}; ang = np.zeros(M.x.shape)
    for q, (P, cut) in enumerate(zip(pieces, cuts)):
        z = P.film(M); at_ = lambda k, m="wrap": map_coordinates(f[k], [z[..., 1] / H - .5, z[..., 0] / H - .5], order=1, mode=m); w = {k: at_(k) for k in f}
        T_, turn, d = edge(M, P.g, cut, 5 + q, 8, 34); on = T_ * w["sh"]; a0 = .5 * np.arctan2(w["ay"], w["ax"]) + P.turn + w["tw"]; ab = .5 * np.arctan2(w["by"], w["bx"]) + P.turn; bl = w["bl"]; a0 = turn(mix(a0, ab, np.clip(bl * 1.4, 0, 1) * .9))
        t = sig((1.4 * w["wide"] + .5 * w["mid"] + heat[0]) / .5); uu = sig((1.3 * w["low"] + .6 * w["mid"] + heat[1]) / .45); rb = sig((w["rub"] + .3) / .35); lip = np.exp(-((d - .9) / 1.) ** 2) * (cut > .5)
        J["a"] = np.maximum(J["a"], on * (.62 + .14 * w["mid"]).clip(.2, 1)); J["b"] = np.maximum(J["b"], on * (.34 + .5 * (1 - t) + .1 * w["mid"]) * (1 - .55 * np.clip(bl, 0, 1.5)).clip(0) * (1 - .3 * uu))
        J["c"] = np.maximum(J["c"], on * ((.06 + .82 * t * (.5 + .55 * rb)) * (1 - .95 * bl).clip(0) + .5 * w["ridge"] + .45 * lip)); J["d"] = np.maximum(J["d"], on * (.8 * uu * (.35 + .75 * rb) * (1 - .7 * bl).clip(0) + .3 * bl * rb)); ang = np.where(d > -30, np.where(T_ > .02, a0, ang), ang)
    W = Wall(M); W.paint(J["a"], ang + .5, 1.5, C[0], (9, 46), .5); W.paint(J["b"], ang, 1., C[1], (7, 36), .3); W.paint(J["d"], ang - .6, .7, C[3], (5, 24), .45); W.paint(J["c"], ang + .55, .7, C[2], (4, 22), .4)
    return W
M_SIZE = (594, 420); FOUR = ("#DDC79A", "#6D8A9B", "#6E3A58", "#B9623C")
def temper(M, spots, base=1.):
    "The temperament of a contour: a value near each spot, and it changes suddenly."
    p = A([s[:2] for s in spots], float); d = np.stack([np.hypot(M.x - a, M.y - b) / k for a, b, k in [(s[0], s[1], s[3]) for s in spots]]); i = d.argmin(0); v = A([s[2] for s in spots])[i]; return np.where(d.min(0) < 1, v, base)
def a(show_only=False):
    M = Mat(L.A2, 9.); c, l, st = film(22); s, g = pick(c, 22); nb = neighbours(c, g)[0]; x0, y0, x1, y1 = g.bounds; k = 372 / (y1 - y0); pv = ((x0 + x1) / 2, (y0 + y1) / 2); P1 = Piece(g, k, 0., (352, 210), pv); P2 = Piece(nb, k, -.075, (352 - 21, 210 + 9), pv)
    if show_only: return [line(shapely.get_coordinates(q.g.exterior), .7, c_) for q, c_ in ((P1, "#100F0F"), (P2, "#B9623C"))], (g.bounds, nb.bounds)
    W = compose(M, [P1, P2], [temper(M, [(446, 200, 0., 62), (366, 392, -1., 44), (300, 20, 0., 40)]), temper(M, [(60, 330, -.8, 90)])], st, FOUR, 0); return crop(W.draw(260000), (10, 10, 574, 400))
if __name__ == "__main__" and "a0" in sys.argv: S, b = a(True); print(b); L.look("t6-plain", crop(S, (9, 9, 576, 402)), T)
if __name__ == "__main__" and "a" in sys.argv: go("t6a", a(), L.A2, [(170, 190, 60, 45), (60, 60, 60, 45), (330, 200, 60, 45)])
def b(show_only=False):
    "Standing. The piece that stayed, nearly as high as the paper; of the one that slid only the point is left on the sheet."
    M = Mat((420, 594), 9.); c, l, st = film(22); s, g = pick(c, 22); nb = neighbours(c, g)[0]; x0, y0, x1, y1 = g.bounds; k = 548 / (y1 - y0); pv = ((x0 + x1) / 2, (y0 + y1) / 2); P1 = Piece(g, k, .03, (252, 298), pv); P2 = Piece(nb, k, -.045, (252 - 34, 298 + 6), pv)
    if show_only: return [line(shapely.get_coordinates(q.g.exterior), .7, c_) for q, c_ in ((P1, "#100F0F"), (P2, "#B9623C"))]
    W = compose(M, [P1, P2], [temper(M, [(392, 300, 0., 84), (210, 570, -1., 58)]), temper(M, [(40, 470, 0., 90)])], st, FOUR, 4, 30., (.15, -.1)); return crop(W.draw(260000), (10, 10, 400, 574))
if __name__ == "__main__" and "b" in sys.argv: go("t6b", b(), (420, 594), [(180, 260, 60, 45), (110, 160, 60, 45), (320, 300, 60, 45)])
if __name__ == "__main__" and "keep" in sys.argv: save("t03-the-scrape-was-there-before-the-break", b(), "A film of paint was laid, scraped, and then it broke. One piece stayed, the other slid; the scrape and the colours still run from one to the other across the gap.", T, (420, 594))
