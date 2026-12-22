"""q11 image: only the things that noticed the missing stone, each with where it has been; the rest of the wall is left out."""
from r4_fitting_lib import *
d = pickle.load(open(W / "q11-2.pkl", "rb")); t = things(); P, C, S = d["P1"], d["P0"], d["S"]; k = d["pull"]; n = len(d["ix"]); m = np.linalg.norm(P[-1] - P[0], axis=1); c = np.linalg.norm(C[-1] - C[0], axis=1); mv = [i for i in range(n) if i != k and m[i] > 3 and m[i] > 2 * c[i]]
G = [put(affinity.scale(t[d["ix"][i]]["poly"], d["ks"][i], d["ks"][i], origin=(0, 0)), *P[0][i]) for i in range(n)]; top = min(g.bounds[1] for g in G); M = np.array([25, 25 - top]); print("noticed", len(mv), "of", n, "sizes moved", sorted(m[mv].round(1)), "control on those", c[mv].max().round(1), "left of/right of pulled", sum(P[0][i, 0] < P[0][k, 0] for i in mv), sum(P[0][i, 0] > P[0][k, 0] for i in mv), "pulled x", P[0][k].round(), "their x", sorted(P[0][mv, 0].round()))
o = []
for i in mv:
    o += [{**s, "p": s["p"] + M, "w": .4} for s in drawn(t[d["ix"][i]], *P[-1][i], k=d["ks"][i])]; last = P[-1][i]; g = put(affinity.scale(t[d["ix"][i]]["poly"], d["ks"][i], d["ks"][i], origin=(0, 0)), *last)
    for z in P[::-1, i]:
        if np.linalg.norm(z[:2] - last[:2]) + abs(z[2] - last[2]) * 25 < 1.1: continue
        last = z
        for q in rings(affinity.scale(t[d["ix"][i]]["poly"], d["ks"][i], d["ks"][i], origin=(0, 0))):
            o += [dict(p=w + M, w=.25) for w in clip(putp(q, *z), g, False)]
size = (round(S[0] + 50), round(S[1] - top + 50)); draw(o, size, 1500).save(W / "q11b.jpg")
if len(sys.argv) > 1: save(T, "q11-what-noticed", o, size, 2, dict(noticed=len(mv), of=n), px=3200)
