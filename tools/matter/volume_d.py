from volume_toss import *
Z = (300, 218); V = (218, 300)
def S_(C, size, w=.4, c=ink.INK, h=True, hk={}):
    C = [resample(x) for x in C]; ok = halo(C, size, **hk) if h else [np.ones(len(x), bool) for x in C]; ws = w if isinstance(w, list) else [w]*len(C)
    return [{"p": q, "w": ww, "c": c} for x, o, ww in zip(C, ok, ws) for q in runs(x[:, :2], o & inside(x, size))]
def beast(seed, pts=4, dims=(34, 28, 6), n=1000, v=(110, -60, 0), size=Z, ay=.5, ax=.45, wb=.7, ws=.22):
    r = np.random.default_rng(seed); cor = box8(*dims); O = toss(r, cor, [FLOOR(190)], (40, 60, 0), v, n); pick = r.permutation(8)[:pts]
    T = [way(O, cor[i]) for i in pick]; G = []
    for t in T: s = t.copy(); s[:, 0] += (190-s[:, 1])*.35; s[:, 1] = 190; G.append(s)
    C, k, o = fit([cam(resample(t), ay, ax) for t in T+G], size, 16)
    return S_(C[:pts], size, wb, h=False)+S_(C[pts:], size, ws, h=False)
def d01():
    for s in (1, 2, 3, 4): out(f"d01-thrown-{s}", beast(s), Z, s)
def d02():  # with the solid itself at each bang
    r = np.random.default_rng(2); cor = box8(34, 24, 10); O = toss(r, cor, [FLOOR(190)], (40, 60, 0), (120, -40, 0), 900); T = [cam(resample(way(O, cor[i])), .5, .35) for i in (0, 3, 5, 6)]
    K = [cam(np.array([o[:3]+qm(o[3:7])@p for p in cor]), .5, .35) for o in O[bangs(O, 7)]]; C, k, o = fit(T+K, Z, 14)
    S = S_(C[:4], Z, .35)
    for c8 in C[4:]: S = minus(S, hull(c8))+[{"p": e[:, :2], "w": .9} for e in solid_edges(c8)]
    out("d02-seen-when-it-hits", S, Z, 2)
def d03():  # thrown at a hidden heap; ribbon of near points
    r = np.random.default_rng(3); B = [FLOOR(200), body(0, (140, 165, 0), np.eye(3), (40, 40, 40), 3), body(2, (190, 140, 10), rotm(r), (50, 0, 22), 0)]; cor = box8(30, 20, 8); C = []
    for i in range(5):
        O = toss(r, cor, B, (r.uniform(20, 280), r.uniform(-40, 40), r.uniform(-20, 20)), (r.uniform(-60, 60), 0, 0), 800, spin=9)
        C += [cam(resample(way(O, p)), .3, .35) for p in cor[[0, 7]]]
    C, *_ = fit(C, Z); out("d03-five-throws-at-a-heap", S_(C, Z, .4), Z, 3)
def d04():  # chair
    r = np.random.default_rng(4); O = toss(r, CHAIR, [FLOOR(240)], (30, 60, 0), (90, -80, 0), 1000, spin=5); c = CHAIR-CHAIR.mean(0)
    C, *_ = fit([cam(way(O, p), .5, .3) for p in c], V); out("d04-chair", S_(C, V, [.3]*4+[.8]*4+[.4]*2), V, 4)
def d05():  # weightless, long, one slab, three points near each other on one edge: ribbon that turns inside out
    r = np.random.default_rng(5); cor = box8(70, 45, 8); W = [body(0, (109+s*(260), 150, 0), np.eye(3), (150, 600, 600), 0) for s in (-1, 1)]+[body(0, (109, 150+s*300, 0), np.eye(3), (600, 150, 600), 0) for s in (-1, 1)]+[body(0, (109, 150, s*260), np.eye(3), (600, 600, 150), 0) for s in (-1, 1)]
    O = toss(r, cor, W, (109, 150, 0), (60, 90, 20), 3000, g=0, w=(1.5, 2.5, .7), damp=1); P = [(70, 45, 8), (70, 38, 8), (70, 26, 8), (70, 8, 8), (-70, 45, 8)]
    C = [cam(way(O, np.array(p, float)), .2, .2, (109, 150, 0)) for p in P]; C, *_ = fit(C, V); out("d05-weightless-ribbon", S_(C, V, .35), V, 5)
def d06():  # herd
    S = []; r = np.random.default_rng(6)
    for i in range(12):
        s = beast(100+i, pts=int(r.integers(3, 6)), dims=tuple(r.uniform([20, 14, 4], [44, 34, 14])), n=int(r.integers(400, 1000)), v=(r.uniform(-120, 120), -60, 0), wb=2.6, ws=.9); o = np.array([i % 4*74+3, i//4*72+4])
        S += [{"p": q["p"]*.24+o, "w": q["w"]*.2, "c": q["c"]} for q in s]
    out("d06-twelve-throws", S, Z, 6)
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
