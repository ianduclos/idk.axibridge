"Cloth under the same tension: warp and weft as they lie after the pull. Twill (two over, two under), dyed threads that have slipped, snapped where stretched too far."
from r17_skin_hide import *
from r17_skin_t4 import hide_of
import sys
def runs(m): e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return zip(e[::2], e[1::2])
def cloth(h, pitch, seed, pens_a, pens_b, fine, dye_a, dye_b, snap=.90, tooth=.30, least=.62, w=.7, rot=.35, where=None, frail=None, pstray=.8, Lh=15., fall=0., wob=0.):
    "pitch in mm of the uncut cloth. dye_*(X, Y) -> index map 0..n-1 (float); every thread reads it a little higher or lower."
    g = np.random.default_rng(seed); lo, hi = h.X.min(0), h.X.max(0); c0 = (lo + hi) / 2; R = np.hypot(*(hi - lo)) / 2; ro = A([[np.cos(rot), -np.sin(rot)], [np.sin(rot), np.cos(rot)]]); n = int(R / pitch); t = np.arange(-R, R, pitch / 4); k = np.arange(-n, n + 1); S, loose = [], []; val = {}
    for ax in (0, 1):
        U, V = np.meshgrid(k * pitch, t, indexing="ij"); q = (np.stack([U, V], -1) if ax == 0 else np.stack([V, U], -1)).reshape(-1, 2) @ ro.T + c0; x = h.map(q).reshape(len(k), len(t), 2); x = x + (0 if not wob else wob * np.stack([gaussian_filter1d(g.normal(size=x.shape[:2]), 5, axis=1), gaussian_filter1d(g.normal(size=x.shape[:2]), 5, axis=1)], -1) * 3.); val[ax] = (x, q.reshape(len(k), len(t), 2))
    st = {ax: np.hypot(*np.moveaxis(np.gradient(val[ax][0], axis=1), -1, 0)) / (pitch / 4) for ax in (0, 1)}; lim = {ax: np.nanquantile(st[ax], snap) for ax in st}
    for ax in (0, 1):
        x, q = val[ax]; gap = np.hypot(*np.moveaxis(np.gradient(x, axis=0), -1, 0)); cr = t / pitch
        for i in range(len(k)):
            ok = ~np.isnan(x[i, :, 0])
            if ok.sum() < 6: continue
            fr = 1. if frail is None else at(frail, *np.nan_to_num(x[i]).T); br = (st[ax][i] * fr > lim[ax] * np.exp(.35 * gaussian_filter1d(g.normal(size=len(t)), 16) * 5 + .10 * g.normal())) & ok; rank = 0 if k[i] % 2 else (1 if k[i] % 4 else 2); thin = (gap[i] * (1 if rank == 0 else 2 if rank == 1 else 4) < least); f = np.floor(cr + .5).astype(int); under = ((f + k[i] * (1 if ax == 0 else 1) + (0 if ax == 0 else 2)) % 4 < 2); near = under & (np.abs((cr + .5) % 1 - .5) < tooth + .22 * 0); near |= under & (gap[i] > 0) & False
            pens, d = (pens_a, dye_a) if ax == 0 else (pens_b, dye_b); X, Y = q[i, :, 0], q[i, :, 1]; ix = np.clip(np.round(d(X, Y) + g.normal() * .28), 0, len(pens) - 1).astype(int); keep = ok & ~br & ~thin & ~near
            if where is not None: xx = np.nan_to_num(x[i]); mk = at(where, xx[:, 0], xx[:, 1]) > .5 + .28 * g.normal(); keep &= mk; br &= mk
            for a, b in runs(keep):
                for a2, b2 in ((a + r0, a + r1) for r0, r1 in _same(ix[a:b])):
                    if b2 - a2 >= 2: S.append(line(x[i, a2:min(b2 + 1, b)] if b2 + 1 <= b else x[i, a2:b2], w, pens[ix[a2]], .02))
            for a, b in runs(br):
                for e, sg in ((a - 1, 1), (b, -1)):
                    if 0 <= e < len(t) and ok[e] and 0 <= e - 3 * sg < len(t) and ok[e - 3 * sg] and g.random() < pstray: v = x[i, e] - x[i, e - 3 * sg]; loose.append((x[i, e], np.arctan2(v[1], v[0]), ax, ix[e]))
    for p, a, ax, j in loose:
        L_ = g.uniform(3, Lh); s = np.arange(0, L_, .5); th = a + np.cumsum(g.normal() * .10 + .05 * gaussian_filter1d(g.normal(size=len(s)), 6) * 6) * .5 * (1 + s / L_); th = th if not fall else np.arctan2(np.sin(th) * (1 - w_(s, fall)) + w_(s, fall), np.cos(th) * (1 - w_(s, fall))); S.append(line(p + np.c_[np.cumsum(np.cos(th)), np.cumsum(np.sin(th))] * .5, *(fine if g.random() < .45 else (w, (pens_a if ax == 0 else pens_b)[j])), .02))
    print("loose ends", len(loose)); return S
w_ = lambda s, fall: ease(np.clip(s / fall, 0, 1))
def _same(v): c = np.flatnonzero(np.diff(v)) + 1; e = np.r_[0, c, len(v)]; return zip(e[:-1], e[1:])
def a(seed=208, turn=0, box=(26, 40, 540, 340)):
    h = hide_of(seed, turn, box); n = cloud((700, 900), 45, 5, 2); lo = h.X.min(0); N = lambda X, Y: at(n, X - lo[0], Y - lo[1]); c = A(h.scrap.centroid.coords[0]); d = h.X.max(0) - lo
    da = lambda X, Y: 1. + 2.2 * (X - c[0]) / d[0] + .9 * N(X, Y); db = lambda X, Y: 1. - 2. * (Y - c[1]) / d[1] + .9 * N(Y, X)
    k = np.sqrt(np.median(np.abs(np.linalg.det((np.stack([h.x[h.T[:, 1]] - h.x[h.T[:, 0]], h.x[h.T[:, 2]] - h.x[h.T[:, 0]]], -1)) @ np.linalg.inv(np.stack([h.X[h.T[:, 1]] - h.X[h.T[:, 0]], h.X[h.T[:, 2]] - h.X[h.T[:, 0]]], -1)))))); S = cloth(h, 1.45 / k, 3, ("#A8323F", "#C9713A", "#4A1626"), ("#2F7364", "#5C5F8E", "#12322F"), (.3, "#2A1218"), da, db)
    return L.crop(S, (9, 9, 576, 402)), [(380, 80), (420, 200), (200, 150)]
def b(seed=202, box=(22, 26, 550, 368), only=None):
    import r17_skin_t4 as Q
    h = hide_of(seed, 0, box); f = Field(); x, y = f.x, f.y; g = h.shape(); print("bounds", [round(v) for v in g.bounds], round(g.area)); n, n2 = cloud(f.shape, 60, 7, 3), cloud(f.shape, 13, 8, 2); front = (x - 292 - .30 * (y - 220)) / 60 + .75 * n + .28 * n2; worn = ease(np.clip(.5 - front, 0, 1)); pile = 1 - worn
    pk = h.x[[i for i in h.fix]]; print(pk.round()[::4].tolist()); pens = ([("#DDBB66", 1.5), ("#9DA9CC", 1.5)], [("#355C9C", .5), ("#8B3354", .5), ("#B5652B", .5)], [("#17203F", .3), ("#3A1230", .3)]); return h, f, n, n2, worn, pile, pens
def c():
    import r17_skin_t4 as Q
    h, f, n, n2, worn, pile, pens = b(); x, y = f.x, f.y; pk = A(PK); felt = np.exp(-(np.hypot((x - pk[0]) / 70, (y - pk[1]) / 60) + .25 * n).clip(0) ** 1.7); calm = ease(np.clip((pile - .15) * 1.4, 0, 1)) * (1 - felt) * ease(np.clip(.75 - (y - 130) / 190 - .3 * n, 0, 1)); e = lambda m: [ease(np.clip(.55 + (y - 215) / 190 + .45 * n, 0, 1)), ease(np.clip(.45 - (y - 215) / 190 - .45 * n, 0, 1)), .85 * np.exp(-((pile - .45) / .28) ** 2)]
    h2 = h; S, g, m = Q.hairy2(h2, f, e, 77, -.6, calm, felt, pens=(pens[0], pens[1], pens[2]), pins=[], comb=.026, amount=pile ** 1.3)
    J = m["J"][m["on"]]; k = np.sqrt(np.median(J)); W = cloth(h, 1.25 / k, 5, ("#B5652B",), ("#DDBB66", "#8B3354"), (.3, "#3A1230"), lambda X, Y: 0 * X, lambda X, Y: .15 + .35 * (np.sin(X / 9.) > .2), snap=.965, w=.5, least=.55, rot=.22, where=(worn > .12) * 1., frail=.72 + .55 * worn * ease(np.clip((250 - x) / 220, 0, 1)), Lh=26., pstray=.7)
    return L.crop(S + W, (9, 9, 576, 402)), [(250, 170), (120, 230), (420, 150)]
PK = (538., 348.)
def d(seed=202, box=(40, 14, 340, 562), sz=(420, 594), save=False):
    import r17_skin_t4 as Q
    h = hide_of(seed, 109, box); f = Field(sz); x, y = f.x, f.y; g = h.shape(); v = list(h.fix); xs = h.x[v]; pk = xs[np.argmin([np.sort(np.hypot(*(xs - p).T))[5] for p in xs])]; print("bounds", [round(b) for b in g.bounds], round(g.area), "pucker", pk.round()); n, n2 = cloud(f.shape, 55, 17, 3), cloud(f.shape, 12, 18, 2); top, bot = g.bounds[1], g.bounds[3]; q = (y - top) / (bot - top)
    front = (q - .47) / .15 + .55 * n + .30 * n2 + .0035 * (x - 210); worn = ease(np.clip(.5 - .5 * front, 0, 1)); pile = 1 - worn; felt = np.exp(-(np.hypot((x - pk[0]) / 80, (y - pk[1]) / 62) + .25 * n).clip(0) ** 1.7); calm = ease(np.clip((pile - .2) * 1.3, 0, 1)) * (1 - felt) * ease(np.clip(.62 + (x - 210) / 170 + .35 * n, 0, 1))
    pens = ([("#C9A08A", 1.5), ("#97A0B0", 1.5)], [("#34507A", .5), ("#7E2E4C", .5), ("#B0602C", .5)], [("#141C36", .3), ("#37112C", .3)]); e = lambda m: [ease(np.clip(.5 - (x - 215) / 210 + .5 * n, 0, 1)), ease(np.clip(.5 + (x - 215) / 210 - .5 * n, 0, 1)), 1.1 * np.exp(-((pile - .35) / .3) ** 2)]
    pens = (pens[0], [pens[1][1], pens[1][0], pens[1][2]], [pens[2][1], pens[2][0]])
    S, _, m = Q.hairy2(h, f, e, 77, 2.4, calm, felt, pens=pens, comb=.03, amount=pile ** 1.15 * (1 + .25 * pile), k=(1.3, .8, .34)); k = np.sqrt(np.median(m["J"][m["on"]]))
    W = cloth(h, 1.2 / k, 5, ("#B0602C",), ("#DDBB66", "#7E2E4C"), (.3, "#37112C"), lambda X, Y: 0 * X, lambda X, Y: .12 + .38 * (cloud((1, 4000), 5, 9)[0][np.round((Y - h.X[:, 1].min()) * 6).astype(int).clip(0, 3999)] > .45), snap=.955, w=.5, least=.52, rot=.22, where=(worn > .10) * 1., frail=.70 + .62 * worn * np.clip(1.15 - 1.6 * q, 0, 1) + .22 * n2 * worn, Lh=44., pstray=.75, fall=9., wob=.13)
    return L.crop(S + W, (9, 9, sz[0] - 18, sz[1] - 18)), [(180, 170), (170, 290), (int(min(350, max(12, pk[0] - 30))), int(min(530, pk[1] - 25)))], sz
def e(seed=202, box=(24, 22, 546, 376), sz=(594, 420), deg=158):
    import r17_skin_t4 as Q
    h = hide_of(seed, deg, box); f = Field(sz); x, y = f.x, f.y; g = h.shape(); v = list(h.fix); xs = h.x[v]; pk = xs[np.argmin([np.sort(np.hypot(*(xs - p).T))[5] for p in xs])]; print("bounds", [round(b) for b in g.bounds], round(g.area), "pucker", pk.round()); n, n2 = cloud(f.shape, 55, 17, 3), cloud(f.shape, 12, 18, 2); tip = h.x[np.argmax(h.x[:, 0] - .8 * h.x[:, 1])]; far = np.hypot(*(h.x - tip).T).max(); q = np.hypot(x - tip[0], y - tip[1]) / far; print('tip', tip.round(), round(far)); ax = A([pk[0] - tip[0], pk[1] - tip[1]]); across = ((x - tip[0]) * -ax[1] + (y - tip[1]) * ax[0]) / np.hypot(*ax)
    front = (q - .47) / .15 + .55 * n + .30 * n2 + .002 * across; worn = ease(np.clip(.5 - .5 * front, 0, 1)); pile = 1 - worn; felt = np.exp(-(np.hypot((x - pk[0]) / 80, (y - pk[1]) / 62) + .25 * n).clip(0) ** 1.7); calm = ease(np.clip((pile - .2) * 1.3, 0, 1)) * (1 - felt) * ease(np.clip(.62 + across / 190 + .35 * n, 0, 1))
    pens = ([("#C9A08A", 1.5), ("#97A0B0", 1.5)], [("#34507A", .5), ("#7E2E4C", .5), ("#B0602C", .5)], [("#141C36", .3), ("#37112C", .3)]); e = lambda m: [ease(np.clip(.5 - across / 200 + .5 * n, 0, 1)), ease(np.clip(.5 + across / 200 - .5 * n, 0, 1)), 1.1 * np.exp(-((pile - .35) / .3) ** 2)]
    pens = (pens[0], [pens[1][1], pens[1][0], pens[1][2]], [pens[2][1], pens[2][0]])
    S, _, m = Q.hairy2(h, f, e, 77, 2.4, calm, felt, pens=pens, comb=.03, amount=pile ** 1.15 * (1 + .25 * pile), k=(1.5, .8, .32)); k = np.sqrt(np.median(m["J"][m["on"]]))
    W = cloth(h, 1.2 / k, 5, ("#B0602C",), ("#DDBB66", "#7E2E4C"), (.3, "#37112C"), lambda X, Y: 0 * X, lambda X, Y: .12 + .38 * (cloud((1, 4000), 5, 9)[0][np.round((Y - h.X[:, 1].min()) * 6).astype(int).clip(0, 3999)] > .45), snap=.955, w=.5, least=.52, rot=.22, where=(worn > .10) * 1., frail=.70 + .62 * worn * np.clip(1.15 - 1.6 * q, 0, 1) + .22 * n2 * worn, Lh=44., pstray=.36, fall=5., wob=.13)
    return L.crop(S + W, (9, 9, sz[0] - 18, sz[1] - 18)), [(int(tip[0] - 150), int(tip[1] + 50)), (250, 180), (int(min(520, max(12, pk[0] - 30))), int(min(360, max(12, pk[1] - 25))))], sz
def g_(seed=202, box=(24, 22, 546, 376), sz=(594, 420), deg=158):
    import r17_skin_t4 as Q
    h = hide_of(seed, deg, box); f = Field(sz); x, y = f.x, f.y; g = h.shape(); v = list(h.fix); xs = h.x[v]; pk = xs[np.argmin([np.sort(np.hypot(*(xs - p).T))[5] for p in xs])]; print("bounds", [round(b) for b in g.bounds], round(g.area), "pucker", pk.round()); n, n2 = cloud(f.shape, 55, 17, 3), cloud(f.shape, 12, 18, 2); tip = h.x[np.argmax(h.x[:, 0] - .8 * h.x[:, 1])]; far = np.hypot(*(h.x - tip).T).max(); q = np.hypot(x - tip[0], y - tip[1]) / far; print('tip', tip.round(), round(far)); ax = A([pk[0] - tip[0], pk[1] - tip[1]]); across = -((x - tip[0]) * -ax[1] + (y - tip[1]) * ax[0]) / np.hypot(*ax)
    front = (q - .47) / .15 + .55 * n + .30 * n2 + .002 * across; worn = ease(np.clip(.5 - .5 * front, 0, 1)); pile = 1 - worn; felt = np.exp(-(np.hypot((x - pk[0]) / 80, (y - pk[1]) / 62) + .25 * n).clip(0) ** 1.7); calm = ease(np.clip((pile - .2) * 1.3, 0, 1)) * (1 - felt) * ease(np.clip(.78 + across / 210 + .35 * n, 0, 1))
    pens = ([("#C9A08A", 1.5), ("#97A0B0", 1.5)], [("#34507A", .5), ("#7E2E4C", .5), ("#B0602C", .5)], [("#141C36", .3), ("#37112C", .3)]); e = lambda m: [ease(np.clip(.42 - across / 170 + .5 * n, 0, 1)), ease(np.clip(.58 + across / 170 - .5 * n, 0, 1)), 1.1 * np.exp(-((pile - .35) / .3) ** 2)]
    pens = (pens[0], [pens[1][1], pens[1][0], pens[1][2]], [pens[2][1], pens[2][0]])
    S, _, m = Q.hairy2(h, f, e, 77, 2.4, calm, felt, pens=pens, comb=.021, amount=pile ** 1.15 * (1 + .25 * pile), k=(1.08, .46, .2)); k = np.sqrt(np.median(m["J"][m["on"]]))
    W = cloth(h, 1.2 / k, 5, ("#B0602C",), ("#DDBB66", "#7E2E4C"), (.3, "#37112C"), lambda X, Y: 0 * X, lambda X, Y: .12 + .38 * (cloud((1, 4000), 5, 9)[0][np.round((Y - h.X[:, 1].min()) * 6).astype(int).clip(0, 3999)] > .45), snap=.955, w=.5, least=.52, rot=.22, where=(worn > .10) * 1., frail=.70 + .62 * worn * np.clip(1.15 - 1.6 * q, 0, 1) + .22 * n2 * worn, Lh=44., pstray=.36, fall=5., wob=.13)
    return L.crop(S + W, (9, 9, sz[0] - 18, sz[1] - 18)), [(int(tip[0] - 150), int(tip[1] + 50)), (250, 180), (int(min(520, max(12, pk[0] - 30))), int(min(360, max(12, pk[1] - 25))))], sz
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(crops("t5-" + n, r[0], r[2] if len(r) > 2 else L.A2, r[1]))
