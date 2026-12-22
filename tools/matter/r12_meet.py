from r12_lib import *
from r11_layers_2 import maze
W, H = 860, 620; one = lambda t: 1
def roads(seed=21, metres=420, takes=3., w=.6, gap=150, n=17):
    P = scatter(W, H, n, gap, seed, 40); x = P[:, 0] / W + .3 * P[:, 1] / H
    return crowd(P, W, H, metres, [(YELLOW, one, lambda i: x[i] < .75), (RED, one, lambda i: .3 < x[i] < 1.), (BLUE, one, lambda i: x[i] > .6)], seed, takes=takes, refuse=1., others=.15, wander=18., room=40., reach=320.)
def c01_roads_in_the_dark():
    """Errands seen through slits. On the right the black gives up and they come out into the light."""
    L = strokes(roads(), .7); p = 6.; w = noise(W, H, 120, 5); N = noise(W, H, 90, 17); R = rows_of(W, H, p, lambda q: np.c_[0 * q[:, 0], 8 * w.at(q)]); s = lambda q: 1.5 + 5.2 * ease((q[:, 0] / W - .52) * 2.4 + .28 * N.at(q))
    return trim(L + black(R, p, s), W, H, 12), (W, H)
def c02_roads_open_the_slits():
    """The errands are not drawn. Where many of them went, the slits stand open and take their colour."""
    L = roads(9, 420, 4., gap=170, n=14); g = {}
    for c, t, q in L:
        a = g.setdefault(c, np.zeros((H // 2 + 1, W // 2 + 1))); u = np.round(q / 2).astype(int); u = u[(u >= 0).all(1) & (u[:, 0] < a.shape[1]) & (u[:, 1] < a.shape[0])]; np.add.at(a, (u[:, 1], u[:, 0]), 1)
    g = {c: Grid(np.clip(nd.gaussian_filter(a, 7) / 1.5, 0, 1), W, H) for c, a in g.items()}; al = Grid(np.clip(sum(x.a for x in g.values()), 0, 1), W, H)
    p = 5.5; w = noise(W, H, 130, 15); R = rows_of(W, H, p, lambda q: np.c_[0 * q[:, 0], 10 * w.at(q)]); s = lambda q: .3 + 3.4 * al.at(q)
    return trim(glow(R, p, s, [(c, lambda q, x=x: x.at(q)) for c, x in g.items()], seed=5) + black(R, p, s), W, H, 12), (W, H)
def c03_soft_dissent():
    """Three mazes of coin tosses. Who dissents is drawn by the errands, and near their edges only now and then."""
    c = 5.2; I, J = int((W + 60) / c), int((H + 60) / c); x, y = np.meshgrid((np.arange(I) + .5) * c - 30, (np.arange(J) + .5) * c - 30); q = np.c_[x.ravel(), y.ravel()]; r = np.random.default_rng(8); g = [np.zeros((H // 2 + 1, W // 2 + 1)) for _ in range(3)]; K = [YELLOW, RED, BLUE]
    for k, t, z in roads(33, 380, 3., gap=165, n=15):
        a = g[K.index(k)]; u = np.round(z / 2).astype(int); u = u[(u >= 0).all(1) & (u[:, 0] < a.shape[1]) & (u[:, 1] < a.shape[0])]; np.add.at(a, (u[:, 1], u[:, 0]), 1)
    d = A([np.clip(Grid(nd.gaussian_filter(a, 9), W, H).at(np.clip(q, 0, [W - 1, H - 1])) / .8, 0, 1) for a in g]); top = d.argmax(0); who = np.where(r.random(len(q)) < d.max(0) ** 1.3, top + 1, 0).reshape(J, I); a = r.integers(0, 2, (J, I)); w = [noise(W, H, 120, k) for k in (1, 2)]; o = []
    for k in range(3): o += pen([z - 30 for z in maze(a ^ (who == k + 1), c)], K[k], .7, lambda q: 10 * np.c_[w[0].at(q), w[1].at(q)])
    return trim(o, W, H, 12), (W, H)
if __name__ == "__main__": run(globals())
