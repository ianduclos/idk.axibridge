from r17_free_grow import *
T = "r17-free"; rng = np.random.default_rng(6); G = Ground(); full = shapely.box(12, 12, 582, 408)
A1 = np.vstack([arc((40, 330), (330, 34), 80), arc((330, 34), (372, 150), 6)]); B1 = np.vstack([arc((566, 90), (540, 322), 16), arc((540, 322), (206, 396), 34)])
body_ = shapely.Polygon(np.vstack([A1, arc((372, 150), (566, 90), -20), B1, arc((206, 396), (40, 330), 10)])).buffer(0)
slit = shapely.Polygon([(92, 146), (110, 128), (276, 232)])
only(G, body_.difference(slit)); fa = far(np.vstack([A1])); fb = far(B1); near = lambda q: np.minimum(fa(q), fb(q))
s1, g1, n = grains(A1, 7, .55, 1, rng, tilt=.55); s2, g2, n = grains(B1, 7, .55, 1, rng, tilt=.55, first=n); gs = rng.uniform(.8, 1.9, n)
m = G.grow(np.vstack([s1, s2]), sep=lambda q: .42 + near(q) * .002, wav=.006, br=.45, spread=.10, life=900, gs=gs, ga=np.r_[g1, g2], steer=.25, seed=2); print(len(m), metres(m))
S = split(m, .3, .5, "#1B2A33", 45); print(show("g5", S, T, boxes=[(270, 200, 60, 45), (110, 160, 60, 45), (440, 280, 60, 45)]))
