"""q07: one yarn, knitted. Some stitches are dropped and run. Every stitch keeps its length of yarn, so a run opens into rungs. The end is pulled out."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from scipy.optimize import brentq

W, H = 720., 560.; NC, NR = 46, 40; w, r, h = 7.4, 5.4, 10.4            # stitch width, row to row, loop height
t = np.linspace(0, 1, 25)
def loop(x0, x1, y, squash=1.):
    d = x1 - x0; return np.c_[x0 + d * t + .2 * w * np.sin(4 * np.pi * t) * squash, y - squash * h / 2 * (1 - np.cos(2 * np.pi * t))]
length = lambda p: np.hypot(*np.diff(p, axis=0).T).sum()
L = length(loop(0, w, 0)); print("yarn in a stitch", round(L, 1), "for a width of", w)

run = np.zeros((NR, NC), bool)                       # row 0 is the top (last knitted); runs go down
for c, a, b in [(6, 9, 40), (7, 21, 40), (17, 3, 17), (24, 14, 40), (25, 14, 33), (26, 18, 40), (27, 30, 40), (38, 6, 26), (39, 12, 26)]: run[a:b, c] = True
rest = np.where(run, .93 * L, w)
# node (row, col) x positions: keep widths, keep columns upright, hold nothing else
idx = lambda i, j: i * (NC + 1) + j
R, C, V, B = [], [], [], []; e = 0
def eq(cs, vs, b, k):
    global e
    for c, v in zip(cs, vs): R.append(e); C.append(c); V.append(v * k)
    B.append(b * k); e += 1
for i in range(NR):
    for j in range(NC): eq([idx(i, j + 1), idx(i, j)], [1, -1], rest[i, j], .55 if run[i, j] else 1.)
    if i:
        for j in range(NC + 1): eq([idx(i, j), idx(i - 1, j)], [1, -1], 0, .32)
    if 1 < i:
        for j in range(NC + 1): eq([idx(i, j), idx(i - 1, j), idx(i - 2, j)], [1, -2, 1], 0, .8)
eq([idx(0, 0)], [1], 74, 1.)
A = sp.csr_matrix((V, (R, C)), (e, NR * (NC + 1))); X = spsolve(A.T @ A, A.T @ np.array(B)).reshape(NR, NC + 1)
Y = 58 + h + r * np.arange(NR)[:, None] + 0 * X
# drawn-in where it is wide: a stretched row pulls its neighbours up a little
wide = (X[:, -1] - X[:, 0]) / (NC * w); Y -= (np.cumsum(wide - 1) * 2.2)[:, None] * np.sin(np.pi * np.linspace(0, 1, NC + 1))[None]

def rung(x0, y0, x1, y1):
    d = np.hypot(x1 - x0, y1 - y0)
    if d >= L * .999: return np.array([(x0, y0), (x1, y1)])
    s = brentq(lambda s: length(np.c_[d * t, 4 * s * t * (1 - t)]) - L, 0, L)
    return np.c_[x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + 4 * s * t * (1 - t)]
rows = []
for i in range(NR):
    seg = []
    for j in range(NC):
        if run[i, j]: seg.append(rung(X[i, j], Y[i, j], X[i, j + 1], Y[i, j + 1]))
        else:
            q = loop(X[i, j], X[i, j + 1], 0); q[:, 1] += Y[i, j] + (Y[i, j + 1] - Y[i, j]) * t; seg.append(q)
    q = np.concatenate(seg); rows.append(q if i % 2 else q[::-1])
# last three rows are pulled out: the yarn keeps the crimp of its stitches, less and less
last = rows[-1]; p = last[-1]; n = 3 * NC; pts = []; s = np.linspace(0, 1, n * 24)
way = lambda u: np.c_[p[0] + (690 - p[0]) * u ** 1.0 + 40 * np.sin(u * 5.2), p[1] + 118 * np.sin(np.pi * .5 * u) ** 2 + 26 * np.sin(u * 7)]
c = way(s); T = np.gradient(c, axis=0); T /= np.hypot(*T.T)[:, None]; k = (1 - s) ** 1.4; ph = 2 * np.pi * np.cumsum(np.hypot(*np.gradient(c, axis=0).T)) / (w * (1.25 + 1.4 * s))
tail = c + np.c_[-T[:, 1], T[:, 0]] * ((np.cos(ph) - 1) * .5 * h * .8 * k)[:, None] + T * (.22 * w * np.sin(2 * ph) * k)[:, None]
S = [np.concatenate(rows + [tail])]
print("pen lines", len(S), "widths", np.round(X[:, -1] - X[:, 0])[[0, 10, 20, 39]], ink.save("r4-crossing", "q07-dropped-and-run", S, size=(W, H), pen=.38, px=3200))
