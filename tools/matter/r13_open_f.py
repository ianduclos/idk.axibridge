"""Dancers from above as pegs, and the theft: two tangles in opaque paint, woven by machine's ORDER."""
from r13_open_e import *
import between as B
D = ROOT / ".local/gesture/corpus/dance"
def dancer(f, a, n, step, W, H, near=.6, m=40):
    "Joints seen straight from above, each measured from the hips, so only the turning and reaching is left. Small distances are opened up."
    import loose_body; nm, R, T_ = loose_body.bvh(D / f, step, a, a + n * step); T_ = np.stack(T_, 1); q = T_[:, :, [0, 2]]; q = q - q[:, :1]; s = np.quantile(np.hypot(*q.reshape(-1, 2).T), .99); q = q / s
    keep_ = [j for j in range(1, len(nm)) if "End" not in nm[j]]; q = q[:, keep_]; d = np.hypot(*q.transpose(2, 0, 1)); q = q / np.maximum(d, 1e-9)[..., None] * (np.log1p(d / near) / np.log1p(1 / near))[..., None]
    r = np.random.default_rng(0); q = q + r.normal(0, .004, (1, q.shape[1], 2)); return [nm[j] for j in keep_], np.clip(q * [W / 2 - m, H / 2 - m] + [W / 2, H / 2] + r.normal(0, .02, (1, q.shape[1], 2)), 12, [W - 12, H - 12])
def f0():
    for f in ("e2-stocos/Staccato_FullBody_Take1_proc.bvh", "e2-stocos/Levitation_FullBody_Take1_proc.bvh", "e2mb-unusual/Anna_Raiola.bvh"):
        W, H = 900, 640; t = time.time(); nm, q = dancer(f, 3000, 240, 5, W, H); r = np.random.default_rng(1); q = [z + r.normal(0, 1e-3, z.shape) for z in q]; P = Pegs(q[0], (0, -1, W, H + 1)); ruled(P, 1); n = [P.total()]
        for i, z in enumerate(q[1:]):
            P.move(z); 
            if i % 20 == 19: n.append(P.total())
            if P.total() > 1e6: break
        print(f, len(nm), i, n, round(time.time() - t, 1))
def opaque(name, S, pens, size, why, px=1500, final=False, **k):
    "Paint laid in drawing order (the machine helper's press), saved in my own folder."
    from r13_machine_press import press
    im = press(S, pens, size, px=px, ss=1 if final else 2); plain = [dict(p=A(s["p"], float), w=pens[s["pen"]]["w"], c=pens[s["pen"]]["c"]) for s in S]; print(name, ink_time(plain))
    if not final: im.save(WORK / f"{name}.jpg", quality=90); return
    keep_ = B.draw; B.draw = lambda *a, **kw: im
    try: put(name, plain, size, why, pens={str(i): v for i, v in pens.items()}, picture="opaque, in drawing order", **k)
    finally: B.draw = keep_
def danced(f, a, n, step, W, H, most, cp=1, dolly=0):
    nm, q = dancer(f, a, n, step, W, H); P = Pegs(q[0], (0, -1, W, H + 1)); ruled(P, cp); st = stir(P, q[1:], most); print(f, "pegs", P.n, "seconds", round(st * step / 50, 2), "strands", P.total(), "unsound", sound(P), flush=True); return P
STA, LEV, ANN = "e2-stocos/Staccato_FullBody_Take1_proc.bvh", "e2-stocos/Levitation_FullBody_Take1_proc.bvh", "e2mb-unusual/Anna_Raiola.bvh"
def f1():
    "one dancer, from above"
    W, H = 900, 640; P = danced(STA, 3000, 240, 2, W, H, 14000); return finish(P, W, H, 1.3, .4, 1., (INK, INK, RED, INK, BLUE, INK, YELLOW, INK), "f1", ends="free")
def thick(P, W, H, pitch, r0, ends):
    L = lay(P, pitch, r0, ends=ends); print(P.info, flush=True); return [(k, soften(z)) for k, z in L], P.k
def weave(final=False):
    from r13_machine_order import turns, lifted
    W, H = 900, 640; A1, n1 = thick(danced(LEV, 3000, 240, 5, W, H, 2300), W, H, 4., 2., "free"); B1, n2 = thick(danced(ANN, 3000, 240, 5, W, H, 1500), W, H, 4., 2., (8, H - 8))
    S = [dict(p=z, w=3.6, col=(0, 1, 0, 2)[k * 4 // n1], who=0) for k, z in A1] + [dict(p=z, w=3.6, col=(3, 4, 5)[k * 3 // n2], who=1) for k, z in B1]
    def crowd_(who):
        g = np.zeros((H // 4 + 1, W // 4 + 1))
        for s in S:
            if s["who"] == who: q = (res(s["p"], 2.) / 4).astype(int); m = (q >= 0).all(1) & (q[:, 0] < g.shape[1]) & (q[:, 1] < g.shape[0]); np.add.at(g, (q[m, 1], q[m, 0]), 1)
        return Grid(nd.gaussian_filter(g, 5), W, H)
    c0, c1_ = crowd_(0), crowd_(1)
    def want(p): thin = c0.at(p) < c1_.at(p); o = np.zeros((len(p), 6)); o[:, :3] = thin[:, None]; o[:, 3:] = ~thin[:, None]; return o - .1
    for s in S: s["col0"] = s["col"]
    # every line keeps its own colour; only its turn is chosen
    from r13_machine_order import order
    R, v, top = order(S, want, W, H, .5, tries=3); R = lifted(R, W, H, .5, 2); C = (INK, "#4F7CAC", "#E9DCC0", "#E4572E", "#F2C14E", INK); pens = {i: dict(c=c, w=3.6, cover=1., wet=0.) for i, c in enumerate(C)}
    opaque("f2" if not final else "n10-thin-over-thick", [dict(p=s["p"], pen=s["col"]) for s in R], pens, (W, H), "Two dancers seen from above have each tangled a ruled sheet; both are painted opaque, and only the queue of the lines is chosen, so that wherever one is crowded the other passes over it.", px=5000 if final else 1500, final=final)
def f2(): weave()
def f3(most=7000):
    "the knot, opened"
    W, H = 900, 900; P = danced(STA, 3000, 240, 2, W, H, most); q = P.p[:P.n]; from scipy.spatial import cKDTree
    near_ = np.argsort(np.sort(np.hypot(*(q[:, None] - q[None]).transpose(2, 0, 1)), 1)[:, 12])[0]; c = q[near_] + .01; d = np.sort(np.hypot(*(q - c).T)); print("distances from the knot", d[[2, 6, 12, 25, 40, -1]].round(1)); t0 = P.total()
    b = P.p[:P.n] + ([W / 2, H / 2] - c); P.p[P.n:] = [[-2000, -2000], [3000, -2000], [3000, 3000], [-2000, 3000]]; print("bad", P.bad()); P.move(b); spread(P, A([W / 2, H / 2]), 6., d[-1], 560.); print("strands", t0, "->", P.total(), "unsound", sound(P))
    return finish(P, W, H, 1.5, .5, 2., (INK, INK, RED, INK, BLUE, INK, YELLOW, INK), "f3", ends="free")
def f4(seed=33, n=30, name="f4"):
    "countries, again"
    W, H = 700, 900; q = wander(n, W, H, 80, 13, seed, 60); P = Pegs(q[0], (-50, -50, W + 50, H + 50)); used = set(); r = np.random.default_rng(seed)
    for s in range(n):
        g = {s}
        if s in used: continue
        for _ in range(3):
            c = [(np.hypot(*(P.p[a] - P.p[b])), b if a in g else a) for a, b in P.edges() if (a in g) != (b in g) and max(a, b) < n and not ({a, b} - g) & used]
            if c: g.add(min(c)[1])
        if len(g) > 2: used |= g; P.loop(g)
    i = stir(P, q[1:], 800); print("step", i, "countries", P.k, [P.total(k) for k in range(P.k)]); L = lay(P, 5.5, 5); print(P.info, crossings(L)); S = []; cols = (INK, BLUE, ORANGE, GREEN, INK, MAGENTA, YELLOW, CYAN)
    for k, z in L: S += fill(Polygon(soften(z)).buffer(0), 1., r.uniform(0, 3), cols[k % len(cols)])
    print(passes(S, (W, H)), ink_time(S)); look(name, S, (W, H)); return S, (W, H)
def f5(rows_=7, name="f5"):
    "bells: plain hunting on eight, and in the fifth row two ringers miss each other"
    n = 8; W, H = 900, 640; rr = np.random.default_rng(4); y = np.linspace(80, H - 80, n); xx = W * A([.30, .62, .44, .75, .28, .58, .72, .40]); r = list(range(n)); Q = [np.c_[xx, y]]; pn = [(), (0, 7)] * 8
    for t, p in enumerate(pn[:rows_]):
        a = r[:]; r = r[:]; i = 0; p = (2, 3) if t == 4 else p
        while i < n:
            if i in p or i + 1 >= n: i += 1
            else: r[i], r[i + 1] = r[i + 1], r[i]; i += 2
        for h in np.linspace(0, np.pi, 9)[1:]:
            z = np.zeros((n, 2))
            for b in range(n): i, j = a.index(b), r.index(b); c = A([xx[i] + xx[j], y[i] + y[j]]) / 2; v = A([xx[i], y[i]]) - c; sg = 1 if min(i, j) % 2 == 0 else -1; z[b] = c + v * np.cos(h) + sg * .35 * A([-v[1], v[0]]) * np.sin(h)
            Q.append(z + rr.normal(0, .02, z.shape))
    P = Pegs(Q[0], (0, -1, W, H + 1)); ruled(P, 1); P.path(Q[1:]); print("row", r, P.total(), flush=True); return finish(P, W, H, 1.8, .7, 4, (INK, RED, INK, INK, INK, BLUE, INK, INK, YELLOW), name, ends="free")
def s9(): put("n09-seven-countries", *f4(), "Seven countries, each once a small patch round three or four pegs, stirred until they are all neighbours; each is still in one piece and none touches another.")
def s10(): weave(True)
def s11():
    S, size = f3(); S = [{**s, "p": A(q)[::2]} for s in S for q in clip(s["p"], 0, 0, *size) if len(q) > 6]; put("n11-one-hand-less-than-a-second", S, size, "The knot that one hand of a dancer, seen from above, winds into ruled paper in 0.8 seconds of staccato, opened up so that its lines have room.")
def s12(): put("n12-two-ringers-miss", *f5(), "Eight bells ring seven rows of plain hunting; every change of places is a half turn of two pegs, and in the fifth row two ringers fail to change.")
if __name__ == "__main__":
    for a in sys.argv[1:]: globals()[a]()
