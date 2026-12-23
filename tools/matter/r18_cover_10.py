"Six crystals grow in a cooling film until they meet or the cold gives out."
from r18_cover_5 import *
from scipy.ndimage import distance_transform_edt as _edt, gaussian_filter as _gf0, label
from scipy.sparse.csgraph import dijkstra
from math import gcd
def grow(M, seeds, speed, h=2.):
    "Arrival time and owner on a coarse grid; seeds = (x, y, start)."
    k = int(h / H); v = speed[k // 2::k, k // 2::k]; J, I = v.shape; idx = np.arange(J * I).reshape(J, I); r, c, w = [], [], []
    for dj in range(0, 5):
        for di in range(-4, 5):
            if (dj == 0 and di <= 0) or gcd(dj, abs(di)) != 1: continue
            a = idx[:J - dj, max(0, -di):I - max(0, di)]; b = idx[dj:, max(0, di):I + min(0, di)]; r.append(a.ravel()); c.append(b.ravel()); w.append(h * np.hypot(dj, di) * .5 * (1 / v.ravel()[a.ravel()] + 1 / v.ravel()[b.ravel()]))
    n = J * I; s = [idx[min(int(y / h), J - 1), min(int(x / h), I - 1)] for x, y, _ in seeds]; r.append(np.full(len(s), n)); c.append(A(s)); w.append(A([t + 1e-3 for *_, t in seeds])); G = sp.csr_matrix((np.concatenate(w), (np.concatenate(r), np.concatenate(c))), (n + 1, n + 1)); T, pre = dijkstra(G, directed=False, indices=n, return_predecessors=True); T = T[:n]; own = np.full(n + 1, -1); own[s] = np.arange(len(s))
    for q in np.argsort(T): own[q] = own[q] if own[q] >= 0 else own[pre[q]]
    T, own = T.reshape(J, I), own[:n].reshape(J, I); up = lambda F, o: map_coordinates(F, [M.y / h - .5, M.x / h - .5], order=o, mode="nearest"); sm = np.stack([up(_gf0((own == q).astype(float), .9), 1) for q in range(len(s))]); return up(_gf0(T, .6), 1), sm.argmax(0)
def a(size=(594, 420), PENS=(("#D6C3A0", 1.5), ("#8C9FA8", 1.), ("#96505A", .7), ("#2C3F5C", .5)), sd=4, seeds=((4, 70, 0), (4, 236, 40), (120, 416, 10), (330, 416, 70), (300, 4, 90), (590, 330, 60)), stop=300, only=False):
    M = Mat(size, 10.); v = np.exp(.62 * M.fract(150, sd, 2) + .5 * M.noise(190, sd + 1, across=34, angle=-.45)); T, own = grow(M, seeds, v); on = (T < stop + 10 * M.fract(60, sd + 5, 3)); de = np.zeros(T.shape); ang = np.zeros(T.shape); tw = np.zeros(T.shape); keep = np.zeros(T.shape, bool)
    for q in range(len(seeds)):
        m = on & (own == q); lb, n = label(m); m = lb == np.bincount(lb.ravel())[1:].argmax() + 1 if n else m; d = _edt(m) * H; keep |= m & (d > .7); de = np.where(m, d, de); gy, gx = np.gradient(gaussian_filter(np.where(own == q, T, T.max()), 2.5)); x, y = M.x - seeds[q][0], M.y - seeds[q][1]; an = np.arctan2(gy, gx); ang = np.where(m, an, ang); tw = np.where(m, np.arctan2(y, x) + .5 * q, tw)
    if only: return keep, own, T
    age_ = np.clip(T / stop, 0, 1); slow = .5 + .5 * np.sin(2 * (ang + A([.2, 1.5, .9, 2.2, .1, 1.2])[own % 6]) + .16 * M.fract(30, sd + 7, 3) + 1.1 * age_); fib = M.fract(3, 71, 2); age = np.clip(T / stop, 0, 1); rings = sum(np.exp(-((T - t0 * stop + 3 * M.fract(18, sd + 9, 3)) / w0) ** 2) * a_ for t0, w0, a_ in ((.5, 9., .75), (.63, 2.2, .5), (.87, 16., .85))); seam = np.exp(-(de / 2.2) ** 2) * (T < stop * .93)
    am = [.7 + .12 * M.fract(50, 21, 3) - .25 * rings, .95 * slow ** 1.2 * (.85 + .13 * M.fract(22, 23, 3)) * (1 - .3 * age), 1.05 * (1 - slow) ** 1.3 * (.85 + .16 * M.fract(16, 25, 3)) * (.5 + .6 * age), .85 * rings * (.85 + .3 * M.fract(40, 27, 3)) + .35 * seam ]
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((20, 130), (16, 100), (12, 80), (7, 44)))): S += lay(np.where(keep & (de > .52 * w + .25), am[i].clip(0, 1.3), 0) * M.on, ang, w, c, 260000, lg, (.05, .07, .1, .16)[i], 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: n_ = sys.argv[-1]; S, z = a(sd=int(n_)); look("10-" + n_, S, z, [(100, 60), (290, 200), (420, 170)])
if __name__ == "__main__" and "forms" in sys.argv:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    f, ax = plt.subplots(3, 4, figsize=(20, 11)); M = Mat((594, 420), 10.)
    for k, x in enumerate(ax.flat): K, o, T = a(sd=11 + 10 * k, only=True); x.imshow(np.where(K, o + 1, 0)[::3, ::3], cmap="tab10", vmin=0, vmax=9); x.set_title(11 + 10 * k); x.axis("off")
    f.tight_layout(); f.savefig(".local/matter/out/r18-cover/work/grains.png", dpi=60)
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(sd=71); L18.save("a09-until-they-met", S, "Six crystals grew from the rim of a cooling film. Where two met, both stopped; elsewhere the cold gave out. The colour comes only from the direction of the fibres, the dark bands are moments when growth slowed.", T8, z)
