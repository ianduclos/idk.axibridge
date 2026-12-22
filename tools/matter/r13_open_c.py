from r13_open_b import *
def spread(P, c, near, far, R, steps=24, centre=None):
    "Fisheye: every peg slides along its own ray from c until distance d becomes R * log(1 + d / near) / log(1 + far / near), about `centre`."
    a = P.p[:P.n].copy(); v = a - c; d = np.hypot(*v.T); t = R * np.log1p(d / near) / np.log1p(far / near); b = c + v / np.maximum(d, 1e-12)[:, None] * t[:, None]
    for z in np.linspace(0, 1, steps + 1)[1:]: P.move(a + (b - a) * z)
def c1(day="2015-06-24", to="2015-06-26", most=5000, cp=5, save_=None, near=.0012):
    "storks asleep: what the error of the satellites did"
    g, n, q = flock(day, to, 300); q = q[:, 2:7] - q[:, 2:7].mean((0, 1)); q = q + np.random.default_rng(0).normal(0, 1e-5, q.shape); print("they sit within m", np.round(np.quantile(np.abs(q), [.5, .99]) * 1000, 1), n[2:7]); H = 8.; f = (-H, -H, H, H)
    P = Pegs(q[0], f); ruled(P, cp); i = stir(P, q[1:], most); i = int(i); print(str(np.datetime64(int(g[i]), "s")), i, P.total(), P.p[:5].round(4).tolist()); return P, g[i]
def finish(P, W, H, pitch, w, r0, cols, name, ends=None, extra=(), view=True):
    L = lay(P, pitch, r0, ends=ends or (6, H - 6)); n = P.k; S = [dict(p=soften(z), w=w, c=cols[min(len(cols) - 1, k * len(cols) // n)]) for k, z in L] + list(extra); print(name, P.info, "crossings", crossings(L), "passes", passes(S, (W, H)), ink_time(S), flush=True)
    if view: look(name, S, (W, H))
    return S, (W, H)
def onto(P, W, H, k, c, steps=1):
    "Scale the world of the pegs onto the sheet (a similarity: nothing can tangle) and give it the sheet as its frame."
    P.p[:P.n] = (P.p[:P.n] - c) * k + [W / 2, H / 2]; P.p[P.n:] = [[0, -1], [W, -1], [W, H + 1], [0, H + 1]]
    if P.bad(): raise ValueError(f"{P.bad()} triangles turned over: peg near the frame")
    return P
def c2(day='2015-06-24', to='2015-06-26', most=3500, near=.004, name='c2', far=6., k=6.0, pitch=1.3):
    "storks to paper"
    P, t = c1(day, to, most, 2); nest = P.p[1:4].mean(0); f = 8; W, H = 900, 900
    P.move(P.p[:5] - nest) ; P.p[5:] -= nest * 0; spread(P, A([0., 0.]), near, far, 2.4); print(P.total(), P.p[:5].round(2)); return finish(onto(P, W, H, W / k, A([0., 0.])), W, H, pitch, .4, 5, (INK, BLUE, INK, RED, INK), name)
def c3(rows_=7, cp=1):
    "bells on a vertical row"
    n = 8; W, H = 900, 640; y = np.linspace(70, H - 70, n); r = list(range(n)); Q = []; rr = np.random.default_rng(1); pn = ([()] + [(0, 7)]) * 7 + [()] + [(0, 1)]
    Q = [np.c_[W / 2 + rr.normal(0, .3, n), y]]
    for p in pn[:rows_]:
        a = r[:]; r = r[:]; i = 0
        while i < n:
            if i in p or i + 1 >= n: i += 1
            else: r[i], r[i + 1] = r[i + 1], r[i]; i += 2
        for h in np.linspace(0, np.pi, 7)[1:]:
            z = np.zeros((n, 2))
            for b in range(n): i, j = a.index(b), r.index(b); m, d = (y[i] + y[j]) / 2, (y[i] - y[j]) / 2; z[b] = [W / 2 + np.sin(h) * d * (1 if min(i, j) % 2 == 0 else -1) + rr.normal(0, .05), m + d * np.cos(h)]
            Q.append(z)
    P = Pegs(Q[0], (0, -1, W, H + 1)); ruled(P, cp); P.path(Q[1:]); print(P.total()); return finish(P, W, H, 1.2, .4, 4, (INK, RED, INK, BLUE, INK, YELLOW, INK, INK, GREEN), "c3")
def c4a(): c4(0)
def c4b(): c4(1)
def c4c(): c4(2)
def score(name, W, H, most, pitch=1.4, w=.35, steps=60, cp=1, cols=C5, tag="score", r0=1.5, m=30, seed=0):
    "Every stroke of an old drawing is the walk of one peg; they all set out together and arrive together."
    q = [res(p, .5) for p in old(name) if len(p) > 1]; q = [p for p in q if np.hypot(*np.diff(p, axis=0).T).sum() > 8]; q = fit(q, (m, m, W - 2 * m, H - 2 * m)); r = np.random.default_rng(seed)
    Q = [A([p[int(t * (len(p) - 1))] for p in q]) + r.normal(0, .05, (len(q), 2)) for t in np.linspace(0, 1, steps + 1)]; P = Pegs(Q[0], (0, -1, W, H + 1)); ruled(P, cp); i = stir(P, Q[1:], most); print(tag, name, "pegs", P.n, "step", i, "of", steps, "strands", P.total(), flush=True); return P, q, i
def c4(k=None):
    for n, a in (("rope/run-past-21", (640, 880)), ("r4-free/q08-only-what-was-sworn", (900, 560)), ("outsider/f06-machine-1-slit", (900, 640)))[slice(k, None if k is None else k + 1)]:
        P, q, i = score(n, *a, 9000); o = finish(P, *a, 1.4, .35, 1.5, C5, "c4-" + n.split("/")[0])
    return o
if __name__ == "__main__":
    for a in sys.argv[1:]: globals()[a]()
