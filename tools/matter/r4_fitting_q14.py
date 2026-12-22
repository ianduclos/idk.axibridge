"""q14: a cloth as wide as half the sheet is dragged over a ruled floor full of crumbs. The cloth is never drawn."""
from r4_fitting_lib import *
from scipy.ndimage import gaussian_filter1d
import time
s0 = time.time(); r = np.random.default_rng(6); t = things(); S = (760, 460); FL = (0, 0, *S); big, K = 66, 3.6; bg = affinity.scale(Polygon(t[big]["poly"].exterior), K, K, origin=(0, 0)).simplify(.5); c = bg.centroid; bg = affinity.translate(bg, -c.x, -c.y); a0 = .5; go = np.linspace(0, 330, 340); B0 = np.array([185., 245.]); home = put(bg, *B0, a0)
pts = []
for _ in range(40000):
    q = r.uniform(12, [S[0] - 12, S[1] - 12])
    if len(pts) < 170 and home.distance(Point(q)) > 14 and all((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 > 23 ** 2 for p in pts): pts.append(q)
n = len(pts); ix = r.integers(0, len(t), n); ks = np.exp(r.normal(size=n) * .4) * .21; gs = [bg] + [affinity.scale(Polygon(t[i]["poly"].exterior), k, k, origin=(0, 0)).simplify(.1) for i, k in zip(ix, ks)]
b = Rub(gs, 2.4, .8, whisker=.4); b.x = np.vstack([[*B0, a0], np.c_[np.array(pts), r.uniform(0, 6.283, n)]]); b.free[0] = False; b.mu = .4; b.w = np.ones(n + 1); b.grip = np.full(n + 1, .15); b.relax(800, FL, tol=1e-3); x0 = b.x.copy(); P = [x0]
b.relax(800, FL, tol=0); idle = np.abs(b.x - x0)[:, :2].max()
for u in go[1:]: b.x[0] = [B0[0] + u, B0[1] + 26 * np.sin(u / 95), a0 + .22 * np.sin(u / 140)]; b.relax(40, FL, tol=1e-3); P.append(b.x.copy())
b.relax(1500, FL, tol=1e-3); P.append(b.x.copy()); P = np.array(P); far = np.linalg.norm(P[-1] - P[0], axis=1)[1:]; print("crumbs", n, "idle control", idle.round(3), "swept >20 mm", (far > 20).sum(), "overlap", round(b.overlap()), round(time.time() - s0), "s", flush=True)
rows = [np.c_[np.full(len(v := np.arange(5, S[1] - 4, .8)), x), v] for x in np.arange(6, S[0] - 5, 3.4)]; own = np.concatenate([np.full(len(q), i) for i, q in enumerate(rows)]); p = np.vstack(rows); rest = p[:, 1].copy(); last = P[0].copy()
for z in P[1:]:
    for i in range(n + 1):
        if np.linalg.norm(z[i, :2] - last[i, :2]) + abs(z[i, 2] - last[i, 2]) * 25 < 1.5: continue
        g = put(gs[i], *last[i]); shapely.prepare(g); u = np.flatnonzero(shapely.contains_xy(g, p[:, 0], p[:, 1]))
        if len(u): q = (p[u] - last[i, :2]) @ rot(z[i, 2] - last[i, 2]).T + z[i, :2]; p[u] += .5 * (q - p[u])
        last[i] = z[i]
    k = np.flatnonzero((np.linalg.norm(np.diff(p, axis=0), axis=1) > 1.8) & (own[1:] == own[:-1]) & (np.diff(rest) > .1))
    if len(k): p = np.insert(p, k + 1, (p[k] + p[k + 1]) / 2, axis=0); rest = np.insert(rest, k + 1, (rest[k] + rest[k + 1]) / 2); own = np.insert(own, k + 1, own[k])
X = P[-1]; U = unary_union([put(gs[i], *X[i]).buffer(.5) for i in range(1, n + 1)]); shapely.prepare(U); M = [24, 24]; o = []
for i in range(len(rows)):
    k = own == i; q = gaussian_filter1d(p[k], 1., axis=0); st = np.linalg.norm(np.diff(q, axis=0), axis=1) / np.maximum(np.diff(rest[k]), 1e-9); st = np.exp(gaussian_filter1d(np.log(np.maximum(st, 1e-3)), 3)); ok = np.r_[st < 3, False] & ~shapely.contains_xy(U, q[:, 0], q[:, 1])
    for run in np.split(np.arange(len(q)), np.flatnonzero(np.diff(ok.astype(int))) + 1):
        if ok[run[0]] and len(run) > 3 and np.ptp(rest[k][run]) > 1.5: o.append(dict(p=q[run] + M, w=.3))
for i in range(1, n + 1): o += [{**s, "p": s["p"] + M, "w": .35} for s in drawn(t[ix[i - 1]], *X[i], k=ks[i - 1])]
H = put(gs[0], *X[0]); edge = [H.exterior.interpolate(v) for v in np.arange(0, H.exterior.length, 3)]; T_ = shapely.STRtree([put(gs[i], *X[i]) for i in range(1, n + 1)]); tch = [T_.query(e, "dwithin", 3) for e in edge]; print("edge of the undrawn cloth held by crumbs:", np.mean([len(q) > 0 for q in tch]).round(2), "by", len(set(np.concatenate(tch))), "of them; line inside it, m", round(sum(LineString(q["p"] - M).intersection(H).length for q in o) / 1000, 2), "of", round(sum(LineString(q["p"]).length for q in o) / 1000, 1), round(time.time() - s0), "s")
if len(sys.argv) > 1: save(T, "q14-the-plough", o, (S[0] + 48, S[1] + 48), 6, dict(big=big), px=3200)
draw(o, (S[0] + 48, S[1] + 48), 1600).save(W / "q14.jpg")
