"""q11: a wall of unrelated things under its own weight; one is pulled from the lowest course. Control: the same time with nothing pulled."""
from r4_fitting_lib import *
import time
s0 = time.time(); sd = int(sys.argv[1]); r = np.random.default_rng(sd); t = things(); S = (720., 900.); n = 85; ix = r.integers(0, len(t), n); ks = np.clip(np.exp(r.normal(size=n) * .45) * .62, .22, 1.7); gs = [affinity.scale(Polygon(t[i]["poly"].exterior), k, k, origin=(0, 0)).simplify(.2) for i, k in zip(ix, ks)]; b = Rub(gs, 2.6); FL = (0, 0, *S); G = (0., .15)
b.x = np.c_[r.uniform(30, S[0] - 30, n), r.uniform(330, S[1] - 20, n), r.uniform(0, 6.283, n)]; b.mu = .1
for k in np.linspace(.1, 1, 50): b.k[:] = k; b.relax(25, FL)
[b.relax(2000, FL, g=(0., 1.), tol=1e-3) for _ in range(4)]; b.mu = .3; [b.relax(2000, FL, g=(0., .4), tol=1e-3) for _ in range(3)]; b.mu = .6
for _ in range(14):
    z = b.x.copy(); b.relax(3000, FL, g=G, tol=1e-4)
    if np.abs(b.x - z)[:, :2].max() < .05 or time.time() - s0 > 28: break
x0 = b.x.copy(); print("settled to", np.abs(b.x - z)[:, :2].max().round(3), round(time.time() - s0), "s", flush=True)
def go(pull, T=100):
    b.x = x0.copy(); b.on[:] = True; P = [x0.copy()]
    if pull is not None: b.on[pull] = False
    for _ in range(T): b.relax(300, FL, g=G, tol=1e-4); P.append(b.x.copy())
    return np.array(P), b.log.copy(), b.ld.copy(), b.overlap()
P0, log, ld, ov = go(None); y1 = np.array([b.geo(i).bounds[3] for i in range(n)]); low = [i for i in range(n) if y1[i] > S[1] - 3 and 160 < x0[i, 0] < S[0] - 160]; pull = max(low, key=lambda i: ld[i]); P1, log1, _, _ = go(pull)
d0 = np.linalg.norm(P0[-1] - P0[0], axis=1); d1 = np.linalg.norm(P1[-1] - P1[0], axis=1); d1[pull] = 0; print("seed", sd, "overlap", round(ov), "of", round(b.m.sum()), "| idle control: median", np.median(d0).round(2), "max", d0.max().round(2), "| pulled", pull, "at x", x0[pull, 0].round(), "size", round(gs[pull].area), "| moved >3:", (d1 > 3).sum(), ">10:", (d1 > 10).sum(), ">30:", (d1 > 30).sum(), "max", d1.max().round(1), "still moving at the end", np.abs(P1[-1] - P1[-2])[:, :2].max().round(2), round(time.time() - s0), "s"); pickle.dump(dict(P0=P0, P1=P1, pull=pull, ix=ix, ks=ks, S=S, log1=log1), open(W / f"q11-{sd}.pkl", "wb"))
o = []; X = P1[-1]
for i in range(n):
    if i == pull: continue
    o += drawn(t[ix[i]], *X[i], k=ks[i])
    if d1[i] > 3:
        for z in P1[:-1:3, i]: o += [dict(p=q, w=.2) for q in rings(put(gs[i], *z))]
draw([{**s, "p": s["p"] + [20, -300]} for s in o], (760, 620), 1100).save(W / f"q11-{sd}.jpg")
