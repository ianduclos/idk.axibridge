"""rope_g: composed histories. Two lines, extreme stocks, and what an earlier state leaves behind."""
from rope_hist import *
from rope_f import begin
RED, BLUE = '#AF3029', '#205EA6'


def ruled(x0, x1, y0, y1, d, g=None, cols=True):
    p = []
    for k, a in enumerate(np.arange(x0, x1, d) if cols else np.arange(y0, y1, d)):
        e = [(a, y0), (a, y1)] if cols else [(x0, a), (x1, a)]
        p += e if k % 2 == 0 else e[::-1]
    return p


def grip(W, m):
    o = W.mumap.copy(); W.mumap[:] = m; return o


def two(seed):
    """a field in one line; a heavy red page is laid on it; the paper turns under both; each is then pulled by one end"""
    g = np.random.default_rng(seed); W = World((340, 240), mu=.45, mus=.5, dt=1/2500)
    i = lay(W, ruled(24, 215, 20, 205, g.uniform(5.5, 7.5)), .55, B=2e4); q, c = doc(g, (120, 40, 318, 215), 3, cols=(1, 2), fill=.7)
    q = lift(q, 1.3, 1.6); q[:, 2] += 3; j = W.rope(q, 'wire', r=1.3, l=1.6, m=5, B=5e5, y=.05, natural=True); W.go(.4)
    o = grip(W, 1.1); W.turn(g.uniform(120, 200), g.uniform(90, 140), g.uniform(48, 66), g.choice([-1, 1])*g.uniform(1.1, 2.4), 70); W.mumap = o
    pull(W, j[0 if g.random() < .5 else -1], (g.uniform(20, 90), g.uniform(20, 220)), 60, 8e6)
    pull(W, i[int(g.uniform(.2, .8)*len(i))], (g.uniform(240, 325), g.uniform(20, 225)), 60, 1.5e6)
    W.go(.6); W.out = W.lines(colour=lambda k: RED if k == 1 else INK); return W


def heavy(seed):
    """a fine page; over it one figure in a stock forty times heavier, hauled off the sheet's middle"""
    g = np.random.default_rng(seed); W = World((240, 320), mu=.4, mus=.7, dt=1/2500)
    p, c = doc(g, (22, 18, 218, 302), 12, cols=(2, 4), fill=.85); i = lay(W, p, .42); f = np.array(fig(g.choice(['zig', 'stairs', 'saw', 'cols']), g, 150, 120), float)+[45, 120]
    q = lift(f, 2.3, 2.8); q[:, 2] += 3; j = W.rope(q, 'lead', r=2.3, l=2.8, m=40, B=6e6, y=.02, creep=.05, natural=True); W.go(.4)
    pull(W, j[-1], (g.uniform(150, 225), g.uniform(230, 305)), 60, 6e7); pull(W, j[0], (g.uniform(15, 70), g.uniform(170, 300)), 60, 6e7)
    pull(W, i[int(g.uniform(.3, .7)*len(i))], (g.uniform(15, 225), 12), 60, 1.2e6); W.go(.6); return W


def trace(seed):
    """as the field, but wherever the line has left its first place that place stays, thin and blue"""
    g = np.random.default_rng(seed); W = World((300, 300), mu=.5, mus=.5, dt=1/2500)
    p = ruled(30, 270, 28, 205, 6.5)[:-1]; q, c = doc(g, (60, 222, 270, 275), 3, cols=(2, 3)); i = lay(W, np.vstack([p, q]), .6, B=3e4); a = W.x[:, :2].copy()
    o = grip(W, 1.1); W.fault(150, 120, g.uniform(-.6, .6), 26, 75, 60); W.turn(g.uniform(80, 220), g.uniform(80, 200), 45, g.choice([-2.2, 2.2]), 70); W.mumap = o
    pull(W, i[int(g.uniform(.2, .6)*len(i))], (g.uniform(40, 260), 285), 60, 1.4e6); W.go(.5)
    from scipy.spatial import cKDTree
    gone = cKDTree(W.x[:, :2]).query(a)[0] > 2.2; e = np.flatnonzero(np.diff(np.r_[0, gone.astype(int), 0])).reshape(-1, 2)
    W.out = [dict(p=a[s:t], w=.22, c=BLUE) for s, t in e if t-s > 4]+W.lines(); return W


def wound(seed):
    """a tall dense page wound by three discs in turn, each meshing with the last, ends held"""
    g = np.random.default_rng(seed); W = World((220, 330), mu=.5, mus=.5, dt=1/2500)
    p, c = doc(g, (24, 20, 196, 310), 11, cols=(1, 3), fill=.85); i = lay(W, p, .5); stockify(W, i, p, c, g, base=.5, chance=.4)
    o = grip(W, 1.1); s = g.choice([-1, 1])
    for x, y, R, a in [(80, 85, 48, 2.2), (138, 172, 55, -1.7), (92, 252, 36, 2.8)]:
        W.hold(i[0], 2e6); W.hold(i[-1], 2e6); W.turn(x+g.normal(0, 12), y+g.normal(0, 8), R, s*a, 80)
    W.mumap = o; W.free(); pull(W, i[int(g.uniform(.3, .7)*len(i))], (g.choice([12, 208]), g.uniform(30, 300)), 60, 1.4e6); W.go(.5); return W


if __name__ == '__main__': go((two, heavy, trace, wound), 'g', (1, 2))
