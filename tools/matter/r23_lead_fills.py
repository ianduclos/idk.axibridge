"""Do mould and the worn surface hold on outlines they weren't made for? Two sets: the three rough outlines of r22_lead_own, and one straight blade with a heavy one beside it (r22 plan c3).
python r23_lead_fills.py FILL SET      FILL: damp drop scraped pelt      SET: own thin"""
import sys, time
from r22_cover_1 import SH, L18
import r22_cover_1 as R22
from r17_cover_t6 import *
from shapely.ops import unary_union
import shapely; from scipy.ndimage import distance_transform_edt as _edt
from r22_lead_own import blob, spike, hook
TH = "r23-lead"; Lz = (594, 420); BOX = shapely.box(-5, -5, 599, 425)
SETS = {"own": [blob, spike, hook], "thin": [g.intersection(BOX) for g in SH["c3"][1]]}
SEEDS = {"own": [(110, 190, 0), (455, 120, 26), (300, 262, 8), (232, 100, 40)], "thin": [(420, 150, 0), (190, 120, 14), (262, 330, 34), (560, 250, 44)]}
def damp(P, key):
    import r21_cover_3 as D
    D.LAY["x"] = (Lz, P, SEEDS[key]); return D.a("x", 23)[0]
def drop(P, key, PENS=(("#DDD8BE", 1.5), ("#A9A0C6", 1.), ("#41716F", .5))):
    "r18 a08: one drop soaked through all of them, its colours coming apart; each shape was turned in the stack, so each has its own, smaller stain."
    at = {"own": [(200, 215, 0., 104), (452, 118, .9, 62), (300, 262, -.6, 80)], "thin": [(196, 150, .8, 80), (430, 160, 0., 112)]}[key]
    M = Mat(Lz, 10.); am = [np.zeros(M.x.shape) for _ in PENS]; ang = np.zeros(M.x.shape); r0, r1, base = M.fract(60, 3, 3), M.noise(2.2, 5, across=26, angle=.5), .5 + .5 * M.fract(120, 8, 2); r2, r3, r4 = M.fract(70, 17, 2), M.fract(24, 37, 4), M.fract(60, 27, 3)
    for k, (g, (ax, ay, turn, reach)) in enumerate(zip(P, at)):
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); de = _edt(on) * H; dx, dy = M.x - ax, M.y - ay; c, s = np.cos(turn), np.sin(turn); u, v = c * dx + s * dy + 297, -s * dx + c * dy + 210; S_ = lambda F: map_coordinates(F, [v / H - .5, u / H - .5], order=1, mode="grid-wrap")
        n = S_(r0); d = np.hypot((u - 297) * .86, v - 210) * (1 + .2 * n) + 2.2 * S_(r1); q = d / reach; tide = lambda t, w: np.exp(-((d - t * reach) / w) ** 2) * (d < t * reach + .5 * w); inside = sig((1 - q) / .012); side = .62 + .38 * np.tanh(1.5 * S_(r2))
        pink = inside * (.34 + .44 * np.exp(-((q - .78) / .3) ** 2) * side) + .55 * tide(1., 2.6) * side; blue = inside * (.86 * np.exp(-(np.clip(q - .06, 0, 9) / .46) ** 2) * (1.05 - .06 * k) * (.8 + .25 * S_(r3)) + .1) + .34 * tide(.66, 3.) * (1.3 - side) + .3 * tide(1., 1.3); paper = .6 + .16 * S_(r4) - .16 * inside * side * sig((.9 - q) / .1)
        gy, gx = np.gradient(gaussian_filter(d, 3)); ring = np.arctan2(gy, gx) + np.pi / 2; near = np.exp(-(np.abs(q - 1) / .06) ** 2) + np.exp(-(np.abs(q - .66) / .05) ** 2); ang = np.where(on, mix(base + turn + .15 * n, ring, np.clip(.25 + near, 0, 1) * (q < 1.1)), ang)
        for i, (x, (_, w)) in enumerate(zip((paper, pink, blue), PENS)): am[i] = np.where(on & (de > .52 * w + .3), np.clip(x, 0, 1.3), am[i])
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((16, 90), (9, 60), (5, 34)))): S += lay(am[i] * M.on, ang, w, c, 260000, lg, .16, 3 + i)
    return crop(S, (10, 10, 574, 400))
def cutout(M, W, P):
    "The surface belongs to the sheet; the outlines only cut it, clean, with marks turning along the contour for the last millimetre."
    T, turn, d = edge(M, unary_union(P), np.ones(M.x.shape), 5)
    for q in W.stack: q["T"] = np.where(d > .52 * q["w"] + .1, q["T"], 0) * T; q["a"] = turn(q["a"])
    return crop(W.draw(260000), (10, 10, 574, 400))
def scraped(P, key):
    M = Mat(Lz, 9.); whole = Piece(shapely.box(-40, -40, 634, 460), 1., 0., (297, 210), (297, 210)); return cutout(M, compose(M, [whole], [np.ones(M.x.shape)], [], FOUR, 4, heat=(.15, -.1)), P)
def pelt(P, key):
    import r18_skin_a as K
    M = Mat(Lz, 9.); x = M.x; M.x = x + 130; W = K.history4(M, nap=-.28 + .45 * M.noise(95, 77), spot=(450, 250)); M.x = x; return cutout(M, W, P)   # moved over, so the dried corner of the first sheet falls off the paper
if __name__ == "__main__":
    n, k = sys.argv[1:3]; t0 = time.time(); P = SETS[k]; S = globals()[n](P, k); dt = time.time() - t0
    out = unary_union(P).buffer(.6); shapely.prepare(out); L_ = shapely.linestrings
    bad = sum(not out.contains(L_(s["p"])) for s in S if len(s["p"]) > 1); m = sum(np.hypot(*np.diff(s["p"], axis=0).T).sum() for s in S) / 1000
    f = L18.look(f"{n}-{k}", S, TH, Lz); L18.look(f"{n}-{k}-crop", S, TH, Lz, box=(60, 60, 150, 110) if k == "own" else (300, 90, 150, 110))
    print(n, k, f, len(S), "strokes", round(m), "m", round(dt, 1), "s; leaving the shapes by .6 mm:", bad)
