from r4_fitting_lib import *
import r4_fitting_q09 as Q
o, G = Q.o, Q.G; M = [20, 20]; S = (680, 490)
save(T, "q09-draught", o, S, 11, dict(lines=150), px=3200)
raw = [i for i, g in enumerate(G) if all(LineString(q["p"] - M).distance(g) > 3 for q in o)]; p = list(o)
for i in raw: p += [{**s, "p": s["p"] + M} for s in drawn(t[Q.ix[i]] if 0 else Q.t[Q.ix[i]], *Q.b.x[i], k=Q.ks[i])]
print(len(raw)); save(T, "q09-what-stays-raw", p, S, 11, dict(raw=len(raw)), px=3200)
