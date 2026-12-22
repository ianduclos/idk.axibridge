"""probes, differences of kind. usage: xray_p2.py name..."""
from xray_fill import *
S = (300, 218)
def b01(r):   # only what is hidden
    q = put(solid("nothing", 11), rrot(r), 95, (150, 108)); h = Hits(q, S); o = []
    for c in curves(q):
        f = med(h.front(c, 1.0), 5); o += st([p for l, p in runs(c, f > 0) if l and len(p) > 8], .4)
    return S, o
def b02(r):   # a loaf: slices lifted off and laid out, the gap between them grows
    q = put(solid("handle"), rotm(.4, 1.1, .3), 62, (0, 0)); o = []; z0, z1 = q.v[:, 2].min(), q.v[:, 2].max(); n = 34
    for i, z in enumerate(np.linspace(z0 + .5, z1 - .5, n)):
        x = 45 + 215 * (i / n) ** 1.7; y = 150 - 80 * (i / n)
        o += st([c[:, :2] * [.8, 1] + [x, y] for c in q.level(q.v[:, 2], z)], .3)
    return S, crop(o, S)
def b03(r):   # the camera turns while the page is crossed
    q = put(solid("bottle"), rotm(1.4, 1.3, .2), 80, (0, 0)); o = []; k = .035
    ang = lambda p: k * p[:, 0]
    def view(p): a = ang(p); return np.c_[p[:, 0] * 1.4 + 150, np.cos(a) * p[:, 1] - np.sin(a) * p[:, 2] + 109]
    a = ang(q.v); V = np.c_[0 * a, np.sin(a), np.cos(a)]
    for c in q.crz + q.silhouette(V): o += st([view(resample(c, .4))], .35)
    for x in np.arange(-110, 110, 5.5): o += st([view(c) for c in q.level(q.v[:, 0], x)], .2)
    return S, crop(o, S)
def b04(r):   # rolled off its own axis, like a tin label
    o = []
    for i, nm in enumerate(["gear", "nothing", "plug", "nothing"]):
        q = put(solid(nm, i), rrot(r), 40, (r.normal() * 14, r.normal() * 14)); q.v += [0, 0, (i - 1.5) * 34]; q.crz = [c + [0, 0, (i - 1.5) * 34] for c in q.crz]
        t = np.arctan2(q.v[:, 1], q.v[:, 0]); rad = np.c_[q.v[:, 0], q.v[:, 1], 0 * t]
        for c in q.crz + q.silhouette(rad):
            c = resample(c, .3); a = np.arctan2(c[:, 1], c[:, 0]) / 6.283; a = np.unwrap(a * 6.283) / 6.283
            for s in (-1, 0, 1): o += st([np.c_[(a + s + .5) * 300, c[:, 2] + 109]], .35)
    return S, crop(o, S)
def b05(r):   # the solid folded into the sphere of its own directions
    o = []; s = solid("femur"); q = put(s, rrot(r), 60, (0, 0))
    for ax, w in ((0, .3), (2, .3)):
        for lv in np.linspace(q.v[:, ax].min(), q.v[:, ax].max(), 36)[1:-1]:
            g = q.v[:, ax]; P = q.v; q.v = q.n; cs = q.level(g, lv); q.v = P
            for c in cs: o += st([c[:, :2] / (1.25 + c[:, 2:3]) * 60 + [150, 109]], w)
    return S, crop(o, S)
def b06(r):   # absorption: the rows give way where the bag is dense
    qs = heap(3, ["wrench", "nothing", "bottle", "gear", "nothing", "femur"], S, (38, 62), (60, 50, 240, 170)); T = sum(Hits(q, S).thick() for q in qs); T = gaussian_filter(T, 1.2)
    o = []
    for x in np.arange(12, 290, 1.7):
        y = np.arange(8, 210, .4); p = np.c_[0 * y + x, y, 0 * y]; t = Hits.at(type("A", (), dict(px=.3, W=T.shape[1], H=T.shape[0])), T, p); o += st([np.c_[x + t * .16, y]], .28)
    return S, o
def b07(r):   # luggage: what covers what decides the material
    qs = heap(8, ["wrench", "nothing", "bottle", "spring", "carton", "scissor"], S, (45, 75), (60, 50, 240, 170)); hs = [Hits(q, S) for q in qs]
    code = sum((h.mask.astype(int) << i) for i, h in enumerate(hs)); o = []
    for q in qs: o += st([c for c in curves(q)], .3)
    kinds = ["flat", "loop", "zig", "dash", "sq", "sin", "lean", None, None]
    for cd in np.unique(code):
        if cd == 0: continue
        g = np.random.default_rng(int(cd)); k = kinds[g.integers(len(kinds))]
        if k and (code == cd).sum() * .09 > 25: o += fill(code == cd, .3, carrier(S, g.integers(0, 12) * 15, g.uniform(1.4, 3.4), k, g.uniform(.5, 1.1), g.uniform(1.8, 4)), .22)
    return S, crop(o, S)
def b08(r):   # cut at the waist: cut faces filled, the rest looks on
    size = (260, 260); s = solid("handle"); q = put(s, rotm(.9, .25, -.3) @ rotm(0, np.pi / 2), 120, (120, 150)); o = []; h = Hits(q, size)
    z0 = np.median(q.v[:, 2]); sg = np.where(h.G >= 0, np.sign(q.fn[h.G, 2]), 0); ins = (sg * (h.Z < z0)).sum(-1); solidm = ins < 0
    solidm = ((sg * (h.Z > z0)).sum(-1) > 0)
    o += st(q.level(q.v[:, 2], z0), .5); o += fill(solidm, .3, carrier(size, 45, 1.1), .3)
    for c in curves(q):
        f = ((h.at(h.Z, c, -1e9) > c[:, 2:3] + 1) & (h.at(h.Z, c, -1e9) < z0)).sum(1) + h.at(solidm, c, False); lo = c[:, 2] < z0; lab = np.where(lo & (f == 0), 1, np.where(~lo, 2, 0))
        for l, p in runs(c, med(lab, 3)):
            if l == 1: o += st([p], .3)
            if l == 2: o += st(dash(p, .4, 2.2), .3)
    return size, crop(o, size)
def b12(r):   # sinogram: every edge of the thing as it passes while the thing turns
    q = put(solid("wrench"), rrot(r), 95, (0, 0)); o = []; T = np.linspace(0, 2 * np.pi, 500)
    pts = np.vstack([c[::14] for c in [resample(c, 1.) for c in q.crz] if len(c) > 5]); 
    for p in pts: o += st([np.c_[T / T[-1] * 280 + 10, 109 + p[0] * np.cos(T) + p[1] * np.sin(T)]], .2)
    return S, o
def b15(r):   # two bodies share one place; only the seam where they collide is drawn
    size = (300, 300); o = []
    for i in range(9):
        A = Solid(nothing(np.random.default_rng(i), 1).at([0, 0, 0], rrot(r)), 1.7, 90); B = [REAL[k] for k in ("gear", "spring", "wrench", "carton", "vertebra", "elbow", "bolt", "handle", "blister")][i](r).at(r.normal(size=3) * .2, rrot(r))
        for c in A.level(B.d(A.v.astype(np.float32)).astype(float), 0): o += st([c[:, :2] * 42 + [50 + 100 * (i % 3), 50 + 100 * (i // 3)]], .4)
    return size, o
def b16(r):   # too big for the sheet, traced badly
    qs = [put(solid("nothing", 9), rrot(r), 190, (60, 60)), put(solid("elbow"), rrot(r), 120, (230, 190)), put(solid("nothing", 4), rrot(r), 40, (210, 60))]; o = []
    for i, q in enumerate(qs):
        h = Hits(q, S)
        for c in curves(q):
            f = h.front(c, 1.5); t = np.gradient(c[:, 0]); on = (np.abs(np.modf(np.degrees(np.arctan2(np.gradient(c[:, 1]), t)) / 45 + .5)[0] - .5) < .36) & (f == 0)
            for g in qs[:i]: on &= True
            o += st([p for l, p in runs(c, on) if l and len(p) > 3], .45)
    return S, crop(o, S)
def b17(r):   # skin peeled in one piece, badly
    size = (300, 300); s = solid("vertebra", 0, 34); q = put(s, np.eye(3), 45, (0, 0)); T = q.t; nt = len(T); from collections import deque
    e2t = {}
    for t in range(nt):
        for e in q.te[t]: e2t.setdefault(e, []).append(t)
    pos = {}; start = int(r.integers(nt)); a, b, c = q.v[T[start]]; x = np.linalg.norm(b - a); cx = (c - a) @ (b - a) / x; cy = np.sqrt(max((c - a) @ (c - a) - cx * cx, 0)); pos[start] = np.array([[0, 0], [x, 0], [cx, cy]]); Q = [start]; o = []
    while Q:
        t = Q.pop(int(r.integers(max(0, len(Q) - 6), len(Q))))
        for e in q.te[t]:
            for u in e2t[e]:
                if u in pos: continue
                i, j = q.e[e]; A = {v: pos[t][k] for k, v in enumerate(T[t])}; k = [v for v in T[u] if v not in (i, j)][0]; kt = [v for v in T[t] if v not in (i, j)][0]
                p, w = A[i], A[j]; L = np.linalg.norm(q.v[j] - q.v[i]); d = (w - p) / (np.linalg.norm(w - p) + 1e-9); nn = np.array([-d[1], d[0]]); side = np.sign((A[kt] - p) @ nn) or 1
                m = q.v[k] - q.v[i]; ax = m @ (q.v[j] - q.v[i]) / (L + 1e-9); ay = np.sqrt(max(m @ m - ax * ax, 0)); K = {i: p, j: w, k: p + d * ax - nn * side * ay}; pos[u] = np.array([K[v] for v in T[u]]); Q.append(u)
    P = np.array([pos[t] for t in range(nt) if t in pos]); mid = np.median(P.reshape(-1, 2), 0)
    for t, X in pos.items():
        for g, gap in ((q.v[:, 2], 2.2),):
            a = g[T[t]]
            for lv in np.arange(np.ceil(a.min() / gap), a.max() / gap):
                z = []
                for i, j in ((0, 1), (1, 2), (2, 0)):
                    if (a[i] > lv * gap) != (a[j] > lv * gap): w = (lv * gap - a[i]) / (a[j] - a[i]); z.append(X[i] + w * (X[j] - X[i]))
                if len(z) == 2: o.append({"p": np.array(z) - mid + 150, "w": .3, "c": INK})
    return size, crop(o, size)
def b18(r):   # three views that do not agree, and the lines that say they do
    o = []; q = [put(solid("nothing", 7), rrot(r), 42, (80, 65)), put(solid("vertebra"), rrot(r), 42, (80, 160)), put(solid("elbow"), rrot(r), 42, (215, 65))]
    for a in q: o += st(curves(a), .35)
    A = curves(q[0]); xs = [c[k] for c in A for k in (0, -1)]
    for x in xs[::3]: o += st([np.array([x[:2], [x[0], 160 + r.normal() * 22]])], .15)
    for x in xs[1::3]: o += st([np.array([x[:2], [215 + r.normal() * 22, x[1]]])], .15)
    return S, crop(o, S)
def b19(r):   # every face its own grain, hidden faces too
    size = (260, 260); q = put(solid("nothing", 9), rrot(r), 95, (130, 130)); o = st(curves(q), .4)
    for l in np.unique(q.lab):
        n = r.normal(size=3); n /= np.linalg.norm(n); gap = r.choice([1.6, 2.5, 4, 7]); m = (q.lab[q.t] == l).all(1)
        if r.random() < .25: continue
        g = q.v @ n
        for lv in np.arange(g.min(), g.max(), gap): o += st(q.level(g, lv, m), .22)
    return size, crop(o, size)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time()
        try: sz, o = globals()[nm](np.random.default_rng(int(nm[1:]))); save("xray", nm, o, sz, int(nm[1:]), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
