"""Whole sheets: some people walk rounds, one hand moves things (or moves them and puts them back)."""
from errand_p6 import *
def sheet_(seed, size, sizes, plan, walkers, hand=.35, handc=ink.INK, warm=100, after=60, fuss=6, rim=8, gap=2, rope=0, ropew=.3, m=1.05, handover=False, near=.0, spread=.2, pts=.0, seam=False):
    """sizes: [(count, rmin, rmax)...] largest first; walkers: [dict(stops, extra, w, c, lane, speed, turn, heavy...)]"""
    r = np.random.default_rng(seed); W, H = size; Th = []
    for n, a, b in sizes:
        k = 0
        for _ in range(5000):
            if k == n: break
            R = r.uniform(a, b); q = (*r.uniform([R*m+rim, R*m+rim], [W-R*m-rim, H-R*m-rim]), r.uniform(0, 6)); B = Thing(shape(r, R) if r.random() < .5 else big(r, R), q, r)
            if all(B.poly().distance(o.poly()) > gap for o in Th): Th.append(B); k += 1
    T = Table(Th, size, rim); home = {i: tuple(B.q) for i, B in enumerate(Th)}; C = []; N = len(Th)
    for d in walkers:
        d = dict(d); d.pop("w", 0); d.pop("c", 0); st, ex = d.pop("stops", None), d.pop("extra", 0); box = d.pop("box", (.05, .05, .95, .95))
        order = list(range(N)) if st is None else list(r.choice(N, min(st, N), replace=False))
        fix, via = d.pop("fix", None), d.pop("via", None)     # fix: own places as fractions; via: order in which they are called on
        C.append(Rounds(T, r, stops=order+list(range(N, N+ex)), extra=[r.uniform([box[0]*W, box[1]*H], [box[2]*W, box[3]*H]) for _ in range(ex)], **d))
        if fix is not None:
            c = C[-1]; M = len(c.mem); base = N+ex
            for i, f in enumerate(fix): c.mem[base+i] = np.array([f[0]*W, f[1]*H])
            c.order = [base+v if v >= 0 else order[-v-1] for v in via]; c.p = c.mem[c.order[-1]].copy()
    A = Hand(r.uniform([8, 8], [W-8, H-8]), {}, r, gap=3, fuss=fuss, rope=Rope(r.uniform([4, 4], [W-4, H-4]), r.uniform([15, 15], [W-15, H-15], (rope, 2))) if rope else None); T.walkers = C; fans = []
    for _ in range(warm): T.tick()
    for what, n in plan:
        if what == "wait":
            for _ in range(n): T.tick()
            continue
        if what == "back": A.goals = home
        elif what == "near": A.goals = {i: (*(B.q[:2]+r.normal(0, 1, 2)*B.R*near), B.q[2]+r.normal(0, .8)) for i, B in enumerate(Th)}
        elif what == "row": A.goals = {i: (W*(.1+.8*(i+.5)/N), H*r.uniform(.45, .55), 0) for i in range(N)}
        else: A.goals = {i: (*r.uniform([spread*W, spread*H], [(1-spread)*W, (1-spread)*H]), r.uniform(0, 6)) for i in range(N)}
        A.tired = {}
        for i in range(n):
            if not A.act(T): break
            if rope: fans.append((A.tight[-1], T.t))
    for _ in range(after): T.tick()
    S = []
    for c, d in zip(C, walkers): S += [{"p": soft(x, 1), "w": d.get("w", .5), "c": d.get("c", ink.INK)} for x in lay(T, c.tr, c.when, seam=seam)]
    if hand: S += [{"p": soft(x, 1), "w": hand, "c": handc} for x in lay(T, A.tr, A.when, over=handover, seam=seam)]
    for l, t in fans: S += [{"p": x, "w": ropew} for x in lay(T, l, np.full(len(l), t))]
    S = [dict(s, p=q) for s in S for q in cut(s["p"], size, 4)]
    print(seed, "N", N, "t", T.t, "laps", [c.lap for c in C], "strokes", len(S), "from home %.1f" % np.mean([err(B.q, home[i], B.R) for i, B in enumerate(Th)]), flush=True); return S, size
def mk(name, *a, **k):
    if (ink.ROOT/"errand/all"/f"{name}.jpg").exists(): return
    S, z = sheet_(*a, **k); ink.save("errand", name, S, z, a[0], dict(a=a[1:], **k))
