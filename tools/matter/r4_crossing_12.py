"""q12: does order alone make a shape? The same thirty rows fall on the same bare ground twice. Left: the stiff ones first. Right: the stiff ones last."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
from shapely.geometry import box
from r4_crossing_8 import fall, body
W, H = 1120., 430.; seg, rad = 2.4, 1.15; NR = 30; rng = np.random.default_rng(9)
L = rng.uniform(170, 330, NR); lean = rng.uniform(-34, 34, NR); at = rng.uniform(-26, 26, NR); stiffs = np.arange(NR) < 6
F = body(box(-1, -1, 1, 1))[None]; S = []
for cx, seq in ((290., np.arange(NR)), (830., np.arange(NR)[::-1])):
    first, n, st, when, pts, a0 = [], [], [], [], [], 0
    for t, r in enumerate(seq):
        m = int(L[r] / seg); u = seg * (np.arange(m) - m / 2); a = np.radians(lean[r]); first.append(a0); n.append(m); a0 += m; st.append(1. if stiffs[r] else .1); when.append(420. * t)
        pts.append(np.c_[cx + at[r] + u * np.cos(a), 150 + u * np.sin(a)])
    p, _ = fall(np.concatenate(pts), np.array(first), np.array(n), np.array(st), np.array(when), seg, rad, F, np.array([(cx, -900.)]), np.zeros(1), np.array([(0., 0., 1.)]), np.array([1e9]), np.array([-.1]), np.array([.1]), 420 * NR + 900, H - 44, W, H, 12, .35, 500)
    for i, r in enumerate(seq): S.append(dict(p=p[first[i]:first[i] + n[i]], w=.8 if stiffs[r] else .4))
print(ink.save("r4-crossing", "q12-same-rows-other-order", S, size=(W, H), pen=.4, px=3200))
