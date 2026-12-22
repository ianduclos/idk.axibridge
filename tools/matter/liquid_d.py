"""liquid_d: one thread fed into things that are not drawn: shelves, jugs, presses. Its substance changes along its length."""
from liquid_lib import *
import liquid_rope as R


class Fall(R.World):
    def __init__(s, size=(218, 300), G=1500., damp=7, mus=.5, dt=1/3000):
        super().__init__(size, mu=0, planar=True, g=0, damp=damp, dt=dt, mus=mus); s.G = np.array([0, G, 0]); s.src = []

    def source(s, x, y=4, vy=280, r=.5, B=2e4, yl=.006, creep=.004, n=20):
        i = s.rope(np.column_stack([np.full(n, float(x)) if not callable(x) else np.full(n, float(x(0))), y+np.arange(n)*1.25*r]), 'string', l=1.25*r, r=r, B=B, y=yl, creep=creep)
        s.src.append(dict(h=i[0], x=x, y=y, vy=vy, r=r, mat=None)); return s.src[-1]

    def feed(s, T, f=100, each=None):
        for k in range(int(T*f)):
            t = s.time
            for q in s.src:
                if q['vy'] == 0: continue
                h = q['h']; l = 1.25*s.r[h]; s.w[h] = 0
                while s.x[h, 1] > q['y']+l:
                    o = len(s.x)
                    for key in s.KEYS: A = getattr(s, key); setattr(s, key, np.concatenate([A, A[h:h+1]]))
                    s.x[o] = [q['x'](t) if callable(q['x']) else q['x'], s.x[h, 1]-l, 0]; s.nx = np.r_[s.nx, h]; s.pv = np.r_[s.pv, -1]; s.pv[h] = o; s.l0[o] = l; s.k0[o] = 0; s.w[h] = 1.
                    if q['mat']: s.r[o], s.B[o], s.yl[o], s.creep[o] = q['mat'](t)
                    h = o
                q['h'] = h; s.w[h] = 0; s.v[h] = [0, q['vy'], 0]
            if each: each(t)
            s.go(1/f)

    def stop(s, q, loose=True):
        q['vy'] = 0; s.w[q['h']] = 1 if loose else 0; s.v[q['h']] = 0

    def out(s, m=-5): s.keep = s.lines(margin=m, gap=.3); return s.keep


soft = lambda r: (r, 3e3, .002, .02)
mid = lambda r: (r, 5e4, .01, .002)
spring = lambda r: (r, 1.2e6, .5, .0)


def mixmat(ks, r=.5):
    """material through time: list of (time, logB, log yield)"""
    T, a, b, w = np.array(ks, float).T
    return lambda t: (np.interp(t, T, w), 10**np.interp(t, T, a), 10**np.interp(t, T, b), 10**np.interp(np.interp(t, T, a), [3, 4.7, 6], [-1.7, -2.7, -4]))


def shelves(s):
    "four tilted shelves; the thread goes from syrup to spring as it is fed"
    g = np.random.default_rng(s); W = Fall(); W.body([(-40, 288), (260, 288)], r=1.5)
    for k in range(5):
        y = 70+k*42; side = 1 if k % 2 else -1; a = 109+side*g.uniform(-8, 22); L = g.uniform(32, 58); W.body([(a-L/2, y-side*L*g.uniform(.05, .3)), (a+L/2, y+side*L*g.uniform(.05, .3))], r=1.)
    q = W.source(lambda t: 109+22*np.sin(.9*t+s), vy=330); q['mat'] = mixmat([(0, 3.3, -2.7, .5), (5, 4.6, -2, .5), (8, 6.2, -.5, .5)]); W.feed(9.5); W.go(.1)
    put(f'd-shelves-{s}', W.out(), W.size, seed=s)


def jug(s, name='d-jug'):
    "a jug nobody sees is filled; the thread sets in it; the jug is taken away and what is still soft runs off"
    g = np.random.default_rng(s); W = Fall((218, 300)); W.body([(-40, 286), (260, 286)], r=1.5)
    c = spline([(70, 95), (84, 130), (48, 180), (62, 232), (109, 240), (150, 232), (166, 185), (130, 130), (150, 92)], 300); W.body(c, r=1.); b = len(W.ropes)-1
    q = W.source(lambda t: 108+6*np.sin(2.1*t), vy=420); q['mat'] = mixmat([(0, 3.3, -2.7, .5), (6, 5, -1.8, .5), (12, 3.3, -2.7, .5)]); W.feed(11)
    h = np.where((W.x[:, 0] < 104+10*np.sin(W.x[:, 1]*.06)) & (W.w > 0))[0]; W.w[h] = .02; W.B[h] = 1e7; W.yl[h] = 9.
    W.x0 = W.x.copy(); hh = W.src[0]['h']; W.stop(q); W.remove(b); W.w[(W.x[:, 0] < 100) & (W.x[:, 1] < 236) & (W.rid > 0)] = 0; W.v[W.w == 0] = 0; W.go(.55)
    put(f'{name}-{s}', W.out(), W.size, seed=s)


def press(s):
    "a filled channel is pressed from above; the thread is squeezed out through three slots"
    g = np.random.default_rng(s); W = Fall((300, 218)); W.body([(60, 40), (60, 130), (92, 130)], r=1.); W.body([(97, 130), (150, 130)], r=1.); W.body([(158, 130), (200, 130)], r=1.); W.body([(212, 130), (240, 130), (240, 40)], r=1.); W.body([(-20, 210), (320, 210)], r=1.5)
    q = W.source(lambda t: 150+78*np.sin(1.7*t), vy=420); q['mat'] = mixmat([(0, 3.3, -2.7, .5), (4, 4.7, -2, .5), (9, 3.5, -2.5, .5)]); W.feed(9.); W.stop(q); W.go(.3)
    p = W.body([(62.5, 30), (237.5, 30)], r=1.); W.push(p, 0, 45); W.G[1] = 2500; W.go(1.5); W.push(p, 0, 0)
    put(f'd-press-{s}', W.out(), W.size, seed=s)


def drain(s, src=('rope', 'c-page')):
    "an old sheet, melting from the right, runs down into three cups"
    g = np.random.default_rng(s); st, size = geo(*src); W = Fall((size[0], size[1]+90), G=900., damp=25, mus=.2); ps = [p for p in join(st, 6.) if length(p) > 15]
    for x, y, a in [(size[0]*.22, size[1]+40, 24), (size[0]*.52, size[1]+15, 32), (size[0]*.85, size[1]+50, 26)]:
        t = np.linspace(0, np.pi, 60); W.body(np.column_stack([x+a*np.cos(t), y+a*.9*np.sin(t)]), r=1.)
    ng = len(W.x)
    for p in ps: W.rope(p, 'string', r=.4, l=.7, B=2e3, y=.02, creep=.02, natural=True)
    for k in range(110):
        n = np.arange(len(W.x)); edge = size[0]*(1.25-1.25*k/110)+18*np.sin(W.x[:, 1]*.05+s); hot = (n >= ng) & (W.x[:, 0] > edge) & (np.sin(W.x[:, 1]*.031+W.x[:, 0]*.02+s) > -.2); hot |= W.x[:, 1] > size[1]*.95; hot[:ng] = False
        W.w[:] = np.where(hot, 1., 0.); W.v[~hot] = 0; W.go(.025); j = W.nx; d = W.x[j]-W.x; down = np.abs(d[:, 1])/(np.hypot(d[:, 0], d[:, 1])+1e-9)
        ii = np.where(hot & (j >= 0) & (W.x[:, 1] < size[1]*.9))[0]; W.grow(ii, 1+.03*down[ii])
    put(f'd-drain-{s}', W.out(), W.size, seed=s, src=src)


if __name__ == '__main__': main([shelves, jug, press, drain])
