"""q07 seen from above: one big cloth shored to the four sides by crumbs under pressure. Take away the crumb that bears least, again and again; keep the last state in which the big thing is still held."""
from r4_fitting_lib import *
import time
sd, big, K, cx, cy = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]); s0 = time.time(); r = np.random.default_rng(sd); t = things(); S = [600., 440.]
bg = affinity.scale(Polygon(t[big]["poly"].exterior), K, K, origin=(0, 0)).simplify(.5); turn = r.uniform(0, 6.283); place = put(bg, cx, cy, turn); a0 = 0
pts = []
for _ in range(60000):      # crumbs dropped wherever the big thing is not
    q = r.uniform(8, [S[0] - 8, S[1] - 8]); 
    if len(pts) >= 330: break
    if place.distance(Point(q)) > 7 and all((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 > 17 ** 2 for p in pts): pts.append(q)
N = len(pts); ang = r.uniform(0, 6.283); ix = r.choice(len(t), N); ks = np.exp(r.normal(size=N) * .35) * .245; gs = [affinity.rotate(place, 0)] + [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.1) for i, k in zip(ix, ks)]
c0 = place.centroid; gs[0] = affinity.translate(place, -c0.x, -c0.y); b = Rub(gs, 2.2, .8, whisker=.45); b.mu = .1; b.x = np.vstack([[c0.x, c0.y, 0], np.c_[np.array(pts), r.uniform(0, 6.283, N)]])
for k in np.linspace(.2, 1, 25): b.k[1:] = k; b.relax(20, (0, 0, *S))
A = b.m.sum(); Ac = b.m[1:].sum(); X, Y = S
for n in range(200):
    X -= 1.2; Y -= .9; b.relax(25, (0, 0, X, Y))
    if n % 4 == 3 and b.overlap() / Ac > .012:
        b.relax(500, (0, 0, X, Y), tol=2e-3)
        if b.overlap() / Ac > .012: break
b.mu = .5; b.relax(4000, (0, 0, X, Y), tol=2e-4); y = b.x.copy(); b.relax(1500, (0, 0, X, Y), tol=0); print(N, "crumbs, frame", round(X), round(Y), "fill", round(A / X / Y, 3), "control: big", np.abs(b.x[0] - y[0]).max().round(4), "crumbs", np.abs(b.x - y)[:, :2].max().round(3), round(time.time() - s0), "s", flush=True)
L0 = b.ld[0]; hist, states = [], []
while b.on.sum() > 3 and time.time() - s0 < 55:
    j = np.flatnonzero(b.on)[1:]; states.append((b.x.copy(), b.on.copy(), b.log.copy())); hist.append((len(j), round(b.ld[0] / L0, 3), np.round(b.x[0] - y[0], 2)))
    if b.ld[0] / L0 < .01: break
    z = j[b.ld[j] < 1e-3 * np.median(b.ld[j])]; g = z if len(z) else j[np.argsort(b.ld[j])[:max(1, len(j) // 60)]]; b.on[g] = False; b.relax(1200, (0, 0, X, Y), tol=1e-3)
for h in hist[::max(1, len(hist) // 25)] + hist[-6:]: print(h[0], "left, big still pressed", h[1], "moved", h[2])
pickle.dump(dict(states=states, hist=hist, ix=ix, ks=ks, big=big, K=K, g0=gs[0], turn=turn, place=(cx, cy), c0=(c0.x, c0.y), F=(X, Y)), open(W / f"q07b-{sd}.pkl", "wb")); print(round(time.time() - s0), "s")
