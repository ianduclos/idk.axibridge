"""r15 misread, probe a: a reader that has to believe in solids (Huffman-Clowes labels, Waltz filtering, then planes in depth).

    G = Graph(segments)            a line drawing: corners G.V, lines G.E, regions G.R (shapely polygons; -1 is the paper outside)
    G.waltz()                      labels left at each corner after strict filtering; an empty list means no solid fits there
    r = G.read(like={"+": -.1})    the cheapest reading. Every corner is always believed; the price is lines that change their meaning
                                   between their two ends. `like` is the reader's taste, so two readers can read the same lines.
    r.lab[e] = (label at first end, label at second end); r.split = lines that change; r.depth() = a plane (gx, gy, c) for every region
Labels seen from a corner outward: + points out, - points in, o / i a hiding edge (body on the right of o, on the left of i; y up).
Not in the dictionary of 1971: crossings (X), loose ends, and corners of 4 and more, which are believed at a price.
"""
import os
for k in ("OMP_NUM_THREADS", "NUMBA_NUM_THREADS"): os.environ.setdefault(k, "2")
import sys, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, shapely
from shapely.ops import unary_union, polygonize
from scipy.optimize import milp, linprog, LinearConstraint, Bounds
from scipy.sparse import coo_matrix
import r14_lib as L
A = np.array; T = "r15-misread"; K = "#100F0F"; rg = np.random.default_rng
def look(n, S, **k): return L.look(n, S, thread=T, **k)
def save(n, S, why, **k): return L.save(n, S, why, thread=T, **k)
def pen(ps, w, c): return [dict(p=np.asarray(p, float), w=w, c=c) for p in ps if len(p) > 1]
FL = {"+": "+", "-": "-", "o": "i", "i": "o"}

def boxes(items):
    "Solid boxes laid over each other. item = (centre, half sizes, rotation 3x3), last on top. Returns the lines one would see."
    seen = []; 
    for c, h, R in items:
        q = []
        for ax in range(3):
            n = R[:, ax]; s = 1 if n[2] > 0 else -1
            if abs(n[2]) < 1e-3: continue
            u, v = [k for k in range(3) if k != ax]; P = []
            for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1)): w = np.zeros(3); w[ax], w[u], w[v] = s * h[ax], a * h[u], b * h[v]; P.append((R @ w)[:2] + c)
            q.append(shapely.Polygon(P))
        b = unary_union([x.buffer(1e-6) for x in q]); seen = [l.difference(b) for l in seen]; seen += [shapely.LineString(x.exterior.coords) for x in q]
    o = []
    for l in seen:
        for g in getattr(l, "geoms", [l]):
            if g.is_empty: continue
            c = np.array(g.coords); o += [(tuple(a), tuple(b)) for a, b in zip(c[:-1], c[1:])]
    return o
def rot(a, b, c):
    ca, sa, cb, sb, cc, sc = np.cos(a), np.sin(a), np.cos(b), np.sin(b), np.cos(c), np.sin(c)
    return A([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]]) @ A([[1, 0, 0], [0, cb, -sb], [0, sb, cb]]) @ A([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]])

class Graph:
    def __init__(s, seg, snap=2.):
        P = A(seg, float).reshape(-1, 2); rep = []
        for i, p in enumerate(P):
            for r in rep:
                if np.hypot(*(p - r)) < snap: P[i] = r; break
            else: rep.append(p.copy())
        P = P.reshape(-1, 2, 2)
        # an end that nearly touches a line is on it
        N = [list(q) for q in P]; ex = [[] for _ in P]
        for r in rep:
            for k, (a, b) in enumerate(P):
                d = b - a; l = d @ d
                if l < 1e-9: continue
                t = (r - a) @ d / l
                if 0 < t < 1 and 1e-9 < np.hypot(*(a + t * d - r)) < snap and min(np.hypot(*(r - a)), np.hypot(*(r - b))) > snap: ex[k].append((t, r))
        ls = [shapely.LineString([a] + [r for _, r in sorted(e, key=lambda z: z[0])] + [b]) for (a, b), e in zip(N, ex) if np.hypot(*(a - b)) > snap]
        u = unary_union(ls); V = {}; E = set()
        def v(p): return V.setdefault((round(p[0], 3), round(p[1], 3)), len(V))
        for g in getattr(u, "geoms", [u]):
            c = np.array(g.coords)
            for a, b in zip(c[:-1], c[1:]):
                i, j = v(a), v(b)
                if i != j: E.add((min(i, j), max(i, j)))
        s.V = A(list(V)); s.E = sorted(E); s.build()
    def build(s):
        # straight corners of two lines vanish
        while True:
            deg = {}; [deg.setdefault(i, []).append(k) for k, e in enumerate(s.E) for i in e]
            for i, q in deg.items():
                if len(q) == 2:
                    a, b = [sum(s.E[k]) - i for k in q]; d1, d2 = s.V[a] - s.V[i], s.V[b] - s.V[i]
                    if a != b and d1 @ d2 < 0 and abs(d1[0] * d2[1] - d1[1] * d2[0]) / np.linalg.norm(d1) / np.linalg.norm(d2) < .03:
                        s.E = [e for k, e in enumerate(s.E) if k not in q]; n = (min(a, b), max(a, b)); s.E += [n] if n not in s.E else []; break
            else: break
        s.arms = {i: sorted(q, key=lambda k: np.arctan2(*((s.V[sum(s.E[k]) - i] - s.V[i]) * [1, -1])[::-1])) for i, q in deg.items()}
        s.R = [r for r in polygonize([shapely.LineString(s.V[list(e)]) for e in s.E]) if r.area > 1]; [shapely.prepare(r) for r in s.R]
        s.side = {}                                   # (line, corner) -> (region right, region left) going outward from that corner, y up
        for k, e in enumerate(s.E):
            for i in e:
                a, b = s.V[i], s.V[sum(e) - i]; d = b - a; l = np.hypot(*d); d /= l; m = a + d * l * .35; n = A([-d[1], d[0]])      # y down: n is right as seen with y up
                s.side[k, i] = tuple(next((r for r, q in enumerate(s.R) if q.contains(shapely.Point(m + n * z))), -1) for z in (.05, -.05))
        s.dic = {i: s.words(i) for i in s.arms}
    def drop(s, pts):
        "rub out the lines nearest to these places"
        for p in pts:
            d = [shapely.LineString(s.V[list(e)]).distance(shapely.Point(p)) for e in s.E]; s.E.pop(int(np.argmin(d))); s.build()
        return s
    def words(s, i):
        "what a corner may mean: [(labels of its lines outward, in the order of arms), price]"
        q = s.arms[i]; n = len(q); ang = A([np.arctan2(-(s.V[sum(s.E[k]) - i] - s.V[i])[1], (s.V[sum(s.E[k]) - i] - s.V[i])[0]) for k in q]); gap = (np.roll(ang, -1) - ang) % (2 * np.pi)
        st = .07; o = []
        def put(k, w, price=0.): z = [None] * n; [z.__setitem__((k + j) % n, x) for j, x in enumerate(w)]; o.append((tuple(z), price))
        s.kind = getattr(s, "kind", {})
        if n == 1: s.kind[i] = "end"; return [((x,), .3) for x in "+-oi"]
        if n == 2:
            k = int(np.argmin(gap)); s.kind[i] = "L"
            for w in ("io", "oi", "+i", "-o", "o+", "i-"): put(k, w)
        elif n == 3:
            f = np.flatnonzero(np.abs(gap - np.pi) < st)
            if len(f): s.kind[i] = "T"; [put((f[0] + 2) % 3, x + "io") for x in "+-oi"]
            elif gap.max() > np.pi: s.kind[i] = "W"; k = (int(gap.argmax()) + 1) % 3; [put(k, w) for w in ("i+o", "+-+", "-+-")]
            else: s.kind[i] = "Y"; [put(0, w) for w in ("+++", "---")]; [put(k, "-oi") for k in range(3)]
        elif n == 4 and max(abs((ang[2] - ang[0]) % (2 * np.pi) - np.pi), abs((ang[3] - ang[1]) % (2 * np.pi) - np.pi)) < st:
            s.kind[i] = "X"; [put(k, x + "i" + y + "o", .2) for k in range(4) for x in "+-oi" for y in "+-"]
        else: s.kind[i] = "many"; [o.append((w, .6)) for w in itertools.product("+-oi", repeat=n)] if n < 6 else None
        return o
    def waltz(s):
        D = {i: [w for w, _ in d] for i, d in s.dic.items()}; ch = True; n = 0
        while ch:
            ch = False; n += 1
            for k, (a, b) in enumerate(s.E):
                ia, ib = s.arms[a].index(k), s.arms[b].index(k); la, lb = {w[ia] for w in D[a]}, {FL[w[ib]] for w in D[b]}; c = la & lb
                if la - c: D[a] = [w for w in D[a] if w[ia] in c]; ch = True
                if lb - c: D[b] = [w for w in D[b] if FL[w[ib]] in c]; ch = True
        return D, n
    def read(s, like={}, sheet=1.5, fixed=None, power=.5, time=20):
        """sheet: price of not believing that the paper lies behind everything. fixed: {(line, corner): label} already certain.
        A line that changes its meaning costs length ** power (long lines are less willing)."""
        col = []; cost = []
        for i, d in s.dic.items():
            for j, (w, c) in enumerate(d):
                for a, k in zip(w, s.arms[i]):
                    ln = np.hypot(*(s.V[s.E[k][0]] - s.V[s.E[k][1]])); c = c + (like(k, i, a) if callable(like) else like.get(a, 0)) * .5
                    r, l = s.side[k, i]
                    if -1 in (r, l) and not (r == l) and a != ("o" if l == -1 else "i"): c += sheet
                    if fixed and (k, i) in fixed and fixed[k, i] != a: c += 1e3
                col.append((i, w)); cost.append(c)
        n = len(col); m = len(s.E); I, J, X, lo, hi = [], [], [], [], []; r = 0
        for i in s.dic:
            for t, (a, w) in enumerate(col):
                if a == i: I.append(r); J.append(t); X.append(1)
            lo.append(1); hi.append(1); r += 1
        at = {}; [at.setdefault((i, k, w[z]), []).append(t) for t, (i, w) in enumerate(col) for z, k in enumerate(s.arms[i])]
        for k, (a, b) in enumerate(s.E):
            for x in "+-oi":                          # chosen at a and not at b -> the line pays
                for t in at.get((a, k, x), []): I.append(r); J.append(t); X.append(1)
                for t in at.get((b, k, FL[x]), []): I.append(r); J.append(t); X.append(-1)
                I.append(r); J.append(n + k); X.append(-1); lo.append(-np.inf); hi.append(0); r += 1
            cost.append((np.hypot(*(s.V[a] - s.V[b])) / 60) ** power)
        res = milp(A(cost), constraints=LinearConstraint(coo_matrix((X, (I, J)), (r, n + m)).tocsr(), lo, hi), integrality=np.r_[np.ones(n), np.zeros(m)], bounds=Bounds(0, 1), options=dict(time_limit=time))
        ch = {col[t][0]: col[t][1] for t in range(n) if res.x[t] > .5}
        return Reading(s, ch)

class Reading:
    def __init__(s, G, ch):
        s.G, s.ch = G, ch; s.lab = [tuple(ch[i][G.arms[i].index(k)] for i in e) for k, e in enumerate(G.E)]; s.split = [k for k, (a, b) in enumerate(s.lab) if a != FL[b]]
    def ends(s):
        "(line, corner, label, region right, region left, place of the corner, place of the middle)"
        for k, e in enumerate(s.G.E):
            for i, l in zip(e, s.lab[k]): yield (k, i, l, *s.G.side[k, i], s.G.V[i], s.G.V[list(e)].mean(0))
    def depth(s, steep=.9, bend=.5, step=9., far=150, paper=True):
        "one plane z = gx x + gy y + c for every region (z towards the eye), as near to the labels as planes can come. Last one is the paper."
        n = len(s.G.R); C = A([300., 210.]); I, J, X, b, w = [], [], [], [], []; r = 0
        def row(items, rhs, weight):                  # sum <= rhs + slack
            nonlocal r
            for g, p, f in items:
                g = n if g == -1 else g
                for z, v in ((0, (p[0] - C[0]) / 100), (1, (p[1] - C[1]) / 100), (2, 1.)): I.append(r); J.append(3 * g + z); X.append(f * v)
            b.append(rhs); w.append(weight); r += 1
        for k, i, l, R, Lf, p, m in s.ends():
            if R == Lf or (not paper and -1 in (R, Lf) and l in "+-"): continue
            q = p * .75 + m * .25; d = m - p; ln = np.hypot(*d); d = d / ln; nr = A([-d[1], d[0]]); W = ln / 50 + .3
            if l in "+-":
                for t in (p, m): row([(R, t, 1), (Lf, t, -1)], 0, W * 2); row([(R, t, -1), (Lf, t, 1)], 0, W * 2)
                f = 1 if l == "+" else -1; t = q + nr * 20; row([(R, t, f), (Lf, t, -f)], -20 * bend, W); t = q - nr * 20; row([(Lf, t, f), (R, t, -f)], -20 * bend, W)
            else:
                f, g = (R, Lf) if l == "o" else (Lf, R)
                for t in (p, p * .3 + m * .7): row([(g, t, 1), (f, t, -1)], -step, W)
        N = 3 * (n + 1); I += list(range(r)); J += list(range(N, N + r)); X += [-1] * r
        # leaning costs a little, so nothing leans without a reason
        M = 2 * n; a0 = N + r
        for g in range(n):
            for z in range(2):
                for f in (1, -1): I += [r, r]; J += [3 * g + z, a0 + 2 * g + z]; X += [f, -1]; b.append(0); r += 1
        c = np.r_[np.zeros(N), w, np.full(M, .002)]; lim = [(-steep * 100, steep * 100), (-steep * 100, steep * 100), (-far, far)] * n + [(0, 0), (0, 0), (0, 0)] + [(0, None)] * (len(c) - N)
        x = linprog(c, coo_matrix((X, (I, J)), (r, len(c))).tocsr(), b, bounds=lim, method="highs"); s.misfit = x.x[N:N + len(w)]
        z = x.x[:N].reshape(-1, 3); z[:, :2] /= 100; z[:, 2] -= z[:, :2] @ C; return z
    def under(s, reach=25., split=True):
        "for every region: its shape together with what it is believed to do behind its neighbours (reach mm), only along the part of a line where it is behind"
        G = s.G; add = {r: [G.R[r]] for r in range(len(G.R))}
        for k, i, l, R, Lf, p, m in s.ends():
            if l in "+-" or R == Lf: continue
            f, g = (R, Lf) if l == "o" else (Lf, R)
            if g == -1: continue
            d = (m - p) / np.hypot(*(m - p)); n = A([-d[1], d[0]]) * (1 if f == R else -1); back = -n * .05; out = reach
            q = shapely.Polygon([p + back, m + back, m + n * out, p + n * out])
            add[g].append(q.intersection(G.R[f]) if f >= 0 else q)
        return {r: unary_union([x.buffer(.02) for x in q]) for r, q in add.items()}
    def debug(s, name):
        S = []; c = {"+": "#D14D41", "-": "#205EA6", "o": K, "i": K}
        for k, i, l, R, Lf, p, m in s.ends():
            S += pen([A([p, m])], 1. if l in "+-" else .5, c[l])
            if l in "oi": d = (m - p) / np.hypot(*(m - p)); n = A([-d[1], d[0]]) * (1 if l == "o" else -1); S += pen([A([p + (m - p) * t, p + (m - p) * t + n * 5]) for t in np.arange(.15, 1, .15)], .3, K)
        for k in s.split: m = s.G.V[list(s.G.E[k])].mean(0); a = np.linspace(0, 7, 40); S += pen([m + 5 * np.c_[np.cos(a), np.sin(a)]], 2, "#D0A215")
        return look(name, S)

def ruled(poly, F, pitch, w=0., phase=0.):
    "level lines of the plane function F = (a, b, c): a x + b y + c = k pitch, inside a polygon"
    a, b, c = F; g = np.hypot(a, b); q = poly.buffer(-w / 2) if w else poly
    if q.is_empty or g < 1e-6: return []
    x0, y0, x1, y1 = q.bounds; P = A([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]); v = P @ [a, b] + c; n = A([a, b]) / g; u = A([-n[1], n[0]]); D = np.hypot(x1 - x0, y1 - y0) + 1; m = A([(x0 + x1) / 2, (y0 + y1) / 2]); fm = m @ [a, b] + c; o = []
    for k in range(int(np.ceil(v.min() / pitch - phase)), int(np.floor(v.max() / pitch - phase)) + 1):
        z = m + n * ((k + phase) * pitch - fm) / g; h = q.intersection(shapely.LineString([z - u * D, z + u * D]))
        o += [(k, A(x.coords)) for x in getattr(h, "geoms", [h]) if x.geom_type == "LineString" and x.length > .6]
    return o

# ------------------------------------------------------------ writing a belief
from xray_core import resample, runs, thin, med
from fill_core import ACTS, heavyf, nz
from scipy.ndimage import gaussian_filter1d
def inside(poly, ps, step=.25, least=.8):
    "pieces of lines inside a polygon; a line that crosses itself stays one line"
    o = []; shapely.prepare(poly)
    for p in ps:
        q = resample(np.asarray(p, float), step); m = shapely.contains_xy(poly, q[:, 0], q[:, 1])
        o += [thin(r, .012) for l, r in runs(q, m) if l and len(r) * step > least]
    return o
def written(poly, F, pitch, act, cw, fat=.8, weight=None, phase=0., seed=0):
    """rows of an invented mark on a plane: they follow the level lines of F and get lower where the plane falls away. weight(x, y) 0..1 makes the
    hand heavy and late (marks melt into strokes)."""
    a, b, c = F; g = np.hypot(a, b); x0, y0, x1, y1 = poly.bounds; big = shapely.box(x0 - 3 * cw, y0 - 3 * cw, x1 + 3 * cw, y1 + 3 * cw).intersection(poly.convex_hull.buffer(3 * cw)); o = []
    for k, q in ruled(big, F, pitch, 0, phase):
        d = q[-1] - q[0]; l = np.hypot(*d); d /= l
        if d @ [1, .01] < 0: q = q[::-1]; d = -d
        n = A([-d[1], d[0]]); h = min(pitch / g, 3.2 * cw) * fat; m = int(l / cw)
        if m < 1: continue
        p = np.vstack([act * [cw, h] + [j * cw, 0] for j in range(m)])
        if weight is not None:
            w = weight(*(q[0] + p[:, :1] * d + p[:, 1:] * n).T); u = cw / 5; M = (3 + 22 * w) * u; p = heavyf(p, M, np.minimum(1 + 24 * w * u ** .7, .95 * M + 2), np.full(len(p), .9 * max(1, u ** .5)), still=.9, give=130)
        else: p = gaussian_filter1d(resample(p, .25), 1.2, axis=0)
        o.append(q[0] + p[:, :1] * d + p[:, 1:] * n)
    return inside(poly, o)
def bent(z, r, u, kap): a, b, c = z[r]; return (u[0] + kap * a, u[1] + kap * b, kap * c)
