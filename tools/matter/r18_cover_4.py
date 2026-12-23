"One sheet, painted with long sweeps, then folded. Every panel is the same painting, turned over and turned round."
from r18_cover_3 import *
from shapely import affinity as AFF
from scipy.ndimage import distance_transform_edt as _edt
def fold(L_, p, ang, side):
    "Fold everything on one side of a line over to the other. A layer: (area as it lies, M, t, face up?), bottom first."
    u = A([np.cos(ang), np.sin(ang)]); n = A([-u[1], u[0]]) * side; far = 3000; H1 = Polygon([p - u * far, p + u * far, p + u * far + n * far, p - u * far + n * far]); R = 2 * np.outer(u, u) - np.eye(2); t = A(p) - R @ A(p); stay, move = [], []
    for g, M, q, f in L_:
        a, b = g.difference(H1), g.intersection(H1)
        for e in shapely.get_parts(a):
            if e.area > 30: stay.append((e, M, q, f))
        for e in shapely.get_parts(b):
            if e.area > 30: move.append((AFF.affine_transform(e, [*R.ravel(), *t]).buffer(0), R @ M, R @ q + t, not f))
    return stay + move[::-1]
def seen(L_):
    out = []; up = Polygon()
    for k, (g, M, t, f) in enumerate(L_[::-1]):
        v = g.difference(up.buffer(.05)); out += [(e, M, t, f, len(L_) - 1 - k) for e in shapely.get_parts(v) if e.geom_type == "Polygon" and e.area > 25]; up = up.union(g)
    return out, up
def make(seed, W=594, Hh=420):
    r = np.random.default_rng(seed); g = thing(int(r.choice([687, 529, 683, 583, 556, 717])), r.uniform(620, 860), r.uniform(0, 360), (0, 0), r.random() < .5); L_ = [(g, np.eye(2), np.zeros(2), True)]
    for _ in range(int(r.integers(3, 5))):
        U = unary_union([l[0] for l in L_]); a, b, c, d = U.bounds; p = A([r.uniform(a * .7 + c * .3, a * .3 + c * .7), r.uniform(b * .7 + d * .3, b * .3 + d * .7)]); L_ = fold(L_, p, r.uniform(0, np.pi), r.choice([-1, 1]))
    V, U = seen(L_); a, b, c, d = U.bounds; w, h = c - a, d - b
    ar = sorted([v[0].area for v in V])[::-1]; big = [x for x in ar if x > 500]; fr = U.area / (W * Hh)
    if not 4 <= len(big) <= 7 or len(ar) > 8: return None
    s = -abs(fr - .42) * 2 + .3 * np.log(big[0] / big[-1]) + .5 * (1 - U.area / U.convex_hull.area) + .4 * min(1, sum(v[0].area for v in V if not v[3]) / U.area * 2) - 1.2 * max(0, w / 640 - 1) - 1.2 * max(0, h / 470 - 1) - .8 * (big[0] / U.area > .55); return s, V, L_, U
if __name__ == "__main__" and "find" in sys.argv:
    from PIL import Image, ImageDraw
    R = []
    for sd in range(3000):
        try: m = make(sd)
        except Exception: continue
        if m: R.append((m[0], sd, m[1], m[3]))
    R.sort(key=lambda q: -q[0]); k = 300; Z = Image.new("RGB", (6 * k, 4 * 230), "#FFFCF0"); d = ImageDraw.Draw(Z); print(len(R))
    for i, (s, sd, V, U) in enumerate(R[:24]):
        a, b, c, e = U.bounds; q = min(280 / (c - a), 205 / (e - b)); C1 = ["#4E9A8B", "#6FB0A3", "#357568", "#88BDB2"]; C2 = ["#DDB7C2", "#E9CFD7", "#CFA1AF", "#D7ABB8"]
        for j, v in enumerate(V): d.polygon([(i % 6 * k + 10 + (x - a) * q, i // 6 * 230 + 15 + (y - b) * q) for x, y in v[0].exterior.coords], fill=(C1 if v[3] else C2)[j % 4], outline="#222")
        d.text((i % 6 * k + 3, i // 6 * 230 + 2), str(sd), fill="#AF3029")
    Z.save(L18.OUT / T8 / "work/folds.png")
def noise_at(z, wide, long, seed):
    "Grain in the painting's own coordinates: long one way, narrow the other."
    r = np.random.default_rng(seed); q = gaussian_filter(r.normal(size=(1400, 1400)), (wide, long / 4), mode="wrap"); q /= q.std(); return map_coordinates(q, [z[..., 1] % 1399, (z[..., 0] / 4) % 1399], order=1, mode="wrap")
def paint_folded(seed, size, k, at, pens, brush=.35, sd=0, turn=0., gap=.55, over=False):
    _, V, L_, U = make(seed); M = Mat(size, 10.); a, b, c, d = U.bounds; m = A([(a + c) / 2, (b + d) / 2]); ct, st = np.cos(turn), np.sin(turn); K = k * A([[ct, -st], [st, ct]]); t0 = A(at, float) - K @ m; place = lambda g: AFF.affine_transform(g, [*K.ravel(), *t0]); Ub, Vb = np.cos(brush), np.sin(brush); T_ = [np.zeros(M.x.shape) for _ in pens]; ang = np.zeros(M.x.shape); done = 0; top = {}
    for g, Mg, t, f, lev in V: top.setdefault(lev, []).append(place(g))
    for g, Mg, t, f, lev in V:
        f = f != over; G = place(g)
        if G.area < 60: continue
        shapely.prepare(G); on = shapely.contains_xy(G, M.x, M.y); de = _edt(on) * H; ins = de > gap; gy, gx = np.gradient(gaussian_filter(de, 2)); tg = np.arctan2(gy, gx) + np.pi / 2
        B = K @ Mg; s0 = K @ t + t0; z = (M.P - s0) @ np.linalg.inv(B).T; w = np.stack([z[..., 0] * Ub + z[..., 1] * Vb, -z[..., 0] * Vb + z[..., 1] * Ub], -1) + 2000       # along and across the sweeps, on the sheet as it was painted
        e = B @ A([Ub, Vb]); an = np.arctan2(e[1], e[0]); n1, n2, n3, n4 = (noise_at(w, x, y, 7 + sd + i) for i, (x, y) in enumerate(((26, 300), (7, 420), (2.2, 260), (60, 260))))
        above = unary_union([p for l, q in top.items() if l > lev for p in q]) if any(l > lev for l in top) else Polygon(); sh = 0.
        if not above.is_empty: sh = np.exp(-(shapely.distance(above, shapely.points(M.P.reshape(-1, 2))).reshape(M.x.shape) if on.any() else 0) / np.maximum(3, 7 + 3 * n2)).clip(0, 1) * on
        a_ = sig((n1 + .5 * n2 + .3 * n3) / .35); b_ = sig((n4 - .6 * n1 + .45 * n2 + .3 * n3 - .1) / .3); d_ = sig((n1 * n4 + .5 * n2 + .35 * n3 - .75) / .22); dry = sig((n3 + .6 * n2 + 1.1) / .4)
        if f: am = (.6 + .12 * n2 - .3 * d_, (.12 + .7 * a_) * dry * (1 - .6 * b_), (.08 + .68 * b_) * dry * (1 - .4 * a_ * d_), .74 * d_ * dry + .5 * sh)
        else: g_ = sig((n3 + .5 * noise_at(w[..., ::-1], 2., 70, 31 + sd) - .5) / .22); am = (.66 + .16 * n2, .62 * a_ * g_, .55 * b_ * g_, .6 * d_ * sig((n3 - .1) / .2) * g_ + .5 * sh)
        for i, x in enumerate(am): T_[i] = np.where(ins, x, T_[i])
        ang = np.where(on, mix(np.full(M.x.shape, an), tg, np.exp(-(de / 1.5) ** 2) * .95), ang); hem = np.exp(-((de - 1.) / .7) ** 2) * on; T_[3] = T_[3] + .55 * hem * (1 if f else .7); T_[0] = np.maximum(T_[0], .8 * hem)
    S = []
    for i, ((c_, w_), lg) in enumerate(zip(pens, ((50, 240), (26, 170), (26, 170), (16, 130)))): S += lay(T_[i] * M.on, ang + (.02, .03, -.03, 0)[i], w_, c_, 260000, lg, .035, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), [place(v[0]) for v in V]
P4 = (("#CDB3B6", 1.5), ("#4B877C", .7), ("#B5673F", .7), ("#2D3A63", .7))
def a(): return paint_folded(1243, (594, 420), 1.2, (262, 214), P4, over=True)[0], (594, 420)
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("4a", S, z, [(150, 150), (260, 300), (420, 200)])
from r18_cover_2 import along_path
def folded(seed, size, k, at, pens, track, half, sd=0, turn=0., over=False, off=(300, 210)):
    "The same, with a surface that has a history: wandering paint, then one wide leaning scrape; then the folds."
    _, V, L_, U = make(seed); M = Mat(size, 10.); a_, b_, c_, d_ = U.bounds; m = A([(a_ + c_) / 2, (b_ + d_) / 2]); ct, st = np.cos(turn), np.sin(turn); K = k * A([[ct, -st], [st, ct]]); t0 = A(at, float) - K @ m; place = lambda g: AFF.affine_transform(g, [*K.ravel(), *t0]); T_ = [np.zeros(M.x.shape) for _ in pens]; ang = np.zeros(M.x.shape); ln = np.zeros(M.x.shape); top = {}; F = fields(sd)
    for g, Mg, t, f, lev in V: top.setdefault(lev, []).append(place(g))
    for g, Mg, t, f, lev in V:
        f = f != over; G = place(g)
        if G.area < 60: continue
        shapely.prepare(G); on = shapely.contains_xy(G, M.x, M.y); de = _edt(on) * H; gy, gx = np.gradient(gaussian_filter(de, 2)); tg = np.arctan2(gy, gx) + np.pi / 2; B = K @ Mg; s0 = K @ t + t0; z = (M.P - s0) @ np.linalg.inv(B).T + A(off); q = {n: map_coordinates(x, [z[..., 1] / H, z[..., 0] / H], order=1, mode="grid-wrap") for n, x in F.items()}
        back = lambda an: np.arctan2(B[1, 0] * np.cos(an) + B[1, 1] * np.sin(an), B[0, 0] * np.cos(an) + B[0, 1] * np.sin(an))
        u, v, ta = along_path(z, track); gr = streaks(u, v, 95 + sd, 130, 1.3); g2 = streaks(u, v, 99 + sd, 40, 5); bl = sig((v + half + 8 * gr) / 7) * sig((half - v - 2 * q["fine"]) / .7) * np.clip(.7 + .36 * gr + .2 * g2 + .5 * v / half, 0, 1.5); ridge = np.exp(-((v - half - 2) / 1.6) ** 2) * (1 + .5 * g2).clip(0, 2)
        a0 = back(mix(.5 * np.arctan2(q["ay"], q["ax"]), ta, np.clip(bl * 1.4, 0, .95))); a0 = mix(a0, tg, np.exp(-(de / 1.3) ** 2) * .9); sh = 0.
        ab = unary_union([p for l, w in top.items() if l > lev for p in w]) if any(l > lev for l in top) else Polygon()
        if not ab.is_empty: sh = np.exp(-shapely.distance(ab, shapely.points(M.P.reshape(-1, 2))).reshape(M.x.shape) / np.maximum(3, 9 + 4 * q["mid"]))
        cold = sig((1.2 * q["wide"] + .7 * q["mid"] + .5) / .5); warm = sig((1.2 * q["low"] + .6 * q["mid"] + .55) / .5); rub = sig((q["rub"] + .3) / .35); keep = (1 - .95 * bl).clip(0)
        am = [.62 + .15 * q["mid"], (.06 + .74 * cold * (.5 + .55 * rub)) * keep + .16 * bl * sig((gr - .4) / .6), (.06 + .74 * warm * (.5 + .55 * rub)) * keep * (1 - .35 * cold) + .16 * bl * sig((g2 - .4) / .6), .7 * cold * warm * rub * keep + .55 * ridge]
        if not f: thr = sig((q["fine"] + .6 * q["rub"] - .05) / .28); am = [.7 + .14 * q["mid"], am[1] * thr * .95, am[2] * sig((q["fine"] + .4 * q["rub"] + .1) / .25) * .9, am[3] * thr * .8]; am[0] = am[0] * (1 - .45 * np.clip(bl, 0, 1))
        am[3] = am[3] + .6 * sh; am[1] = am[1] * (1 - .3 * sh)
        for i, x in enumerate(am): T_[i] = np.where(on & (de > .52 * pens[i][1] + .25), x, T_[i])
        ang = np.where(on, a0, ang)
    S = []
    for i, ((c, w), lg) in enumerate(zip(pens, ((14, 90), (9, 52), (9, 48), (6, 34)))): S += lay(T_[i] * M.on, ang + (.1, .25, -.25, .1)[i], w, c, 260000, lg, .28, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
def c(): return folded(1243, (594, 420), 1.2, (262, 214), (("#CBBDB4", 1.5), ("#4E8578", .7), ("#B0545A", 1.), ("#2C3658", .7)), [(-240, 30), (120, 214), (360, 336), (760, 540)], 27, 200, over=True, off=(330, 250))
if __name__ == "__main__" and "c" in sys.argv: S, z = c(); look("4c", S, z, [(150, 130), (230, 280), (420, 220)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = c(); L18.save("a03-folded-by-somebody-careless", S, "One painted sheet with one scrape across it was folded a few times. Every panel is the same painting, turned; the scrape breaks at each crease; three panels show the back.", T8, z)
