from r17_skin_hide import *
import sys
def dice(seed, slack=.66, ns=(1, 3), big=1.1):
    "One scrap, treated unevenly."
    g = np.random.default_rng(seed); n = int(g.integers(4, 7)); a = np.sort(g.uniform(0, 2 * np.pi, n) * .35 + np.arange(n) / n * 2 * np.pi * .9); r = g.uniform(70, 150, n); c = np.c_[np.cos(a) * r * 1.2, np.sin(a) * r * .9]; scrap = shapely.Polygon(c).buffer(0); c = shapely.get_coordinates(scrap.exterior)[:-1]; n = len(c); sl = []
    for _ in range(int(g.integers(*ns))): m = g.normal(size=2) * 26 + scrap.centroid.coords[0]; t = g.uniform(0, np.pi); l = g.uniform(30, 75); sl.append((m - l * A([np.cos(t), np.sin(t)]), m + l * A([np.cos(t), np.sin(t)])))
    h = Hide(scrap, sl, 7., seed); o = g.permutation(n); far = g.permutation([big, .5, .25, .1, .05, .02])
    for q, k in enumerate(o):
        d = c[k] / np.hypot(*c[k]); t = g.normal() * .5; d = A([d[0] * np.cos(t) - d[1] * np.sin(t), d[0] * np.sin(t) + d[1] * np.cos(t)])
        if q == 1: b = (k + 1) % n; e = (c[b] - c[k]); u = A([-e[1], e[0]]) * -.05; h.batten(c[k] * .97 + c[b] * .03, c[b] * .97 + c[k] * .03, c[k] + d * 14, c[b] + d * 14 + e * .3) if np.hypot(*e) > 40 else 0
        elif q == 2: e = c[(k + 1) % n] - c[k]; h.gather(c[k] + e * .2, c[k] + e * .8, c[k] + e * .5 + d * 30, 11., seed)
        else: h.pull(c[k], c[k] + d * 190 * far[q])
    return h.solve(slack, 1500)
def outline(g, w=.5, c=K): return [dict(p=shapely.get_coordinates(r), w=w, c=c) for p in shapely.get_parts(g) if p.geom_type == "Polygon" for r in (p.exterior, *p.interiors)]
def many(start=0, **kw):
    S = []
    for k in range(12):
        h = dice(start + k, **kw); g = h.shape(); x0, y0, x1, y1 = g.bounds; f = min(134 / (x1 - x0), 122 / (y1 - y0)); o = A([12 + 143 * (k % 4) + 4, 12 + 132 * (k // 4) + 4]); S += [dict(s, p=(s["p"] - A([x0, y0])) * f + o) for s in outline(g)]
    return L.crop(S, (9, 9, 576, 402)), []
def m1(): return many(0)
def m2(): return many(100, slack=.80, ns=(0, 2), big=1.5)
def m3(): return many(200, slack=.80, ns=(0, 2), big=1.5)
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(crops("u-" + n, r[0], r[2] if len(r) > 2 else L.A2, r[1]))
