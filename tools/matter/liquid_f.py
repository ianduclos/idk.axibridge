"""liquid_f: second lives. The end of one sheet becomes the walk of another hand: coiled, stirred, overshot, limp."""
from liquid_lib import *
from scipy.ndimage import gaussian_filter1d as gf
import liquid_rope as R


def whole(src, gap=4., keep=25):
    st, size = geo('liquid', src); ps = [p for p in join(st, gap) if length(p) > keep]; return ps, size


def curv(q, sig):
    d = np.diff(q, axis=0); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); return gf(np.abs(np.r_[0, np.diff(a), 0]), sig)/np.hypot(*d[0])


def retrace(s, src='e-haul-1', sc=1.):
    "the hauled heap walked again by a pouring hand that dawdles wherever the line was troubled"
    ps, size = whole(src); g = np.random.default_rng(s); out = []
    for p in ps:
        q = res(p*sc, .5); k = curv(q, 16); q = gf(q, 2, axis=0); T = np.linspace(0, 1, len(q))
        out.append(pour(q, lambda t: 1.03/(1+9*np.interp(t, T, k)), lambda t: .8+3.4*np.exp(-5*np.interp(t, T, k)), g, .03))
    put(f'f-retrace-{src}', out, (size[0]*sc, size[1]*sc), seed=s, pen=.25, src=src)


def overshoot(s, src='e-turned-1'):
    "the same sheet written by a pen with weight on a spring; the spring slackens along the line"
    ps, size = whole(src); out = []
    for p in ps:
        q = res(p, .25); n = len(q); x = q[0].copy(); v = np.zeros(2); o = []; dt = 1/400
        for i in range(n):
            f = i/n; w = 2*np.pi*(14-12.5*np.sin(np.pi*f)**1.5); z = .8-.72*np.sin(np.pi*f); v += dt*(w*w*(q[i]-x)-2*z*w*v); x = x+dt*v; o.append(x)
        out.append(np.array(o))
    put(f'f-overshoot-{src}', out, size, seed=s, pen=.3, src=src)


def stirred(s, src='d-press-1', n=9):
    "part of the sheet turns out to be liquid, and somebody has stirred it"
    ps, size = whole(src); g = np.random.default_rng(s); P = [res(p, .12) for p in ps]; A = np.vstack(P)
    for _ in range(n):
        c = A[g.integers(len(A))]+g.normal(0, 9, 2); G = g.choice([-1, 1])*g.uniform(150, 1200); a = g.uniform(5, 16)
        for k, p in enumerate(P):
            d = p-c; r2 = (d**2).sum(1); th = G/(r2+a*a)*np.exp(-r2/(6*a*a)); C, S = np.cos(th), np.sin(th); P[k] = np.column_stack([d[:, 0]*C-d[:, 1]*S, d[:, 0]*S+d[:, 1]*C])+c
    put(f'f-stirred-{src}-{s}', P, size, seed=s, pen=.3, src=src)


def folio(s, src='e-moulds-1'):
    "the twelve castings poured again: straight where they hung, coiled where they were crowded"
    retrace(s, src, 1.)


def ghosts(s, src='e-haul-1'):
    "every later pass forgets a little more: the sheet relaxed nine times, laid side by side"
    ps, size = whole(src); out = []
    for k in range(9):
        for p in ps:
            q = res(p, .6); q = gf(q, .4+1.9**k*.8, axis=0, mode='nearest') if k else q; out.append(q*.42+[8+(k % 3)*100*1.32, 4+(k//3)*92])
    put(f'f-ghosts-{src}', out, (400, 290), seed=s, pen=.3, src=src)


if __name__ == '__main__':
    if len(sys.argv) < 2: retrace(1); retrace(1, 'd-press-1'); retrace(1, 'e-turned-1'); folio(1); overshoot(1); overshoot(1, 'e-haul-1'); stirred(1); stirred(2, 'd-jug-1'); ghosts(1)
