"""rope_hist: a page in one line, then a sequence of events. Shared by the later sets."""
from rope import *
from rope_doc import *


def stockify(W, i, path, cells, g, kinds=('wire', 'string', 'steel', 'lead'), base=.6, chance=.35):
    """the one line changes stock from figure to figure"""
    x = W.x[i, :2]; n = len(i); from scipy.spatial import cKDTree
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]; b = [int(L[c[1]]/L[-1]*n) for c in cells]+[n]
    for a, e in zip(b[:-1], b[1:]):
        j = i[a:e]
        if g.random() > chance: continue
        k = g.choice(kinds)
        if k == 'string': W.r[j] = base*.6; W.B[j] = 60; W.k0[j] = 0; W.w[j] = 2.5
        if k == 'steel': W.B[j] = 3e6; W.w[j] = .8; W.yl[j] = 5; W.creep[j] = 0
        if k == 'lead': W.r[j] = base*2.4; W.w[j] = .15; W.B[j] = 1.5e6; W.yl[j] = .01; W.creep[j] = .1; W.grip[j] = 1.4
        if k == 'wire': W.B[j] = 4e5; W.yl[j] = .06


def lay(W, path, r=.6, **kw):
    kw = {**dict(B=6e4, y=.1, natural=True), **kw}
    return W.rope(lift(path, r, r*1.25), 'wire', r=r, l=r*1.25, **kw)


def pull(W, bead, to, speed=45, f=8e5, z=2.5, keep=False):
    a = W.x[bead]; T = max(.2, float(np.hypot(to[0]-a[0], to[1]-a[1]))/speed)
    W.move(bead, (to[0], to[1], z), T, f); W.go(T)
    if not keep: W.free(bead)


def shove(W, poly, by, speed=40, back=True, r=1.6):
    """an unseen thing slides in and is taken away again"""
    b = W.body(poly, r, closed=True); d = np.hypot(*by); T = d/speed; W.push(b, by[0]/T, by[1]/T); W.go(T)
    if back: W.push(b, -by[0]/T, -by[1]/T); W.go(min(T, .3))
    W.remove(b)


def rod(W, pts, r=1.8, stock='steel', drop=8, **kw):
    p = resample(pts, 2.); return W.rope(np.column_stack([p, np.full(len(p), float(drop))]), stock, r=r, **{**dict(m=6), **kw})


def blob(g, x, y, R, k=9, sq=.35):
    a = np.sort(g.uniform(0, 2*np.pi, k)); q = R*(1+sq*g.normal(size=k).clip(-1.4, 1.4)); return np.column_stack([x+q*np.cos(a), y+q*np.sin(a)])
