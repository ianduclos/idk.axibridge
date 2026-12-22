"""q10: thirty-seven rows are laid up into one rope and let out again. Only what lies on the front is drawn. Twice the rope is pushed together and its outer layer stands off."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
from scipy.interpolate import CubicSpline
from shapely.geometry import LineString
W, H = 1000., 620.; rng = np.random.default_rng(1); rho = 1.35
P = np.array([(300, 170), (400, 178), (520, 250), (610, 400), (520, 520), (400, 470), (440, 340), (600, 262), (760, 250), (850, 300)], float)
d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; cs = CubicSpline(d, P); s = np.linspace(0, d[-1], 9000); C = cs(s)
s = np.r_[0, np.cumsum(np.hypot(*np.diff(C, axis=0).T))]; T = np.gradient(C, axis=0); T /= np.hypot(*T.T)[:, None]; Nn = np.c_[-T[:, 1], T[:, 0]]
LAY = [(0, 1, 1, 1e9), (1, 6, 1, 46.), (2, 12, -1, 64.), (3, 18, 1, 84.)]             # layer, strands, hand, pitch
g = lambda c, w: np.exp(-.5 * ((s - c) / w) ** 2)
swell = {3: 34 * g(330, 26) + 15 * g(905, 20), 2: 11 * g(330, 22), 1: 0 * s, 0: 0 * s}
th, R = [], []
for l, n, hand, pitch in LAY:
    for i in range(n): th.append(2 * np.pi * i / n + .4 * l + hand * 2 * np.pi * s / pitch); R.append(l * 2 * rho + swell[l])
th, R = np.array(th), np.array(R); U = R * np.sin(th); Z = R * np.cos(th); n = len(U)
vis = np.ones(U.shape, bool)
for i in range(n):
    for j in range(n):
        if i != j: vis[i] &= ~((np.abs(U[i] - U[j]) < rho * .98) & (Z[j] > Z[i] + 1e-6))
# where the rope passes over itself the later turn is on top
f = np.abs(U).max(0) + rho; D = np.hypot(C[::20, None, 0] - C[None, ::20, 0], C[::20, None, 1] - C[None, ::20, 1]); a, b = np.where(D < 12); k = np.abs(a - b) > 40
under = np.zeros(len(s), bool)
if k.any():
    over = int(np.median(np.maximum(a, b)[k])) * 20; O = LineString(C[max(over - 700, 0):over + 700:5])
broken = 22; bs = 520.; heavy = {3, 20, 27, 28}; S = []
order_in, order_out = np.argsort(U[:, 0]), np.argsort(U[:, -1]); import shapely
for i in range(n):
    p = C + Nn * U[i][:, None]; v = vis[i].copy()
    if k.any():
        near = shapely.distance(shapely.points(p), O) < f[over] + .6; mine = np.zeros(len(s), bool); mine[max(over - 900, 0):] = True; v &= ~(near & ~mine)
    if i == broken: v &= s < bs
    w = .8 if i in heavy else .4
    r = int(np.where(order_in == i)[0][0]); y = 60 + 6.1 * r; lead = np.array([(38. + 18 * (r % 3 == 1), y), (150 + 8 * np.sin(r * .9), y), p[0]])
    e = int(np.where(order_out == i)[0][0]); ang = np.radians(-62 + 128 * e / (n - 1)) + np.arctan2(T[-1, 1], T[-1, 0]) * .4; L = rng.uniform(60, 150); q = np.linspace(0, 1, 40)
    out = p[-1] + np.c_[np.cos(ang * q) * L * q, np.sin(ang * q) * L * q]
    ix = np.where(v)[0]; runs = [z for z in np.split(ix, np.where(np.diff(ix) > 1)[0] + 1) if len(z) > 4]
    segs = [p[z] for z in runs]
    if runs and runs[0][0] == 0: segs[0] = np.r_[lead, segs[0]]
    else: segs.append(lead)
    if i != broken:
        if runs and runs[-1][-1] == len(s) - 1: segs[-1 if len(segs) == len(runs) else -2] = np.r_[segs[-1 if len(segs) == len(runs) else -2], out[1:]]
        else: segs.append(out)
    S += [dict(p=z, w=w) for z in segs]
print(len(S), "in 37, out 36; on the front at mid-rope", int(vis[:, 6000].sum()), ink.save("r4-crossing", "q10-laid-up-and-let-out", S, size=(W, H), pen=.4, px=3200))
