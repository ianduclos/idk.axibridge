"""Q13: the 210 years of Q9 with no boundary drawn at all: only what stood in the ground at the corners. A tree is its rings, one
for every ten years it was found standing (girth forty times too large); a stake is one short stroke along the line it was set to begin."""
import sys, io, contextlib; sys.path.insert(0, "tools/matter")
import ink; real = ink.save; ink.save = lambda *a, **k: None
import r4_free_q09 as q; ink.save = real
import numpy as np
k = 2.6; st = []; q.visit.last = None; years = list(q.DEC); rings = {}
for y in years:
    g = q.visit(y); pos = q.visit.last
    for j in range(q.n):
        if q.die[j] > y: rings[j] = rings.get(j, 0)+1
        else:
            a = np.radians(q.DEC[y]-q.DEC[1790]); R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); u = R @ q.c[j]; u = u/np.hypot(*u)
            st.append(np.array([pos[j]*k, pos[j]*k+u*9]))
t = np.linspace(0, 2*np.pi, 90)
for j, n in rings.items():
    for r in range(n): st.append(q.P0[j]*k+(1.2+.95*r)*np.c_[np.cos(t), np.sin(t)])
al = np.vstack(st); lo = al.min(0)-[70, 70]; sz = np.ptp(al, axis=0)+[140, 140]
real("r4-free", "q13-only-trees-and-stakes", [s-lo for s in st], size=tuple(sz), px=3200, pen=.5, seed=6, params={"deed": 6, "tree_girth_exaggerated": 40})
