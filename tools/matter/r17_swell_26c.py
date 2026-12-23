from r17_swell_26b import *
import r17_swell_26 as F
def regions(G, pens, seed, scale, thr):
    X = G.X + 12 * G.noise(12, seed + 1) + 3 * G.noise(2.5, seed + 3); Y = G.Y + 12 * G.noise(12, seed + 2) + 3 * G.noise(2.5, seed + 4); xy = [np.clip(Y / H_ - .5, 0, G.ny - 1), np.clip(X / H_ - .5, 0, G.nx - 1)]; s = .06 + .5 * ease(.5 + .6 * G.noise(35, seed + 7)); return [ease((t + s - map_coordinates(G.noise(scale, seed + 20 + k), xy, order=1)) / s) for k, t in enumerate(thr)]
def bundle(p, q, pens, seed, n=2, sag=.05):
    "long threads through the body, from pin to pin"
    r = np.random.default_rng(seed); return [s for pn in pens for s in hem([(*p, r.normal(0, sag), .02), (*q, 0, 0)], [pn], int(r.integers(1e6)), n, 1., .5) if np.hypot(*(s["p"][0] - s["p"][-1])) > 5][: n * len(pens) * 2]
def make(nm, size, pins, pens, seed, tot=.6, curl=1.7, thr=(.5, .5, .5, .5), scale=60, soft=((200, 250, 1.5),), through=(), boxes=(), save=None, why=""):
    t0 = time.time(); G = Grid2(size); bent = [(p, q) for p, q in zip(pins, pins[1:] + pins[:1]) if p[3]]; S = []
    for p, q in bent: S += [s for s in hem([p, q], pens, seed + int(p[0])) if True] if False else []
    H = hem(pins, pens, seed); P = A([p[:2] for p in pins], float)
    for s in H:          # straight cuts get no thread: the marks stop there by themselves
        a, b = s["p"][0], s["p"][-1]; m = s["p"][len(s["p"]) // 2]; l = np.hypot(*(b - a)); off = abs((m - a)[0] * (b - a)[1] - (m - a)[1] * (b - a)[0]) / max(l, 1e-6)
        if off > .012 * l: S.append(s)
    for i, j, n in through: S += bundle(tuple(P[i]), tuple(P[j]), pens, seed + 7 * i + j, n)
    S = cut(S, size); here = regions(G, pens, seed + 100, scale, thr); V = fields(G, pins, pens, seed, list(soft), tot, curl, 9.)
    for i, (pn, (v, st, a)) in enumerate(zip(pens, V)): s, d = eat(np.clip(v * here[i], 0, 1.2), st, pn["w"], pn["c"], seed=i + 1, ang=a, pull=.2, start=.38, stop=.05, lost=.8); S += s
    print(len(S), round(time.time() - t0, 1)); show(nm, S, size, boxes=boxes); print(round(time.time() - t0, 1))
    if save: L.save(save, S, why, T, size)
PENS2 = [dict(c="#D98873", w=1., tight=1., off=0.), dict(c="#DDB04E", w=1., tight=.35, off=.5), dict(c="#5E9AA0", w=.7, tight=-.35, off=-.4), dict(c="#7E4F86", w=.5, tight=-1., off=.2)]
# a very large arc cut by the paper on the right, a bite with a torn place at its bottom, a horn
PINS2 = [(26, 206, .13, .11), (292, 30, -.3, .1), (300, 70, .25, .1), (334, 46, -.18, .05), (352, 84, .17, .12), (396, 540, 0, 0), (372, 572, -.26, .10), (214, 520, -.05, .07), (247, 318, .8, .1), (239, 305, 0, 0), (226, 322, -.6, .1), (214, 300, -.09, .06), (62, 432, -.1, .1), (14, 232, .6, .1)]
if __name__ == "__main__": make("t6c", (420, 594), PINS2, PENS2, 5, thr=(.7, .45, .35, .2), through=((3, 9, 2), (0, 8, 1), (6, 1, 1)), boxes=[(290, 28), (204, 286), (60, 150)])
