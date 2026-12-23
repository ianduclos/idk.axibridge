from r17_free_grow import *
from scipy.ndimage import gaussian_filter
T = "r17-free"; rng = np.random.default_rng(12); G = Ground(); full = shapely.box(13, 13, 581, 407); only(G, full)
def field(seed, blur, G=G): z = gaussian_filter(np.random.default_rng(seed).normal(size=(G.FH, G.FW)), blur / G.FC); return (z - z.min()) / np.ptp(z)
def crop_(n, area, rng, k=(4, 16), t=(0, 130), early=3):
    "A few grains start early and get large, most come late and stay small."
    a, g1, m = nuclei(area, early, rng, k=k[1], t0=0, t1=8); b, g2, m = nuclei(area, n - early, rng, k=k[0], t0=t[0] + 15, t1=t[1], first=m); return np.vstack([a, b]), np.r_[g1, g2], rng.lognormal(.15, .32, m).clip(.75, 2.2)
f1, f2 = field(3, 60), field(8, 70); X = G.xy[..., 0] / 594; Y_ = G.xy[..., 1] / 420
L1 = shapely.box(13, 13, 581, 407); s, ga, gs = crop_(46, L1, rng); y = G.grow(s, sep=.95, wav=.008, br=.22, spread=.10, life=600, gs=gs, ga=ga, steer=.3, seed=1, least=2.5, ink=.8); print("ochre", len(y), metres(y))
s, ga, gs = crop_(26, shapely.box(13, 13, 250, 407), rng, early=4); r = G.grow(s, sep=.7, wav=.008, br=.22, spread=.10, life=500, gs=gs, ga=ga, steer=.3, seed=2, through=.992, least=2.5, ink=1.); print("ox", len(r), metres(r))
s, ga, gs = crop_(24, shapely.box(360, 13, 581, 407), rng, early=4); p = G.grow(s, sep=.7, wav=.008, br=.22, spread=.10, life=500, gs=gs, ga=ga, steer=.3, seed=3, through=.99, least=2.5); print("petrol", len(p), metres(p))
S = ink(y, .5, "#D98E32") + split(r, .3, .5, "#8A1F33", 45) + split(p, .3, .5, "#17505E", 45)
print(show("g6", S, T, boxes=[(270, 200, 60, 45), (70, 160, 60, 45), (440, 280, 60, 45)]))
