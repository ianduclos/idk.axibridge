"""Q14: close in. One bend of the river of Q6, two metres to a cell, 1992-2021, and only the lands that touch it.
Sides left by words are laid down chain by chain; sides made by water and law are one unbroken line."""
import sys; sys.path.insert(0, "tools/matter")
import r4_free_q01 as q; from r4_free_q01 import *
from r4_free_q07 import chained
import r4_free_q05geo as G
from scipy.spatial import cKDTree
q.PX = PX = 2.; L = G.lands(".local/matter/out/r4-free/work/deeds.json")
P = {y: smooth(resample(p, step=q.STEP), 3) for y, p in river("Watut_River").items()}
c = L[8].mean(0); w = np.array([1500., 1150.]); o = c-w/2; sh = (int(w[1]/PX), int(w[0]/PX)); print("window", o, sh)
F = np.zeros(sh, np.int32)
for n, poly in enumerate(L, 1):
    a = (poly-o)/PX; r, cc = polygon(a[:, 1], a[:, 0], sh); F[r, cc] = n
Q = {y: (p-o)/PX for y, p in P.items()}
for A, B, s, yy in q.intervals(Q):
    n = len(A); t = np.linspace(0, n-1, n*16); f = lambda v: np.interp(t, np.arange(n), v); S = s[np.round(t).astype(int)]
    near = lambda X: (X[:, 0] > -600) & (X[:, 0] < sh[1]+600) & (X[:, 1] > -600) & (X[:, 1] < sh[0]+600)
    a, b = np.c_[f(A[:, 0]), f(A[:, 1])], np.c_[f(B[:, 0]), f(B[:, 1])]; m = near(a) | near(b)
    drag(F, a[m, 0], a[m, 1], b[m, 0], b[m, 1], S[m], 420)
print("owners in the window", np.unique(F)); k = 1.6
worded = cKDTree(np.vstack([resample((p-o)/PX, step=.5) for p in [x[:len(x)] for x in L]])); st = []
for b in borders(F, 40, 1.3, labels=np.unique(F[F > 0])):
    b = resample(b, step=1.); e = 4; b = b[(b[:, 0] > e) & (b[:, 0] < sh[1]-e) & (b[:, 1] > e) & (b[:, 1] < sh[0]-e)]
    if len(b) < 20: continue
    d = np.hypot(*np.diff(b, axis=0).T); st += [s for s in np.split(b, np.where(d > 3)[0]+1) if len(s) > 10]
out = []
for b in st:
    on = worded.query(b)[0] < 2.2; cut = np.where(np.diff(on.astype(int)))[0]+1
    for s, w0 in zip(np.split(b, cut), [on[0]]+[on[i] for i in cut]):
        if w0 and len(s) > 30:
            step = int(4*5.0292/PX); out += [s[i:i+step-1]*k for i in range(0, len(s)-2, step)]
        elif len(s) > 1: out.append(np.vstack([s, s[-1:]])*k)
size = (sh[1]*k+80, sh[0]*k+80); save("r4-free", "q14-one-bend-close-in", [s+40 for s in out if len(s) > 1], size=size, px=3200, pen=.5, params={"cell_m": PX, "mm_per_cell": k})
