from volume_f import *
from volume_c import relief, at, pushed
def fray(seed, N=40, eps=.004, n=900, pt=(1, 1, 1), dims=(34, 28, 6), v=(110, -60, 0), B=None, size=Z, w=.25, ay=.5, ax=.3, h=False, x0=(40, 60, 0), pts=1, m=10, g=600, lo=.8, spin=5, mode="spin", damp=8):
    """the same throw again and again, its spin or start off by a hair: one line until the first knocks, then a crowd"""
    r = np.random.default_rng(seed); q = r.normal(size=4); ww = r.normal(0, spin, 3); cor = box8(*dims); C = []; B = B or [FLOOR(190)]; pick = r.permutation(8)[:pts]
    for i in range(N):
        e = eps*(i-N/2)/N*2; O = toss(r, cor, B, np.array(x0)+(e*40 if mode == "place" else 0), v, n, g=g, w=ww*(1+(e if mode == "spin" else 0)), q=q, damp=damp)
        C += [cam(way(O, cor[j]), ay, ax) for j in pick]
    C, *_ = fit(C, size, m); return S_(C, size, w, h=h)
def g01(): out("g01-same-throw-overlaid", fray(8, 40, .02), Z, 8)
def g02(): out("g02-frays-two-corners", fray(12, 26, .006, n=1300, pts=2, dims=(40, 20, 12), v=(70, -120, 10), damp=5), Z, 12)
def g03(): out("g03-frays-upright", fray(5, 60, .01, n=1000, dims=(30, 30, 4), v=(0, 0, 0), x0=(150, 40, 0), size=V, spin=8, w=.2), V, 5)
def scrawl(i, seed=8, dw=.0022, n=620, cor=box8(34, 28, 6), v=(110, -60, 0)):
    r = np.random.default_rng(seed); q = r.normal(size=4); O = toss(r, cor, [FLOOR(190)], (40, 60, 0), v, n, w=np.array([4., 3, -5])*(1+dw*i), q=q); return [cam(way(O, cor[j]), .5, .45)[:, :2]-[80, 100] for j in (0, 3, 5, 6)]
def g04():  # rows of the same small throw, going round something larger thrown the same way
    S = [dict(s, w=.45) for s in beast(2, size=V, wb=.45, ws=.45, n=1000, v=(40, -90, 20))]; D = dist(S, V); T = []; i = 0
    for y in np.arange(13, 292, 9.2):
        for x in np.arange(11, 210, 9.4):
            i += 1; L = [resample(np.c_[t, t[:, 0]*0]*.052, .15)[:, :2]+[x, y] for t in scrawl(i, dw=.0009, n=480)]; p = np.vstack(L); ix = np.clip((p*2).astype(int), 0, [V[0]*2-1, V[1]*2-1])
            if D[ix[:, 1], ix[:, 0]].min() > .6: T += [{"p": l, "w": .2} for l in L]
    out("g04-writing-round-a-throw", S+T, V, 2)
def g05():  # three cases, each with its wake, nearest last
    S = []; r = np.random.default_rng(77); I = []; W_ = []
    B = ROOM(0, 0, 150, 100, 70)
    for j in range(3):
        d = r.uniform([34, 22, 10], [52, 34, 18]); cor = box8(*d); O = toss(r, cor, B, r.uniform([-80, -60, -30], [80, 0, 30]), r.uniform([-120, -40, -20], [120, 40, 20]), 1100, g=200, damp=3, spin=3); a, b = cor[7], cor[int(r.choice([3, 5, 6]))]
        W_ += [cam(way(O, a+(b-a)*u**1.7), .35, .3, (0, 0, 0)) for u in np.linspace(0, 1, 6)]; I += [cam(np.array([o[:3]+qm(o[3:7])@p for p in cor]), .35, .3, (0, 0, 0)) for o in O[bangs(O, 4)]]
    C, *_ = fit(W_+I, Z, 10); S = S_(C[:18], Z, .25)
    for c8 in sorted(C[18:], key=lambda c: c[:, 2].mean()): S = minus(S, hull(c8).buffer(.6))+[{"p": e[:, :2], "w": .7} for e in solid_edges(c8)]
    out("g05-three-cases", S, Z, 77)
def g06():  # the pushed-things drawing projected on furniture that is not there
    S, z = pushed(8); r = np.random.default_rng(6); up = lambda a: qm(np.array([math.cos(a/2), 0, 0, math.sin(a/2)]))
    B = np.array([body(0, (90, 170, 20), up(.4), (42, 26, 22), 1), body(0, (140, 100, 14), up(-.3), (24, 40, 36), 1), body(4, (70, 90, 0), qm(np.array([.707, 0, .707, 0])), (30, 0, 18), 1)])
    T = np.maximum(np.nan_to_num(relief(B, 0., 218, 300, 2)[:, :, 0], nan=0.), 0); C = []
    for s in S: p = s["p"]; h = at(T[:, :, None], p)[:, 0]; C.append(resample(cam(np.c_[p, h], 0, -.85, (109, 150, 0))))
    C, *_ = fit(C, z, 12); out("g06-projected-on-furniture", [{"p": q, "w": s.get("w", .4), "c": s.get("c", ink.INK)} for s, c in zip(S, C) for q in runs(c[:, :2], inside(c, z))], z, 8)
def g07():  # a chair, only touched
    r = np.random.default_rng(7); R = qm(np.array([.93, .25, .25, .05])); f = lambda p: R@np.array(p, float)+[109, 150, 0]
    B = np.array([body(0, f((x, 45, z)), R, (5, 45, 5), 1) for x in (-42, 42) for z in (-42, 42)]+[body(0, f((0, 0, 0)), R, (50, 6, 50), 1), body(0, f((0, -55, -45)), R, (48, 50, 5), 1)])
    C = throw(r, B, 60, 1300, V, grip=70, turn=.012, stiff=400, corr=80, depth=70); out("g07-touched-chair", [{"p": soft(q[:, :2], 1), "w": .5} for c in C for q in runs(c, (c[:, 4] < .35) & inside(c, V), 12)], V, 7)
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
