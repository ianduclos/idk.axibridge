"""SHAPE: from tangle to shape. Shared tools for the r11 shape pages.
rewire(strokes, rule)  keep every line, change only how it goes through its crossings
rooms(strokes)         the faces a tangle closes, as polygons
Run from the repo root with .local/gesture/.venv/bin/python"""
import sys; from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent)]
from between_g import *
from between import nibs, ink_time
import between, shapely.affinity as aff
from shapely.geometry import LineString, MultiLineString, box as sbox
from shapely.ops import unary_union, polygonize
T = "r11-shape"
def black(seed, box=None):
    "Only the black lines of an UNDER 3 sheet, joined where the width function had cut them."
    d = json.loads((OUT / f"under3/all/seed-{seed:03d}.json").read_text()); q = [A(s["p"], float) for s in d["strokes"] if s["c"] == INK and len(s["p"]) > 3]
    out = []
    for p in q:
        if out and np.hypot(*(out[-1][-1] - p[0])) < 2: out[-1] = np.vstack([out[-1], p])
        else: out.append(p)
    return (fit(out, box) if box else out), d["size"]
def smooth(p, s, closed=False):
    if len(p) < 5: return p
    if closed: return nd.gaussian_filter1d(p, s, axis=0, mode="wrap")
    return nd.gaussian_filter1d(p, s, axis=0, mode="nearest") if len(p) > 4 * s else p
def crossings(q):
    "All crossings of a set of strokes: (stroke, position, stroke, position, point)."
    a = np.vstack([p[:-1] for p in q]); b = np.vstack([p[1:] for p in q]); si = np.repeat(np.arange(len(q)), [len(p) - 1 for p in q]); ki = np.concatenate([np.arange(len(p) - 1) for p in q])
    ls = shapely.linestrings(np.stack([a, b], 1)); i, j = shapely.STRtree(ls).query(ls, predicate="intersects"); m = (i < j) & ~((si[i] == si[j]) & (abs(ki[i] - ki[j]) < 3)); i, j = i[m], j[m]
    r, s = b[i] - a[i], b[j] - a[j]; D = r[:, 0] * s[:, 1] - r[:, 1] * s[:, 0]; ok = abs(D) > 1e-9; i, j, r, s, D = i[ok], j[ok], r[ok], s[ok], D[ok]; w = a[j] - a[i]
    t = np.clip((w[:, 0] * s[:, 1] - w[:, 1] * s[:, 0]) / D, 0, .999); u = np.clip((w[:, 0] * r[:, 1] - w[:, 1] * r[:, 0]) / D, 0, .999)
    return [(si[x], ki[x] + t[n], si[y], ki[y] + u[n], a[x] + r[n] * t[n]) for n, (x, y) in enumerate(zip(i, j))]
def rewire(q, rule, close=True, raw=False):
    """rule(point, n) -> 0 go straight, 1 turn with the flow, 2 turn against it. Every line stays; only the crossings change. -> closed loops, open lines"""
    q = [p if raw else res(p, .8) for p in q if len(p) > 2]; q = [np.vstack([p, p[:1]]) if close and np.hypot(*(p[0] - p[-1])) < 3 else p for p in q]; X = crossings(q); cut = {k: [] for k in range(len(q))}
    for n, (i, s, j, u, c) in enumerate(X): cut[i].append((s, n, 0)); cut[j].append((u, n, 1))
    arcs = []; port = {}; free = []
    for k, p in enumerate(q):
        c = sorted(cut[k]); e = [(0., None, 0)] + c + [(len(p) - 1., None, 0)]
        for (s0, n0, w0), (s1, n1, w1) in zip(e, e[1:]):
            idx = np.arange(int(np.floor(s0)) + 1, int(np.ceil(s1))); g = [np.interp([s0], np.arange(len(p)), p[:, d])[0] for d in (0, 1)]; h = [np.interp([s1], np.arange(len(p)), p[:, d])[0] for d in (0, 1)]
            m = len(arcs); arcs.append(np.vstack([[g], p[idx], [h]]))
            for n, w, side_, end in ((n0, w0, 1, 0), (n1, w1, 0, 1)):
                if n is None: free.append((m, end))
                else: port[(n, w, side_)] = (m, end)
    link = {}
    for n, x in enumerate(X):
        g = rule(x[4], n); pairs = [((0, 0), (0, 1)), ((1, 0), (1, 1))] if g == 0 else [((0, 0), (1, 1)), ((1, 0), (0, 1))] if g == 1 else [((0, 0), (1, 0)), ((0, 1), (1, 1))]
        for a, b in pairs: a, b = port[(n, *a)], port[(n, *b)]; link[a] = b; link[b] = a
    seen = set(); loops, opens = [], []
    def walk(m, end):
        out = []; first = m
        while m not in seen:
            seen.add(m); out.append(arcs[m] if end == 0 else arcs[m][::-1]); nx = link.get((m, 1 - end))
            if nx is None: return np.vstack(out), False
            m, end = nx
        return np.vstack(out), True
    for m, end in free:
        if m not in seen: opens.append(walk(m, end)[0])
    for m in range(len(arcs)):
        if m not in seen: loops.append(walk(m, 0)[0])
    return loops, opens
def area(p): x, y = p.T; return abs((x * np.roll(y, 1) - y * np.roll(x, 1)).sum()) / 2
def rooms(q, W=None, H=None, least=60.):
    l = [LineString(p) for p in q if len(p) > 1]; l += [sbox(0, 0, W, H).exterior] if W else []; return [g for g in polygonize(unary_union(l)) if g.area > least]
def P(q, c, w): return [dict(p=p, w=w, c=c) for p in q if len(p) > 1]
def look(name, s, size, px=1500): o = OUT / T / "work"; o.mkdir(parents=True, exist_ok=True); draw(s, size, px).save(o / f"{name}.jpg", quality=88)
def put(name, s, size, why, **k): save(name, s, size, params=dict(why=why, time=ink_time(s), **k), thread=T); print(name, ink_time(s))
def chain(q):
    "Several strokes made into one closed line, nearest end to nearest end."
    q = [p for p in q]; out = [q.pop(0)]
    while q:
        e = out[-1][-1]; k = min(range(len(q)), key=lambda i: min(np.hypot(*(q[i][0] - e)), np.hypot(*(q[i][-1] - e)))); p = q.pop(k); out.append(p if np.hypot(*(p[0] - e)) <= np.hypot(*(p[-1] - e)) else p[::-1])
    p = np.vstack(out + [out[0][:1]]); return res(p, .8)
def one_line(p, seed=0, soft=5, prefer=None):
    "The same tangle as ONE closed line that never crosses itself: turn with the flow everywhere, then flip just enough crossings to join all loops."
    p = res(np.vstack([p, p[:1]]) if np.hypot(*(p[0] - p[-1])) > 1e-6 else p, .8); X = crossings([p]); n = len(X); cuts = sorted([(x[1], k, 0) for k, x in enumerate(X)] + [(x[3], k, 1) for k, x in enumerate(X)]); m = len(cuts); pos = {(k, w): i for i, (_, k, w) in enumerate(cuts)}
    nxt = {}                                                                 # arc i runs from cut i to cut i+1
    for k in range(n): a, b = pos[(k, 0)], pos[(k, 1)]; nxt[(a - 1) % m] = b; nxt[(b - 1) % m] = a
    lab = -np.ones(m, int); c = 0
    for i in range(m):
        if lab[i] < 0:
            while lab[i] < 0: lab[i] = c; i = nxt[i]
            c += 1
    par = list(range(c))
    def f(a):
        while par[a] != a: a = par[a]
        return a
    r = np.random.default_rng(seed); w = r.random(n) if prefer is None else A([prefer(x[4]) for x in X]); flip = set()
    for k in np.argsort(w):
        a, b = f(lab[pos[(k, 0)]]), f(lab[pos[(k, 1)]])
        if a != b: par[a] = b; flip.add(int(k))
    L, O = rewire([p], lambda c, k: 2 if k in flip else 1, False, True); L = sorted([l for l in L + O if len(l) > 20], key=area, reverse=True); return [res(smooth(np.vstack([l, l[:1]]), soft, True), .5) for l in L], n, c
def slack(p, times, d=.5):
    "Let a simple closed line go slack: every bend straightens at a speed of its own curvature. Small squiggles die first; the line never crosses itself. times in mm2."
    p = res(p, d); t = 0.; out = []
    for T1 in times:
        while t < T1:
            L = np.hypot(*np.diff(np.vstack([p, p[:1]]), axis=0).T).sum(); h = d if t < 30 else min(2.5, d + (t - 30) / 400); sg = 1.; p = smooth(p[:-1] if np.allclose(p[0], p[-1]) else p, sg, True); p = res(np.vstack([p, p[:1]]), h); t += (h * sg) ** 2 / 2
        out.append(np.vstack([p, p[:1]]))
    return out
def whole(p):
    "Even-odd area of a closed line, also when it touches itself at a neck."
    f = list(polygonize(unary_union(LineString(p)))); g = Polygon(p); w = g.is_valid
    if w: return g
    r = np.array([x.representative_point().coords[0] for x in f]); a, b = p[:-1], p[1:]; keep = []
    for x, y in r: m = (a[:, 1] > y) != (b[:, 1] > y); keep.append((((b[m, 0] - a[m, 0]) * (y - a[m, 1]) / (b[m, 1] - a[m, 1]) + a[m, 0]) > x).sum() % 2 == 1)
    return unary_union([x for x, k in zip(f, keep) if k])
def body(p, seed=0, t=30, prefer=None):
    "Tangle -> one shape: one closed line, slackened."
    return whole(slack(one_line(p, seed, 4, prefer)[0][0], (t,))[0])
def cut(strokes, g, inside=True, least=1.2):
    "Exact cut of strokes by an area."
    shapely.prepare(g); out = []
    for s in strokes:
        l = LineString(s["p"]); l = l.intersection(g) if inside else l.difference(g)
        for x in getattr(l, "geoms", [l]):
            if x.geom_type == "LineString" and x.length > least: out.append({**s, "p": A(x.coords)})
    return out
def straight(g_or_box, pitch, ang, off=0.):
    "Two-point parallel lines covering a box (x0, y0, x1, y1)."
    x0, y0, x1, y1 = g_or_box; c = A([(x0 + x1) / 2, (y0 + y1) / 2]); R = np.hypot(x1 - x0, y1 - y0) / 2 + 5; u = A([np.cos(ang), np.sin(ang)]); n = A([-u[1], u[0]])
    return [A([c + n * k - u * R, c + n * k + u * R]) for k in np.arange(-R, R, pitch) + off]
def swing(strokes, a, at): c, s_ = np.cos(a), np.sin(a); return [{**s, "p": (s["p"] - at) @ A([[c, s_], [-s_, c]]) + at} for s in strokes]
def swing_area(g, a, at): return aff.rotate(g, a, origin=tuple(at), use_radians=True)
def ground(W, H, pitch, ang, storm, seed, blur=55, d=.6): w = weather(seed, W, H, blur); return bend(lines(W + 160, H + 160, pitch, ang, m=-90, d=d), lambda q: (storm * w.at(q))[:, None] * side(ang))
def tangle(name, box=400., turn=0., seed=4, length=4.):
    "One closed line from an old drawing ('thread/name') or a Gesture hand ('marden')."
    q = fit(old(name) if "/" in name else hand(name, seed, length), (0, 0, box, box), turn); q = [res(smooth(res(x, .8), 2), .8) for x in q if len(x) > 3]; return chain(q[:: max(1, len(q) // 60)])
def mask(g, W, H, c=2.):
    im = Image.new("L", (int(W / c), int(H / c)), 0); d = ImageDraw.Draw(im)
    for x in getattr(g, "geoms", [g]):
        d.polygon([(a / c, b / c) for a, b in x.exterior.coords], fill=1)
        for h in x.interiors: d.polygon([(a / c, b / c) for a, b in h.coords], fill=0)
    return np.array(im).astype(bool)
def fall(occ, g, W, floor, c=2., rng=None, tries=300, like=lambda y, x: y):
    "Drop a shape straight down on what lies there; the place and turn where it comes to rest lowest. -> angle, move"
    rng = rng or np.random.default_rng(0); h, wd = occ.shape; big = h + 400; F = np.zeros((big, wd), bool); F[400:] = occ; F[400 + int(floor / c):] = True
    idx = np.where(F, np.arange(big)[:, None], big * 2); nxt = np.minimum.accumulate(idx[::-1], 0)[::-1]; best = None; o = A(g.centroid.coords[0])
    for _ in range(tries):
        a = rng.uniform(-np.pi, np.pi); k = aff.rotate(g, a, origin=tuple(o), use_radians=True); x0, y0, x1, y1 = k.bounds
        if x1 - x0 > W - 30: continue
        dx = rng.uniform(15 - x0, W - 15 - x1); m = mask(aff.translate(k, dx, -y0 + 2), W, 800, c); y, x = np.nonzero(m); m0 = (nxt[y, x] - y).min() - 2; cy = (y.mean() + m0 - 400) * c; s = like(cy, x.mean() * c)
        if (y.min() + m0 - 400) * c < 0: continue
        if best is None or s > best[0]: best = (s, a, A([dx, -y0 + 2 + (m0 - 400) * c]), o)
    return best[1:]
def carry(strokes, a, move, o): return [{**s, "p": s["p"] + move} for s in swing(strokes, a, o)]
def carry_area(g, a, move, o): return aff.translate(aff.rotate(g, a, origin=tuple(o), use_radians=True), *move)
def journeys(p, T1, every=1.4, d=.5, start=0.):
    "Paths of points of a simple closed line while it goes slack until T1. -> paths, and for each whether it moved into the body (+) or out of it (-); last line"
    p = slack(p, (start,), d)[0] if start else np.vstack([res(p, d), p[:1]]); g0 = whole(p); z = res(p, every)[:-1]; tr = [z.copy()]; t = start; last = z.copy()
    while t < T1:
        q = p[:-1] if np.allclose(p[0], p[-1]) else p; n = smooth(q, 1., True); L = np.hypot(*np.diff(np.vstack([q, q[:1]]), axis=0).T); h = d if t < 30 else min(2.5, d + (t - 30) / 400); _, i = cKDTree(q).query(z, k=2); wt = 1 / (np.hypot(*(q[i] - z[:, None]).transpose(2, 0, 1)) + .05); wt /= wt.sum(1, keepdims=True); z = z + ((n - q)[i] * wt[:, :, None]).sum(1); t += L.mean() ** 2 / 2; p = res(np.vstack([n, n[:1]]), h)
        if np.hypot(*(z - last).T).max() > .4: tr.append(z.copy()); last = z.copy()
    tr = np.array(tr).transpose(1, 0, 2); tr[:, -1] = z; mid = tr[:, tr.shape[1] // 2]; shapely.prepare(g0); return tr, shapely.contains(g0, shapely.points(mid)), p
def uncrowd(paths, W, H, cell=.55, full=2, seed=0, m=40):
    "Each path runs until it enters a place where `full` others already lie. No spot is drawn over and over."
    r = np.random.default_rng(seed); n = np.zeros((int((H + 2 * m) / cell), int((W + 2 * m) / cell)), int); out = [None] * len(paths)
    for i in r.permutation(len(paths)):
        p = res(paths[i], .3); ij = ((p[:, ::-1] + m) / cell).astype(int); ok = ((ij >= 0) & (ij < n.shape)).all(1); ij = np.clip(ij, 0, A(n.shape) - 1); f = np.flatnonzero(n[ij[:, 0], ij[:, 1]] >= full); k = f[0] if len(f) else len(p); u = np.unique(ij[:k][ok[:k]], axis=0); n[u[:, 0], u[:, 1]] += 1; out[i] = p[:k]
    return out
import pickle
def stage(name, s, size, why, **k):
    "Look first, and keep the strokes, so that saving needs no second run."
    look(name.split("-")[0], s, size); (OUT / T / "work" / f"{name}.pkl").write_bytes(pickle.dumps((s, size, why, k))); print("staged", name, ink_time(s))
def accept(name): s, size, why, k = pickle.loads((OUT / T / "work" / f"{name}.pkl").read_bytes()); put(name, s, size, why, **k)
def settle(g, occ, W, H, floor, c=2., steps=400, turn=.012):
    "Let a shape come down on what lies there and topple until its weight is between two contacts. -> shape, contact points (mm), stable?"
    h, wd = occ.shape; up = 300; F = np.zeros((h + up, wd), bool); F[up:] = occ; F[up + int(floor / c):] = True; n = h + up; nxt = np.minimum.accumulate(np.where(F, np.arange(n)[:, None], 10 * n)[::-1], 0)[::-1]
    def cells(g): m = mask(aff.translate(g, 0, up * c), W, H + up * c, c)[:n]; return np.nonzero(m)
    def rest(g):
        for _ in range(60):
            y, x = cells(g)
            if not F[y, x].any(): break
            g = aff.translate(g, 0, -c)
        d = nxt[y, x] - y; k = d.min() - 1; g = aff.translate(g, 0, k * c); t = d <= k + 2; return g, x[t] * c + 1, (y[t] + k - up) * c + 1
    last = 0
    for i in range(steps):
        g, cx, cy = rest(g); gx = g.centroid.x
        if cx.min() < gx < cx.max(): return g, np.c_[cx, cy], True
        s = 1 if gx >= cx.max() else -1; j = np.argmax(cx) if s > 0 else np.argmin(cx); last = s; g = aff.rotate(g, s * turn, origin=(cx[j], cy[j]), use_radians=True)
    return g, np.c_[cx, cy], False
def few_lines(p, k=4, seed=0, soft=5):
    "The same tangle as k closed lines, none crossing itself or another: loops are joined, longest first grows slowest, until k are left."
    p = res(np.vstack([p, p[:1]]) if np.hypot(*(p[0] - p[-1])) > 1e-6 else p, .8); X = crossings([p]); n = len(X); cuts = sorted([(x[1], i, 0) for i, x in enumerate(X)] + [(x[3], i, 1) for i, x in enumerate(X)]); m = len(cuts); pos = {(i, w): j for j, (_, i, w) in enumerate(cuts)}; nxt = {}
    for i in range(n): a, b = pos[(i, 0)], pos[(i, 1)]; nxt[(a - 1) % m] = b; nxt[(b - 1) % m] = a
    s = A([c[0] for c in cuts]); ln = np.r_[np.diff(s), s[0] + len(p) - s[-1]]; lab = -np.ones(m, int); c = 0
    for j in range(m):
        if lab[j] < 0:
            while lab[j] < 0: lab[j] = c; j = nxt[j]
            c += 1
    par = np.arange(c); size = np.bincount(lab, ln, c); r = np.random.default_rng(seed); E_ = {i: (lab[pos[(i, 0)]], lab[pos[(i, 1)]]) for i in range(n)}; flip = set()
    def f(a):
        while par[a] != a: a = par[a]
        return a
    while c > k:                                                                 # the smallest is always taken in by its smallest neighbour
        best = None
        for i, (a, b) in E_.items():
            a, b = f(a), f(b)
            if a != b: v = (min(size[a], size[b]), max(size[a], size[b]) * r.uniform(.7, 1.4)); best = (v, i, a, b) if best is None or v < best[0] else best
        if best is None: break
        _, i, a, b = best; par[a] = b; size[b] += size[a]; flip.add(i); c -= 1
    L, O = rewire([p], lambda c, i: 2 if i in flip else 1, False, True); return [res(smooth(np.vstack([l, l[:1]]), soft, True), .5) for l in L + O if len(l) > 20]
