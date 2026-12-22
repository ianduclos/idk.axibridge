"""Q4: can the openings in the written lands be closed by each other's measured sides? No turning: bearings are fixed."""
import sys, json; sys.path.insert(0, "tools/matter")
import numpy as np
from shapely.geometry import Polygon
from ink import save
D = [np.array(d["calls"]) for d in json.load(open(sys.argv[1]))]
W = [np.vstack([[0, 0], np.cumsum(c, 0)]) for c in D]
def poly(p): return Polygon(p).buffer(0)
def fits(W, tol=.12, room=.15):
    out = []
    for i, a in enumerate(W):
        g = a[0]-a[-1]; G = np.hypot(*g)
        if G < 40: continue
        A = poly(a)
        for j, b in enumerate(W):
            if i == j: continue
            B = poly(b); 
            for m in range(len(b)):
                for n in range(len(b)):
                    if m == n: continue
                    e = np.hypot(*((b[n]-b[m])-g))
                    if e > tol*G: continue
                    o = a[-1]-b[m]+(g-(b[n]-b[m]))/2
                    ov = A.intersection(Polygon(np.asarray(b)+o).buffer(0)).area/max(min(A.area, B.area), 1)
                    if ov < room: out.append((abs(n-m) != 1, ov, e/G, i, j, m, n, o))
    return out
F = fits(W); hit = {f[3] for f in F}; opn = sum(np.hypot(*(a[0]-a[-1])) >= 40 for a in W)
print("openings", opn, "with a partner", len(hit), "fits", len(F))
rng = np.random.default_rng(1); ch = []
for t in range(12):
    R = []
    for a in W:
        th = rng.uniform(0, 2*np.pi); R.append(a @ np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]))
    ch.append(len({f[3] for f in fits(R)}))
print("same lands turned at random:", ch)
# assemble: start from the biggest, let each opening call its best neighbour, no overlap with what is there
best = None
for s0 in range(len(W)):
    pos = {s0: np.zeros(2)}; go = True
    while go:
        go = False; cand = []
        for f in F:
            i, j, o = f[3], f[4], f[7]
            for new, p in ((j, pos.get(i, None) is not None and pos[i]+o), (i, pos.get(j, None) is not None and pos[j]-o)):
                other = i if new == j else j
                if new in pos or other not in pos: continue
                Q = Polygon(W[new]+p).buffer(0)
                ov = max(Q.intersection(Polygon(W[h]+q).buffer(0)).area/max(min(Q.area, poly(W[h]).area), 1) for h, q in pos.items())
                if ov < .15: cand.append((ov+f[2]+.2*f[0], new, p))
        if cand: _, new, p = min(cand, key=lambda c: c[0]); pos[new] = p; go = True
    if best is None or len(pos) > len(best): best = pos
print("placed together", len(best), "of", len(W))
q = np.vstack([W[i]+p for i, p in best.items()]); lo = q.min(0); s = np.ptp(q, axis=0); k = 620/max(s); M = 60
save("r4-free", "q04-openings-closed-by-others", [(W[i]+p-lo)*k+M for i, p in best.items()], size=tuple(s*k+2*M), px=3200, pen=.45, params={"mm_per_pole": k, "deeds": list(best)})
json.dump({str(i): list(p) for i, p in best.items()}, open(sys.argv[2], "w"))
