"""Q13. Each pen lets go everywhere, but shows only inside what the next pen takes for one room."""
from r11_layers_8 import *
W, H = 700, 900
Z = tangle_hands(W, H, [("marden", 27, 4, -.3, -.2, 1.4, .95, .5), ("river_oxbow", 41, 4, -.15, .1, 1.4, 1., -.7), ("dance_thrusting", 72, 4, -.2, .35, 1.2, .9, .3), ("matisse", 63, 4, .2, -.1, 1.1, .8, .9)])
K = Tangle(Z); M = Rooms(K, W, H); n = len(K.X); print("crossings", n, "rooms", M.n); r = np.random.default_rng(37); base = r.integers(0, 2, n); L = noise(W, H, 120, 44); loose = lambda q: ease(.55 + .5 * L.at(q))
C = [coins(K, base, loose, 200 + i) for i in range(3)]; lab = [M.joined(c) for c in C]; w = [noise(W, H, 7, k) for k in (51, 52)]; out = []; wob = lambda q: .32 * np.c_[w[0].at(q), w[1].at(q)]
for i, c in enumerate((RED, BLUE, YELLOW)):
    l = lab[(i + 1) % 3]; g = np.unique(l); a = A([M.area[l == x].sum() for x in g]); order = g[np.argsort(-a)]; take = [x for k, x in enumerate(order) if k < 26 and (k + i) % 3 != 1 and k != 0]; G = unary_union([M.F[f] for f in np.flatnonzero(np.isin(l, take))]).buffer(-.7)
    t = np.random.default_rng(210 + i)
    for q, cl in K.rings(C[i]):
        s = letgo(q, cl, lambda z: np.ones(len(z)), t.uniform(1.5, 2.7) * t.uniform(.85, 1.25, 60)); out += pen(cut(bend(s, wob), G), c, .6) if s else []
agree = [M.F[f] for f in np.argsort(-M.area)[:60] if len({int(x[f]) for x in lab}) == 1][:9]
for f in agree[1::2]: out += pen([A(f.buffer(-1.6 - .55 * k).exterior.coords) for k in range(3) if f.buffer(-1.6 - .55 * k).geom_type == "Polygon" and not f.buffer(-1.6 - .55 * k).is_empty], INK, .6)
put("q13-shown-only-in-your-rooms", trim(out, W, H, 11), (W, H), "Each pen lets its lines go everywhere, but shows them only inside what the next pen takes for one room. A few rooms all three agree on get a black edge.", (300, 400, 180, 160))
