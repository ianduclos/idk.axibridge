"b01. Mould on five papers. It starts from a few spores, creeps faster along damp edges, rests on dry days (a ring), stops where the paper is dry, dies in its oldest middle, and gets from one paper to the next only where they touch."
from r19_cover_forms import *
from r18_cover_10 import grow
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt, label
def a(size=(420, 594), PENS=(("#E2DDC6", 1.5), ("#B9B1CF", 1.), ("#86A595", .7), ("#4B6A72", .4)), stop=118., sd=5, only=False):
    P = G["m2"][1]; M = Mat(size, 10.); own = np.zeros(M.x.shape, int)
    for q, g in enumerate(P): shapely.prepare(g); own = np.where(shapely.contains_xy(g, M.x, M.y) & (own == 0), q + 1, own)
    on = (own > 0) & (M.on > 0); de = np.min([np.where(own == q + 1, _edt(own == q + 1) * H, 1e3) for q in range(len(P))], 0); de = np.where(on, de, 0)
    wet = M.fract(150, sd, 2); wet = (wet - wet[own > 0].mean()) / wet[own > 0].std(); lobes = M.fract(17, sd + 3, 3); v = .85 * np.exp(.5 * wet + .42 * lobes + .95 * np.exp(-(de / 7) ** 2)); dry = sig((wet + .25 * M.fract(40, sd + 9, 3) + 1.05) / .1); v = np.where(_edt(own == 0) * H < 2.6, v * (.12 + .88 * dry), .004)
    r = np.random.default_rng(sd); seeds = [(150, 150, 0), (322, 236, 26), (376, 420, 8), (112, 380, 44), (86, 528, 20)]
    j, i = np.nonzero(on & (de > 3) & (dry > .5)); k = r.permutation(len(j))[:46]; seeds += [(i[q] * H, j[q] * H, stop - 3 - 24 * r.random() ** 2.2) for q in k]
    t, c = grow(M, seeds, v); t = np.where(own > 0, t, 999); age = stop - t                                          # how long it has been here
    if only: return t, own, M
    gy, gx = np.gradient(gaussian_filter(np.minimum(t, stop + 60), 2)); out = np.arctan2(gy, gx); fine = M.fract(4.5, 31, 3); mid = M.fract(26, 33, 3); big = M.fract(90, 35, 2); inn = sig(age / 1.4)
    e_ = np.zeros(on.shape, bool); e_[:, 1:] |= c[:, 1:] != c[:, :-1]; e_[1:] |= c[1:] != c[:-1]; seam = np.exp(-(_edt(~e_) * H / 1.5) ** 2) * inn * sig((age - 6) / 2)
    days = ((22, 2.4, .9), (46, 1.5, .55), (71, 3.2, 1.), (95, 1.6, .5)); ring = sum(w_ * np.exp(-((t - d + 1.6 * mid) / s) ** 2) for d, s, w_ in days) * inn; rest = sum(w_ * np.exp(-((t - d - 6 + 1.6 * mid) / 4.5) ** 2) for d, s, w_ in days) * inn
    halo = np.exp(-((age + 7 + 2 * mid) / 7) ** 2) * (1 - inn); bare = np.exp(-((age + 1.5) / 1.6) ** 2) ; dead = sig((age - 88 - 12 * mid) / 6); rim = np.exp(-((age - 2.5) / 2.4) ** 2)
    x = [(.46 + .17 * big + .1 * mid) * (1 - .3 * dead) + .32 * halo - .5 * bare,
         inn * (.26 + .6 * np.exp(-((age - 12) / 17) ** 2) + .22 * rest) * (1 + .16 * mid) * (1 - .55 * dead) + .16 * halo * sig(mid),
         inn * (1.0 * sig((age - 20 - 9 * mid) / 11) * (1 - .8 * dead) * (1 - .5 * np.clip(rest, 0, 1)) + .1) * np.clip(.86 + .42 * fine, 0, 1.5) + .25 * ring,
         .8 * ring * np.clip(.75 + .4 * mid, 0, 1.4) + .5 * seam + .42 * rim * np.clip(.4 + .6 * mid, 0, 1.2) + .5 * inn * sig((fine + .5 * mid - 1.0) / .25) * sig((age - 16) / 8) * (1 - .6 * dead) + .55 * np.exp(-(de / 1.5) ** 2) * inn * sig((age - 10) / 6)]
    an = out + .5 * M.fract(12, 41, 2) * (1 - np.clip(ring + rim, 0, 1)) + np.pi / 2 * np.clip(ring + seam, 0, 1); base = .5 + .5 * M.fract(120, 8, 2) + A([0, .3, 1.7, -.4, 1.1, .8])[own]; gy, gx = np.gradient(gaussian_filter(np.where(own > 0, np.minimum(_edt(own > 0) * H, 30), 0), 1.5)); rimm = np.arctan2(gy, gx) + np.pi / 2; big_ = _gf0(sig((age - 6) / 6), 8); an0 = base; an0 = np.where(de < 2.2, rimm, an0); an = np.where((de < 1.4), rimm, an); x[0] = np.maximum(x[0], np.where(de < 4, .55, .36) * (own > 0)); S = []
    for i, ((c_, w), lg, tr) in enumerate(zip(PENS, ((4, 22), (1.6, 7), (.9, 3.6), (.5, 2.2)), (.22, .6, .8, .8))):
        y = np.where(on & (de > .52 * w + .3), x[i] * (1., .7, .66, .46)[i], 0).clip(0, 1.1); S += lay(np.where(y > .07, y, 0) * M.on, an0 if i == 0 else an, w, c_, (420000, 700000, 1200000, 1500000)[i], lg, tr, 3 + i, thr=(.3, .22, .2, .2)[i], clear=.25 if i < 3 else .1)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__":
    if "forms" in sys.argv:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        f, ax = plt.subplots(1, 4, figsize=(22, 8))
        for q, x in enumerate(ax): t, o, M = a(sd=5 + 20 * q, only=True); x.imshow(np.where(o > 0, np.minimum(t, 125), np.nan)[::2, ::2], cmap="prism"); x.set_title(5 + 20 * q)
        f.tight_layout(); f.savefig(L18.OUT / T9 / "work/1-growth.png", dpi=60)
    if "a" in sys.argv: S, z = a(sd=int(sys.argv[-1])); look9("1a", S, z, [(110, 110), (190, 220)])
    if "keep" in sys.argv: S, z = a(sd=45); L18.save("b01-damp", S, "Mould on five papers. It started from a few spores, crept faster along the damp edges, rested on dry days and left a ring each time, stopped where the paper was dry and died in its oldest middle. The smallest paper is overgrown, its neighbour has one spot.", T9, z)
