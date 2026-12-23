"""Ages of one body; only its shadows; a field without a middle; markers."""
from r14_built_lib import *
from r14_built_b import b1
def f1():
    "the same bells after five, seven and eight rows on the same pegs: the older the line, the finer the pen"
    S = []
    for rows, pitch, w, c in ((5, 5.2, 2., YELLOW), (7, 1.7, .5, RED), (8, 1.3, .3, BLUE)):
        Q = bells(rows, W=440, H=300); P = rung(Q, [(3, 2)]); print(rows, P.total()); L = laid("f1", P, pitch, 2.2); S += strokes(smooth(L, P), w, (c,))
    return middle(S)
def spacing(L, step=.6):
    "For every line: its points every `step` mm and the distance there to the nearest other strand."
    Q = [even_steps(p, step) for _, p in L]; X = np.vstack(Q); own = np.concatenate([np.full(len(q), i) for i, q in enumerate(Q)]); at = np.concatenate([np.arange(len(q)) for q in Q]); d, i = cKDTree(X).query(X, k=14, workers=2); far = (own[i] != own[:, None]) | (np.abs(at[i] - at[:, None]) > 12 / step); d = np.where(far, d, 9.).min(1); n = np.cumsum([0] + [len(q) for q in Q]); return [(k, q, nd.gaussian_filter1d(d[a:b], 3)) for (k, _), q, a, b in zip(L, Q, n[:-1], n[1:])]
def runs(q, m, least):
    e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return [q[a:b] for a, b in zip(e[::2], e[1::2]) if (b - a) >= least]
def f2():
    "one line, drawn only where its neighbours press on it"
    k = 1.2; Q = bells(8, W=430 * k, H=300 * k, miss=(4,)); P = rung(Q, [(6, 2)]); print(P.total()); L = laid("f2", P, 1.05, 2.); S = [dict(p=spare(x), w=.3, c=INK) for _, q, d in spacing(smooth(L, P)) for x in runs(q, d < .62, 8)]; return middle(S)
def f3():
    "forty pegs in a field larger than the paper, every one busy with its neighbours only"
    r = np.random.default_rng(3); g = []
    for x in r.uniform([-60, -60], [660, 480], (4000, 2)):
        if all(np.hypot(*(x - y)) > 74 for y in g): g.append(x)
    q = A(g); P = rung([q], [(s, 2) for s in range(0, len(q), 3)]); m = churn(P, 400, 4, 110, 9000); print("pegs", P.n, "lines", P.k, "turns", m, P.total(), sound(P)); L = laid("f3", P, 1.1, 2.5); return strokes(smooth(L, P), .4, (INK, INK, BLUE, INK, RED, YELLOW, INK, GREEN))
def f4():
    "markers: 2 mm, a body of which only a few folds fit on the paper"
    r = np.random.default_rng(8); q = r.uniform([0, 0], [1500, 1000], (900, 2)); g = [q[0]]
    for x in q:
        if all(np.hypot(*(x - y)) > 420 for y in g): g.append(x)
    P = rung([A(g)], [(0, 2), (3, 2)]); m = churn(P, 60, 2, 700, 1500); print("pegs", P.n, "turns", m, P.total()); L = laid("f4", P, 4.6, 14.); return strokes(smooth(L, P, 22.), 2., (ORANGE, BLUE))
def f5():
    "the other half of f2: the same line without the places where it is pressed"
    k = 1.2; Q = bells(8, W=430 * k, H=300 * k, miss=(4,)); P = rung(Q, [(6, 2)]); L = laid("f2", P, 1.05, 2.); a = [dict(p=q, w=.3, c=INK) for _, q, _ in [(0, p, 0) for _, p in smooth(L, P)]]; X = np.vstack([s["p"] for s in a]); m = A([297, 210]) - (X.min(0) + X.max(0)) / 2
    return [dict(p=spare(x) + m, w=.3, c=BLUE) for _, q, d in spacing(smooth(L, P)) for x in runs(q, d >= .62, 8)]
def f6():
    "one peg is far too big"
    r = np.random.default_rng(5); q = [A([330, 200])]; rad = [112.]
    for x in r.uniform([20, 0], [640, 420], (4000, 2)):
        if np.hypot(*(x - q[0])) > 165 and all(np.hypot(*(x - y)) > 105 for y in q[1:]): q.append(x); rad.append(3.)
    P = rung([A(q)], [(1, 2)]); m = churn(P, 90, 11, 260, 2600); at = P.p[:P.n]; big = int(np.argmin(np.hypot(*(at - q[0]).T))); ra = np.full(P.n, 3.); ra[big] = 112.; print("pegs", P.n, "turns", m, P.total(), sound(P)); L = laid("f6", P, 1.2, ra, fan=5.); return middle(strokes(smooth(L, P), .5, (INK, ORANGE)))
def f7():
    "a tall one, standing: sixteen bells one above the other"
    n = 16; r = np.random.default_rng(2); xs = .2 + .6 * ((np.arange(n) * .618) % 1); Q = bells(6, (3,), 440, 690, n, xs, 2, wrong=(6, 7)); P = rung(Q, [(1, 2), (6, 2), (11, 2), (14, 2)]); print(P.total(), [P.total(i) for i in range(P.k)], sound(P)); L = laid("f7", P, 1.1, 2.5); return middle(strokes(smooth(L, P), .4, (INK, GREEN, INK, ORANGE)), (9, 9, 402, 576))
SIZE = dict(f7=(420, 594)); BOX = dict(f7=(9, 9, 402, 576))
if __name__ == "__main__":
    for a in sys.argv[1:]:
        S = globals()[a](); pickle.dump(S, open(WORK / f"{a}.pkl", "wb"))
        if a == "f4": chart(a, S); continue
        look(a, crop(S, BOX.get(a, (9, 9, 576, 402))), T, size=SIZE.get(a, A2))
