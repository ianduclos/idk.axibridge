"""liquid_b: the line as body in the plane: poured in folds, hung, melted, broken into grains."""
from liquid_lib import *
import liquid_rope as R


def batter(s, T=5.2, name='b-batter'):
    "side view: a soft ribbon falls on a table and folds; it goes on being fed; it sags where it lies"
    g = np.random.default_rng(s); W = R.World((300, 218), mu=0, planar=True, g=0, damp=9, dt=1/3000, mus=.6); W.G = np.array([0, 1500., 0])
    W.body([(-60, 196), (360, 196)], r=2.); r = .75; n = 900
    top = np.column_stack([np.full(60, 150.), np.linspace(120, 4, 60)]); i = W.rope(top, 'string', r=r, B=1.2e4, y=.004, creep=.004, m=1.)
    return W, i, g


def feed(W, end, x, y, vy, T, wobble=0., f=60):
    """push thread in at (x, y): the end bead is carried down and a new one is born behind it"""
    n = int(T*f)
    for k in range(n):
        a = x+(wobble(k/f) if callable(wobble) else 0)
        W.w[end] = 0; W.v[end] = [0, vy, 0]; W.go(1/f)
        while W.x[end, 1] > y:
            o = len(W.x); l = 1.25*W.r[end]
            for key in W.KEYS:
                A = getattr(W, key); setattr(W, key, np.concatenate([A, A[end:end+1]]))
            W.x[o] = [a, W.x[end, 1]-l, 0]; W.nx = np.r_[W.nx, end]; W.pv = np.r_[W.pv, -1]; W.pv[end] = o; W.l0[o] = l; W.k0[o] = 0
            W.w[end] = 1.; W.v[o] = [0, vy, 0]; W.w[o] = 0; end = o
    return end


def pile(s):
    W, i, g = batter(s); e = i[-1]; W.nx[i], W.pv[i] = W.nx[i], W.pv[i]
    # rope runs bottom->top: make the top the head
    a = W.nx[i].copy(); W.nx[i] = W.pv[i]; W.pv[i] = a
    e = feed(W, e, 150, 4, 260, 4.5); W.go(.3); put('b-pile'+(f'-{s}' if s > 1 else ''), W.lines(width=1), seed=s)


def pileslow(s):
    "the same fall; the ribbon stiffens as it is fed, so late folds stand up like springs on early syrup"
    W, i, g = batter(s); e = i[-1]; a = W.nx[i].copy(); W.nx[i] = W.pv[i]; W.pv[i] = a
    for k in range(9):
        W.B[e] = 3e3*3.2**k; W.yl[e] = .002*2**k; W.creep[e] = .006*.6**k
        e = feed(W, e, 60+22*k, 4, 260, .62)
    W.go(.3); put('b-pileslow'+(f'-{s}' if s > 1 else ''), W.lines(width=1), seed=s)


def melt(s, src=('rope', 'g-heavy-2'), name='b-melt'):
    "a finished sheet from another history is stood upright; a warm patch passes over it; warm line runs and thins"
    st, size = geo(*src); ps = [p for p in join(st, 6.) if length(p) > 15]; g = np.random.default_rng(s)
    W = R.World(size, mu=0, planar=True, g=0, damp=30, dt=1/2500, mus=.1); r = .3; W.G = np.array([0, 700., 0]); W.str = None
    for p in ps: W.rope(p, 'string', r=r, l=.8, B=2e3, y=.02, creep=.02, natural=True)
    L0 = W.l0.copy(); C = [(g.uniform(.2, .8)*size[0], g.uniform(.2, .6)*size[1], g.uniform(25, 60)) for _ in range(3)]
    for k in range(70):
        heat = sum(np.exp(-((W.x[:, 0]-a)**2+(W.x[:, 1]-b)**2)/(2*c*c)) for a, b, c in C); hot = heat > .5
        W.w[:] = np.where(hot, 1., 0.); W.v[~hot] = 0; W.k0[:] = np.where(hot, W.k0*.8, W.k0)
        W.go(.02); j = W.nx; d = W.x[j]-W.x; down = np.abs(d[:, 1])/(np.hypot(d[:, 0], d[:, 1])+1e-9)
        ii = np.where(hot & (j >= 0) & (W.l0 < 1.6))[0]; W.l0[ii] *= 1+.05*heat[ii]*down[ii]
    out = []
    for c in W.chains(): out += ribbon(R.smooth(W.x[c]), .42)
    put(name+(f'-{s}' if s > 1 else ''), out, size, seed=s, src=src)


def nails(s):
    "one line over nails; its slack grows from none to far too much; and from wire to wet string"
    g = np.random.default_rng(s); W = R.World((300, 218), mu=0, planar=True, g=0, damp=5, dt=1/3000, mus=.05); W.G = np.array([0, 2200., 0]); n = 13; X = np.linspace(14, 286, n); Y = 24+g.uniform(0, 22, n)
    p = []
    for k in range(n-1):
        t = np.linspace(0, 1, 40)[:-1]; a = X[k]+(X[k+1]-X[k])*t; b = Y[k]+(Y[k+1]-Y[k])*t; f = k/(n-2); h = 130*f**1.6
        p.append(np.column_stack([a, b+h*np.sin(np.pi*t)*(1+.0*t)]))
    p = np.vstack(p); i = W.rope(p, 'string', r=.55, B=1e3, y=9)
    fr = np.linspace(0, 1, len(i)); W.B[i] = 10**(6.3-5*fr)
    for k in range(n): j = i[np.argmin(((W.x[i, :2]-[X[k], Y[k]])**2).sum(1))]; W.w[j] = 0
    W.v[:, 0] = 60; W.go(2.5); put('b-nails', W.lines(), seed=s)


def grains(s):
    "a brittle line snaps to pieces from left to right; the pieces fall and heap"
    g = np.random.default_rng(s); W = R.World((300, 218), mu=0, planar=True, g=0, damp=3, dt=1/3000, mus=.9); W.G = np.array([0, 2600., 0])
    W.body([(-40, 204), (340, 204)], r=2.); p = spline([(8, 60), (70, 30), (110, 80), (60, 110), (140, 130), (190, 40), (245, 70), (292, 50)], 1500); i = W.rope(p, 'steel', r=.7, B=8e6, y=9, natural=True)
    a = 0; x = np.linspace(0, 1, len(i)); W.w[i] = 0
    while a < len(i)-4:
        f = 1-x[a]; m = max(4, int(g.exponential(2+40*(1-f)**3)+5+6*(1-f))); b = min(a+m, len(i)-1); 
        if x[a] > .8: break
        W.cut(i[b]); W.w[i[a:b+1]] = 1; a = b+1
    W.go(2.6); put('b-grains', W.lines(), seed=s)


if __name__ == '__main__': main([pile, pileslow, melt, nails, grains])
