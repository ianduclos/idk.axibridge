import sys, json, time
from between import *
from r13_open_pegs import *
from r13_open_try import storks
T = "r13-open"; WORK = OUT / T / "work"
def look(name, S, size, box=None, px=1500):
    if box: x, y, w, h = box; S = [{**s, "p": q} for s in S for q in clip(s["p"], x, y, w, h)]; size = (w, h)
    draw(S, size, px).save(WORK / f"{name}.jpg", quality=88)
def clip(p, x, y, w, h):
    p = res(p, .5); m = (p[:, 0] > x) & (p[:, 0] < x + w) & (p[:, 1] > y) & (p[:, 1] < y + h); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return [p[a:b] - [x, y] for a, b in zip(e[::2], e[1::2]) if b - a > 1]
def put(name, S, size, why, **k):
    S = [s for s in S if len(s["p"]) > 1]; t = ink_time(S); save(name, S, size, params=dict(why=why, ink=t, **k), thread=T, px=5000); print("saved", name, t)
def ring(P, seeds, size):
    "Grow a connected group of pegs from seeds by nearest edges."
    g = set(seeds); 
    while len(g) < size:
        c = [(np.hypot(*(P.p[a] - P.p[b])), b if a in g else a) for a, b in P.edges() if (a in g) != (b in g) and max(a, b) < P.n]; g.add(min(c)[1])
    return g
def frame(q, m=1.): q = np.vstack(q); lo, hi = q.min(0), q.max(0); d = (hi - lo).max() * m + 1; return (*(lo - d), *(hi + d))
def lines(L, w=.4, cols=(INK,)): return [dict(p=soften(q), w=w, c=cols[k % len(cols)]) for k, q in L]
def crossings(L, soft=True):
    "How often the finished line really crosses itself or another (should be 0)."
    import shapely; q = [shapely.linestrings(np.stack([p[:-1], p[1:]], 1)) for p in ((soften(x) if soft else x) for _, x in L)]; o = np.concatenate([np.full(len(x), i) for i, x in enumerate(q)]); k = np.concatenate([np.arange(len(x)) for x in q]); n = A([len(x) for x in q]); q = np.concatenate(q)
    i, j = shapely.STRtree(q).query(q, predicate="crosses"); m = (i < j) & ~((o[i] == o[j]) & ((abs(k[i] - k[j]) < 2) | (abs(k[i] - k[j]) > n[o[i]] - 2))); return int(m.sum())
def passes(S, size, c=.25):
    "How many times ink lies on one spot: (99.9th percentile, share of the inked paper with more than 5)."
    n = np.zeros((int(size[1] / c) + 2, int(size[0] / c) + 2)); a = np.zeros(n.shape)
    for w in {s["w"] for s in S}:
        a[:] = 0
        for s in S:
            if s["w"] != w: continue
            p = res(s["p"], c); q = (p / c).astype(int); m = (q >= 0).all(1) & (q[:, 0] < n.shape[1]) & (q[:, 1] < n.shape[0]); np.add.at(a, (q[m, 1], q[m, 0]), 1)
        k = max(1, int(round(w / c))); n += nd.uniform_filter(a, 5) * w / c      # mm of pen times its width, per mm2, over 1.25 mm
    v = n[n > .05]; return round(float(np.quantile(v, .999)), 1), round(float((v > 5).mean()), 3)
def stir(P, steps, most, fine=4):
    "Move through steps, stop just before the line would cross more than `most` edges. -> steps done (a fraction counts: each step is cut in `fine`)."
    for i, z in enumerate(steps):
        a = P.p[:P.n].copy()
        for f in range(1, fine + 1):
            old = P.p.copy(), dict(P.T), dict(P.w); P.move(a + (A(z) - a) * f / fine)
            if P.total() > most: P.p, P.T, P.w = old; return i + (f - 1) / fine
    return i + 1
