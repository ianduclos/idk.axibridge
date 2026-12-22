from r13_oehlen_polke_2 import *
from r13_oehlen_polke_1 import fm
def raster(img, W, H, P, rmin=.6, rmax=.47, gamma=.9):
    nx, ny = int(W / P), int(H / P); a = nd.zoom(nd.gaussian_filter(img, img.shape[0] / ny / 2.2), (ny / img.shape[0], nx / img.shape[1]), order=1)[:ny, :nx]; return np.maximum(rmin, np.sqrt(np.clip(1 - a, 0, 1)) ** gamma * rmax * P)
def round_(p, P): q = res(p, P / 14); return np.c_[nd.gaussian_filter1d(q[:, 0], 1.3, mode="nearest"), nd.gaussian_filter1d(q[:, 1], 1.3, mode="nearest")] if len(q) > 5 else q
def outside(p, R, P, o, gap=.2):
    "Cut the part of a journey that lies in its own first and last dot."
    return p
def filed(img, W, H, P, lane, ink, wd, wj, seed=0, take=None, dear=.35):
    R = raster(img, W, H, P); ny, nx = R.shape; o = ((W - nx * P) / 2, (H - ny * P) / 2); r = np.random.default_rng(seed)
    idx = [(j, i) for j in range(ny) for i in range(nx)]; idx.sort(key=lambda e: R[e]); idx = idx if take is None else take(idx)
    J, use, cap = streets(R, P, idx, lane, seed, dear, o); d = [dict(p=disc((o[0] + (i + .5) * P, o[1] + (j + .5) * P), R[j, i], wd, r.uniform(0, 6.28)), w=wd, c=INK) for j in range(ny) for i in range(nx)]
    print("dots", R.size, "journeys", len(J), "fullest street", max(u.max() for u in use), "over capacity", round(100 * float(sum((u > c + .5).sum() for u, c in zip(use, cap)) / sum(u.size for u in use)), 1), "%")
    return d + [dict(p=round_(p, P), w=wj, c=ink) for p in J]
def d01_filed():
    """A photograph as a raster of dots. One pen visits the dots in the order of their size, going only by the streets between them. Small dots leave wide streets, so the light part of the picture fills with traffic."""
    W, H = 700, 525; a = level(photo(RIV, 700, (.02, .05, .72, .95))); return filed(1 - a, W, H, 17.5, 1.2, RED, 1., .4), (W, H), (200, 120, 180, 130)
def traffic(img, W, H, P, lane, pens, seed=0, m=22, dear=.35, rmin=.6, rmax=.47, gamma=.9, key=None):
    "Only the journeys; the dots stay out. pens: [(share, colour, mm)] along the one line."
    R = raster(img, W - 2 * m, H - 2 * m, P, rmin, rmax, gamma); ny, nx = R.shape; o = ((W - nx * P) / 2, (H - ny * P) / 2); idx = sorted([(j, i) for j in range(ny) for i in range(nx)], key=key(R) if key else lambda e: R[e])
    J, use, cap = streets(R, P, idx, lane, seed, dear, o, True); print("dots", R.size, "fullest", max(u.max() for u in use), "over capacity %", round(100 * float(sum((u > c + .5).sum() for u, c in zip(use, cap)) / sum(u.size for u in use)), 1))
    q = round_(np.vstack(J), P); L = arc(q); s = []; a = 0.
    for sh, c, w in pens: b = a + sh * L[-1]; m = (L >= a) & (L <= b); s.append(dict(p=q[m], w=w, c=c)); a = b
    return s
def n04_streets():
    """The same filing order without the dots: one unbroken line goes from the smallest dot to the largest by the streets between them. The dots are only the places nobody went."""
    W, H = 720, 540; a = level(photo(RIV, 700, (.02, .05, .72, .95))); return traffic(1 - a, W, H, 30., 1.5, [(.4, YELLOW, .7), (.35, RED, .7), (.25, INK, .7)], gamma=1.3), (W, H), (200, 120, 180, 130)
def n05_streets_again():
    """The same with a bubble chamber plate and one black pen: a single line, never lifted."""
    W, H = 600, 600; a = level(photo("earth/bc-05/bc-05.jpg", 700)); return traffic(a, W, H, 24., 1.3, [(1., INK, .6)], gamma=1.4), (W, H), (200, 120, 180, 130)
def n06_cloth_pulled():
    """The cloth that traffic wove is laid on a copier and pulled while it is read."""
    s, (W, H), _ = n04_streets(); d1, d2, d3 = fm(24, H, 30, 26), fm(25, H, 45, 40), fm(26, H, .22, 60)
    return clip(copied(s, H, lambda y: (d2(y), d1(y), d3(y)), (W / 2, H / 2)), W, H, 6), (W, H), (200, 120, 180, 130)
def n07_held_too_long():
    """The same cloth. The hand holds still, then drags along with the bar for a while (one row is read for a long time), then lets go."""
    s, (W, H), _ = n04_streets()
    def mv(y):
        a = ease((y - 150) / 40) * 0; k = np.clip(y - 170, 0, 110) * .93 + np.clip(y - 400, 0, 60) * .95; return 60 * np.sin(np.clip(y - 170, 0, 110) / 17) * ease((y - 170) / 30) * ease((280 - y) / 30) + 40 * ease((y - 400) / 60), k - 165 * ease((y - 285) / 60) * 0, .0 * y
    return clip(copied(s, H, mv, (W / 2, H / 2)), W, H, 6), (W, H), (200, 120, 180, 130)
if __name__ == "__main__": run(globals())
