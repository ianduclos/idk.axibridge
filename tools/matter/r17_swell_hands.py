"A plain look at many hands, to choose from. Six by five on a sheet; order printed."
from r17_swell_lib import *
import sys
N = sys.argv[2].split(","); se = int(sys.argv[3]); S = []; k = 0
for j in range(5):
    for i in range(7):
        nm = N[k % len(N)]; sd = se + k // len(N); k += 1
        try: q = hand(nm, sd, float(sys.argv[4]), (14 + i * 82, 14 + j * 80, 74, 70))
        except Exception as e: print(nm, sd, e); continue
        S += [line(silk(p, .4, .2), .4, INK) for p in q if len(p) > 3]; print(f"r{j}c{i} {nm} {sd} n={len(q)}", end="; ")
print(); L.look(sys.argv[1], S, T)
