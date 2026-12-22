"""sewn, second lot: what the inside is made of; more than one; bigger than the sheet"""
import os; os.environ["NUMBA_NUM_THREADS"] = "1"
from solids_o1 import *
def carton(r, k=5, H=.02, gaps=(0, 5, 21), breath=.02, area=1., stiff=.2, it=4500, long=26):
    A = scaled(strips(r, k), area); c = Cloth([A], H, r); n = len(c.edge[0]); a = 0
    while a < n - 20: L = int(r.integers(8, long) * .03 / H); L = min(L, (n - a) // 2 - 1); zipself(c, 0, a + L, L) if L > 3 else 0; a += 2 * max(L, 4) + int(r.choice(gaps))
    return c.close().chords().guess(r).settle(it, bend=.5, seam=0, breath=breath, stiff=stiff)
class Flat(Solid):
    """the same body, but cut open again along every seam: curves drawn on the flat piece live here"""
    def __init__(s, b):
        c = b.c; s.v = b.v[c.w]; s.t = c.T0; s.lab = np.zeros(len(s.v), int); s.uv = c.uv; e = np.sort(s.t[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1); s.e, inv = np.unique(e, axis=0, return_inverse=True); s.te = inv.reshape(-1, 3)
def cloth(b, H, a, gap, inside=True, w=.2, wob=None, eps=1.2):
    """threads of the flat piece at angle a, only where the visible side is the inside (or outside)"""
    f = Flat(b); g = f.uv @ [np.cos(a), np.sin(a)]
    if wob: g = g + wob(f.uv)
    m = (b.fn[:, 2] < 0) == inside; o = []
    for v in np.arange(g.min() + gap * .37, g.max(), gap):
        for p in f.level(g, v, tmask=m):
            p = resample(p, .5)
            if len(p) < 4: continue
            o += [q for l, q in runs(p, med(H.front(p, eps), 2)) if l == 0 and len(q) > 4]
    return st(o, w)
def one(c, r, size=S, fill=.78, tries=60, **k):
    R, sp = look(c, r, tries); b = Body(c, R, fit(c, R, sp, size, fill), (size[0] / 2, size[1] / 2)); return b, Hits(b, size, .3), size
def inner_seen(b, H): 
    t = H.G[..., 0]; return ((t >= 0) & (b.fn[t, 2] < 0)).sum() / max(1, (t >= 0).sum())
def o05(r):   # striped lining, plain outside; pick the view that lets you look in
    c = carton(r, 5, gaps=(0, 9, 30)); best = None
    for _ in range(12):
        b, H, _s = one(c, r, tries=5); q = -abs(inner_seen(b, H) - .35)
        if best is None or q > best[0]: best = (q, b, H)
    _, b, H = best; return show(b, S, hits=H) + cloth(b, H, r.uniform(0, 3.14), .024)
def o06(r):   # five small ones thrown on a sheet, each hiding what it lies on
    o = []; taken = np.zeros((727, 1000), bool); z = []
    for i in range(7):
        c = carton(r, int(r.integers(2, 6)), H=.03, it=2500); R, sp = look(c, r, 20); k = fit(c, R, sp) * r.uniform(.45, .8); b = Body(c, R, k, (r.uniform(20, 280), r.uniform(20, 198))); h = Hits(b, S, .3)
        for s in show(b, S, hits=h): o += [{**s, "p": q} for q in clip(s["p"], ~taken[:h.H, :h.W], .3)]
        taken[:h.H, :h.W] |= h.mask
    return o
def o07(r):   # so close that the sheet is inside it
    c = carton(r, 7, gaps=(0, 12)); b, H, _s = one(c, r, fill=2.3); return show(b, S, hits=H, hidden=.16)
def o08(r):   # long comb, many legs, sewn leg to wrong leg
    g = shapely.box(-1, -.12, 1, .12)
    for x in np.linspace(-.9, .9, 7): g = g.union(shapely.affinity.rotate(shapely.box(x - .09, 0, x + .09, r.uniform(.4, 1.) * r.choice([-1, 1])) if False else shapely.box(x - .09, min(0, q := r.uniform(.4, 1.) * r.choice([-1, 1])), x + .09, max(0, q)), r.normal() * 6, origin=(x, 0)))
    A = scaled(np.array(g.exterior.coords)[:-1]); c = Cloth([A], .018, r); e = c.edge[0]; n = len(e); a = np.arange(0, n - n // 13, n // 12); r.shuffle(a); q = n // 26
    for i in range(0, 10, 2): c.sew(e[a[i]:a[i] + q], e[a[i + 1]:a[i + 1] + q][::-1])
    c.close().chords(.1).guess(r).settle(5000, bend=.5, seam=0, breath=.01); b, H, _s = one(c, r); return show(b, S, hits=H, hidden=.15)
def main(g, suf=""):
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); f, sd = nm.split("-"); r = np.random.default_rng(int(sd))
        try: o = g[f](r); z = S; o = crop(o, z); save("solids", "o-" + nm[1:] + suf, o, z, int(sd), {"probe": f}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
if __name__ == "__main__": main(globals())
