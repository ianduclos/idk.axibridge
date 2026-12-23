"One film, painted, scraped, dried. The blade caught and broke it. One surface, five fates."
from r18_cover_body import *
from r17_cover_crack import film
from r17_cover_t4 import cells
PENS = (("#BDC6CC", 1.5), ("#AD5470", 1.), ("#857C3C", .7), ("#28424F", .7))
def parts(seed=3363, n=8):
    c, l, st = film(seed, n=n); W = rect(0, 0, 594, 420); return [g for g in c if g.intersection(W).area > 7000 and g.intersection(W).area > .72 * g.area], st
def lie(g, st, k, at, piv, slide=(0, 0), turn=0., flip=False):
    "A piece where it was on the film (film point piv lies at `at`), then slid by mm and turned about its own middle."
    c, s = np.cos(turn), np.sin(turn); M = k * A([[c, -s], [s, c]]) @ np.diag([-1. if flip else 1., 1.]); m = A(g.centroid.coords[0]); t = A(at, float) + k * (m - A(piv, float)) + A(slide, float) - M @ m
    return dict(g=shapely.affinity.affine_transform(g, [*M.ravel(), *t]).buffer(0), M=M, t=t, st=st @ M.T + t, flip=flip)
import shapely.affinity
def along_path(z, pts):
    q = silk(res(A(pts, float), 1.), 3, 1.); u = along(q); t = np.gradient(q, axis=0); t /= np.hypot(*t.T)[:, None]; d, i = cKDTree(q).query(z.reshape(-1, 2)); e = z.reshape(-1, 2) - q[i]; sh = z.shape[:2]
    return (u[i] + (e * t[i]).sum(1)).reshape(sh), (e[:, 0] * -t[i, 1] + e[:, 1] * t[i, 0]).reshape(sh), np.arctan2(t[i, 1], t[i, 0]).reshape(sh)
_C = {}
def net(step, seed):
    if (step, seed) not in _C: F = Mat((594, 420), 0.); r = np.random.default_rng(seed); c, i, o, n = cells(F, step, seed, step * .2, 1.4); _C[(step, seed)] = (c, r.uniform(0, 1, n)[i], r.normal(0, 1, n)[i])
    return _C[(step, seed)]
def fated(size, k, at, piv, moves, tempers, TRACK, half, seed, pens, over=(), notes=None):
    g, st = parts(); order = sorted(range(len(g)), key=lambda i: -g[i].area); P = [lie(g[i], st, k, at, piv, *moves[q]) for q, i in enumerate(order)]
    box_ = rect(9, 9, size[0] - 9, size[1] - 9)
    for p in P: p["g"] = unary_union([q for q in shapely.get_parts(p["g"].intersection(box_.buffer(40))) if q.intersection(box_).area > 400])
    for p in P:
        for q in shapely.get_parts(p["g"].intersection(box_)):
            if q.area < 400: p["g"] = max(shapely.get_parts(p["g"].difference(q.buffer(2.5))), key=lambda e: e.area)
    if notes == "plan": return P
    B = Body(size, P, tempers, seed); S_ = lambda m, z: map_coordinates(m, [z[..., 1] / H, z[..., 0] / H], order=1, mode="nearest")
    for i, j, m in over: B.above(i, j, m(B) if callable(m) else m)
    for q in range(len(P)):
        f = B.f(q, film=0); z = f["z"] / k; tn = moves[q][1] if len(moves[q]) > 1 else 0.; fate = FATE[q]
        u, v, a = along_path(z, TRACK); a = a + tn; gr = streaks(u, v, 95 + seed, 120, 1.2); g2 = streaks(u, v, 99 + seed, 34, 5); bite = np.clip(.72 + .34 * gr + .16 * g2 + .55 * v / half, 0, 1.6); bl = sig((v + half + 7 * gr) / 6) * sig((half - v - 1.5 * f["fine"]) / .6) * sig((u - 14 - 8 * gr) / 3) * bite; ridge = np.exp(-((v - half - 1.6) / 1.4) ** 2) * sig((u - 14) / 4) * (1 + .6 * g2).clip(0, 2)
        resid = bl * sig((gr - .15) / .3); resid2 = bl * sig((g2 + .5 * gr - .5) / .3)
        ds = np.min([np.hypot(z[..., 0] - p[0], z[..., 1] - p[1]) for p in st], 0); c, r1, r2 = net(10, 19 + seed); near = np.exp(-(ds / 24) ** 2); chip = np.where(S_(r1, z) < .7 * np.exp(-(ds / 17) ** 2), 0, sig((S_(c, z) - 2.6 * near + .9) / .2)); a0 = mix(f["a"], a, np.clip(bl * 1.4 + (.62 * sig((half + 30 - np.abs(v)) / 9) if fate == "combed" else 0), 0, .93)) + S_(r2, z) * near * .8
        # the history they share
        cold = sig((1.1 * f["wide"] + .7 * f["mid"]) / .55); warm = sig((1.2 * f["low"] + .5 * f["mid"] + .15) / .5); rub = sig((f["rub"] + .25) / .35); on = chip; keep = (1 - .95 * bl).clip(0)
        A0, A1, A2, A3 = .64 + .15 * f["mid"], (.1 + .62 * warm * (.5 + .55 * rub)) * keep + .15 * resid * (.4 + rub), (.08 + .66 * cold * (.45 + .6 * rub)) * keep + .2 * resid2, (.62 * cold * warm * rub + .12) * keep + .5 * ridge + .3 * B.lip(q)
        if fate == "combed": A3 = A3 - .3 * B.lip(q); A1 = A1 * .5 + .2 * sig(gr); A0 = np.maximum(A0, .56); A2 = A2 * .7 + .5 * sig((gr + .3 * g2 - .8) / .2); A3 = A3 * .7
        if fate == "drowned": A2 = np.maximum(A2, .45 + .2 * f["mid"]); A3 = A3 + .42 * rub * sig(f["mid"] + .4); A0 = A0 * .8
        if fate == "dried":
            c2, w1, w2 = net(21, 29 + seed); gap = S_(c2, z) - (.75 + .8 * f["mid"] + .5 * f["low"]).clip(0, 2.4); skin = sig(gap / .2) * (S_(w1, z) > .1); a0 = a0 * 1. + .5 * S_(w2, z); A1, A2, A3 = A1 * (.35 + .9 * skin) + .25 * (1 - skin), A2 * skin, A3 * skin
        if fate == "turned": thr = sig((f["fine"] + .5 * f["rub"] - .1) / .3); A0, A1, A2, A3 = .6 + .16 * f["mid"] - .3 * bl, (A1 * .75 + .1) * thr, (A2 * .8 + .08) * sig((f["fine"] - .4) / .25), (A3 * .7) * sig((f["fine"] + .3 * f["mid"] - .1) / .2) + .25 * B.lip(q)
        L_ = dict(combed=((30, 150), (14, 80), (14, 80), (10, 60)), drowned=((10, 50), (6, 26), (5, 30), (4, 18)), dried=((10, 46), (5, 24), (5, 24), (4, 18)), turned=((12, 60), (3, 12), (3, 10), (4, 20))).get(fate, ((14, 80), (8, 44), (7, 38), (5, 28))); tw = dict(combed=.1, turned=.6).get(fate, .4)
        for pen, (am, off) in enumerate(((A0, .4), (A1, 0.), (A2, .5), (A3, -.5))): B.lay(q, pen, am * on, a0 + off * (.25 if fate == "combed" else 1) * (1 - .8 * np.clip(bl, 0, 1)), L_[pen], tw)
    return B.draw(pens), B
FATE = ("stayed", "combed", "dried", "drowned", "turned")
def a(plan=None):
    size = (420, 594); g, st = parts(); k = 1.19; piv = (225, 215); at = (213, 288)
    moves = [((0, 0), 0.), ((-26, 19), .115), ((-19, 26), -.055), ((-5, 6), .0), ((-10, 14), .36, True)]
    return fated(size, k, at, piv, moves, [[], [], [], [], []], [(420, -60), (300, 90), (170, 220), (60, 450)], 46, 200, PENS, over=[(2, 3, lambda B: sig((B.M.x - 214 + 7 * B.M.noise(9, 5)) / 9)), (4, 0, 1.), (4, 3, 0.), (4, 1, 0.)], notes=plan)
def hot(S, size):
    n = sum(L18.RP.passes(S, size, 4, blot=0.).values()); j, i = np.nonzero(n > 10.5); print("spots over 10:", len(j), sorted({(int(a / 40) * 10, int(b / 40) * 10) for a, b in zip(i, j)})[:14])
if __name__ == "__main__" and __file__.endswith("r18_cover_2.py"):
    if "plan" in sys.argv: P = a("plan"); [print(i, round(p["g"].area), [round(v) for v in p["g"].bounds]) for i, p in enumerate(P)]; L18.plain("2a", [p["g"].intersection(rect(9, 9, 411, 585)) for p in P], T8, (420, 594))
    if "a" in sys.argv: S, B = a(); hot(S, (420, 594)); look("2a", S, (420, 594), [(200, 130), (215, 262), (30, 440)])
    if "keep" in sys.argv: S, B = a(); L18.save("a01-the-blade-caught", S, "One film was painted, scraped and dried; then the blade caught and broke it. One piece stayed, one slid over its neighbour, one was combed, one lies on its back in the gap. The scrape still runs through them.", T8, (420, 594))
