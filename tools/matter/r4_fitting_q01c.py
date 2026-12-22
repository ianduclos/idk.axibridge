"""q01 images. a: the locked page with only the load drawn on it. b: tall sheet, what still holds on top, the pie below in the order it let go."""
from r4_fitting_lib import *
d = pickle.load(open(W / "q01.pkl", "rb")); t = things("cloth|plate"); gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(d["ix"], d["ks"])]; F = d["F"]; n = len(gs)
x, live, R, at, log = pickle.load(open(W / "q01b-6.pkl", "rb")); H = 1010; b = Bodies(gs, 2.6); x0 = d["x"].copy(); b.x = np.c_[np.arange(n) * 400. + 9000, np.full(n, -9000.), np.zeros(n)]; im, iI = b.im.copy(), b.iI.copy(); b.im[:] = 0; b.iI[:] = 0
bx = (0, -1e6, F[0], H)
for k, g in enumerate(R):
    for i in g: b.x[i] = at[i]; b.v[i] = 0; b.im[i], b.iI[i] = im[i], iI[i]
    b.x[~np.isin(np.arange(n), np.concatenate(R[:k + 1])), 0] = 200; b.x[~np.isin(np.arange(n), np.concatenate(R[:k + 1])), 1] = -9000
    b.run(260, bx, g=(0, .05), mu=.45, damp=.985, it=10, vmax=3.)
b.run(700, bx, g=(0, .05), mu=.5, damp=.93, it=14, vmax=3.)
print("top of heap", min(b.geo(i).bounds[1] for i in np.concatenate(R)), "moving", np.abs(b.v[:, :2]).max())
o = []
for i in range(n): o += drawn(t[d["ix"][i]], *(b.x[i] if not live[i] else x[i]), k=d["ks"][i])
save(T, "q01-lift-test-pie", [{**s, "p": s["p"] + [22, 22]} for s in o], (round(F[0] + 44), H + 44), 3, dict(need=6, rounds=[len(q) for q in R]), px=3200)
# the load only: at each contact a short bar across the joint, as long as the push there
q = d["log"]; o = []; f = {}
for i, j, a, c, l, _ in q:
    k = (min(i, j), max(i, j), round(a / 4), round(c / 4)); e = f.setdefault(k, [0, a, c, i, j]); e[0] += l
m = np.array([e[0] for e in f.values()]); print("contacts", len(m), np.quantile(m, [.5, .9, .99, 1]))
for l, a, c, i, j in f.values():
    L = 26 * (l / m.max()) ** .5; p0 = d["x"][int(i), :2]; p1 = d["x"][int(j), :2] if j >= 0 else np.array({-1: [-40, c], -2: [F[0] + 40, c], -3: [a, -40], -4: [a, F[1] + 40]}[int(j)], float)
    u = (p1 - p0) / np.linalg.norm(p1 - p0); o.append(np.array([[a, c] - u * L, [a, c] + u * L]))
save(T, "q01-only-the-load", [p + [30, 30] for p in o], (round(F[0] + 60), round(F[1] + 60)), 3, dict(), px=2400)
