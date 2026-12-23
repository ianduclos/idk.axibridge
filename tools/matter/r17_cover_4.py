"Black covers its own colours. It is cut hard on one side; on the other it runs, and its dyes come apart, each as far as it can."
from r17_cover_seep import *
K, Y, R, V = "#100F0F", "#EDB83D", "#E4573D", "#6B2C5A"
def a():
    F = rect(20, 20, 574, 400); o, h = (20, 20), 1.; W, H = 554, 380; X, Yy = cells(o, W, H, h)
    q1 = curve([(210, 20), (96, 66), (60, 150), (104, 236), (84, 310), (180, 400)]); q2 = curve([(210, 20), (222, 90), (300, 160), (246, 250), (128, 306), (180, 400)])
    g = Polygon(np.vstack([q1, q2[::-1]])).buffer(0); s = has(g, X, Yy).astype(float); th = threads(len(s), 4)
    k = seep(s, h, 16, 9, 1.5, m=1, thread=th ** 2); v = seep(s, h, 80, 16, 3, m=.6, thread=th); r = seep(s, h, 170, 26, 5, m=.6, thread=th); y = seep(s, h, 300, 34, 8, m=.6, thread=th)
    P = grid((24, 24, 546, 372), 1.); no = X < 0; left = Polygon(np.vstack([q1, [(600, 420), (600, 0)]])).buffer(0); may = has(left.buffer(-.4), P[..., 0], P[..., 1])
    S = []
    for f, c, w, l, sd in ((k, K, 1., 2., 1), (v, V, .7, 3., 2), (r, R, .7, 3., 3), (y, Y, .7, 3., 4)): S += strokes(down(at(f, P, o, h), may, w, l, sd), P, c, w)
    return S
if __name__ == "__main__" and "a" in sys.argv[1:]: go("4a", a(), L.A2, [(230, 130, 130, 100), (60, 180, 130, 100)])
def poolsheet(gap, kn, right, size=L.A2, runs=((10, 5, 1.5), (34, 9, 3), (70, 14, 4), (150, 20, 6)), cols=(K, V, R, Y), left=20, seed=4, how=.3, amount=1.):
    "Two blacks lock along a gap that swells. The left one leaks into it, the right one has a cut lip that stops everything."
    W, H = size; o, h = (0, 0), 1.; X, Yy = cells(o, W, H, h); q = curve(gap); r = prof(q, kn); n = np.gradient(q, axis=0); n = np.c_[-n[:, 1], n[:, 0]] / np.hypot(*n.T)[:, None]; n *= -np.sign(n[:, :1].mean()) * -1
    e1, e2 = q - n * r[:, None], q + n * r[:, None]; top, bot = q[0, 1], q[-1, 1]
    one = Polygon(np.vstack([e1, [(left, bot), (left, top)]])).buffer(0); two = Polygon(np.vstack([e2, right])).buffer(0).difference(one.buffer(.3)); wall = has(two.buffer(.6), X, Yy); s = has(one, X, Yy).astype(float) * amount
    th = threads(len(s), seed, how); F = [seep(s, h, a, b, c, wall=wall, thread=th, m=.7) for a, b, c in runs]
    P = grid((left, top + .5, W - left - 12, bot - top - 1), 1.); free = ~has(two.buffer(.85), P[..., 0], P[..., 1]); ins = has(one.buffer(-.4), P[..., 0], P[..., 1]); S = []
    for i, (f, c) in enumerate(zip(F, cols)):
        D = at(f, P, o, h); D = np.where(ins, 1. if i == 0 else 0, D)      # inside, the black hides its own colours: nothing else is drawn there
        S += strokes(down(D, free, 1. if i == 0 else .7, 1.4 if i == 0 else 2., seed + i), P, c, 1. if i == 0 else .7)
    return S + fat(two, 3., .7, cols[0], .3), one, two
def b():
    S, *_ = poolsheet([(330, 20), (236, 84), (252, 170), (330, 232), (300, 306), (214, 350), (268, 400)], [(0, .5), (.16, 5), (.36, 44), (.53, 15), (.66, 2), (.8, 25), (.93, 2), (1, 1)], [(430, 400), (468, 330), (440, 260), (486, 160), (452, 70), (486, 20)]); return S
if __name__ == "__main__" and "b" in sys.argv[1:]: go("4b", b(), L.A2, [(220, 120, 130, 100), (190, 300, 130, 100)])
def c():
    "Quiet: the big black is only unsure of itself where the opening is widest; a blade stands in front and holds what comes."
    cols = (K, "#5E2748", "#D4566C", "#D9C77A"); F = rect(20, 20, 574, 400); o, h = (0, 0), 1.; X, Yy = cells(o, *L.A2, h)
    e = curve([(372, 20), (318, 60), (214, 112), (196, 190), (290, 238), (396, 262), (404, 318), (338, 352), (322, 400)]); one = Polygon(np.vstack([e, [(20, 400), (20, 20)]])).buffer(0)
    b1 = curve([(384, 20), (372, 80), (330, 150), (352, 212), (408, 258), (413, 322), (372, 362), (330, 400)]); b2 = curve([(384, 20), (424, 90), (470, 150), (440, 215), (424, 262), (452, 330), (420, 380), (330, 400)])
    two = Polygon(np.vstack([b1, b2[::-1]])).buffer(0).difference(one.buffer(.5)); two = max(shapely.get_parts(two), key=lambda g: g.area); wall = has(two.buffer(.6), X, Yy); s = has(one, X, Yy).astype(float); y = Yy[:, 0]
    th = threads(len(s), 11, .22, 2.5, 26); wet = np.exp(-((y - 176) / 40) ** 2) + .35 * np.exp(-((y - 372) / 16) ** 2); th = th * (.05 + wet); P = grid((20.5, 20.5, 560, 379), 1.); free = ~has(two.buffer(.85), P[..., 0], P[..., 1]); ins = has(one.buffer(-.4), P[..., 0], P[..., 1]); S = []
    for i, ((a, b, sl), col) in enumerate(zip(((9, 3, 1), (34, 8, 2), (74, 12, 3), (150, 18, 5)), cols)):
        f = seep(s, h, a, b, sl, wall=wall, thread=th, m=.7); D = at(f, P, o, h); D = np.where(ins, 1. if i == 0 else 0, D); wp = .7 if i else 1.
        S += strokes(down(D, free, wp, 2. if i else 1.2, i + 1, 1. if i else 0), P, col, wp)
    return S + fat(two, 3., .7, K, 1.35)
if __name__ == "__main__" and "c" in sys.argv[1:]: go("4c", c(), L.A2, [(200, 120, 130, 100), (320, 290, 130, 100)])
