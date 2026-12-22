"""q01, last image: the least that still holds. Bisect the need between staying and falling; draw what is left at the last moment before the cliff."""
from r4_fitting_lib import *
from r4_fitting_q01d import lift
import sys
sd, lo, hi = int(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]); d = pickle.load(open(W / f"q01d-{sd}.pkl", "rb")); t = things("cloth|plate"); gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(d["ix"], d["ks"])]; b = Soft(gs, 3.); b.x = d["x"].copy(); best = None
for _ in range(7):
    m = (lo + hi) / 2; q = lift(b, d["F"], m); print(round(m, 4), q[1].sum(), [len(z) for z in q[2]], flush=True)
    if q[1].sum() > 5: lo, best = m, q
    else: hi = m
best = best or lift(b, d["F"], lo); x, on, R, at, log = best; F = d["F"]; o = []
for i in np.flatnonzero(on): o += drawn(t[d["ix"][i]], *x[i], k=d["ks"][i])
save(T, f"q01-least-that-holds", [{**s, "p": s["p"] + [25, 25]} for s in o], (round(F[0] + 50), round(F[1] + 50)), sd, dict(need=lo, falls_at=hi, stay=int(on.sum())), px=2400)
