"""quick look at every object, plain x-ray: visible solid, hidden thinner and broken by depth"""
from xray_things import *
import time
def plain(q, size, w=(.45, .25, .2), eps=None):
    h = Hits(q, size, .3); out = []
    for c in curves(q):
        f = med(h.front(c, .8), 4)
        for l, p in runs(c, np.minimum(f, 3)):
            if l == 0: out += st([p], w[0])
            elif l == 1: out += st(dash(p, 2.2, 1.2), w[1])
            else: out += st(dash(p, .5, 1.3), w[2])
    return out
if __name__ == "__main__":
    size = (300, 300); out = []; r = np.random.default_rng(5)
    names = list(REAL) + ["n%d" % i for i in range(12)]
    for i, n in enumerate(names):
        t = time.time(); s = solid(n, int(n[1:]) if n[0] == "n" and n[1:].isdigit() else 0)
        q = put(s, rrot(r), 20, (30 + 60 * (i % 5), 30 + 60 * (i // 5))); a = plain(q, size); out += a; print(n, len(s.v), len(a), round(time.time() - t, 1), flush=True)
    save("xray", "a01-stock", out, size, 5, {"names": names})
