from r11_layers_8 import *
W, H = 640, 860
Z = tangle_hands(W, H, [("marden", 6, 4, -.3, -.1, 1.3, .8, .3), ("dance_thrusting", 21, 5, -.1, .15, 1.3, 1.05, -.5), ("matisse", 14, 5, .1, -.2, 1.1, .9, .9), ("river_oxbow", 9, 4, -.2, .4, 1.3, .8, .1), ("mime_mantis", 9, 5, -.05, .3, 1.1, .8, .4)])
K = Tangle(Z); M = Rooms(K, W, H); L = noise(W, H, 120, 9); loose = lambda q: ease((q[:, 1] / H - .22) * 1.6 + .35 * L.at(q)); base = np.random.default_rng(5).integers(0, 2, len(K.X)); print("crossings", len(K.X), "rooms", M.n)
r = np.random.default_rng(13); ctr = A([f.representative_point().coords[0] for f in M.F]); G0 = noise(W, H, 200, 6); ang = .5 + .55 * G0.at(ctr) + r.normal(0, .13, M.n) + np.where(r.random(M.n) < .12, 1.4, 0); pit = r.choice([1.35, 1.5, 1.7, 2.6, 4.2], M.n, p=[.25, .25, .2, .2, .1]); w = [noise(W, H, s_, k) for s_, k in ((60, 1), (60, 2), (9, 3), (9, 4))]
wob = lambda q: 6 * np.c_[w[0].at(q), w[1].at(q)] + .3 * np.c_[w[2].at(q), w[3].at(q)]; out = []; bare = r.random(M.n) < .22; big = np.argsort(-M.area)[:14]; bare[big] = False; bare[big[[2, 7]]] = True
for i, c in enumerate((YELLOW, RED, BLUE)):
    lab = M.joined(coins(K, base, loose, 80 + i))
    for g in np.unique(lab):
        if bare[g]: continue
        G = unary_union([M.F[f] for f in np.flatnonzero(lab == g)]).buffer(-.8)
        if not G.is_empty: out += pen(cut(bend(lines(W + 60, H + 60, pit[g], ang[g], m=-60, d=1.), wob), G), c, .5)
put("q08b-three-floor-plans-close", trim(out, W, H, 10), (W, H), "The same idea with rooms hatched at nearly the same angle: where the pens disagree about what is one room, their lines beat against each other.", (250, 450, 180, 160))
