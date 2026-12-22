"""mechanism2 (o): parts at depths, exact lines, and the carried rule: each made from the one before."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from mechanism_o_lib import np, ink, box, Polygon, Point, LineString, unary_union, af, polys, lines, split, Hand, unit, perp, disc, bar, slot
T = "mechanism2"; pi = np.pi; A = np.asarray
def rg(*s): return np.random.default_rng(list(s))

def carry(first, copy, n, **k):
    """The carried piece: thing i+1 is made from thing i, never from the first."""
    out = [first]
    for i in range(1, n): out.append(copy(out[-1], i, **k))
    return out

class Sh:
    """Shapes and lines at depths; what lies higher covers what is lower."""
    def __init__(s, seed=0, over=.35, slip=.05): s.h = Hand(rg(seed, 5), over, slip); s.st = []; s.bo = []
    def part(s, g, z=0, w=.4, solid=True):
        for q in polys(g if g.is_valid else g.buffer(0)):
            for ring in [q.exterior, *q.interiors]: s.st += [(e, z, w, True) for e in split(A(ring.coords))]
        if solid: s.bo.append((g, z))
    def line(s, p, z=0, w=.4): s.st.append((A(p, float), z, w, False))
    def out(s, size=(300, 218), m=0):
        page = box(m, m, size[0] - m, size[1] - m); zs = sorted({z for _, z in s.bo}); cov = {}
        for z in {q[1] for q in s.st}: cov[z] = unary_union([g for g, y in s.bo if y > z]) if any(y > z for y in zs) else None
        o = []
        for p, z, w, ruled in s.st:
            if ruled: p = s.h(p)
            if len(p) < 2: continue
            l = LineString(p).intersection(page)
            if cov[z] is not None: l = l.difference(cov[z])
            o += [dict(p=q, w=w) for q in lines(l) if np.hypot(*np.diff(q, axis=0).T).sum() > .5]
        return o, size

def hidden(r, c, s):
    """Something that is never drawn: a few bars and discs grown together, about s mm across."""
    g = []; p = A(c, float); a = r.uniform(0, pi)
    for _ in range(r.integers(2, 5)):
        l = s * r.uniform(.3, .8); w = s * r.uniform(.12, .4); q = p + l * A([np.cos(a), np.sin(a)]); g.append(bar(p, q, w) if r.random() < .6 else disc(q, w * .8).union(slot(p, q, w * .5))); p = p + (q - p) * r.uniform(.3, 1); a += r.choice([-1, 1]) * r.uniform(.7, 1.9)
    g = unary_union(g); x, y = g.centroid.coords[0]; return af.translate(g, c[0] - x, c[1] - y)

def go(name, seed, f, **k):
    st, size = f(seed, **k); ink.save(T, name, st, size, seed=seed, params=dict(k, probe=f.__name__)); print(name, len(st), flush=True)
