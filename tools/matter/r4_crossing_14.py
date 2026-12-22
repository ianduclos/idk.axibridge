"""q14: rows sent in end first, through two openings above the sheet. A shelf that doesn't move stands in the way of one."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
from shapely.geometry import box
from r4_crossing_8 import fall, body
W, H = 1160., 720.; seg, rad = 2.4, 1.15; rng = np.random.default_rng(14); t0 = time.time()
shelf = box(-120, -6, 120, 6); F = body(shelf)[None]; first, n, st, when, pts, a0 = [], [], [], [], [], 0
kinds = "l s l l s s l l l s l s l l s l l s l l".split()
for t, k in enumerate(kinds):
    L = rng.uniform(420, 640) if k == "s" else rng.uniform(300, 560); m = int(L / seg); x = 330. if t % 3 else 800.; x += rng.uniform(-7, 7); u = seg * np.arange(m)
    first.append(a0); n.append(m); a0 += m; st.append(1. if k == "s" else .1); when.append(900. * t); pts.append(np.c_[x + .6 * np.sin(u / 60 + t), 4 - u])
p, _ = fall(np.concatenate(pts), np.array(first), np.array(n), np.array(st), np.array(when), seg, rad, F, np.array([(770., 400.)]), np.array([.42]), np.array([(0., 0., 1.)]), np.array([1e12]), np.array([.42]), np.array([.42]), 900 * len(kinds) + 500, H - 60, W, H, 12, .35, 500)
S = [dict(p=p[a:a + m], w=.8 if s == 1 else .4) for a, m, s in zip(first, n, st)]
print(time.time() - t0, p.min(0), p.max(0), ink.save("r4-crossing", "q14-end-first", S, size=(W, H), pen=.4, px=3200))
