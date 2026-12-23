"""More: two bodies on one another; bodies as pegs of a body; a history too long to draw."""
from r14_built_lib import *
def e1():
    "two bodies that know nothing of each other, one yellow and one blue, on one spot"
    S = []
    for i, (c, seed, at) in enumerate(((YELLOW, 5, (0, 0)), (BLUE, 9, (60, -20)))):
        q = np.random.default_rng(seed).uniform([0, 0], [360, 230], (400, 2)); g = [q[0]]
        for x in q:
            if all(np.hypot(*(x - y)) > 95 for y in g): g.append(x)
        q = A(g); P = rung([q], [(0, 2)]); m = churn(P, 60, seed, 200, 1500); print("pegs", P.n, "turns", m, P.total()); L = laid(f"e1{i}", P, 1.9, 4.); S += [{**s, "p": s["p"] + at} for s in strokes(smooth(L, P), 1., (c,))]
    return middle(S)
def small(seed, R, most, pitch, n=6, cols=(INK,), w=.3):
    "a small body, wound until it has `most` crossings and then shrunk into a circle of radius R"
    a = np.arange(n) * 2.4 + seed; q = np.c_[np.cos(a), np.sin(a)] * (12 + 42 * np.sqrt((np.arange(n) + .5) / n))[:, None]; P = rung([q], [(0, 2), (3, 2)]); churn(P, 60, seed, 90, most); L = laid(f"small{seed}", P, pitch, 1.5); L = smooth(L, P, 3.); X = np.vstack([p for _, p in L]); c = (X.min(0) + X.max(0)) / 2; r = np.hypot(*(X - c).T).max(); print("small", seed, P.total(), "shrunk", round(R / r, 2)); return [(k, (p - c) * R / r) for k, p in L], w, cols
def e2():
    "a body whose pegs are bodies"
    q = A([[70, 80], [250, 40], [420, 110], [160, 235], [345, 270.]]); rad = A([40, 30, 46, 34, 38.]); P = rung([q], [(0, 2)]); m = churn(P, 40, 6, 400, 700); print("turns", m, P.total(), sound(P)); L = laid("e2", P, 1.5, rad); S = strokes([(k, bend(p, P.p[:P.n], 12., .16)) for k, p in L], .5, (INK,))
    at = P.p[:P.n]; near = [int(np.argmin(np.hypot(*(q - x).T))) for x in at]
    for i, x in enumerate(at): L2, w, cols = small(20 + i, rad[i] - 3.5, 700, .9, cols=((RED, ORANGE), (BLUE, INK), (YELLOW, RED), (GREEN, BLUE), (RED, BLUE))[i]); S += [{**s, "p": s["p"] + x} for s in strokes(L2, .3, cols)]
    return middle(S)
def e3():
    "the first body rung for sixty rows with a mistake every fifth: only the proportions are left"
    Q = bells(60, tuple(range(4, 60, 5)), W=396, H=276); P = rung(Q, [(3, 2)]); print("a line crossing", f"{float(P.total()):.2e}", "edges"); print("unsound", reduce(P, 3400), sound(P)); L = laid("e3", P, .8, 2.); n = [len(p) for _, p in L]; print("closed lines", len(L), sorted(n)[::-1][:12]); o = np.argsort(np.argsort(n)[::-1]); L = [(int(i), p) for i, (_, p) in zip(o, L)]
    return middle(strokes(smooth(L, P), .3, lambda k: (INK, RED, BLUE, YELLOW, GREEN, ORANGE)[min(k, 5)]))
def e4():
    "e2 again, but the outer line feels the outlines of the bodies it goes round, not discs"
    import shapely
    q = A([[75, 90], [265, 60], [440, 130], [150, 290], [350, 310.]]) * 1.25; rad = A([62, 50, 72, 58, 66.]) * 1.2; P = rung([q], [(0, 2)]); m = churn(P, 60, 3, 420, 1000); print("turns", m, P.total(), sound(P)); L = laid("e4", P, .5, rad + 11, fan=5.); S = []; X = []
    for i, x in enumerate(P.p[:P.n]):
        L2, w, cols = small(40 + i, rad[i], 800, .9, cols=((RED, ORANGE), (BLUE, INK), (YELLOW, RED), (GREEN, BLUE), (INK, YELLOW))[i]); L2 = [(k, p + x) for k, p in L2]; S += strokes(L2, .4, cols)
        g = shapely.concave_hull(shapely.MultiPoint(np.vstack([p[::3] for _, p in L2])), .12).buffer(2.2); c = even_steps(A(g.exterior.coords), 5.)[:-1]; X.append(c)
    X = np.vstack(X); P2 = Pegs(X + np.random.default_rng(0).normal(0, .01, X.shape), wide(X)); take_in(P2, [p for _, p in L]); print("pegs on outlines", P2.n, P2.total(), sound(P2)); L = laid("e4b", P2, 1.5, .8, fan=9.); print("crossings", crossings(L, False)); return middle(S + strokes(smooth(L, P2, 6.), .5, (INK,)))
def keep():
    save("a07-yellow-and-blue-on-one-spot", crop(pickle.load(open(WORK / "e1.pkl", "rb")), (9, 9, 576, 402)), "Two bodies that know nothing of each other, one yellow and one blue, drawn on one spot and cut by the paper; every green is the two inks.", T)
def keep8():
    save("a08-sixty-rows", crop(e3(), (9, 9, 576, 402)), "The bells after sixty rows: the line would cross 2 x 10^19 edges, so only its proportions are drawn, and they fall apart into three closed lines.", T)
if __name__ == "__main__":
    if sys.argv[1].startswith("keep"): globals()[sys.argv[1]](); sys.exit()
    for a in sys.argv[1:]:
        S = globals()[a](); pickle.dump(S, open(WORK / f"{a}.pkl", "wb"))
        try: look(a, S, T)
        except ValueError as e: print(e); look(a, crop(S, (9, 9, 576, 402)), T)
