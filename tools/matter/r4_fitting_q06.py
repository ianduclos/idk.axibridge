"""q06: the fill is the load. Fringes of equal shear in each thing of the least page that holds (point loads on an endless edge, summed; the free edges are not corrected for)."""
from r4_fitting_lib import *
from r4_fitting_q01d import lift
from skimage.measure import find_contours
from scipy.ndimage import gaussian_filter
d = pickle.load(open(W / "q01d-5.pkl", "rb")); t = things("cloth|plate"); gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(d["ix"], d["ks"])]; b = Soft(gs, 3.); b.x = d["x"].copy(); F = d["F"]
x, on, R, at, log = lift(b, F, .3273); q = log; n = len(gs); M = [25, 25]; o = []; e = .4; X, Y = np.meshgrid(np.arange(0, F[0], e), np.arange(0, F[1], e)); fr = []
def shear(i):
    f = []
    for a in q:
        if a[0] == i: f.append((a[2], a[3], a[4] * a[5], a[4] * a[6]))
        elif a[1] == i: f.append((a[2], a[3], -a[4] * a[5], -a[4] * a[6]))
    g = put(gs[i], *x[i]); x0, y0, x1, y1 = g.bounds; sl = np.s_[max(int(y0 / e) - 1, 0):int(y1 / e) + 2, max(int(x0 / e) - 1, 0):int(x1 / e) + 2]; P, Q = X[sl], Y[sl]; S = np.zeros((3,) + P.shape)
    for px, py, fx, fy in f:
        u, v = P - px, Q - py; r2 = u * u + v * v + 1.5; s = -(2 / np.pi) * (fx * u + fy * v) / r2; S += s * np.array([u * u, v * v, u * v]) / r2
    return g, P, Q, np.hypot(S[0] - S[1], 2 * S[2]), len(f)
D = {i: shear(i) for i in np.flatnonzero(on)}; med = np.median(np.concatenate([D[i][3][shapely.contains_xy(D[i][0], D[i][1], D[i][2])] for i in D])); step = med / 2.2
for i, (g, P, Q, T_, m) in D.items():
    o += [dict(p=r + M, w=.45) for r in rings(g)]; gy, gx = np.gradient(T_, e); G = np.hypot(gx, gy); inn = g.buffer(-.5); c = 0
    for l in range(1, 40):
        for z in find_contours(T_, l * step):
            p = np.c_[P[0, 0] + z[:, 1] * e, Q[0, 0] + z[:, 0] * e]; j = z.round().astype(int); ok = step / np.maximum(G[j[:, 0].clip(0, G.shape[0] - 1), j[:, 1].clip(0, G.shape[1] - 1)], 1e-9) > .75      # closer than the pen can tell: stop
            for run in np.split(np.arange(len(p)), np.flatnonzero(np.diff(ok.astype(int))) + 1):
                if ok[run[0]] and len(run) > 6:
                    for w in clip(p[run], inn): o.append(dict(p=w + M, w=.3)); c += 1
    fr.append((round(float(np.median(T_[shapely.contains_xy(g, P, Q)])) / med, 2), round(g.area), m))
print("shear/median, area, contacts:", sorted(fr)); print("load vs size corr", np.corrcoef([a[0] for a in fr], [a[1] for a in fr])[0, 1].round(2))
save(T, "q06-what-each-one-carries", o, (round(F[0] + 50), round(F[1] + 50)), 5, dict(step=step, need=.3273), px=2800)
