"""Q6: the settled lands of Q5, after the river has moved for 29 years under the law of Q1. Unclaimed ground counts as nobody's,
and nobody gains by accretion like anyone else."""
import sys, json; sys.path.insert(0, "tools/matter")
import r4_free_q01 as q; from r4_free_q01 import *
from ink import ROOT
q.PX = PX = 6.
P, sh = q.setup(); raw = {y: smooth(resample(p, step=q.STEP), 3) for y, p in river("Watut_River").items()}
o = np.vstack(list(raw.values())).min(0)-1500
J = json.load(open(ROOT/"r4-free/all/q05-lands-taken-to-a-real-river.json")); ids = J["params"]["settled"]
# undo Q5's page scale by matching: Q5 used the extent of river+lands; rebuild it from the lands' own river
import r4_free_q05geo as G
F0 = np.zeros(sh, np.int32)
for n, poly in enumerate(G.lands(sys.argv[1]), 1):
    p = (poly-o)/PX; r, c = polygon(p[:, 1], p[:, 0], sh); F0[r, c] = n
F = q.run(P, F0.copy(), sub=130)
a, b = (np.bincount(x.ravel(), minlength=20)[1:]*PX*PX/4047 for x in (F0, F))
for n in range(len(ids)): print("deed", ids[n], "acres", round(a[n]), "->", round(b[n]), "pieces", label(F == n+1, connectivity=1).max())
print("total", round(a.sum()), round(b.sum()))
st = borders(F, 14, 1.0, labels=np.unique(F[F > 0])); al = np.vstack(st); lo, sz = al.min(0), np.ptp(al, axis=0); k = 600/max(sz)
save("r4-free", "q06-the-same-lands-29-years-later", [(s-lo)*k+45 for s in st], size=tuple(sz*k+90), px=3200, pen=.45)
