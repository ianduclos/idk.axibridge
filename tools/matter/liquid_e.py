"""liquid_e: more undrawn apparatus: pins, a slow wheel, gravity that turns, a strand hauled out, one mould filled twelve times."""
from liquid_d import *


def bar(W, pts, r=1.): W.body(pts, r=r); return len(W.ropes)-1


def pins(s):
    "a loose fall over rows of pins; every hanging loop is wet and lengthens"
    g = np.random.default_rng(s); W = Fall((218, 300), mus=.35)
    for j in range(4):
        for i in range(5-j % 2): x = 34+i*37+18*(j % 2)+g.normal(0, 3); y = 80+j*46+g.normal(0, 5); W.body(np.column_stack([x+2.4*np.cos(np.linspace(0, 6, 9)), y+2.4*np.sin(np.linspace(0, 6, 9))]), r=.8)
    q = W.source(lambda t: 109+88*np.sin(1.1*t+s), vy=520, r=.45); q['mat'] = mixmat([(0, 5.7, -1, .45), (3.5, 4.2, -2.4, .45), (8, 3.2, -2.7, .45)])
    def each(t):
        if t > 1:
            d = W.x[W.nx]-W.x; ii = np.where((W.nx >= 0) & (W.rid == len(W.ropes)-1) & (np.abs(d[:, 1]) > 1.6*np.abs(d[:, 0])) & (W.x[:, 1] > 100))[0]
            if int(t*100) % 5 == 0: W.grow(ii[W.w[ii] > 0], 1.004)
    W.feed(7.5, each=each); W.go(.05); put(f'e-pins-{s}', W.out(), W.size, seed=s)


def wheel(s):
    "a slow wheel with four arms, not drawn, takes up a thread that is still setting"
    g = np.random.default_rng(s); W = Fall((300, 300), mus=.9); c = np.array([165., 150.]); R0 = 62; pts = []; 
    n0 = len(W.x)
    for k in range(3): a = k*np.pi/3*1+.2; u = np.array([np.cos(a), np.sin(a)]); W.body([c-u*R0, c+u*R0], r=1.)
    n1 = len(W.x); W.body([(-40, 290), (340, 290)], r=1.5)
    q = W.source(lambda t: 118+10*np.sin(t), vy=300, r=.55); q['mat'] = mixmat([(0, 5.8, -1, .55), (4, 4.5, -2.2, .55), (9, 3.4, -2.6, .55)])
    def each(t):
        w = -1.15; e = W.x[n0:n1, :2]-c; W.v[n0:n1, 0] = -e[:, 1]*w; W.v[n0:n1, 1] = e[:, 0]*w
    W.feed(9, each=each); put(f'e-wheel-{s}', W.out(), W.size, seed=s)


def turned(s):
    "a heap sets on one side, then the whole sheet is stood on its end and the wet side runs; twice"
    g = np.random.default_rng(s); W = Fall((280, 280), mus=.45); W.body([(5, 5), (5, 275), (275, 275), (275, 5)], r=1.); W.body([(70, 150), (120, 165)], r=1.); W.body([(185, 200), (185, 235)], r=1.)
    q = W.source(lambda t: 105+38*np.sin(.8*t), vy=500, r=.5); q['mat'] = mixmat([(0, 5.6, -1, .5), (3, 4.4, -2.2, .5), (7, 3.2, -2.7, .5)]); W.feed(6.5); W.stop(q)
    for th in ((1, 0), (.25, -1)):
        m = W.rid >= 0; body = np.array([W.ropes[int(k)].get('ghost', False) for k in W.rid]); u = W.x[:, 0]*.6+30*np.sin(W.x[:, 1]*.05+s)+g.uniform(-30, 30)
        cut = np.percentile(u[~body], 35); sx = np.where(body | (u < cut), 0., 1.); W.w[:] = sx; W.v[sx == 0] = 0; W.G[:2] = 1500*np.array(th); W.go(.55)
    put(f'e-turned-{s}', W.out(), W.size, seed=s)


def haul(s):
    "a set heap on a ledge; one strand from its middle is hauled out and up while the rest is still soft"
    g = np.random.default_rng(s); W = Fall((300, 240), mus=.35); W.body([(20, 180), (150, 186)], r=1.); W.body([(-40, 230), (340, 230)], r=1.5)
    q = W.source(lambda t: 85+24*np.sin(.9*t), vy=480, r=.5); q['mat'] = mixmat([(0, 3.4, -2.6, .5), (4, 5.2, -1.6, .5), (7, 4, -2.4, .5)]); W.feed(6.5); W.stop(q); W.go(.2)
    n = np.flatnonzero(W.w > 0); a = n[np.argmin(((W.x[n, :2]-[95, 168])**2).sum(1))]; b = n[np.argmin(((W.x[n, :2]-[60, 172])**2).sum(1))]
    W.move(a, (285, 24), 2.2, 6e6); W.move(b, (262, 90), 2.2, 6e6); W.go(2.2); put(f'e-haul-{s}', W.out(), W.size, seed=s)


def moulds(s):
    "one mould filled twelve times; the substance is a little further gone each time; then the moulds are opened"
    g = np.random.default_rng(s); W = Fall((300, 250), mus=.5); m = np.array([(-22, -18), (-22, 24), (-6, 24), (-6, 6), (6, 6), (6, 30), (22, 30), (22, -18)], float); B = []
    for k in range(12):
        c = np.array([42+(k % 4)*72, 50+(k//4)*74.]); W.body(m+c, r=.9); B.append(len(W.ropes)-1); f = k/11; e = 6-2.9*f
        q = W.source((lambda x0: lambda t: x0+12*np.sin(5*t+x0))(c[0]), y=c[1]-36, vy=230, r=.45, B=10**e, yl=10**(-.6-2.1*f), creep=10**(-4+2.3*f), n=8)
    W.feed(3.1); [W.stop(q) for q in W.src]; [W.remove(b) for b in B]
    fr = np.array([((k % 13)//1) for k in W.rid]); W.w[:] = 1; low = np.zeros(len(W.x), bool)
    for q in range(12): i = np.where(W.rid == q*2+1)[0]; y = W.x[i, 1]; W.w[i[y < np.percentile(y, 30)]] = 0
    W.v[:] = 0; W.go(.16); put(f'e-moulds-{s}', W.out(), W.size, seed=s)


if __name__ == '__main__': main([pins, wheel, turned, haul, moulds])
