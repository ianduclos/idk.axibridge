"""rope_doc: one line that lays out a page of figures, for things to happen to afterwards."""
from rope import *


def fig(kind, g, W, H):
    """a figure from (0,0) to (W,0), living inside +-H/2"""
    h = H/2; n = int(g.integers(3, 8))
    if kind == 'rule': return [(0, 0), (W, 0)]
    if kind == 'rows':
        n = max(2, int(H/g.uniform(3.5, 7))//2*2); y = np.linspace(-h, h, n+1); p = [(0, 0), (0, -h)]
        for k, a in enumerate(y): p += [(0, a), (W, a)] if k % 2 == 0 else [(W, a), (0, a)]
        return p+[(W, 0)]
    if kind == 'cols':
        n = max(3, int(W/g.uniform(3.5, 9))); x = np.linspace(0, W, n+1); p = [(0, 0)]
        for k, a in enumerate(x): p += [(a, -h), (a, h)] if k % 2 == 0 else [(a, h), (a, -h)]
        return p+[(W, 0)]
    if kind == 'stairs':
        p = [(0, 0), (0, h)]
        for k in range(n): p += [(W*(k+1)/n, h-H*k/n), (W*(k+1)/n, h-H*(k+1)/n)]
        return p+[(W, 0)]
    if kind == 'zig':
        n = 2*n+1; return [(0, 0)]+[(W*(k+.5)/n, h*(1 if k % 2 else -1)*g.uniform(.3, 1)) for k in range(n)]+[(W, 0)]
    if kind == 'loops':
        t = np.linspace(0, 1, 60*n); R = min(h, .9*W/n)
        return [(0, 0)]+list(zip(.12*W+.76*W*t-R*np.sin(2*np.pi*n*t)*.9, R-R*np.cos(2*np.pi*n*t)-R*.6))+[(W, 0)]
    if kind == 'spiral':
        m = int(max(2, min(W, H)/14)); d = h/(m+.5); p = [(0, 0), (0, -h)]
        for k in range(m): a = k*d; p += [(W-a-d, -h+a), (W-a-d, h-a), (a+d, h-a), (a+d, -h+a+d)]
        q = [(x+0, y) for x, y in p]; e = q[-1]
        return q+[((e[0]+W)/2, 0), (W, 0)]
    if kind == 'frame':
        a = .12*W; return [(0, 0), (a, 0), (a, -h), (W-a, -h), (W-a, h), (a, h), (a, 1.5), (W-a+3, 1.5), (W, 0)]
    if kind == 'graph':
        m = int(W/2.5); y = np.cumsum(g.standard_t(2.5, m)); y = y-np.linspace(y[0], y[-1], m); y = y/np.abs(y).max()*h
        return [(0, 0)]+list(zip(np.linspace(0, W, m), y))+[(W, 0)]
    if kind == 'arch': t = np.linspace(0, np.pi, 40); return list(zip(W/2-W/2*np.cos(t), -h*np.sin(t)))
    if kind == 'saw':
        p = [(0, 0)]
        for k in range(n): p += [(W*(k+1)/n, -h), (W*(k+1)/n, h*.2)]
        return p+[(W, 0)]


KINDS = 'rule rows cols stairs zig loops spiral frame graph arch saw'.split()


def doc(g, box, rows=4, cols=(1, 4), kinds=KINDS, fill=.75):
    """serpentine page: figures in uneven cells, one contiguous line; returns path and per-cell info"""
    x0, y0, x1, y1 = box; hs = g.dirichlet(np.full(rows, 3.))*(y1-y0); y = y0; p = []; cells = []; last = None
    for r in range(rows):
        n = int(g.integers(cols[0], cols[1]+1)); ws = g.dirichlet(np.full(n, 2.5))*(x1-x0); row = []; x = 0
        for w in ws:
            k = g.choice([q for q in kinds if q != last]); last = k
            gapw = min(6, .15*w); f = np.array(fig(k, g, w-2*gapw, hs[r]*fill), float)
            row.append((k, f+[x+gapw, 0], (x, w))); x += w
        for k, f, (a, w) in row:
            q = f.copy(); q[:, 0] = x0+q[:, 0] if r % 2 == 0 else x1-q[:, 0]; q[:, 1] += y+hs[r]/2
            cells.append((k, len(p), (x0+a if r % 2 == 0 else x1-a-w, y, w, hs[r]))); p += list(map(tuple, q))
        y += hs[r]
    return np.array(p), cells
