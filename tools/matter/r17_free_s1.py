from r17_free_grip import *
T = "r17-free"
def skin(p, size, rng, first=0, tilt=.6, every=.5, tv=6., skip=()):
    "Grains along a closed contour, growing inward. skip: stretches (0..1, 0..1) of the contour that stay cold-less: no seeds there."
    g = area(p); q = res(p, .5); s = along(q) / along(q)[-1]; m = np.ones(len(q), bool)
    for a, b in skip: m &= ~((s > a) & (s < b))
    d = np.gradient(q, axis=0); n = np.c_[-d[:, 1], d[:, 0]] / np.hypot(*d.T)[:, None]; side = np.where(shapely.contains_xy(g, *(q + n * 1.5).T), 1, -1); S_, A_ = [], []; e = np.flatnonzero(np.r_[True, (np.diff(side) != 0) | (np.diff(m.astype(int)) != 0), True])
    for a, b in zip(e[:-1], e[1:]):
        if b - a < 5 or not m[a]: continue
        x, an, first = grains(q[a:b], size, every, side[a], rng, tilt, tv, first); S_.append(x); A_ += list(an)
    return np.vstack(S_), first
if __name__ == "__main__":
    save_ = "save" in sys.argv; rng = np.random.default_rng(7); a = one(529, 0, 452, (285, 210)); b = one(1079, -60, 300, (372, 226)); P = np.vstack([a, b]); print(P.min(0), P.max(0))
    GA, GB = area(a), area(b); AB = GA & GB; G = Ground(); S = []; o = dict(wav=.006, br=.34, spread=.10, life=900, steer=.28, least=1.8)
    # ochre starts on the edges of the shared part and runs out into both bodies
    fo = lambda q: shapely.distance(AB, shapely.points(q)); only(G, (GA | GB)); e = np.vstack([edge(shapely.get_coordinates(x.exterior), .8, sd, rng=rng, fan=.25, tv=10) for x in shapely.get_parts(AB) if x.area > 30 for sd in (1, -1)])
    y = G.grow(e, sep=lambda q: .6 + fo(q) * .012, wav=.012, br=.28, spread=.12, life=lambda q: 2.4 + 60 * np.exp(-(fo(q) / 48) ** 2), steer=.5, seed=1, least=1.8, ink=.8); print("ochre", len(y), metres(y))
    only(G, GA); s, n = skin(a, 9, rng); fa = far(a); p = G.grow(s, sep=lambda q: .43 + np.minimum(fa(q), 60) * .0035, gs=rng.uniform(.8, 1.9, n), ga=rng.normal(0, .003, n), through=.997, seed=2, **o); print("petrol", len(p), metres(p))
    only(G, GB); s, n = skin(b, 8, rng); fb = far(b); r = G.grow(s, sep=lambda q: .43 + np.minimum(fb(q), 60) * .003, gs=rng.uniform(.8, 1.9, n), ga=rng.normal(0, .004, n), through=.996, seed=3, **o); print("ox", len(r), metres(r))
    S = ink(y, .4, "#D2862B") + split(p, .3, .5, "#12424F", 38) + split(r, .3, .5, "#7C1A2E", 38)
    print(show("s1", S, T, boxes=[(300, 180, 60, 45), (110, 130, 60, 45), (330, 240, 60, 45)]))
