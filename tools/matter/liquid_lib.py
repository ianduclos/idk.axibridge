"""liquid: shared small tools. A poured thread (after Brun/Audoly's 'fluid mechanical sewing
machine'), a pen with mass, a stirred fluid, and reading back other sheets as beginnings."""
import json, sys, time
from pathlib import Path
import numpy as np
from numba import njit
sys.path.insert(0, str(Path(__file__).parent))
import ink
from ink import ROOT, INK, PAPER
RED, BLUE = '#AF3029', '#205EA6'


def res(p, l):
    p = np.asarray(p, float); d = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
    n = max(3, int(round(d[-1]/l))+1); s = np.linspace(0, d[-1], n)
    return np.column_stack([np.interp(s, d, p[:, k]) for k in range(p.shape[1])])


def length(p): return float(np.hypot(*np.diff(p[:, :2], axis=0).T).sum())


def spline(q, n=600, closed=False):
    from scipy.interpolate import splprep, splev
    q = np.asarray(q, float); t, _ = splprep(q.T, s=0, per=closed, k=min(3, len(q)-1)); return np.column_stack(splev(np.linspace(0, 1, n), t))


def noise(n, scale, g):
    """smooth 1d noise, sd about 1, correlation `scale` samples"""
    from scipy.ndimage import gaussian_filter1d
    a = gaussian_filter1d(g.normal(size=n+int(8*scale)), scale)[int(4*scale):int(4*scale)+n]
    return a*np.sqrt(2*scale*np.sqrt(np.pi))


@njit(cache=True)
def _pour(N, v, Rc, wob, ds, psi):
    """N nozzle path sampled by arclength step 0.1; v, Rc sampled along it; returns laid thread"""
    M = len(N); u = 0.; out = np.empty((4000000, 3)); m = 0
    px = N[0, 0]+.3*Rc[0]; py = N[0, 1]; b = .715
    while u < M-2 and m < len(out):
        i = int(u); f = u-i; nx = N[i, 0]*(1-f)+N[i+1, 0]*f; ny = N[i, 1]*(1-f)+N[i+1, 1]*f
        qx = px-nx; qy = py-ny; r = np.sqrt(qx*qx+qy*qy); ph = np.arctan2(qy, qx); R = Rc[i]; a = psi-ph; c = np.cos(a)
        rr = r/R; k = np.sqrt(rr)*(1+b*b*c/(1-b*c)*rr)*np.sin(a)/R+wob[i]/R
        k = min(max(k, -6/R), 6/R)
        psi += k*ds; px += np.cos(psi)*ds; py += np.sin(psi)*ds; u += v[i]*ds/.1
        out[m, 0] = px; out[m, 1] = py; out[m, 2] = u/M; m += 1
    return out[:m]


def pour(path, v, Rc, g=None, wob=0., ds=.05):
    """a viscous thread falls on the path. v: nozzle speed / thread speed (1 = straight, .6 meander, .3 loops, 0 coils).
    returns (x, y, u) with u the fraction of path done"""
    N = res(path, .1); n = len(N); t = np.linspace(0, 1, n)
    f = lambda a: np.asarray(a(t) if callable(a) else np.full(n, a), float)
    w = wob*noise(n, 30, g) if g is not None and wob else np.zeros(n)
    d = N[1]-N[0]; o = _pour(N[:, :2].copy(), np.maximum(f(v), .004), f(Rc), w, ds, float(np.arctan2(d[1], d[0])))
    return o[::4]


def geo(thread, name):
    d = json.loads((ROOT/thread/'all'/f'{name}.json').read_text())
    return [dict(p=np.array(s['p']), w=s['w'], c=s['c']) for s in d['strokes']], d['size']


def join(st, gap=3.):
    """sew the pieces of a logged sheet back into long lines (crossing gaps closed)"""
    ps = [s['p'] for s in st]; out = [ps[0]]
    for p in ps[1:]:
        if np.hypot(*(p[0]-out[-1][-1])) < gap: out[-1] = np.vstack([out[-1], p])
        else: out.append(p)
    return out


def ribbon(p, w, c=INK, q=.06):
    """variable pen width along a path, cut into runs of equal width"""
    w = np.maximum(np.round(np.broadcast_to(w, len(p))/q).astype(int), 1); e = np.r_[0, np.flatnonzero(np.diff(w))+1, len(p)-1]
    return [dict(p=p[a:b+1, :2], w=float(w[a]*q), c=c) for a, b in zip(e[:-1], e[1:]) if b > a]


def put(name, st, size=(300, 218), seed=None, pen=.35, **params):
    f = ROOT/'liquid/all'/f'{name}.jpg'
    if f.exists(): print('exists', name); return
    st = [({**d, 'p': d['p'][:, :2]} if isinstance(d, dict) else np.asarray(d)[:, :2]) for d in st]
    ink.save('liquid', name, st, size, seed=seed, params=params, pen=pen); print(name, len(st), flush=True)


def main(fns, seeds=(1,)):
    """python file.py [fn[:seed,seed]] ..."""
    A = {f.__name__: f for f in fns}
    for a in (sys.argv[1:] or A):
        n, _, s = a.partition(':'); t = time.time()
        for k in ([int(q) for q in s.split(',')] if s else seeds):
            try: A[n](k)
            except Exception as e:
                import traceback; traceback.print_exc()
        print(n, round(time.time()-t, 1), 's', flush=True)
