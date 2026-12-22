"""q08: a tilted deck. Plates slip first, cloth last; what slid leaves scrapes that begin at the outline it left."""
from r4_fitting_lib import *
import time
s0 = time.time(); sd = int(sys.argv[1]) if len(sys.argv) > 1 else 3; r = np.random.default_rng(sd); t = things(); S = (720, 440); FL = (0, 0, *S); n = 46
ix = r.permutation(len(t))[:n]; ks = np.exp(r.normal(size=n) * .55) * .62; ks = np.clip(ks, .15, 1.9); gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(ix, ks)]; kind = np.array([t[i]["kind"] for i in ix]); b = Rub(gs, 2.6)
b.x = np.c_[r.uniform(30, S[0] * .8, n), r.uniform(30, S[1] - 30, n), r.uniform(0, 6.283, n)]; b.mu = .1
for k in np.linspace(.1, 1, 50): b.k[:] = k; b.relax(25, FL)
b.relax(2500, FL, tol=1e-3); b.mu = .4; b.w = 6 * b.m / b.m.mean(); b.grip = np.where(kind == "cloth", .5, np.where(kind == "plate", .12, .24)) * np.exp(r.normal(size=n) * .15); x0 = b.x.copy(); path = [x0]; hist = []
for s in np.arange(.08, .56, .04):
    y = b.x.copy()
    for _ in range(45):
        z = b.x.copy(); b.relax(250, FL, tol=2e-3, g=(s, 0.)); path.append(b.x.copy())
        if np.abs(b.x - z)[:, :2].max() < .12: break
    mv = np.linalg.norm(b.x - y, axis=1); hist.append((round(s, 2), *(int((mv[kind == q] > 2).sum()) for q in ("plate", "blank", "cloth")), round(b.w @ b.x[:, 0] / b.w.sum()), len(path)))
    if time.time() - s0 > 55: break
print("tilt, plates/blanks/cloths moving, centre of weight x:"); [print(*h) for h in hist]; print({q: int((kind == q).sum()) for q in ("plate", "blank", "cloth")}, "overlap", round(b.overlap()), round(time.time() - s0), "s"); pickle.dump(dict(path=np.array(path), hist=hist, ix=ix, ks=ks, kind=kind, grip=b.grip), open(W / f"q08-{sd}.pkl", "wb"))
P_ = np.array(path); cut = {}
for sX, *_, L in hist: cut[sX] = L - 1
stop = float(sys.argv[2]) if len(sys.argv) > 2 else .4; e = cut[min(cut, key=lambda q: abs(q - stop))]; P_ = P_[:e + 1]; X = P_[-1]; geo = [put(gs[i], *X[i]) for i in range(n)]; all_ = unary_union(geo); o = []; M = [24, 24]
for i in range(n): o += [{**s, "p": s["p"] + M} for s in drawn(t[ix[i]], *X[i], k=ks[i])]
far = np.linalg.norm(X[:, :2] - P_[0][:, :2], axis=1); print("went more than 20 mm:", {q: int(((far > 20) & (kind == q)).sum()) for q in ("plate", "blank", "cloth")}, "furthest", far.max().round())
for i in np.flatnonzero(far > 8):      # burrs all round the edge, one every 5 mm; the scrape is seen where nothing lies on it now
    R = np.vstack([np.array([l.interpolate(u).coords[0] for u in np.arange(0, l.length, 7.)]) for l in [polys(gs[i])[0].exterior]]); own = put(gs[i], *P_[0][i])
    for z in R:
        p = np.array([rot(q[2]) @ z + q[:2] for q in P_[:, i]]); keep = np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > .25]; p = p[keep]
        if len(p) < 3: continue
        for q in clip(p, all_.buffer(.6), False):
            if LineString(q).length > 3: o.append(dict(p=q + M, w=.28))
draw(o, (S[0] + 48, S[1] + 48), 1500).save(W / f"q08-{sd}-look.jpg"); pickle.dump(o, open(W / f"q08-{sd}-o.pkl", "wb"))
