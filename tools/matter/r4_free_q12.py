"""Q11 second image: only nobody's land. Q12: the same territory when every owner insists on the sworn acres: the unmeasured side
swells until the number is true; earlier claims still outrank, so a later swelling stops where it meets someone."""
import sys; sys.path.insert(0, "tools/matter")
from r4_free_q11 import *
from r4_free_q07 import closing, sarea, D as DD
pl, T = settle(); T2 = T.buffer(.05)
holes = [Polygon(r) for g in getattr(T2, "geoms", [T2]) for r in g.interiors]; holes = [h for h in holes if h.area > 200]
b = unary_union(holes).bounds; k = 1.5; M = 75; lo = np.array(b[:2]); sz = ((b[2]-b[0])*k+2*M, (b[3]-b[1])*k+2*M)
save("r4-free", "q11-only-nobodys-land", [(np.array(h.exterior.coords)-lo)*k+M for h in holes], size=sz, px=3200, pen=.5, params={"acres": round(sum(h.area for h in holes)/160)})
# --- quantity
DD[17]["calls"] = D[17]["calls"]; ruled, swell, taken = [], [], None; got, want = 0, 0
for i, p, P in pl:
    try: w, c = closing(i)
    except ValueError: print("no arc can hold the acres:", i); w = W[i]; c = np.array([w[-1], w[0]])
    c = c+(p[0]-W[i][0]); ring = Polygon(np.vstack([p, c[1:-1]])).buffer(0); want += DD[i]["acres"]
    def cut(g): return g if taken is None else g.difference(taken.buffer(-.8))
    for a, e in zip(p[:-1], p[1:]):
        g = cut(LineString([a, e])); ruled += [np.array(s.coords) for s in getattr(g, "geoms", [g]) if not s.is_empty and s.length > 1]
    g = cut(LineString(c)); swell += [np.array(s.coords) for s in getattr(g, "geoms", [g]) if not s.is_empty and s.length > 1]
    new = ring if taken is None else ring.difference(taken); got += new.area/160; taken = ring if taken is None else taken.union(ring)
from shapely.ops import linemerge
m = linemerge([LineString(s) for s in swell]); swell = [np.array(g.coords) for g in getattr(m, "geoms", [m])]
print("acres sworn", round(want), "acres had", round(got))
al = np.vstack(ruled+swell); lo = al.min(0); k = 1.15; M = 60; sz = tuple(np.ptp(al, axis=0)*k+2*M); print(sz)
st = [(q-lo)*k+M for s in ruled for q in chained(s, k, gap=1.9)]+[{"p": (s-lo)*k+M, "w": .5} for s in swell]
save("r4-free", "q12-everyone-insists-on-the-acres", st, size=sz, px=3200, pen=.5, params={"mm_per_pole": k})
