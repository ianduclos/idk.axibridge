from r18_free_body import *
import r17_free_grow as GR
C = ("#D9C545", "#A78CC0", "#2C7B6C", "#1F2B38"); W_ = (2., 1., .7, .5)
def layout(): return [con(2887, 640, (430, 130), 160), con(2411, 316, (150, 330), 10), con(2834, 40, (74, 84), -30)], L.A2
def crystals(g, rng, sep, lines_every=.6, size=8, seed=1, br=.4, tilt=.55):
    "The grown texture of round 17: grains starting on the skin of g and crowding inward."
    G = GR.Ground(); GR.only(G, g.buffer(-.2)); from r17_free_s1 import skin
    p = shapely.get_coordinates(shapely.simplify(g.exterior, .1)); s, n = skin(p, size, rng, tilt=tilt, every=lines_every); return G.grow(s, sep=sep, gs=rng.uniform(.8, 1.7, n), ga=rng.normal(0, .004, n), wav=.006, br=br, spread=.10, life=900, steer=.28, least=2., seed=seed)
def make(sd=11):
    gs, size = layout(); gs = [whole(paper(g, size, 9.5)) for g in gs]; big, cres, crumb = gs; M = Mat(size, 9.); f = fields(M, sd); x, y = M.x, M.y; low, mid, fine, wide, rub = (f[k] for k in ("low", "mid", "fine", "wide", "rub")); w = Wall(M); r = sig((rub + .2) / .35)
    T1, t1, d1 = edge(M, big, temper(M, [(330, 20, 0., 60), (560, 345, -1., 74)]), 3, 9, 40); T3, t3, d3 = edge(M, crumb, temper(M, []), 7, 5, 8)
    bl, ridge, ba = scrape(M, [(260, -30), (330, 90), (430, 210), (640, 300)], 30, 26, sd, .7); keep = (1 - .9 * bl).clip(0); near = np.exp(-(shapely.distance(cres, shapely.points(M.P.reshape(-1, 2))).reshape(x.shape) / 42) ** 2)
    a1 = t1(mix(M.curl(150, 5 + sd), ba, np.clip(bl * 1.3, 0, .95))); warm = sig((1.1 * low + .8 * mid + .1) / .4); green = sig((1.2 * wide + .8 * mid + (y - 190) / 170) / .45)
    w.paint(T1 * (.74 + .14 * mid), a1, W_[0], C[0], (16, 90), .3); w.paint(T1 * ((.08 + .85 * warm * (.35 + .75 * r)) * keep + .3 * ridge), a1 + .45, W_[1], C[1], (7, 44), .4)
    w.paint(T1 * ((.08 + .85 * green * (.4 + .7 * r)) * keep + .2 * bl * r), a1 - .4, W_[2], C[2], (6, 34), .4)
    w.paint(T1 * ((.75 * near * (.5 + .6 * r) + .55 * sig((mid - .9) / .2) * warm) * keep + .5 * ridge + .3 * np.exp(-((d1 - 1) / 1.1) ** 2)), a1 + .2, W_[3], C[3], (4, 22), .5)
    a3 = t3(M.curl(8, 23)); w.paint(T3 * .7, a3, W_[1], C[1], (3, 12), .6); w.paint(T3 * .6, a3 + .8, W_[2], C[2], (3, 10), .7); w.paint(T3 * .75, a3 - .7, W_[3], C[3], (2, 9), .8)
    S = {c: [] for c in C}
    for q in w.draw(300000): S[q["c"]].append(q)
    rng = np.random.default_rng(4); u = lambda q: np.clip((q[..., 0] - 20) / 280, 0, 1)
    y_ = GR.ink(crystals(cres, rng, lambda q: 1.5 + 2.2 * u(q), 1.6, 12, 1, .16), W_[1], C[1]); v = GR.ink(crystals(cres, rng, lambda q: .75 + 1.6 * (1 - u(q)), .9, 9, 2, .3), W_[2], C[2]); k = GR.ink(crystals(cres, rng, lambda q: .62 + 1.3 * np.abs(u(q) - .55), .7, 7, 3, .35), W_[3], C[3])
    S[C[1]] += y_; S[C[2]] += v; S[C[3]] += k; return clean([q for c in C for q in S[c]], gs, size), size
if __name__ == "__main__" and "keep" in sys.argv: S, size = pickle.loads(Path(SC + "a02.pkl").read_bytes()); R.save("a02-held-off", S, "a mass too large for the paper is held off by something much smaller; the gap between them narrows and never closes", T, size); sys.exit()
if __name__ == "__main__":
    t = time.time(); S, size = make(); Path(SC + "a02.pkl").write_bytes(pickle.dumps((S, size))); see("a02", S, size, [(150, 330, 60, 45), (300, 200, 60, 45), (430, 230, 60, 45)]); print(round(time.time() - t), "s")
