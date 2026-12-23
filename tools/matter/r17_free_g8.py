from r17_free_grow import *
T = "r17-free"; rng = np.random.default_rng(21); G = Ground(); only(G, shapely.box(13, 13, 581, 407)); H = Path(SC)
hump = lambda q, x, y, r: np.exp(-(((q[..., 0] - x) / r) ** 2 + ((q[..., 1] - y) / r) ** 2))
def some(first, big, n, area, t, k=5):
    "big: list of hand-placed grains (x, y, deg, k, t, curve, looseness); then n late small ones."
    S_, c, l = [], [], []; g = 0
    for x, y, d, kk, t0, cu, lo in big: S_.append(rod(x, y, d, kk, t0, g, rng)); c.append(cu); l.append(lo); g += 1
    if n: s, a, m = nuclei(area, n, rng, k=k, t0=t[0], t1=t[1], first=g); S_.append(s); c += list(rng.normal(0, .0035, n)); l += list(rng.lognormal(.1, .3, n).clip(.75, 2)); g = m
    return dict(seeds=np.vstack(S_), ga=np.array(c), gs=np.array(l))
o = dict(wav=.006, br=.22, spread=.10, steer=.3, least=2.5)
y = G.grow(**some(0, [(60, 380, -48, 60, 0, .0021, 1.25), (330, 392, -80, 14, 10, -.004, 1.7)], 13, shapely.box(360, 20, 575, 330), (20, 90)), sep=.95, life=900, seed=1, ink=.8, **o); print("ochre", len(y), metres(y))
lr = lambda q: 2.6 + 300 * hump(q, 150, 40, 175) ** 1.5 + 160 * hump(q, 350, 190, 105) ** 1.5
r = G.grow(**some(0, [(30, 40, 28, 40, 0, .0026, .85), (300, 60, 75, 18, 20, -.004, 1.2)], 9, shapely.box(200, 80, 430, 290), (30, 100)), sep=.7, life=lr, seed=2, through=.992, **o); print("ox", len(r), metres(r))
lp = lambda q: 2.6 + 300 * hump(q, 560, 130, 200) ** 1.5 + 200 * hump(q, 380, 235, 115) ** 1.5
p = G.grow(**some(0, [(570, 60, 160, 44, 0, -.0028, .85), (470, 300, 215, 16, 20, .004, 1.1)], 9, shapely.box(290, 110, 500, 330), (30, 100)), sep=.7, life=lp, seed=3, through=.99, **o); print("petrol", len(p), metres(p))
S = ink(y, .5, "#D98E32") + split(r, .3, .5, "#8A1F33", 45) + split(p, .3, .5, "#17505E", 45)
if "save" in sys.argv: save("t01-three-growths", S, "three inks crystallise one after the other, each through the gaps of the last; only the middle has all of them", T); sys.exit()
print(show("g8", S, T, boxes=[(330, 200, 60, 45), (120, 270, 60, 45), (200, 100, 60, 45)]))
