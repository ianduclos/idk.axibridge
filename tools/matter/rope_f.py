"""rope_f: a sheet with a random past. Layout, stocks and events all come from the seed."""
from rope_hist import *
import sys

SIZES = [(300, 218), (218, 300), (260, 260), (340, 200)]


def begin(W, g):
    w, h = W.size; k = g.choice(['page', 'margin', 'giant', 'field', 'band']); r = .55
    if k == 'page': p, c = doc(g, (22, 22, w-22, h-22), int(g.integers(4, 9)), cols=(1, 3), fill=.82)
    if k == 'margin':
        p, c = doc(g, (12, 12, w*g.uniform(.28, .45), h-12), int(g.integers(9, 14)), cols=(1, 2), fill=.8)
        if g.random() < .5: p[:, 0] = w-p[:, 0]; c = [(a, b, (w-q[0]-q[2], *q[1:])) for a, b, q in c]
    if k == 'giant':
        kd = g.choice(['spiral', 'zig', 'stairs', 'saw', 'graph']); f = np.array(fig(kd, g, w*.72, h*.78), float)+[w*.05, h*.5]
        x0 = w*g.uniform(.45, .6); y0 = h*g.uniform(.08, .5); q, c = doc(g, (x0, y0, x0+w*.33, y0+h*.4), 6, cols=(1, 2), fill=.8)
        c = [('giant', 0, (0, 0, w, h))]+[(a, b+len(f), z) for a, b, z in c]; p = np.vstack([f, [(w*.94, h*.5), (w*.94, y0-3), (x0, y0-3)], q]); c = [c[0]]+[(a, b+3, z) for a, b, z in c[1:]]
    if k == 'field':
        d = g.uniform(5, 9); xs = np.arange(20, w-20, d); p = []
        for n, x in enumerate(xs): e = [(x, 20), (x, h-20-(h*.4 if n > len(xs)*.6 else 0))]; p += e if n % 2 == 0 else e[::-1]
        q, c = doc(g, (w*.62, h*.66, w-18, h-16), 4, cols=(1, 2)); c = [('field', 0, (0, 0, w, h))]+[(a, b+len(p), z) for a, b, z in c]; p = np.vstack([p, q[::-1] if False else q])
    if k == 'band':
        y = h*g.uniform(.25, .6); p, c = doc(g, (10, y, w-10, y+h*.26), 5, cols=(3, 6), fill=.85)
    i = lay(W, p, r); stockify(W, i, p, c, g, chance=.35, base=r); return i, k


def event(W, g, i, log):
    w, h = W.size; n = len(i); k = g.choice(['pull', 'course', 'shove', 'turn', 'fault', 'rod', 'snap'], p=[.2, .2, .15, .18, .09, .13, .05]); log.append(str(k))
    P = lambda m=15: (g.uniform(m, w-m), g.uniform(m, h-m)); b = i[int(g.uniform(.03, .97)*n)]
    if k == 'pull': pull(W, b, P(), 60, 1.2e6)
    if k == 'course':
        for _ in range(int(g.integers(2, 4))): W.peg(*P(40), g.uniform(3, 14))
        # nails may land on rope: they push it aside, as nails do
        for _ in range(3): pull(W, b, P(12), 70, 1.5e6, keep=True)
        W.free(b); W.pegs = W.pegs[:0]
    if k == 'shove':
        W.ceil[:] = 2.6; a = g.uniform(0, 2*np.pi); L = np.hypot(w, h)/2; R = g.uniform(18, 45); D = L+R*1.3
        c = np.array([w/2+D*np.cos(a), h/2+D*np.sin(a)]); t = np.array(P(60)); v = (t-c); v = v/np.hypot(*v)*np.hypot(*v)
        shove(W, blob(g, *c, R, int(g.integers(4, 9))), v, 60); W.ceil[:] = 1e9
    if k == 'turn': m = W.mumap.copy(); W.mumap[:] = 1.1; W.turn(*P(60), g.uniform(20, 70), g.choice([-1, 1])*g.uniform(.8, 3), 70); W.mumap = m
    if k == 'fault': m = W.mumap.copy(); W.mumap[:] = 1.1; W.fault(*P(70), g.uniform(0, np.pi), g.uniform(8, 35), g.choice([-1, 1])*g.uniform(25, 80), 60); W.mumap = m
    if k == 'rod':
        a, b = np.array(P(10)), np.array(P(10)); b = a+(b-a)/np.hypot(*(b-a))*g.uniform(90, 230); b = np.clip(b, 8, [w-8, h-8]); r = g.uniform(1.1, 2.4)
        H = rod(W, [a, b], r, g.choice(['steel', 'lead', 'wire']), m=8); W.go(.4); pull(W, H[0 if g.random() < .5 else -1], P(10), 60, 1.5e7)
    if k == 'snap': W.cut(b)


def past(seed):
    """a sheet with a random past"""
    g = np.random.default_rng(seed); size = SIZES[int(g.integers(4))]; W = World(size, mu=g.uniform(.35, .6), mus=.5, dt=1/2500)
    i, k = begin(W, g); log = [str(k)]
    for _ in range(int(g.integers(3, 6))): event(W, g, i, log)
    W.go(.6); W.log = log; print(seed, log, flush=True); return W


if __name__ == '__main__': go((past,), 'f', range(1, 9)) if len(sys.argv) < 2 else go((past,), 'run', range(21, 30))
