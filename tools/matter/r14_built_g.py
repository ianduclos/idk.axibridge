"""Three bodies with air between their lines; a line that snaps where it is pressed."""
from r14_built_lib import *
from r14_built_f import spacing, runs
def scatter(seed, W, H, gap):
    g = []
    for x in np.random.default_rng(seed).uniform([0, 0], [W, H], (900, 2)):
        if all(np.hypot(*(x - y)) > gap for y in g): g.append(x)
    return A(g)
def g1():
    "three inks, three bodies, standing, wide enough apart to let the paper through"
    S = []
    for i, (c, seed, w, at) in enumerate(((YELLOW, 31, 1.5, (0, 0)), (RED, 32, .7, (-30, 90)), (BLUE, 33, .7, (40, -40)))):
        P = rung([scatter(seed, 420, 560, 170)], [(0, 2)]); m = churn(P, 60, seed, 330, (420, 900, 900)[i]); print(c, "pegs", P.n, "turns", m, P.total()); L = laid(f"g1{i}", P, (4.4, 2.6, 2.6)[i], 6.); S += [{**s, "p": s["p"] + at} for s in strokes(smooth(L, P, 10.), w, (c,))]
    return middle(S, (9, 9, 402, 576))
def curl(q, back, turns, r0):
    "The end of a broken line: it has sprung back by `back` mm and rolled up, tighter and tighter, to the radius r0."
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
    if L[-1] < back + 12: return None
    q = q[L < L[-1] - back]; d = q[-1] - q[-6]; a = np.arctan2(d[1], d[0]); n = 160; k = np.linspace(0, 1, n) ** 1.6 / r0; ds = abs(turns) * 2 * np.pi / k.sum(); th = a + np.sign(turns) * np.cumsum(k) * ds; return np.vstack([q, q[-1] + np.cumsum(np.c_[np.cos(th), np.sin(th)] * ds, 0)])
def g2():
    "where the line is pressed below half its room it snaps, and both ends spring back and roll up"
    Q = bells(7, W=520, H=370); P = rung(Q, [(3, 2)]); print(P.total()); L = laid("g2", P, 2.6, 4.); S = []; r = np.random.default_rng(1)
    for _, q, d in spacing(smooth(L, P)):
        for x in runs(q, d > 1.25, 60):
            for _ in range(2):
                y = curl(x, r.gamma(2., 5.), r.uniform(.6, 1.5) * (1 if x[-1][0] > x[-6][0] else -1), r.uniform(1.6, 3.)); x = (x if y is None else y)[::-1]
            S.append(dict(p=spare(x), w=.5, c=INK))
    return middle(S)
if __name__ == "__main__":
    for a in sys.argv[1:]:
        S = globals()[a](); pickle.dump(S, open(WORK / f"{a}.pkl", "wb")); v = dict(g1=((9, 9, 402, 576), (420, 594))).get(a, ((9, 9, 576, 402), A2)); look(a, crop(S, v[0]), T, size=v[1])
