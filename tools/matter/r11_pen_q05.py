"""Errands: one line going from place to place for 250 m. Going where it has gone before is easy, until the paper is soaked there; then it must go round."""
from r11_pen_lib import *
from skimage.graph import MCP_Geometric
def errands(places, W, H, metres, seed=0, cell=3., easy=.72, takes=9., refuse=1.2, m=16, secs=50, rough=.35, pull=1.):
    """places: (n, 2) mm. easy: how much cheaper a trodden way is. takes: passes the paper can bear. Returns the legs, each mm by mm, and the wear."""
    r = np.random.default_rng(seed); nx, ny = int(W / cell), int(H / cell); wear = np.zeros((ny, nx)); hill = nd.gaussian_filter(r.normal(size=(ny, nx)), 7); hill = 1 + rough * hill / np.abs(hill).max(); b = int(m / cell)
    at = int(r.integers(len(places))); legs = []; L = 0; t0 = time.time(); ix = lambda q: (int(q[1] / cell), int(q[0] / cell)); pop = r.uniform(.3, 1, len(places)) ** 2
    while L < metres * 1000 and time.time() - t0 < secs:
        d = np.hypot(*(places - places[at]).T); p = pop * np.exp(-d / (pull * 260)); p[at] = 0; to = int(r.choice(len(places), p=p / p.sum()))
        cost = hill * (1 - easy * np.clip(wear / (takes * .5), 0, 1)) + refuse * np.clip(wear - takes, 0, None); cost[:b] = cost[-b:] = 60; cost[:, :b] = cost[:, -b:] = 60
        g = MCP_Geometric(cost); g.find_costs([ix(places[at])], [ix(places[to])]); way = A(g.traceback(ix(places[to])), float)[:, ::-1]; q = (way + .5) * cell; q[0], q[-1] = places[at], places[to]
        lay = np.zeros_like(wear); w = way.astype(int); lay[w[:, 1], w[:, 0]] = 1; lay = nd.gaussian_filter(lay, .8); wear += lay / max(lay.max(), 1e-9)
        q = np.c_[nd.gaussian_filter1d(q[:, 0], 2.2, mode="nearest"), nd.gaussian_filter1d(q[:, 1], 2.2, mode="nearest")]; q = res(np.vstack([places[at], q, places[to]]), .8); t = np.gradient(q, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]
        side = r.normal(0, 1.1) + nd.gaussian_filter1d(r.normal(0, 1, len(q)), 30, mode="nearest") * 4; fade = np.minimum(1, np.minimum(np.arange(len(q)), np.arange(len(q))[::-1]) / 25); q = q + np.c_[-t[:, 1], t[:, 0]] * (side * fade)[:, None]
        legs.append(q); L += arc(q)[-1]; at = to
    return legs, wear
if __name__ == "__main__":
    W, H = 820, 580; r = np.random.default_rng(4); pl = np.c_[r.uniform(50, W - 50, 60), r.uniform(50, H - 50, 60)]; keepers = [pl[0]]
    for q in pl[1:]:
        if min(np.hypot(*(q - k)) for k in keepers) > 95: keepers.append(q)
    legs, wear = errands(A(keepers), W, H, 260, 4); n = len(legs); print(len(keepers), n, wear.max())
    C = [(YELLOW, .3), (RED, .6), (BLUE, .85), (INK, 1.)]; s = [dict(p=q, w=.4, c=next(c for c, e in C if i / n < e)) for i, q in enumerate(legs)]
    draw(s, (W, H), 1500).save(WORK / "try-q05.jpg")
    if sys.argv[1] == "save": put("q05-errands", s, (W, H), "one line runs errands between a few places for 260 metres; old tracks are easier, until the paper has had enough and it has to go round")
