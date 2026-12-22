"""q07 image: the big cloth and the crumbs still needed when a twentieth of the pressure is left."""
from r4_fitting_lib import *
t = things(); d = pickle.load(open(W / "q07b-2.pkl", "rb")); k = max(i for i, h in enumerate(d["hist"]) if h[1] >= .05); x, on, log = d["states"][k]; F = d["F"]; M = [30, 30]; c0 = np.array(d["c0"]); o = []
for p, w in t[d["big"]]["in"]:
    q = putp(p, *d["place"], d["turn"], d["K"]) - c0; o.append(dict(p=putp(q, *x[0]) + M, w=.5 if w > .35 else .35))
for i in np.flatnonzero(on)[1:]: o += [{**s, "p": s["p"] + M, "w": .3} for s in drawn(t[d["ix"][i - 1]], *x[i], k=d["ks"][i - 1])]
print(d["hist"][k]); save(T, "q07-shored-by-crumbs", o, (round(F[0] + 60), round(F[1] + 60)), 2, dict(crumbs=int(on.sum()) - 1, pressed=float(d["hist"][k][1])), px=3200)
