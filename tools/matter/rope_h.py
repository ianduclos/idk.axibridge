"""rope_h: gathering, and scale inside one line."""
from rope_hist import *
from rope_g import grip, ruled, RED, BLUE


def noose(seed):
    """a cord is laid round a page, gets wet and shrinks; then is cut and taken away; one thing is pulled out"""
    g = np.random.default_rng(seed); W = World((300, 300), mu=.3, mus=.3, dt=1/2500)
    p, c = doc(g, (45, 40, 255, 260), 9, cols=(1, 3), fill=.85); i = lay(W, p, .5); stockify(W, i, p, c, g, base=.5, chance=.35); W.ceil[:] = 1.6
    t = np.linspace(0, 2*np.pi, 90)[:-1]; e = 1+.06*np.sin(3*t+g.uniform(0, 6)); W.hold(i[0], 3e6); W.hold(i[-1], 3e6)
    cx, cy = g.uniform(120, 180, 2); j = W.rope(np.column_stack([150+142*e*np.cos(t), 150+138*e*np.sin(t)]), 'string', r=1.3, m=4, B=2e4, closed=True, grip=1.5)
    for _ in range(120): W.l0[W.rid == 1] *= .9935; W.go(.035)
    W.ceil[:] = 1e9; W.remove(1); W.go(.3); W.free(); pull(W, i[int(g.uniform(.3, .7)*len(i))], (g.choice([14, 286]), g.uniform(20, 280)), 60, 1.6e6); W.go(.5); return W


def scale(seed):
    """one line: minute writing, one enormous figure in a heavy stock, minute writing; the paper turns, the writing is pulled across"""
    g = np.random.default_rng(seed); W = World((320, 240), mu=.5, mus=.6, dt=1/2500); r = .4
    a, c = doc(g, (16, 16, 105, 92), 7, cols=(2, 3), fill=.85); b, c2 = doc(g, (225, 165, 304, 224), 6, cols=(1, 3), fill=.85)
    f = np.array(fig(g.choice(['zig', 'saw', 'stairs', 'loops']), g, 235, 165), float)+[45, 125]; p = np.vstack([a, f, b])
    i = lay(W, p, r, B=3e4); L = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]/np.hypot(*np.diff(p, axis=0).T).sum()
    s, e = int(L[len(a)]*len(i)), int(L[len(a)+len(f)-1]*len(i)); h = i[s:e]
    W.r[h] = 1.7; W.x[h, 2] += 1.8; W.w[h] = .06; W.B[h] = 4e6; W.yl[h] = .01; W.creep[h] = .1; W.go(.4)
    o = grip(W, 1.1); W.turn(g.uniform(110, 215), g.uniform(80, 160), g.uniform(45, 70), g.choice([-1, 1])*g.uniform(1.2, 2.5), 70); W.mumap = o
    pull(W, i[int(s*g.uniform(.3, .7))], (g.uniform(200, 305), g.uniform(15, 100)), 60, 1.2e6); pull(W, i[int(e+(len(i)-e)*g.uniform(.3, .7))], (g.uniform(15, 100), g.uniform(140, 225)), 60, 1.2e6)
    W.go(.5); return W


if __name__ == '__main__': go((noose, scale), 'h', (1, 2, 3))
