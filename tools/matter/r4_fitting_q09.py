"""q09: a flame let in low on the left, flue high on the right, through the gaps of a crowd. A gap twice as wide lets eight times as much through. Equal shares of the fire between neighbouring lines; the things themselves are not drawn."""
from r4_fitting_lib import *
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from skimage.measure import find_contours
import time
s0 = time.time(); r = np.random.default_rng(11); t = things(); S = (640, 450); n = 60; ix = r.integers(0, len(t), n); ks = np.clip(np.exp(r.normal(size=n) * .7) * .5, .14, 2.4); gs = [affinity.scale(Polygon(t[i]["poly"].exterior), k, k, origin=(0, 0)).simplify(.2) for i, k in zip(ix, ks)]; b = Soft(gs, 3.); b.x = np.c_[r.uniform(20, S[0] - 20, n), r.uniform(20, S[1] - 20, n), r.uniform(0, 6.283, n)]
for k in np.linspace(.1, 1, 60): b.k[:] = k; b.relax(25, (12, 12, S[0] - 12, S[1] - 12))
b.relax(3000, (12, 12, S[0] - 12, S[1] - 12), tol=1e-3); G = [b.geo(i) for i in range(n)]; print("fill", round(b.m.sum() / S[0] / S[1], 2), "overlap", round(b.overlap()), round(time.time() - s0), "s")
h = .8; nx, ny = int(S[0] / h), int(S[1] / h); X, Y = np.meshgrid((np.arange(nx) + .5) * h, (np.arange(ny) + .5) * h); U = unary_union(G); shapely.prepare(U); M = shapely.contains_xy(U, X, Y); D = distance_transform_edt(~M) * h; D = np.minimum(D, np.minimum(np.minimum(X, S[0] - X), np.minimum(Y, S[1] - Y)) + .4)
res = np.where(M, 1e6, 1 / np.maximum(D, .3) ** 2)       # resistance: the stream function is flat inside a thing, whatever its value turns out to be
bc = np.full((ny, nx), np.nan); y = Y[:, 0]; x = X[0]; top, bot = 1., 0.; bc[0, :] = top; bc[-1, :] = bot; bc[:, 0] = np.clip((400 - y) / 50, 0, 1); bc[:, -1] = np.where(y < 40, top, np.clip(1 - (y - 40) / 50, 0, 1))
free = np.isnan(bc); idx = -np.ones((ny, nx), int); idx[free] = np.arange(free.sum()); I, J, V = [], [], []; rhs = np.zeros(free.sum()); dia = np.zeros(free.sum())
for a, c in (((slice(None), slice(None, -1)), (slice(None), slice(1, None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None)))):
    w = .5 * (res[a] + res[c]); w = np.minimum(w, 1e5)
    for p, q in ((a, c), (c, a)):
        m = free[p]; k = idx[p][m]; np.add.at(dia, k, w[m]); f = free[q][m]; I.append(k[f]); J.append(idx[q][m][f]); V.append(-w[m][f]); np.add.at(rhs, k[~f], (w[m] * np.nan_to_num(bc[q][m]))[~f])
N = free.sum(); A = coo_matrix((np.r_[dia, np.concatenate(V)], (np.r_[np.arange(N), np.concatenate(I)], np.r_[np.arange(N), np.concatenate(J)])), (N, N)).tocsr(); psi = bc.copy(); psi[free] = spsolve(A, rhs); print("solved", round(time.time() - s0), "s", psi.min().round(3), psi.max().round(3))
gy, gx = np.gradient(psi, h); sp = np.hypot(gx, gy); o = []; free_ = box(0, 0, *S).difference(U.buffer(.35)); L = 150
for v in (np.arange(L) + .5) / L:
    for z in find_contours(psi, v):
        j = z.round().astype(int); ok = sp[j[:, 0], j[:, 1]] < 1 / L / .62; p = (z[:, ::-1] + .5) * h
        for run in np.split(np.arange(len(p)), np.flatnonzero(np.diff(ok.astype(int))) + 1):
            if ok[run[0]] and len(run) > 4: o += [dict(p=q + [20, 20], w=.3) for q in clip(p[run], free_) if LineString(q).length > 2]
v = sp[~M]; print("half of the open space carries", round(np.sort(v)[:len(v) // 2].sum() / v.sum(), 3), "of the flow; things touched by none of 150 lines:", sum(all(LineString(q["p"] - [20, 20]).distance(g) > 3 for q in o) for g in G), "of", n)
pickle.dump((o, G, psi), open(W / "q09.pkl", "wb")); draw(o, (S[0] + 40, S[1] + 40), 1700).save(W / "q09-look.jpg"); print(round(time.time() - s0), "s")
