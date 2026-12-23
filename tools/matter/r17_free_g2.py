from r17_free_grow import *
import time
T = "r17-free"; rng = np.random.default_rng(2); G = Ground(); t0 = time.time()
bar = shapely.Polygon([(196, 128), (208, 118), (322, 232), (310, 244)]); wedge = shapely.Polygon([(470, 12), (486, 12), (424, 208)])
for w in (bar, wedge): G.wall(w)
def report(n, a): print(n, len(a), "metres", round(sum(np.hypot(*np.diff(p, axis=0).T).sum() for p, g in a) / 1000), round(time.time() - t0, 1))
# ground: ochre from the left edge, early and wide
a = G.grow(edge([(14, 400), (14, 14)], 2.5, 1, rng=rng, fan=.15, tv=8), sep=1.1, wav=.02, br=.05, spread=.12, life=260, seed=1); report("ochre", a); S = ink(a, .4, "#D9A441")
# oxblood from the lower right, a long slanted cold edge
b = G.grow(edge([(330, 404), (578, 250)], 2., -1, rng=rng, fan=.05, tv=5), sep=.95, wav=.008, br=.06, spread=.10, life=330, through=.994, seed=2); report("ox", b); S += ink(b, .3, "#7A1F2B")
# petrol from the top
c = G.grow(edge([(120, 14), (460, 14)], 2., 1, rng=rng, fan=.05, tv=5), sep=.95, wav=.008, br=.06, spread=.10, life=300, through=.992, seed=3); report("petrol", c); S += ink(c, .3, "#1F4E5F")
print(show("g2", S, T, boxes=[(230, 120, 60, 45), (300, 250, 60, 45), (90, 90, 60, 45)]))
