"""liquid_gen: one thread fed into apparatus that is never drawn, things done to it while it sets,
and then a second life for stretches of the same line (sprung, coiled, stirred).

    from liquid_gen import generate
    strokes, size = generate(7, turns=2, end=3.2)
    python liquid_gen.py --seed 7 --count 12 --set turns=2 --set second=coil [--name g]

A parameter left at None is chosen by the seed. Offline, deterministic, no files read.
"""
import argparse, sys, time, zlib
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d as gf
sys.path.insert(0, str(Path(__file__).parent))
import liquid_rope as R
from numba import njit
from liquid_lib import res, length, ink, ROOT, INK
from liquid_d import Fall

P = lambda d, a, b, t: dict(default=d, min=a, max=b, text=t)
C = lambda d, c, t: dict(default=d, choices=c, text=t)
PARAMS = dict(
    layout=C(None, ['fall', 'series'], "fall: one apparatus of several parts. series: one mould filled many times, the substance a little further gone each time."),
    parts=P(None, 1, 12, "How many undrawn things the thread falls on, or how many moulds in a series."),
    start=P(None, 3., 6.4, "Substance of the first thread: 3 is syrup, 4.7 wet string, 6.4 spring wire."),
    end=P(None, 3., 6.4, "Substance of the last thread, on the same scale."),
    turns=P(None, 0, 3, "How often the whole sheet is stood on another edge, so what is still soft runs."),
    hauls=P(None, 0, 3, "How many strands are dragged out of the heap by a hand."),
    melts=P(None, 0, 3, "How many warm patches pass over the heap; warm thread goes limp and lengthens."),
    opened=P(None, 0., 1., "Share of the apparatus that is taken away before the end."),
    second=C(None, ['none', 'spring', 'coil', 'stir', 'fray', 'crumble', 'mixed'], "What stretches of the line become afterwards: a slack sprung pen, a poured coil, stirred liquid, loose fibres, dry crumbs, or several in turn."),
    share=P(None, 0., 1., "How much of the line has that second life."),
    pen=P(None, .2, .7, "Width of the thread in mm; it is also its real thickness, so it sets how tightly the heaps pack."),
)


def pick(seed, given):
    bad = set(given)-set(PARAMS)
    if bad: raise ValueError(f'unknown parameter {sorted(bad)}; known: {list(PARAMS)}')
    # each parameter has its own stream: fixing one leaves the others as the seed had them
    q = {k: np.random.default_rng([seed, zlib.crc32(k.encode())]) for k in [*PARAMS, 'amount', 'firm']}
    lay = given.get('layout') or ('series' if q['layout'].random() < .22 else 'fall'); ser = lay == 'series'
    d = dict(layout=lay, parts=int(q['parts'].choice([4, 6, 9, 12]) if ser else q['parts'].integers(2, 9)), amount=q['amount'].uniform(.55, 1.15), start=q['start'].uniform(3, 6.3), end=q['end'].uniform(3, 6.3),
             turns=int(q['turns'].choice([0, 1, 2], p=[.5, .32, .18])), hauls=int(q['hauls'].choice([0, 1, 2], p=[.45, .35, .2])), melts=int(q['melts'].choice([0, 1, 2], p=[.55, .3, .15])), opened=float(q['opened'].choice([0, .5, 1], p=[.35, .3, .35])),
             firm=q['firm'].uniform(.15, .7), second=str(q['second'].choice(['none', 'spring', 'coil', 'stir', 'fray', 'crumble', 'mixed'], p=[.24, .12, .12, .14, .09, .07, .22])), share=q['share'].uniform(.2, .6), pen=q['pen'].uniform(.38, .56))
    for k, v in given.items():
        if v is None: continue
        s = PARAMS[k]
        if 'choices' in s:
            if v not in s['choices']: raise ValueError(f"{k} must be one of {s['choices']}")
            d[k] = v
        else: d[k] = type(d[k])(np.clip(float(v), s['min'], s['max']))
    return d


# ---------- substance
def stuff(e, r):
    """log stiffness -> radius, bending, yield curvature, creep: syrup keeps every bend, wire none"""
    return r, 10**e, 10**np.interp(e, [3, 4.7, 5.6, 6.4], [-2.7, -2.1, -1., .3]), 10**np.interp(e, [3, 4.7, 6], [-1.7, -2.6, -4])


class Sheet(Fall):
    def go(s, T, damp=None):
        """as before, but what has fallen well clear of the sheet lies where it is"""
        while T > 1e-9:
            t = min(T, .05); super().go(t, damp); T -= t; x = s.x; far = (x[:, 0] < -110) | (x[:, 0] > s.size[0]+110) | (x[:, 1] < -110) | (x[:, 1] > s.size[1]+110)
            if far.any(): s.w[far] = 0; s.v[far] = 0


# ---------- apparatus: each returns a list of (points, spin)
def circle(c, a, b=None, t0=0, t1=2*np.pi, n=40): t = np.linspace(t0, t1, n); return np.column_stack([c[0]+a*np.cos(t), c[1]+(b or a)*np.sin(t)])


def thing(g, c, w):
    k = g.choice(['ledge', 'ledge', 'cup', 'pins', 'post', 'box', 'jug', 'hook', 'wheel', 'channel'], p=[.13, .13, .13, .12, .08, .11, .1, .07, .07, .06]); s = g.choice([-1, 1])
    if k == 'ledge': a = g.normal(0, .28); u = np.array([np.cos(a), np.sin(a)]); return k, [([c-u*w, c+u*w*g.uniform(.4, 1)], 0)]
    if k == 'cup': a = g.normal(0, .35); return k, [(circle(c, w*.8, w*g.uniform(.4, 1.1), .1+a, np.pi-.1+a), 0)]
    if k == 'pins': n = g.integers(3, 7); return k, [(circle(c+[(i-(n-1)/2)*w*2.2/n, g.normal(0, 5)], g.uniform(1.2, 3.5), n=9), 0) for i in range(n)]
    if k == 'post': return k, [(circle(c, w*g.uniform(.15, .5)), 0)]
    if k == 'box':
        h = w*g.uniform(.5, 1.2); f = g.uniform(-.7, .7); hole = g.uniform(1.5, 5); return k, [([c+[-w, -h], c+[-w, 0], c+[f*w-hole, 0]], 0), ([c+[f*w+hole, 0], c+[w, 0], c+[w, -h*g.uniform(.3, 1)]], 0)]
    if k == 'jug':
        from liquid_lib import spline
        h = w*g.uniform(1, 1.7); n = w*g.uniform(.25, .5); b = w*g.uniform(.6, 1); return k, [(spline(np.array([(-n*1.6, -h), (-n, -h*.6), (-b, 0), (-b*.6, h*.7), (0, h*.8), (b*.7, h*.7), (b*g.uniform(.7, 1.2), 0), (n, -h*.6), (n*1.6, -h)])+c, 120), 0)]
    if k == 'hook': return k, [(np.vstack([[c+[0, -w*1.2]], circle(c, w*.35, None, 0, np.pi*g.uniform(.9, 1.4))])*1. if s > 0 else np.vstack([[c+[0, -w*1.2]], circle(c+[-w*.7, 0], w*.35, None, 0, np.pi)]), 0)]
    if k == 'wheel': m = g.integers(2, 4); q = s*g.uniform(.5, 1.6); return k, [([c-np.array([np.cos(a), np.sin(a)])*w*.9, c+np.array([np.cos(a), np.sin(a)])*w*.9], q) for a in np.arange(m)*np.pi/m+g.uniform(0, 1)]
    a = g.uniform(.5, .9)*s; u = np.array([np.cos(a), np.sin(a)]); v = np.array([-u[1], u[0]])*g.uniform(3, 7); return k, [([c-u*w+v, c+u*w+v], 0), ([c-u*w*.6-v, c+u*w-v], 0)]


def mould(g, w):
    """an open tray with a stepped floor"""
    n = g.integers(3, 6); X = np.linspace(-w, w, n+1); H = g.choice([0, .5, 1, 1.5], n)*w*.7; p = [(-w, -w*.9)]
    for i in range(n): p += [(X[i], H[i]), (X[i+1], H[i])]
    return np.array(p+[(w, -w*.9)])


def simulate(g, o):
    r = o['pen']/1.2; cap = 7200
    if o['layout'] == 'series':
        n = o['parts']; cols = {1: 1, 2: 2, 3: 3, 4: 2, 6: 3, 8: 4, 9: 3, 12: 4}.get(n, int(np.ceil(np.sqrt(n)))); rows = -(-n//cols); cw = min(75, 300/cols); w = cw*.38; size = (cols*cw+20, rows*cw*1.02+24)
        W = Sheet(size, dt=1/2700, mus=.5); M = mould(g, w); ph = g.uniform(1, 6); dr = g.normal(0, .12, M.shape)*w; app = []
        for k in range(n):
            c = np.array([10+cw*(k % cols+.5), 12+cw*1.02*(k//cols+.55)]); f = k/max(1, n-1); W.body(M+dr*f*2+c, r=.9); app.append((len(W.ropes)-1, c, 0))
        for k in range(n):
            c = app[k][1]; e = o['start']+(o['end']-o['start'])*k/max(1, n-1); q = W.source((lambda x0: lambda t: x0+w*.55*np.sin(ph*t+x0))(c[0]), y=c[1]-w*1.35, vy=250, **dict(zip(('r', 'B', 'yl', 'creep'), stuff(e, r))), n=8)
        T = 2.7*o['amount']; W.feed(min(T, cap*1.25*r/n/250), f=80); return W, app, size
    size = [(300, 218), (218, 300), (260, 260)][g.integers(3)]; W = Sheet(size, dt=1/2700, mus=g.uniform(.25, .7)); app = []; n = o['parts']; x0 = size[0]*g.uniform(.3, .7); col = [x0]; at = size[1]*.2; walls = g.random() < .55
    if walls: W.body([(3, 3), (3, size[1]-3), (size[0]-3, size[1]-3), (size[0]-3, 3)], r=1.)
    elif g.random() < .5: W.body([(-90, size[1]-8), (size[0]+90, size[1]-8)], r=1.5)
    step = size[1]*.68/n
    for k in range(n):
        w = g.uniform(14, 48); c = np.array([np.clip(g.choice(col)+g.normal(0, 13), 20, size[0]-20), at+step*g.uniform(.2, .8)]); at += step; name, bits = thing(g, c, w); col = (col+[c[0]-w, c[0]+w, c[0]])[-5:]
        for p, spin in bits: W.body(np.asarray(p, float), r=1.); app.append((len(W.ropes)-1, c, spin))
    amp = size[0]*g.uniform(.02, .32); om = g.uniform(.5, 2.2); vy = g.uniform(330, 520); T = min(8.*o['amount'], cap*1.25*r/vy); m = g.choice([1, 1, 2]); spins = [(np.where(W.rid == a)[0], c, s) for a, c, s in app if s]
    for j in range(m):
        q = W.source((lambda b, z: lambda t: np.clip(b+amp*np.sin(om*t+z), 8, size[0]-8))(x0 if j == 0 else size[0]-x0+20, g.uniform(0, 6)), vy=vy, r=r); q['mat'] = lambda t: stuff(np.interp(t, [0, T/m], [o['start'], o['end']])+.35*np.sin(3*t), r)
    def each(t):
        for i, c, s in spins: e = W.x[i, :2]-c; W.v[i, 0] = -e[:, 1]*s; W.v[i, 1] = e[:, 0]*s
    W.feed(T/m, f=80, each=each)
    for i, c, s in spins: W.v[i] = 0
    return W, app, size


def happen(W, app, size, g, o):
    """the apparatus is opened, the sheet is stood on another edge, strands are hauled: in some order"""
    ev = ['melt']*o['melts']+['turn']*o['turns']+['haul']*o['hauls']+(['open'] if o['opened'] > 0 else []); ser = o['layout'] == 'series'
    for q in W.src: W.stop(q)
    if not ev: W.go(.12); return
    g.shuffle(ev); a = g.uniform(0, 6)
    for e in ev:
        mine = np.array([not W.ropes[int(k)].get('ghost', False) for k in W.rid]); L = 1 if ser else 2.2; field = np.sin(W.x[:, 0]/26/L*2+a)+np.sin(W.x[:, 1]/22/L*2+1.7*a)+.012*W.x[:, 1]*np.cos(a)
        field += g.normal(0, .02, len(field)); W.w[:] = np.where(mine & (field > np.quantile(field[mine], o['firm'])), 1., 0.); W.v[:] = 0
        if e == 'open':
            W.w[mine & (W.w == 0)] = 0; keep = [q for q in app if g.random() > o['opened']]
            for q in app:
                if q not in keep: W.remove(q[0])
            app[:] = keep; W.go(g.uniform(.15, .3) if ser else g.uniform(.3, .6))
        elif e == 'melt':
            n = np.flatnonzero(mine & (W.x[:, 0] > 0) & (W.x[:, 0] < size[0]) & (W.x[:, 1] > 0) & (W.x[:, 1] < size[1]))
            if not len(n): continue
            c = W.x[g.choice(n), :2].copy(); R0 = g.uniform(12, 30) if ser else g.uniform(22, 60); lim = len(W.x)+3200; go = g.uniform(-1, 1, 2)*22
            for k in range(26):
                d = W.x[:, :2]-c-go*k/26; mine = np.array([not q.get('ghost', False) for q in W.ropes])[W.rid.astype(int)]; hot = mine & (np.hypot(*d.T) < R0*(1+.2*np.sin(3*np.arctan2(d[:, 1], d[:, 0])+a))); W.w[:] = np.where(hot, 1., 0.); W.v[~hot] = 0
                W.B[hot] = np.minimum(W.B[hot], 4e3); W.k0[hot] *= .8; W.yl[hot] = .01; W.creep[hot] = .01
                if len(W.x) < lim: W.grow(np.flatnonzero(hot), 1.032)
                W.go(.016)
        elif e == 'turn':
            th = g.uniform(.6, 2.6)*g.choice([-1, 1]); G = W.G[:2].copy(); c, s = np.cos(th), np.sin(th); W.G[:2] = [G[0]*c-G[1]*s, G[0]*s+G[1]*c]; W.go(.3 if ser else g.uniform(.35, .6)); 
        else:
            n = np.flatnonzero(mine); z = (W.x[n, 0] > 0) & (W.x[n, 0] < size[0]) & (W.x[n, 1] > 0) & (W.x[n, 1] < size[1]); n = n[z]
            if not len(n): continue
            i = g.choice(n); far = np.array([(g.uniform(.05, .95)*size[0], g.choice([.07, .93])*size[1]) if g.random() < .5 else (g.choice([.05, .95])*size[0], g.uniform(.05, .95)*size[1]) for _ in range(5)]); d = np.hypot(*(far-W.x[i, :2]).T); to = far[np.argsort(d)[3]]
            W.w[n] = np.where(np.hypot(*(W.x[n, :2]-W.x[i, :2]).T) < 45, 1., W.w[n]); W.w[i] = 1; D = float(np.hypot(*(to-W.x[i, :2]))); W.move(i, to, D/160+.1, 6e6); W.go(D/160+.1); W.free()
    

# ---------- second lives
def mask(n, share, g, l, k=1):
    """k smooth, separate windows along a line of n samples, together about `share` of it"""
    out = []; L = share*n/k; at = np.sort(g.uniform(0, max(n-share*n, 1), k))+np.arange(k)*L; t = np.arange(n); f = min(25/l, L/3+1)
    for a in at: out.append(np.clip((t-a)/f, 0, 1)*np.clip((a+L-t)/f, 0, 1))
    return out


def sprung(p, m, g):
    q = res(p, .25); M = np.interp(np.linspace(0, 1, len(q)), np.linspace(0, 1, len(m)), m); w1 = g.uniform(1.4, 3.2); x = q[0].copy(); v = np.zeros(2); o = np.empty_like(q); dt = 1/400
    for i in range(len(q)):
        w = 2*np.pi*(30*(1-M[i])+w1*M[i]) if M[i] < 1 else 2*np.pi*w1; z = .9-.8*M[i]; v = v+dt*(w*w*(q[i]-x)-2*z*w*v); x = x+dt*v; o[i] = x
    return o


@njit(cache=True)
def _coil(N, v, Rc, psi, ds):
    """a viscous thread landing behind a moving nozzle (geometric model of Brun, Audoly et al.); N sampled every 0.1 mm"""
    M = len(N); u = 0.; out = np.empty((1500000, 2)); m = 0; px = N[0, 0]; py = N[0, 1]; b = .715
    while u < M-2 and m < len(out):
        i = int(u); f = u-i; qx = px-(N[i, 0]*(1-f)+N[i+1, 0]*f); qy = py-(N[i, 1]*(1-f)+N[i+1, 1]*f); r = np.sqrt(qx*qx+qy*qy); R = Rc[i]; a = psi-np.arctan2(qy, qx); c = np.cos(a); rr = min(r/R, 2.)
        psi += np.sqrt(rr)*(1+b*b*c/(1-b*c)*rr)*np.sin(a)/R*ds; px += np.cos(psi)*ds; py += np.sin(psi)*ds; u += (v[i] if r < 2.5*R else .1*v[i])*ds/.1
        out[m, 0] = px; out[m, 1] = py; m += 1
    return out[:m]


def runs(m, least=60):
    e = np.flatnonzero(np.diff(np.r_[0, (m > .02).astype(int), 0])).reshape(-1, 2); return [(a, b) for a, b in e if b-a > least]


def coiled(p, m, g):
    """each window is poured again; the hand dawdles where the line was crooked"""
    out = []; at = 0
    for a, b in runs(m, 150):
        q = gf(res(p[a:b], .1), 5, axis=0, mode='nearest'); n = len(q); d = np.diff(q, axis=0); h = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); M = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, b-a), m[a:b]); k = gf(np.abs(np.r_[0, np.diff(h), 0]), 80)*4
        z = gf(g.normal(size=n), 350, mode='wrap')*np.sqrt(2*350*1.77); slow = np.clip(.66-.9*k+.22*z, .17, .93); R1 = g.uniform(1.4, 3.4)*np.exp(.35*np.roll(z, 200))
        c = _coil(q, .97*(1-M)+M*slow, .5*(1-M)+M*R1, float(h[0]), .04)[::3]; out += [p[at:a], c]; at = b
    return np.vstack(out+[p[at:]])


def frayed(p, m, g):
    """one line comes apart into fibres which leave it at different places"""
    out = [p]
    for a, b in runs(m, 200):
        n = b-a; d = np.gradient(gf(p[a:b], 8, axis=0, mode='nearest'), axis=0); N = np.column_stack([-d[:, 1], d[:, 0]])/(np.hypot(*d.T)[:, None]+1e-9); wide = g.uniform(5, 20); t = np.linspace(0, 1, n)
        for _ in range(g.integers(4, 11)):
            u = gf(g.normal(size=n), g.uniform(60, 260), mode='nearest'); u *= wide/(np.abs(u).max()+1e-9); f = max(int(n*g.uniform(.4, 1)), 50); go = np.clip((t-g.uniform(0, .4))*1.7, 0, 1); drift = gf(np.cumsum(g.normal(size=(n, 2)), 0), 90, axis=0, mode='nearest')*.02*go[:, None]
            base = gf(p[a:b], g.uniform(30, 240), axis=0, mode='nearest'); out.append((base*go[:, None]+p[a:b]*(1-go[:, None])+N*(u*go)[:, None]+drift)[:f])
    return out


def crumbled(p, m, g, G):
    """dried out: it cracks, finer in the middle of the window, and the crumbs slide and turn"""
    out = []; at = 0; i = 0; n = len(p); G = G/(np.hypot(*G)+1e-9); H = g.uniform(3, 16)
    while i < n-3:
        if m[i] < .05: i += 1; continue
        if at < i: out.append(p[at:i])
        k = int(np.clip(g.exponential(14+120*(1-m[i])**2)+6, 6, 260)); q = p[i:i+k]; c = q.mean(0); a = g.normal(0, .5)*m[i]; C, S = np.cos(a), np.sin(a); d = q-c
        out.append(np.column_stack([d[:, 0]*C-d[:, 1]*S, d[:, 0]*S+d[:, 1]*C])+c+G*abs(g.normal())*H*m[i]**2+g.normal(0, .5*m[i], 2)); i += k+int(2+3*m[i]); at = i
    if at < n-3: out.append(p[at:])
    return [q for q in out if len(q) > 2]


def stirred(ps, ms, g, n):
    A = np.vstack([p for p in ps]); 
    from scipy.spatial import cKDTree
    T = cKDTree(A); Q = [p.copy() for p in ps]; W = np.concatenate(ms); live = np.flatnonzero(W > .5)
    if not len(live): return ps
    for _ in range(n):
        c = A[g.choice(live, 14)]; c = c[np.argmin([len(T.query_ball_point(b, 7)) for b in c])]+g.normal(0, 7, 2); G = g.choice([-1, 1])*g.uniform(1.5, 7); a = g.uniform(5, 15); F = G*a*a
        for k, p in enumerate(Q):
            d = p-c; r2 = (d**2).sum(1); th = ms[k]*F/(r2+a*a)*np.exp(-r2/(5*a*a)); C, S = np.cos(th), np.sin(th); Q[k] = np.column_stack([d[:, 0]*C-d[:, 1]*S, d[:, 0]*S+d[:, 1]*C])+c
    return Q


def generate(seed, **params):
    o = pick(seed, params); g = np.random.default_rng([seed, 11]); W, app, size = simulate(g, o); happen(W, app, size, np.random.default_rng([seed, 12]), o); g = np.random.default_rng([seed, 13]); pen = o['pen']
    if o['second'] == 'none' or o['share'] <= 0: st = W.lines(margin=-3, gap=.25); st = [{**d, 'w': pen} for d in st]
    else:
        ps = [R.smooth(W.x[c, :2]) for c in W.chains() if len(c) > 8 and not W.ropes[int(W.rid[c[0]])].get('ghost')]; ps = [res(p, .15) for p in ps]; kinds = [str(k) for k in g.choice(['spring', 'coil', 'stir', 'fray', 'crumble'], g.integers(2, 4), replace=False, p=[.24, .24, .24, .16, .12])] if o['second'] == 'mixed' else [o['second']]; kinds.sort(key=['spring', 'coil', 'stir', 'fray', 'crumble'].index)
        ps = [p[::-1] if g.random() < .5 else p for p in ps]
        for kind in kinds:
            ms = [np.max(mask(len(p), o['share'] if len(kinds) == 1 else o['share']*.6, g, .15, int(g.integers(1, 4))), 0) for p in ps]
            if kind == 'stir': ps = stirred(ps, ms, g, int(g.integers(3, 9)))
            elif kind == 'fray': ps = [q for p, m in zip(ps, ms) for q in frayed(p, m, g)]
            elif kind == 'crumble': ps = [q for p, m in zip(ps, ms) for q in crumbled(p, m, g, W.G[:2])]
            else: ps = [({'spring': sprung, 'coil': coiled}[kind])(p, m, g) for p, m in zip(ps, ms)]
            ps = [res(p, .15) for p in ps]
        st = R.clip([dict(p=p, w=min(pen, .42), c=INK) for p in ps], size, -3)
    if not st: return [], size
    A = np.vstack([d['p'] for d in st]); lo = np.maximum(A.min(0)-g.uniform(14, 34, 2), 0); hi = np.minimum(A.max(0)+g.uniform(14, 34, 2), size); size = tuple(float(v) for v in np.round(hi-lo, 1))
    return R.clip([{**d, 'p': d['p']-lo} for d in st], size, 2), size


def cli(gen, params, tag, pick=None):
    a = argparse.ArgumentParser(epilog='\n'.join(f"{k}: {v['text']} [{v.get('choices') or (v['min'], v['max'])}]" for k, v in params.items()), formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--seed', type=int, default=1); a.add_argument('--count', type=int, default=1); a.add_argument('--set', action='append', default=[]); a.add_argument('--name', default=tag); a = a.parse_args(); kw = {}
    for s in a.set: k, v = s.split('=', 1); kw[k] = v if 'choices' in params.get(k, {}) else float(v)
    for s in range(a.seed, a.seed+a.count):
        if (ROOT/'liquid/all'/f'{a.name}-{s}.jpg').exists(): print('exists', a.name, s); continue
        t = time.time(); st, size = gen(s, **kw); ink.save('liquid', f'{a.name}-{s}', st, size, seed=s, params=dict(generator=tag, given=kw, **(pick(s, kw) if pick else {}))); print(a.name, s, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in (pick(s, kw) if pick else {}).items()}, len(st), round(time.time()-t, 1), 's', flush=True)


if __name__ == '__main__': cli(generate, PARAMS, 'gen', pick)
