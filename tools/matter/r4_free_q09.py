"""Q9: one land, the same words, walked again every ten years 1790-2000 with a true compass whose north has moved
(Richmond, Va., NOAA values). A living corner tree outranks the compass; where the tree is dead the words decide.
Assumed, not known: the year each tree dies (even chance over 60 to 240 years; one draw, seed 6, not chosen from several)."""
import sys, json; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
DEC = dict(zip(range(1790, 2001, 10), [.57, .72, .73, .58, .27, -.18, -.75, -1.35, -2.02, -2.67, -3.25, -3.85, -4.52, -5.03, -5.63, -5.78, -5.78, -6.1, -6.78, -7.95, -9.0, -9.97]))
D = json.load(open(".local/matter/out/r4-free/work/deeds.json"))
c = np.array(D[6]["calls"]); n = len(c); L = np.hypot(*c.T)
c = c-np.outer(L/L.sum(), c.sum(0))          # as first run: the survey closed on the ground
P0 = np.vstack([[0, 0], np.cumsum(c, 0)])[:-1]
die = 1790+np.random.default_rng(6).uniform(60, 240, n).astype(int); print("trees die", die)
def visit(y):
    a = np.radians(DEC[y]-DEC[1790]); R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])   # east + turns clockwise on a y-down page
    live = die > y; pos = np.full((n, 2), np.nan); s = int(np.argmax(live)) if live.any() else 0
    pos[s] = P0[s] if live.any() else visit.last[s]; legs = []
    for j in range(n):
        i, m = (s+j) % n, (s+j+1) % n; e = pos[i]+R @ c[i]; t = P0[m] if live[m] else e
        legs.append((pos[i], t if live[m] else e, live[i], live[m])); 
        if j < n-1: pos[m] = t
    visit.last = pos; return legs
k = 2.6; st = []
for y in DEC:
    g = visit(y); print(y, "standing", int((die > y).sum()), end="; ")
    for a, b, la, lb in g:       # nothing to touch at a dead corner: the pen stops 2 mm short
        u = (b-a)/np.hypot(*(b-a)); st.append(np.array([a+u*(0 if la else 2/k), b-u*(0 if lb else 2/k)])*k)
al = np.vstack(st); lo = al.min(0)-[60, 60]; sz = np.ptp(al, axis=0)+[120, 120]; print(sz)
save("r4-free", "q09-the-same-words-every-ten-years", [s-lo for s in st], size=tuple(sz), px=3200, pen=.45, seed=6, params={"deed": 6, "mm_per_pole": k})
