"""Q12, second image: with everyone holding the sworn acres, only the ground that two or more people own."""
import sys; sys.path.insert(0, "tools/matter")
from r4_free_q11 import *
from r4_free_q07 import closing, D as DD
pl, T = settle(); DD[17]["calls"] = D[17]["calls"]; R = []
for i, p, P in pl:
    w, c = closing(i); R.append(Polygon(np.vstack([p, (c+(p[0]-W[i][0]))[1:-1]])).buffer(0))
pairs = [(a, b, R[a].intersection(R[b])) for a in range(len(R)) for b in range(a)]
st = []; tot = 0; kinds = 0
for a, b, g in pairs:
    for s in getattr(g, "geoms", [g]):
        if s.geom_type == "Polygon" and s.area > 160: st.append(np.array(s.exterior.coords)); tot += s.area/160
print(len(st), "patches", round(tot), "acres owned twice")
al = np.vstack(st); lo = al.min(0); k = 1.5; M = 110; sz = tuple(np.ptp(al, axis=0)*k+2*M); print(sz)
save("r4-free", "q12-only-what-is-owned-twice", [(s-lo)*k+M for s in st], size=sz, px=3200, pen=.5, params={"patches": len(st), "acres": round(tot)})
