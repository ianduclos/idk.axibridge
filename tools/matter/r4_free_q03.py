"""Q3: 33 written land descriptions, Brunswick County, Virginia, 1789-94, walked exactly as written."""
import sys, json; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
D = [np.array(d["calls"]) for d in json.load(open(sys.argv[1]))]
walk = lambda c, o=(0, 0): np.vstack([[0, 0], np.cumsum(c, 0)]) + o
# the whole book as one walk
p = np.vstack([[0, 0], np.cumsum(np.vstack(D), 0)]); print("travels", p[-1].round(), "of", np.hypot(*np.vstack(D).T).sum().round())
b = p.min(0); s = np.ptp(p, axis=0); k = 640/max(s); m = 45
save("r4-free", "q03-the-whole-deed-book-one-walk", [(p-b)*k+m], size=tuple(s*k+2*m), px=3200, pen=.45, params={"mm_per_pole": k})
# one wrong word: deed 17 as written (West) and as it must have been (East)
c = D[17]; e = c.copy(); e[2, 0] *= -1; k = .62
a, z = walk(c)*k, walk(e)*k; q = np.vstack([a, z]); o = q.min(0) - [40, 70]
save("r4-free", "q03-west-for-east", [a-o, {"p": (z-o)[2:], "w": .4}], size=tuple(np.ptp(q, axis=0)+[80, 170]), pen=.4, px=2000)
