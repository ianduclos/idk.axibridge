"A sheet broke, its pieces drifted, and crystals filled the gaps from the broken edges inward."
from r18_cover_14 import *
from r17_cover_crack import film
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
def drift(seed, n=6, spread=.24, turn=.13):
    c, l, st = film(seed, n=n); r = np.random.default_rng(seed); W = rect(0, 0, 594, 420); P = [g for g in c if g.intersection(W).area > 2500]; o = A([r.uniform(200, 400), r.uniform(140, 280)]); out = []
    for g in P: m = A(g.centroid.coords[0]); t = r.normal(0, turn); out.append((AFF.rotate(AFF.translate(g, *((m - o) * spread + r.normal(0, 7, 2))), np.degrees(t), origin=tuple(m + (m - o) * spread)), t))
    return out
def a(seed, size=(594, 420), PENS=(("#D5D0C2", 1.5), ("#B79A55", 1.), ("#4F7F80", .7), ("#2C2F4E", .5)), deep=30., **k):
    P = drift(seed, **k); M = Mat(size, 10.); own = np.zeros(M.x.shape, int); tn = np.zeros(M.x.shape)
    for q, (g, t) in enumerate(P): shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y) & (own == 0); own = np.where(on, q + 1, own); tn = np.where(on, t, tn)
    gap = own == 0; d, (jn, in_) = _edt(gap, return_indices=True); d = d * H; near = own[jn, in_]; at_ = lambda F: F[jn, in_]; teeth = at_(M.fract(5, 3, 2)) * .5 + at_(M.fract(16, 4, 2)) * .5; de = d * (1 + .2 * teeth.clip(-2, 2)); di = _edt(~gap) * H
    edge = np.zeros(M.x.shape, bool); edge[:, 1:] |= near[:, 1:] != near[:, :-1]; edge[1:] |= near[1:] != near[:-1]; meet = _edt(~edge) * H; half = d + meet; f = np.clip(de / np.minimum(np.maximum(half, 2.), deep), 0, 1.4); gy, gx = np.gradient(_gf0(d, 1.2)); an = np.arctan2(gy, gx) + .22 * teeth.clip(-2, 2); big = M.fract(110, 7, 2); fine = M.fract(7, 8, 3)
    open_ = sig((deep * (1 + .1 * big + .12 * teeth) - de) / .8); ins = gap & (d > .3)
    x = [.62 + .3 * sig((f - .5) / .12), .95 * sig((f - .42 - .1 * big) / .1) * sig((1.02 - f) / .05) + .22 * fine * (f > .3), .95 * np.exp(-((f - .34 - .08 * big) / .2) ** 2) + .35 * sig(big - .4), 1.05 * np.exp(-(de / (3.4 + 1.6 * big.clip(-1, 1))) ** 2) + .55 * np.exp(-((f - .62) / .055) ** 2) * sig((half - 9) / 2) + .8 * np.exp(-(meet / .9) ** 2) * (d < deep)]
    worn = .5 * M.fract(90, 9, 4) + .34 * np.stack([M.noise(200, 40 + q, across=14, angle=1.1 + np.pi / 2 + (P[q - 1][1] if q else 0)) for q in range(len(P) + 1)])[own, np.arange(M.x.shape[0])[:, None], np.arange(M.x.shape[1])[None]]; old = [.62 * sig((worn - .1) / .5) * (di > 1.4), .0 * d, .0 * d, .0 * d]; old[0] = dith(old[0], M, 1.1 + np.pi / 2, 77); S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((8, 44), (8, 40), (6, 34), (4, 24)))):
        v = np.where(ins, x[i] * open_, old[i]).clip(0, 1.15); S += lay(np.where(v > .1, v, 0) * M.on, np.where(ins, an, 1.1 + tn + np.pi / 2 + .1 * big), w, c, 300000, lg, .07, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "forms" in sys.argv:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    f, ax = plt.subplots(3, 5, figsize=(22, 10))
    for j, x in enumerate(ax.flat):
        s_ = [3363, 11, 27, 48, 60, 77, 101, 134, 150, 178, 201, 222, 260, 303, 333][j]
        for g, t in drift(s_): 
            for e in shapely.get_parts(g.intersection(rect(9, 9, 585, 411))):
                if e.geom_type == "Polygon": x.fill(*shapely.get_coordinates(e.exterior).T, color="#444")
        x.set_xlim(0, 594); x.set_ylim(420, 0); x.set_aspect("equal"); x.set_title(s_)
    f.tight_layout(); f.savefig(".local/matter/out/r18-cover/work/drift.png", dpi=52)
if __name__ == "__main__" and "i" in sys.argv: n_ = sys.argv[-1]; S, z = a(int(n_)); look("21-" + n_, S, z, [(200, 130), (300, 220), (420, 200)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(150); L18.save("a16-healed", S, "A sheet broke and its pieces drifted apart; then crystals grew inward from every broken edge until they met, and where the gap was too wide they left it open. The pieces are almost bare, the colour is in what healed them.", T8, z)
