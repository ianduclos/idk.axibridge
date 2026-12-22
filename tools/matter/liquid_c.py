"""liquid_c: second probes. repaired falls, plus wringing, drying, freezing, sagging outlines, and pouring along an old sheet."""
from liquid_lib import *
import liquid_rope as R
from liquid_b import feed


def newfall(x=150, r=.7, B=2e4, y=.006, creep=.004, floor=198, G=1500.):
    W = R.World((300, 218), mu=0, planar=True, g=0, damp=7, dt=1/3000, mus=.5); W.G = np.array([0, G, 0])
    if floor: W.body([(-60, floor), (360, floor)], r=2.)
    p = np.column_stack([x+np.linspace(0, .6, 40)**2, np.linspace(4, 40, 40)]); i = W.rope(p, 'string', r=r, B=B, y=y, creep=creep)
    return W, i[0]


def feedhead(W, h, x, y, vy, T, f=100, dx=0.):
    """push thread in from the head side; x may be a function of time"""
    l = 1.25*W.r[h]
    for k in range(int(T*f)):
        xx = x(k/f) if callable(x) else x+dx*k/f
        W.w[h] = 0; W.v[h] = [0, vy, 0]; W.go(1/f)
        while W.x[h, 1] > y+l:
            o = len(W.x)
            for key in W.KEYS: A = getattr(W, key); setattr(W, key, np.concatenate([A, A[h:h+1]]))
            W.x[o] = [xx, W.x[h, 1]-l, 0]; W.nx = np.r_[W.nx, h]; W.pv = np.r_[W.pv, -1]; W.pv[h] = o; W.l0[o] = l; W.k0[o] = 0
            W.w[h] = 1.; W.v[o] = [0, vy, 0]; h = o
    return h


def tower(s):
    "side view: one soft ribbon let down on a table, folding on itself"
    g = np.random.default_rng(s); W, h = newfall(150); feedhead(W, h, lambda t: 150+1.5*np.sin(9*t), 4, 330, 7.); put(f'c-tower-{s}', W.lines(), seed=s)


def tower3(s):
    "three falls side by side on one floor, each a different substance"
    g = np.random.default_rng(s); W, h = newfall(60, B=3e3, y=.002, creep=.02); H = [h]
    for x, B, y, c in [(150, 5e4, .01, .002), (240, 8e5, .03, .0008)]:
        i = W.rope(np.column_stack([x+np.linspace(0, .6, 40)**2, np.linspace(4, 40, 40)]), 'string', r=.7, B=B, y=y, creep=c); H.append(i[0])
    for k in range(330):
        for q, x in enumerate((60, 150, 240)):
            h = H[q]; l = 1.25*W.r[h]; W.w[h] = 0; W.v[h] = [0, 280, 0]
            while W.x[h, 1] > 4+l:
                o = len(W.x)
                for key in W.KEYS: A = getattr(W, key); setattr(W, key, np.concatenate([A, A[h:h+1]]))
                W.x[o] = [x, W.x[h, 1]-l, 0]; W.nx = np.r_[W.nx, h]; W.pv = np.r_[W.pv, -1]; W.pv[h] = o; W.l0[o] = l; W.k0[o] = 0; W.w[h] = 1.; h = o
            H[q] = h
            W.w[h] = 0; W.v[h] = [0, 280, 0]
        W.go(.012)
    put(f'c-tower3-{s}', W.lines(), seed=s)


def oldpour(s, src=('rope', 'f-past-7')):
    "an old sheet used as the walk of a pouring hand; fast on its straights, dawdling in its knots"
    from scipy.ndimage import gaussian_filter1d
    st, size = geo(*src); ps = [p for p in join(st, 5.) if length(p) > 30]; out = []; g = np.random.default_rng(s)
    for p in ps:
        q = res(p, .5); d = np.diff(q, axis=0); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); q = gaussian_filter1d(q, 3, axis=0)
        k = gaussian_filter1d(np.abs(np.r_[0, np.diff(a), 0]), 14)/.5; T = np.linspace(0, 1, len(q))
        out.append(pour(q, lambda t: 1.02/(1+22*np.interp(t, T, k)), lambda t: 1.1+2.4*np.exp(-9*np.interp(t, T, k)), g, .02))
    put(f'c-oldpour-{s}', out, size, seed=s, pen=.25, src=src)


def wring(s):
    "a cloth of threads wrung between two hands: twist gathers in the middle; seen flat, hidden threads left out"
    g = np.random.default_rng(s); n = 1400; t = np.linspace(0, 1, n); st = []; m = 44
    tw = 26*(1/(1+np.exp(-(t-.5)*9))-.5); w0 = 62; nar = 1-.93*np.exp(-((t-.55)/.2)**2); ax = 105+9*np.sin(2.2*t*np.pi+.4)
    for k in range(m):
        a = (k/(m-1)*2-1); th = tw*(1+.18*a); x = 12+276*t; y = ax+w0*nar*a*np.cos(th); z = w0*nar*a*np.sin(th)
        st.append(np.column_stack([x, y, z, np.full(n, .3)]))
    put(f'c-wring-{s}', R.weave(st, None, [INK]*m, .35), seed=s, pen=.3)


def dry(s):
    "a wet skin dries onto a shrinking body: smooth outline, then wrinkles, then folds that touch"
    g = np.random.default_rng(s); W = R.World((300, 218), mu=.0, planar=True, g=0, damp=30, dt=1/3000, mus=.3)
    a = np.linspace(0, 2*np.pi, 300)[:-1]; e = 1+.15*np.sin(2*a+1)+.1*np.sin(3*a); ps = []; H = []
    for R0 in (88, 66, 44, 24): i = W.rope(np.column_stack([150+1.35*R0*e*np.cos(a), 109+R0*e*np.sin(a)]), 'string', r=.7, B=6e4, y=.02, creep=.01, closed=True); H.append(i)
    for k in range(60):
        big = np.where(W.x[:, 0] > 110+40*np.sin(W.x[:, 1]*.03))[0]; W.grow(big, 1+.022*np.clip((W.x[big, 0]-110)/120, 0, 1))
        W.w[:] = np.where(W.x[:, 0] < 95, 0, 1); W.v[W.w == 0] = 0; W.go(.03)
    put(f'c-dry-{s}', W.lines(), seed=s)


def nails(s):
    "one line over nails; slack grows from none to far too much, stiffness falls from wire to wet string"
    g = np.random.default_rng(s); W = R.World((300, 218), mu=0, planar=True, g=0, damp=4, dt=1/3000, mus=.05); W.G = np.array([0, 2200., 0]); n = 15; X = np.linspace(14, 286, n); Y = 24+g.uniform(0, 26, n); p = []
    for k in range(n-1):
        t = np.linspace(0, 1, 60)[:-1]; f = k/(n-2); h = 6+75*f**1.4; p.append(np.column_stack([X[k]+(X[k+1]-X[k])*t+3*np.sin(6*np.pi*t)*f, Y[k]+(Y[k+1]-Y[k])*t-h*np.sin(np.pi*t)]))
    p = np.vstack(p); i = W.rope(p, 'string', r=.5, B=1e3, y=9); W.B[i] = 10**(7-5.5*np.linspace(0, 1, len(i)))
    for k in range(n): W.w[i[np.argmin(((p[:, None]*0+0)[:0].sum(1)) if 0 else ((W.x[i, :2]-[X[k], Y[k]])**2).sum(1))]] = 0
    W.go(1.6); put(f'c-nails-{s}', W.lines(), seed=s)


def shatter(s):
    "a long coiled brittle line; it breaks more finely towards one end and the pieces heap"
    g = np.random.default_rng(s); W = R.World((300, 218), mu=0, planar=True, g=0, damp=3, dt=1/3000, mus=.9); W.G = np.array([0, 2600., 0]); W.body([(-40, 208), (340, 208)], r=2.)
    p = [];  
    for k in range(18): y = 12+k*8.; p += [(20, y), (280, y)][::1 if k % 2 == 0 else -1]
    p = R.smooth(np.array(p, float), 2); i = W.rope(p, 'steel', r=.55, B=8e6, y=9, natural=True); a = 0; W.w[i] = 0
    while a < len(i)-4:
        f = max(0, (W.x[i[a], 0]-90)/190); 
        if f <= 0: a += 5; continue
        m = int(4+g.exponential(60*(1-f)**2+3)); b = min(a+m, len(i)-1); W.cut(i[b]); W.w[i[a:b+1]] = 1; a = b+1
    W.go(1.8); put(f'c-shatter-{s}', W.lines(), seed=s)


if __name__ == '__main__': main([oldpour, wring, dry, nails, shatter, tower, tower3])
