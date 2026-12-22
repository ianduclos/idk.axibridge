"""q01b: the rows are left out. What is drawn is every moment that has the same reading on the clock, joined from row to row."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, shapely, ink
from skimage.measure import find_contours
from r4_crossing_1 import part, W, H, L0, WID

ds = .5; x = np.arange(0, WID + ds, ds); y = np.arange(26, 306, ds)
X, Y = np.meshgrid(x + L0, y)
ins = shapely.contains_xy(part, X, Y).astype(float)
EPS, A, B = .9, .55, .0125                              # clock rate inside; drift per mm down with nothing in the way; what a mm of chord adds
c = np.cumsum(1 + EPS * ins, 1) * ds
chord = ins.sum(1) * ds
drift = np.cumsum(A - B * chord) * ds                  # kept from row to row, and never given back
F = c + drift[:, None]
S = []
for lv in np.arange(np.floor(F.min() / 5) * 5, F.max(), 5.):
    for q in find_contours(F, lv):
        p = np.c_[L0 + q[:, 1] * ds, 26 + q[:, 0] * ds]
        if len(p) > 6: S.append(p)
print(len(S), ink.save("r4-crossing", "q01-same-moment", S, size=(W, H), pen=.35, px=2400, params=dict(eps=EPS, A=A, B=B)))
