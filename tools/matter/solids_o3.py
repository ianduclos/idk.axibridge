"""sewn, third lot: the missing edge drawn; the comb pushed"""
import os; os.environ["NUMBA_NUM_THREADS"] = "1"
from solids_o2 import *
from solids_o2 import main as _main
def comb(r, legs=7, joins=5, H=.018, both=True, wide=.09, long=(.4, 1.), spine=.12, breath=.01, tilt=6):
    g = shapely.box(-1, -spine, 1, spine)
    for x in np.linspace(-.9, .9, legs):
        q = r.uniform(*long) * (r.choice([-1, 1]) if both else 1); g = g.union(shapely.affinity.rotate(shapely.box(x - wide, min(0, q), x + wide, max(0, q)), r.normal() * tilt, origin=(x, 0)))
    g = max(getattr(g, "geoms", [g]), key=lambda q: q.area); A = scaled(np.array(g.exterior.coords)[:-1]); c = Cloth([A], H, r); e = c.edge[0]; n = len(e); k = 2 * joins + 2; a = np.arange(k) * n // k; r.shuffle(a); q = n // (2 * k)
    for i in range(0, 2 * joins, 2): c.sew(e[a[i]:a[i] + q], e[a[i + 1]:a[i + 1] + q][::-1])
    return c.close().chords(.1).guess(r).settle(5000, bend=.5, seam=0, breath=breath)
def full(b, H, **k): o = show(b, S, hits=H, **k); return o + crossing(b, H, o)
def o09(r): b, H, _ = one(comb(r), r); return full(b, H)
def o10(r):   # lining striped, comb
    c = comb(r, 5, 3, wide=.16); b, H, _ = one(c, r); return full(b, H) + cloth(b, H, r.uniform(0, 3.14), .03)
def o11(r):   # many joins, thin legs
    b, H, _ = one(comb(r, 13, 9, H=.014, wide=.035, long=(.5, 1.3), spine=.05), r); return full(b, H)
def o12(r):   # two pieces that do not match, sewn at five places only
    A, B = scaled(strips(r, 4)), scaled(rough(r, 6)); c = Cloth([A, B], .024, r); a, b = c.edge; k = 5; q = len(b) // 14
    pa, pb = np.arange(k) * len(a) // k, (np.arange(k) * len(b) // k)[::-1]
    for i, j in zip(pa, pb): c.sew(a[i:i + q], b[j:j + q][::-1])
    c.close().chords().guess(r).settle(5000, bend=.5, seam=0, breath=.01); w, H, _ = one(c, r); return full(w, H)
if __name__ == "__main__": _main(globals())
