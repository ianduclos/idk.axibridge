"""q12: rows ruled on the deck, dragged half along by whatever slides over them. Nothing else is drawn."""
from r4_fitting_lib import *
import time
s0 = time.time(); d = pickle.load(open(W / "q08-3.pkl", "rb")); t = things(); S = (720, 440); P = d["path"]; e = [h for h in d["hist"] if abs(h[0] - .36) < .01][0][-1] - 1; P = P[:e + 1]; n = len(d["ix"]); gs = [affinity.scale(Polygon(t[i]["poly"].exterior), k, k, origin=(0, 0)) for i, k in zip(d["ix"], d["ks"])]
rows = [np.c_[np.full(len(v := np.arange(4, S[1] - 3, .7)), x), v] for x in np.arange(5, S[0] - 4, 3.2)]; last = P[0].copy(); own = np.concatenate([np.full(len(r), i) for i, r in enumerate(rows)]); pts = np.vstack(rows); rest = pts[:, 1].copy()
for z in P[1:]:
    for i in range(n):
        h = np.linalg.norm(z[i, :2] - last[i, :2]) + abs(z[i, 2] - last[i, 2]) * 25
        if h < 1.: continue
        g = put(gs[i], *last[i]); shapely.prepare(g); u = np.flatnonzero(shapely.contains_xy(g, pts[:, 0], pts[:, 1]))
        if len(u): q = (pts[u] - last[i, :2]) @ rot(z[i, 2] - last[i, 2]).T + z[i, :2]; pts[u] += .5 * (q - pts[u])
        last[i] = z[i]
    gap = np.flatnonzero((np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1.4) & (own[1:] == own[:-1]))
    if len(gap): pts = np.insert(pts, gap + 1, (pts[gap] + pts[gap + 1]) / 2, axis=0); rest = np.insert(rest, gap + 1, (rest[gap] + rest[gap + 1]) / 2); own = np.insert(own, gap + 1, own[gap])
from scipy.ndimage import gaussian_filter1d
o = []; LIM = 3.
for i in range(len(rows)):      # a thread stretched more than three times its length has snapped; what is left lies where it was dragged
    k = own == i; q = gaussian_filter1d(pts[k], 1., axis=0); st = np.linalg.norm(np.diff(q, axis=0), axis=1) / np.maximum(np.abs(np.diff(rest[k])), 1e-9); st = np.exp(gaussian_filter1d(np.log(np.maximum(st, 1e-3)), 3)); ok = np.r_[st < LIM, False]
    for run in np.split(np.arange(len(q)), np.flatnonzero(np.diff(ok.astype(int))) + 1):
        if ok[run[0]] and len(run) > 3 and np.ptp(rest[k][run]) > 1.5: o.append(dict(p=(q[run] + [24, 24]).clip([20, 20], [S[0] + 28, S[1] + 28]), w=.3))
_ = [dict(p=(gaussian_filter1d(pts[own == i], 1., axis=0) + [24, 24]).clip([20, 20], [S[0] + 28, S[1] + 28]), w=.3) for i in range(len(rows))]; dn = np.histogram2d(pts[:, 0], pts[:, 1], bins=(72, 44), range=((0, S[0]), (0, S[1])))[0]
print("steps", e, "points", len(pts), "ink total m", round(sum(LineString(q["p"]).length for q in o) / 1000, 1), "cells with no row left", len(o), 'pieces', (dn == 0).mean().round(3), "densest over mean", (dn.max() / dn.mean()).round(1), round(time.time() - s0), "s")
if len(sys.argv) > 1: save(T, "q12-ruled-deck", o, (768, 488), 3, dict(drag=.5, snaps_at=LIM), px=3200)
else: draw(o, (768, 488), 1600).save(W / "q12.jpg")
