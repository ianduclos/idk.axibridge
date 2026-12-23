"""One loaded plate that tumbles over the paper. Wet paint between plate and paper is pulled into ribs when the plate lifts; every rib drains to the last place of contact.
Ribs: shortest ways through a scattered net to the last contact, merged like streams; a chain is one unlifted line."""
from r18_skin_cut import *
import r17_free_taut as FT, shapely.affinity as F, shapely.ops
from scipy.spatial import Delaunay
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
def plate(seed, big):
    p = FT.good(np.random.default_rng(seed)); g = shapely.make_valid(shapely.Polygon(p)); g = unary_union([q for q in shapely.get_parts(g) if q.area > 6 and q.geom_type == "Polygon"]).buffer(.4).buffer(-.2); x0, y0, x1, y1 = g.bounds; f = big / max(x1 - x0, y1 - y0); return F.scale(g, f, f, origin=(0, 0))
def ribs(g, roots, space, seed, wander=.7, along_=None, pull=0.):
    "g: printed area; roots: area of last contact; space(x, y): mm between ribs. Returns chains (points, how many ends drain through each point)."
    r = np.random.default_rng(seed); x0, y0, x1, y1 = g.bounds; m = 1.3; n = int((x1 - x0) * (y1 - y0) / m ** 2 * 1.2); p = (np.arange(n)[:, None] * A([.7548776662, .5698402910]) + r.random(2)) % 1 * [x1 - x0, y1 - y0] + [x0, y0]; p += r.normal(size=p.shape) * .35; s = space(p[:, 0], p[:, 1]); p = p[(r.random(n) < (m / s) ** 2 * 1.0)]; shapely.prepare(g); p = p[shapely.contains_xy(g, *p.T)]
    T_ = Delaunay(p).simplices; E = np.unique(np.sort(np.vstack([T_[:, [0, 1]], T_[:, [1, 2]], T_[:, [2, 0]]]), 1), axis=0); d = np.hypot(*(p[E[:, 0]] - p[E[:, 1]]).T); mid = (p[E[:, 0]] + p[E[:, 1]]) / 2; ok = shapely.contains_xy(g, *mid.T) & (d < 14); E, d = E[ok], d[ok]; w = d ** 1.25 * np.exp(wander * r.normal(size=len(d)))
    ro = np.flatnonzero(shapely.contains_xy(roots, *p.T)); ro = r.choice(ro, max(1, min(len(ro), max(3, len(ro) // 5))), replace=False); D, par, _ = dijkstra(csr_matrix((np.r_[w, w], (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(len(p),) * 2), indices=ro, return_predecessors=True, min_only=True); o = np.argsort(D)[::-1]; o = o[np.isfinite(D[o])]; acc = np.ones(len(p)); 
    for k in o:
        if par[k] >= 0: acc[par[k]] += acc[k]
    best = np.full(len(p), -1); 
    for k in o[::-1]:
        q = par[k]
        if q >= 0 and (best[q] < 0 or acc[k] > acc[best[q]]): best[q] = k
    out = []
    for k in o[::-1]:
        q = par[k]
        if q >= 0 and best[q] == k: continue
        c = ([q] if q >= 0 else []) + [k]
        while best[c[-1]] >= 0: c.append(best[c[-1]])
        if len(c) > 2: a = p[c]; b = gaussian_filter1d(a, 1.1, axis=0, mode="nearest"); b[0], b[-1] = a[0], a[-1]; out.append((soft(b, 2), np.interp(np.linspace(0, 1, len(soft(b, 2))), np.linspace(0, 1, len(c)), acc[c])))
    return out
INK2 = ("#1E2F5C", "#D9A5A0")
def tumble(Q, steps, travel):
    "steps: (turn in degrees, reach in mm): turns over the corner that is furthest ahead, lands with only what lies within reach of that corner."
    u = A(travel, float); u /= np.hypot(*u); out = []; pv = None
    for deg, reach in steps:
        if pv is not None: Q = F.rotate(Q, deg, origin=tuple(pv))
        out.append((Q, pv, reach)); c = shapely.get_coordinates(Q.convex_hull.exterior); pv = c[np.argmax(c @ u)]
    return out
def p1(seed=529, big=300, at_=(-60, 30), rot=0, steps=((0, 999), (96, 150), (88, 92), (74, 52), (80, 26)), travel=(1, .25), size=L.A2, boxes=((110, 150), (300, 150), (420, 150))):
    Q = F.translate(F.rotate(plate(seed, big), rot, origin=(0, 0)), 0, 0); Q = F.translate(Q, at_[0] - Q.bounds[0], at_[1] - Q.bounds[1]); M = Mat(size, 9.); mid, fine = M.fract(26, 3, 4), M.fract(5, 5, 3); S = []; pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); prints = tumble(Q, steps, travel); taken = None
    for k, (q, pv, reach) in enumerate(prints):
        nx = prints[k + 1][1] if k + 1 < len(prints) else pv; r_ = np.random.default_rng(k + 2)
        if pv is not None:
            t = np.linspace(0, 2 * np.pi, 220); rr = reach * (1 + .22 * gaussian_filter1d(r_.normal(size=220), 9, mode="wrap") * 4 + .06 * gaussian_filter1d(r_.normal(size=220), 1.2, mode="wrap") * 2); q = q.intersection(shapely.Polygon(A(pv) + rr[:, None] * np.c_[np.cos(t), np.sin(t)]).buffer(0))
        q = unary_union([a for a in shapely.get_parts(q.intersection(pa)) if a.area > 8]); print(k, round(q.area), None if pv is None else A(pv).round())
        if q.is_empty: continue
        root = A(nx if k == 0 else pv, float); far = max(np.hypot(*(shapely.get_coordinates(q) - root).T)); load = (1., .80, .62, .46, .34)[min(k, 4)]
        sp = lambda X, Y: (1.45 + 2.1 * np.hypot(X - root[0], Y - root[1]) / far) * (1 + .22 * PL.at(np.kron(mid, np.ones((1, 1))), X * 2, Y * 2)).clip(.65, 1.7) / np.sqrt(load)
        C = ribs(q, shapely.Point(root).buffer(max(9, .10 * far)), sp, 40 + k); 
        for c, a in C:
            th = 34 / load; n = int((a > th).sum())
            if n > 6: S.append(line(c[:n], 1.5, INK2[0], .02))
            S.append(line(c[max(0, n - 1):], .5, INK2[0], .02)) if len(c) - n > 3 else None
        on = M.inside(q); dd = np.hypot(M.x - root[0], M.y - root[1]) / far; film = on * np.clip((.95 - .8 * dd + .28 * mid) * (.6 + .4 * load), 0, .9) * sig((.75 - dd + .25 * mid + .1 * fine) / .07); S += clip(lay(film, np.arctan2(M.y - root[1], M.x - root[0]) + .3 * mid, 1.5, INK2[1], 200000, (6, 40), .4, 90 + k), q.buffer(-.5))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .3), size, boxes
def p2(seed=687, big=430, at_=(-90, -70), rot=20, steps=((0, 999), (-74, 235), (-82, 130), (-66, 64), (-70, 30)), travel=(.9, .75), size=L.A2, C=("#10424A", "#E3C65B", "#3F8C86"), boxes=((110, 110), (300, 200), (430, 300)), den=1., sd=0):
    "Dense: the ribs are the surface. Three pens: straw film where the paint stayed wet, teal between, near-black teal in the finest ribs."
    Q = F.rotate(plate(seed, big), rot, origin=(0, 0)); Q = F.translate(Q, at_[0] - Q.bounds[0], at_[1] - Q.bounds[1]); M = Mat(size, 9.); mid, fine, low = M.fract(24, 3 + sd, 4), M.fract(5, 5 + sd, 3), M.fract(90, 9 + sd, 3); S = []; pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); prints = tumble(Q, steps, travel)
    for k, (q, pv, reach) in enumerate(prints):
        nx = prints[k + 1][1] if k + 1 < len(prints) else pv; r_ = np.random.default_rng(k + 2)
        if pv is not None:
            t = np.linspace(0, 2 * np.pi, 400); rr = reach * (1 + .30 * gaussian_filter1d(r_.normal(size=400), 16, mode="wrap") * 5 + .05 * gaussian_filter1d(r_.normal(size=400), 1.2, mode="wrap") * 2); q = q.intersection(shapely.Polygon(A(pv) + rr[:, None] * np.c_[np.cos(t), np.sin(t)]).buffer(0))
        q = unary_union([a for a in shapely.get_parts(q.intersection(pa)) if a.area > 12]); print(k, round(q.area), None if pv is None else A(pv).round())
        if q.is_empty: continue
        root = A(nx if k == 0 else pv, float); root = A(shapely.ops.nearest_points(q, shapely.Point(root))[0].coords[0]); far = max(np.hypot(*(shapely.get_coordinates(q) - root).T)); load = (1., .86, .72, .60, .5)[min(k, 4)]; tone = lambda X, Y: PL.at(low, X * 2, Y * 2) * .28 + PL.at(mid, X * 2, Y * 2) * .22
        sp = lambda X, Y: 1.32 / den * np.exp(.42 * (np.hypot(X - root[0], Y - root[1]) / far - .4) + tone(X, Y)).clip(.8, 2.3) / np.sqrt(load)
        for j, (w, c, mul, wan) in enumerate(((.7, C[2], 1.75, .55), (.4, C[0], 1., .45))):
            for c_, a in ribs(q, shapely.Point(root).buffer(max(10, .16 * far)), lambda X, Y: np.maximum(1.3, sp(X, Y) * mul), 40 + k + 100 * j + sd, wan):
                if len(c_) > 5: S.append(line(c_, w, c, .02))
        on = M.inside(q); dd = np.hypot(M.x - root[0], M.y - root[1]) / far; film = on * np.clip(1.05 - .9 * dd + .3 * mid + .25 * low, 0, .95) * sig((.62 * load - dd + .28 * mid + .08 * fine + .2 * low) / .06); S += clip(lay(film, np.arctan2(M.y - root[1], M.x - root[0]) + .3 * mid, 1.5, C[1], 200000, (6, 40), .4, 90 + k), q.buffer(-.5))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .2), size, boxes
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
