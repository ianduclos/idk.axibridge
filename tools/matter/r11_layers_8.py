"""Q8. The rooms of one tangle, read three ways: opening a crossing joins two rooms, and each pen opens them its own way."""
from r11_layers_tangle import *
from shapely.ops import unary_union, polygonize
class Rooms:
    def __init__(s, K, W, H, m=4):
        box = shapely.box(m, m, W - m, H - m); u = unary_union([shapely.LineString(p) for p in K.S] + [box.exterior]); s.F = [f for f in polygonize(u) if box.buffer(.01).contains(f.representative_point())]; s.t = STRtree(s.F); s.K = K; s.n = len(s.F); s.area = A([f.area for f in s.F])
        def dirs(x): p = K.S[x[0]]; i = min(int(x[1]), len(p) - 2); d = p[i + 1] - p[i]; return d / np.hypot(*d)
        s.pairs = []
        for k, x in enumerate(K.X):
            a, b = dirs(x[0]), dirs(x[1]); s.pairs.append([(s.of(K.xy[k] + v * .7), s.of(K.xy[k] - v * .7)) for v in ((a + b) / max(.05, np.hypot(*(a + b))), (a - b) / max(.05, np.hypot(*(a - b))))])
    def of(s, p): h = s.t.query(shapely.Point(p), predicate="within"); return int(h[0]) if len(h) else -1
    def joined(s, coin):
        "Which rooms are one, for a pen with these turns: a label per room (the largest room in the group)."
        up = np.arange(s.n)
        def top(i):
            while up[i] != i: i = up[i]
            return i
        for k, c in enumerate(coin):
            a, b = s.pairs[k][c]
            if a < 0 or b < 0: continue
            a, b = top(a), top(b)
            if a != b: a, b = (a, b) if s.area[a] >= s.area[b] else (b, a); up[b] = a
        return A([top(i) for i in range(s.n)])
def cut(sheet, g, least=2.):
    "Lines of a sheet inside geometry g."
    shapely.prepare(g); t = [shapely.LineString(p) for p in sheet if len(p) > 1]; r = shapely.intersection(A(t, dtype=object), g); parts = shapely.get_parts(shapely.get_parts(r)); return [A(q.coords) for q in parts if q.geom_type == "LineString" and q.length > least]
if __name__ == "__main__":
    W, H = 640, 860
    Z = tangle_hands(W, H, [("marden", 6, 4, -.3, -.1, 1.3, .8, .3), ("dance_thrusting", 21, 4, -.1, .25, 1.3, .95, -.5), ("matisse", 14, 4, .1, -.2, 1.1, .9, .9), ("river_oxbow", 9, 3, -.2, .5, 1.3, .7, .1)])
    K = Tangle(Z); M = Rooms(K, W, H); L = noise(W, H, 120, 9); loose = lambda q: ease((q[:, 1] / H - .42) * 1.9 + .3 * L.at(q)); base = np.random.default_rng(4).integers(0, 2, len(K.X)); print("crossings", len(K.X), "rooms", M.n)
    r = np.random.default_rng(12); ang = r.uniform(0, np.pi, M.n); pit = r.choice([1.9, 2.6, 3.6, 5.2], M.n); bare = r.random(M.n) < .4; w = [noise(W, H, s_, k) for s_, k in ((60, 1), (60, 2), (9, 3), (9, 4))]
    wob = lambda q: 5 * np.c_[w[0].at(q), w[1].at(q)] + .35 * np.c_[w[2].at(q), w[3].at(q)]; out = []
    for i, c in enumerate((YELLOW, RED, BLUE)):
        lab = M.joined(coins(K, base, loose, 60 + i))
        for g in np.unique(lab):
            if bare[g]: continue
            G = unary_union([M.F[f] for f in np.flatnonzero(lab == g)]).buffer(-.9)
            if G.is_empty: continue
            out += pen(cut(bend(lines(W + 60, H + 60, pit[g], ang[g], m=-60, d=1.), wob), G), c, .5)
    put("q08-three-floor-plans", trim(out, W, H, 10), (W, H), "The rooms of one tangle. Opening a crossing joins two rooms; each pen opens the crossings its own way, so it hatches other rooms as one.", (250, 450, 180, 160))
