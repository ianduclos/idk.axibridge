"""liquid_drift_gen: one small accident (a bit of thread that fell on something) told again and again by one line.
Across the sheet the hand's spring goes slack, down the sheet the thing is forgotten, or poured, or leans with the wet.
No two tellings are the same step apart, and the tellings may overlap.

    from liquid_drift_gen import generate
    python liquid_drift_gen.py --seed 3 --count 4 --set overlap=1.6
"""
from liquid_gen import *
from liquid_gen import _coil
P = lambda d, a, b, t: dict(default=d, min=a, max=b, text=t)
C = lambda d, c, t: dict(default=d, choices=c, text=t)
WAYS = ['slack', 'forget', 'coil', 'wet', 'swell']
PARAMS = dict(
    cols=P(None, 1, 16, "Tellings per row."), rows=P(None, 1, 20, "Rows."),
    overlap=P(None, .5, 3., "Size of a telling against the space it has; above 1 they run into each other."),
    across=C(None, WAYS, "What happens to the substance from left to right: slack spring, forgetting, coiling, running wet, swelling."),
    down=C(None, WAYS, "What happens to it from top to bottom."),
    far=P(None, .1, 1.5, "How far gone it is at the far corner."),
    substance=P(None, 3., 6.4, "What the first accident was made of: 3 syrup, 4.7 wet string, 6.4 spring wire."),
    length=P(None, 60, 900, "Length of thread in one telling, mm before scaling: short is a sign, long is a heap."),
    errors=P(None, 0, 1., "How much each telling gets wrong; the next telling copies the error."),
    joined=C(None, ['yes', 'no'], "Whether one line runs through every telling of a row."),
)


def pick2(seed, given):
    bad = set(given)-set(PARAMS)
    if bad: raise ValueError(f'unknown parameter {sorted(bad)}; known: {list(PARAMS)}')
    q = {k: np.random.default_rng([seed, zlib.crc32(k.encode()), 2]) for k in PARAMS}; a = str(q['across'].choice(WAYS)); 
    d = dict(cols=int(q['cols'].integers(3, 12)), rows=int(q['rows'].integers(3, 13)), overlap=float(np.exp(q['overlap'].normal(.05, .3))), across=a, down=str(q['down'].choice([w for w in WAYS if w != (given.get('across') or a)])), far=q['far'].uniform(.5, 1.1),
             substance=q['substance'].uniform(3.2, 6.3), length=float(np.exp(q['length'].uniform(np.log(110), np.log(520)))), errors=q['errors'].uniform(.1, .8), joined=str(q['joined'].choice(['yes', 'no'], p=[.6, .4])))
    for k, v in given.items():
        if 'choices' in PARAMS[k]:
            if v not in PARAMS[k]['choices']: raise ValueError(f"{k} must be one of {PARAMS[k]['choices']}")
            d[k] = v
        elif v is not None: d[k] = type(d[k])(np.clip(float(v), PARAMS[k]['min'], PARAMS[k]['max']))
    return d


def accident(g, o):
    """a short thread dropped over two or three undrawn things, then tipped"""
    W = Sheet((120, 120), dt=1/2500, mus=.4); W.body([(-40, 108), (160, 108)], r=1.); x = 60
    for k in range(g.integers(1, 4)):
        for p, _ in thing(g, np.array([x+g.normal(0, 14), 40+k*22+g.uniform(0, 14)]), g.uniform(9, 26))[1]: W.body(np.asarray(p, float), r=.8)
    q = W.source(lambda t: x+g.uniform(8, 20)*0+14*np.sin(3*t), y=6, vy=330, **dict(zip(('r', 'B', 'yl', 'creep'), stuff(o['substance'], .55)))); W.feed(o['length']/330, f=80); W.stop(q); W.go(.25); th = g.uniform(-1.2, 1.2); W.G[:2] = 1500*np.array([np.sin(th), np.cos(th)]); W.go(.12)
    p = max((W.x[c, :2] for c in W.chains() if not W.ropes[int(W.rid[c[0]])].get('ghost')), key=len); p = R.smooth(p); return (p-(p.min(0)+p.max(0))/2)/np.ptp(p, axis=0).max()


def change(q, way, f, tell):
    """tell: the fixed character of this sheet's drift, so neighbours differ only by f"""
    n = len(q); t = np.linspace(0, 1, n)
    if f <= 0: return q
    if way == 'forget': return gf(q, n*.008*(np.exp(2.9*f)-1), axis=0, mode='nearest')
    if way == 'swell':
        d = np.gradient(gf(q, 6, axis=0, mode='nearest'), axis=0); N = np.column_stack([-d[:, 1], d[:, 0]])/(np.hypot(*d.T)[:, None]+1e-9); return q+N*(tell['u']*f*.13*np.sin(np.pi*t)**.5)[:, None]
    if way == 'wet': y = q[:, 1]-q[:, 1].min(); return q+np.column_stack([.5*f*tell['s']*y**1.5, f*(.55*(.5+.5*np.sin(tell['w']*q[:, 0]*6+tell['a']))*y**2)])
    if way == 'slack':
        w = 2*np.pi*(26*(1-min(f, 1))**3+tell['w']+1.3); z = .85-.7*min(f, 1); x = q[0].copy(); v = np.zeros(2); o = np.empty_like(q); dt = 2.2/n
        for i in range(n): v = v+dt*(w*w*(q[i]-x)-2*z*w*v); x = x+dt*v; o[i] = x
        return o
    s = 60.; L = length(q)*s; m = res(q*s, .1); v = np.full(len(m), max(.97-.72*f, .14)); r = np.full(len(m), (.6+2.6*min(f, 1.2))*tell['r']); d = m[3]-m[0]; return _coil(gf(m, 6, axis=0, mode='nearest'), v, r, float(np.arctan2(d[1], d[0])), .05)[::3]/s


def generate(seed, **params):
    o = pick2(seed, params); g = np.random.default_rng([seed, 21]); q = accident(g, o); q = res(q, length(q)/1100); c, r = o['cols'], o['rows']; cw = 270/max(c, r*.9); size = (c*cw+44, r*cw*.86+44); sc = cw*o['overlap']
    u = gf(g.normal(size=len(q)), 26, mode='nearest'); u /= np.abs(u).max(); tell = dict(u=u, s=g.choice([-1, 1]), w=g.uniform(.4, 1.6), a=g.uniform(0, 6), r=g.uniform(.6, 1.2)); warp = np.exp(g.normal(0, .5, 2)); cell = gf(g.normal(size=(r, c)), .8, mode='nearest')*.16; st = []
    E = np.cumsum(gf(g.normal(size=(r*c+1, len(q), 2)), 45, axis=1, mode='nearest'), 0)*o['errors']*.75/np.sqrt(r*c)  # the walk of errors, telling after telling
    for j in range(r):
        row = []
        for i in range(c):
            fx = (i/max(1, c-1))**warp[0]*o['far']; fy = (j/max(1, r-1))**warp[1]*o['far']; a = max(0, fx+cell[j, i]*fx) if c > 1 else 0; b = max(0, fy+cell[j, i]*fy); p = q+E[j*c+i]-E[0]
            for way, f in sorted([(o['across'], a), (o['down'], b)], key=lambda z: WAYS.index(z[0]) if z[0] != 'coil' else 9): p = change(p, way, f, tell)
            row.append(p*sc+[22+cw*(i+.5), 22+cw*.86*(j+.5)])
        if o['joined'] == 'yes':
            line = [row[0]]
            for p in row[1:]:
                a, b = line[-1][-1], p[0]; t = np.linspace(0, 1, 24)[1:-1, None]; D = np.hypot(*(b-a)); ta = line[-1][-1]-line[-1][-6]; tb = p[5]-p[0]; ta = ta/(np.hypot(*ta)+1e-9)*D; tb = tb/(np.hypot(*tb)+1e-9)*D
                line += [(2*t**3-3*t**2+1)*a+(t**3-2*t**2+t)*ta+(3*t**2-2*t**3)*b+(t**3-t**2)*tb, p]
            row = [np.vstack(line)]
        st += [dict(p=p, w=.3, c=INK) for p in row]
    return R.clip(st, size, 2), size


if __name__ == '__main__': cli(generate, PARAMS, 'drift', pick2)
