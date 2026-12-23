"""Waxed and bent once, again (after r18 a03, same division of the cloth).
The edges are poured, not cut: they wander, swell, and are nibbled in places. Dye pools in the seams, dries in tide lines, and a rust bath shows through where the last bath was thin.
Cracks (b04): the wax splits piece by piece, every split runs from an older crack to another, so nothing ends loose; older ones are wider; dye stands in them and creeps into the cloth beside."""
from r19_skin_base import *
C1 = ("#EBD88C", "#3F8F88", "#B5502F", "#1F1B38")
STAGE = {6: 0, 1: 1, 3: 2, 5: 1, 2: 0}; BEND = ((150, 420), (470, 60))
def at(M, q, p): return map_coordinates(q, [p[:, 1] / .5 - .5, p[:, 0] / .5 - .5], order=1, mode="nearest")
def poured(M, g, amp=1., sd=0):
    "Shared edges move together: one field of small displacement, strong in some stretches and nearly still in others."
    where = np.clip(.45 + .55 * M.noise(34, 700 + sd), .08, 1.9); D = [amp * (1.5 * M.noise(15, 710 + sd + k) + where * (.75 * M.noise(3.6, 720 + sd + k) + .38 * M.noise(1.3, 730 + sd + k))) for k in (0, 1)]
    def ring(c): p = res(A(c.coords), .6); return p + np.c_[at(M, D[0], p), at(M, D[1], p)]
    q = shapely.make_valid(shapely.Polygon(ring(g.exterior), [ring(h) for h in g.interiors if h.length > 4])); return unary_union([z for z in shapely.get_parts(q) if z.geom_type == "Polygon" and z.area > 2])
def blob(r, c, s):
    t = np.linspace(0, 2 * np.pi, 40)[:-1]; q = s * (1 + .16 * np.cos(2 * t + r.random() * 6) + .10 * np.cos(3 * t + r.random() * 6) + .05 * np.cos(5 * t + r.random() * 6)); a = r.random() * 3; e = r.uniform(1, 1.5); x, y = q * np.cos(t) * e, q * np.sin(t); return shapely.Polygon(np.c_[c[0] + x * np.cos(a) - y * np.sin(a), c[1] + x * np.sin(a) + y * np.cos(a)])
def split(g, line_, r, target, wob=.045, tries=9000):
    "Break g piece by piece. target(p): the size (mm) a shard may keep there. Returns cracks (points, age) from old to young."
    out = []; Q = [(q, 0, 0) for q in shapely.get_parts(g) if q.area > 20]
    while Q and tries:
        tries -= 1; q, age, miss = Q.pop(0); c = A(q.representative_point().coords[0]) if not q.contains(q.centroid) else A(q.centroid.coords[0]); ps = shapely.get_coordinates(q.exterior); ps = ps[:: max(1, len(ps) // 24)]; tg = np.array([target(p) for p in np.vstack([ps, c[None]])]); j = int(np.argmin(tg)); s = np.sqrt(q.area)
        if s < 1.15 * (tg.min() if s > 70 else .5 * tg.min() + .5 * tg[-1]) * r.uniform(.75, 1.4): continue
        o = np.vstack([ps, c[None]])[j]; o = c + (o - c) * (.0 if s < 25 else r.uniform(.45, .85)); 
        if not q.contains(shapely.Point(o)): o = c
        e = A(q.minimum_rotated_rectangle.exterior.coords)[:4]; u = e[1] - e[0]; v = e[2] - e[1]; lo = u if np.hypot(*u) > np.hypot(*v) else v; th = np.arctan2(lo[1], lo[0]) + np.pi / 2 + r.normal() * .38
        if s > 60: th = np.arctan2(*(A(line_[1]) - A(line_[0]))[::-1]) + r.choice([0, np.pi / 2, .5, -.6]) + r.normal() * .25
        R = 1.5 * np.hypot(*(ps.max(0) - ps.min(0))) + 5; t = np.arange(-R, R, .8); k = r.normal(size=len(t)); w = gaussian_filter1d(k, 9) * 9 ** .5 * .8 * wob + gaussian_filter1d(r.normal(size=len(t)), 2) * .16 + (r.random(len(t)) < .03) * r.normal(size=len(t)) * .9; w = th + np.cumsum(w - 0) * .35; m = len(t) // 2; w -= w[m] - th; p = np.cumsum(np.c_[np.cos(w), np.sin(w)] * .8, 0); p += o - p[m]
        i = shapely.LineString(p).intersection(q); i = [z for z in shapely.get_parts(i) if z.geom_type == "LineString"]
        again = lambda: Q.append((q, age, miss + 1)) if miss < 8 else None
        if not i: again(); continue
        l = min(i, key=lambda z: z.distance(shapely.Point(o)))
        if l.length < .8: again(); continue
        z = A(l.coords); ext = np.vstack([z[0] - (z[1] - z[0]) * .05, z, z[-1] + (z[-1] - z[-2]) * .05]); d = [a for a in shapely.get_parts(shapely.ops.split(q, shapely.LineString(ext))) if a.area > .4]
        if len(d) < 2: again(); continue
        out.append((z, age)); Q += [(a, age + 1, 0) for a in d]
    return out
def cloth(size=L.A2, C=C1, w=(1.5, .7, .5, .4), sd=2, crack=False, amp=1., boxes=(), seam=.75, near=7., far=150., spat=0, rust=1.):
    pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); M = Mat(size, 9.); x, y = M.x, M.y; low, mid, fine, tiny = M.fract(140, 1 + sd, 3), M.fract(32, 11 + sd, 4), M.fract(4.5, 21 + sd, 3), M.noise(.9, 31 + sd)
    r = np.random.default_rng(4 + sd); CE = [poured(M, g, amp) for g in cells(47, size, 8)]; sh = [(g.buffer(-seam), STAGE.get(k, 3), k) for k, g in enumerate(CE)]
    drops = []                                                                     # wax that fell beside the brush
    for k, s, n in ((3, 1, spat), (0, 2, spat), (4, 2, spat // 3), (7, 2, spat // 3)):
        if k >= len(CE): continue
        g = CE[k].intersection(pa); 
        if g.is_empty: continue
        for _ in range(n // 6 + 1):
            b = g.exterior if g.geom_type == "Polygon" else max(shapely.get_parts(g), key=lambda z: z.area).exterior; c = A(b.interpolate(r.random(), normalized=True).coords[0]); a = r.random() * 6.3
            for i in range(6): 
                p = c + A([np.cos(a), np.sin(a)]) * abs(r.normal()) * 26 + r.normal(size=2) * 7; b_ = blob(r, p, np.exp(r.normal() * .55) * .85)
                if g.buffer(-1.5).contains(b_): drops.append((b_, s, -1))
    al = sh + drops
    def state(k):
        gs = [g for g, s, _ in al if s <= k]; m = M.inside(unary_union(gs)) if gs else np.zeros_like(x); d = (EDT(m > .5) - EDT(m < .5)) * .5; lam = np.minimum((.8, 1.1, .8)[k] * np.exp(1.0 * M.fract(40, 61 + k + sd, 3)), 2.2); free = np.where(d <= 0, 1., np.exp(-(np.maximum(d, 0) / lam) ** 1.3)); return free, d
    (f0, d0), (f1, d1), (f2, d2) = (state(k) for k in range(3)); e = np.zeros_like(x)
    lab = np.zeros(x.shape, int) - 1
    for g, s, k in sh: lab[M.inside(g) > .5] = k
    seamd = EDT(lab >= 0) * .5; pool = np.exp(-(seamd / (1.6 * np.exp(.7 * M.noise(28, 91)))) ** 1.2)                       # dye standing in the seams
    def tide(d, a, b, sd_): q = np.maximum(d, 0) + 5 * M.fract(46, sd_, 4) + .6 * fine; return sum(h * np.exp(-((q - z) / 1.5) ** 2) * (q < z) + h * .55 * np.exp(-np.maximum(z - q, 0) / 9.) * (q < z) for z, h in zip(a, b))
    ins = {k: EDT(lab == k) * .5 for k in STAGE}; inn = max(range(1), key=lambda _: 0); dip = sig((y + .25 * x - .62 * size[1] + 34 * low) / 40)
    warp_, weft = 1.40 + .16 * M.noise(90, 5) + .10 * mid, -.10 + .16 * M.noise(90, 6) + .10 * fine
    straw = (.80 - .28 * f2) * f0 * (1 + .14 * mid + .08 * fine); green = f1 * (.56 + .16 * low + .03 * mid + .06 * fine) * np.where(lab == 3, 1, .82); green *= 1 - .22 * f2; green += (lab == 3) * .26 * tide(-d1, (13, 34, 62), (1, .7, .5), 95) ; green = green * (1 + .10 * tiny)
    light = np.exp(-(((x - 330) * .8 + (y - 200) * .3) / 95) ** 2 - ((y - 200 - .1 * (x - 330)) / 80) ** 2) * (1 + .25 * mid)                 # where the cloth was held up, the baths ran thin
    g3 = (lab == 3); shade = sig(((x - 300) * .25 + (y - 235) * 1. + 22 * low) / 34) * np.exp(-((x - 400) / 150) ** 2); rs = f1 * g3 * np.clip(.05 + .50 * shade + .03 * mid + .04 * fine, 0, .6) + f2 * (.30 + .42 * light + .10 * low + .08 * mid) + f0 * (1 - f1) * 0; green = green * (1 - .45 * light)
    small = (lab != 3) * (x > 360) * (y > 250); night = f2 * np.clip(.31 - .07 * small + .16 * dip + .07 * mid + .09 * fine + .10 * low - .30 * light, .04, .6) + .55 * pool * (seamd > 0) * f0 * .6; bare = 1 - f0
    if crack:
        gs = unary_union([g for g, s, k in sh if s < 3]).intersection(pa); a0_, z0_ = A(BEND[0], float), A(BEND[1], float); u = (z0_ - a0_) / np.hypot(*(z0_ - a0_)); nrm = A([-u[1], u[0]]); wig = gaussian_filter1d(np.random.default_rng(8).normal(size=900), 22) * 60
        off = lambda p: abs((p - a0_) @ nrm + wig[int(np.clip((p - a0_) @ u + 150, 0, 899))]); K = []
        sm_ = min([g for g, s, k in sh if s == 0], key=lambda g: g.intersection(pa).area).buffer(1)
        for q in shapely.get_parts(gs):
            if q.area < 200 or (q.area < 9000 and sm_.contains(q.centroid)): continue
            K += split(q.simplify(.15), BEND, r, lambda p: min(150., near * np.exp((off(p) / 30.) ** 1.2)) * (1 + .45 * np.sin(p[0] / 31. + 1) * np.sin(p[1] / 23.)))
        print("cracks", len(K)); P, W_, T_ = [], [], []; core = []
        for c, age in K:
            p = res(c, .4); d = np.array([off(q) for q in p]); wd = (1.55 * .82 ** age + .28) * np.clip(1.25 - d / 58., .10, 1) * np.exp(.45 * gaussian_filter1d(r.normal(size=len(p)), 7, mode="nearest") * 5) ; t = np.gradient(p, axis=0) if len(p) > 2 else np.zeros_like(p); P.append(p); W_.append(wd); T_.append(np.arctan2(t[:, 1], t[:, 0])); core.append((p, wd))
        P, W_, T_ = np.vstack(P), np.concatenate(W_), np.concatenate(T_); d, i = cKDTree(P).query(M.P.reshape(-1, 2), distance_upper_bound=14); ok = np.isfinite(d); i = np.where(ok, i, 0); d = np.where(ok, d, 99.); wd = W_[i].reshape(x.shape); d = d.reshape(x.shape); ca = T_[i].reshape(x.shape); on = (lab >= 0) & (np.isin(lab, [k for k, s in STAGE.items()])); e = np.maximum(d - wd * .5, 0)
        halo = np.exp(-e / (.7 + 1.5 * wd)) * np.clip(wd * 1.1, 0, 1) * on * (1 + .35 * mid).clip(.3, 1.6); core_ = (d < wd * .5) * on * (wd > .55); far_ = np.exp(-e / (2.5 + 3.2 * wd)) * np.clip(wd, 0, 1) * on; far_ = far_ * (far_ > .2)
        green = np.maximum(green, 0) + .34 * halo * bare + .15 * halo * f0 * (1 - f1); rs = np.clip(rs + .42 * halo * (1 - .4 * g3) + .16 * far_ * bare + .3 * core_, 0, .95); night = np.clip(night + .55 * core_ + .12 * halo, 0, 1); straw = straw + .55 * far_ * bare; near_c = np.exp(-(d / 4.5) ** 4) * on
    reg = [pa.difference(unary_union([g for g, s, _ in al if s <= k]).buffer(-q)) for k, q in ((0, .5), (1, 1.5), (2, 1.2), (2, .9))]
    if crack: v = unary_union([shapely.LineString(p).buffer(1.) for p, _ in core]); ink = unary_union([g for g, s, k in sh if s < 3]); reg = [unary_union([q, v.buffer(z).intersection(ink)]) for q, z in zip(reg, (5, 2.5, 2.5, 0))]
    FR = []; reg[2] = unary_union([reg[2], *[g.buffer(-.2) for g, s, k in sh if s == 2]]); S = []; AN = [warp_, weft, warp_ + .55, weft - .5]
    bd = np.where(lab >= 0, EDT(lab >= 0), 0) * .5; edge_ = (EDT((lab == np.roll(lab, 1, 0)) & (lab == np.roll(lab, 1, 1))) * .5); gy, gx = np.gradient(gaussian_filter(edge_, 4)); tan = np.arctan2(gy, gx) + np.pi / 2; k_ = np.exp(-(edge_ / 2.6) ** 2)
    AN = [mix(q, tan, k_ * z) for q, z in zip(AN, (.5, .95, .95, .9))]
    if crack: AN = [mix(q, ca, near_c * .97) for q in AN]
    for k, (t, a, l, turn) in enumerate(((straw, AN[0], (10, 80), .18), (green, AN[1], (5, 42), .3), (rs * rust, AN[2], (3, 22), .35), (night, AN[3], (3, 20), .4))): S += clip(lay(np.clip(t, 0, 1.) * (t > .035) * M.on, a, w[k], C[k], 600000, l, turn, 60 + k + sd, thr=(.3, .3, .2 if crack else .12, .2)[k]), reg[k])
    if crack:
        for p, wd in core:
            m = np.ones(len(p), bool); ed = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0]))
            for a_, b_ in zip(ed[::2], ed[1::2]):
                if b_ - a_ < 3: continue
                q = p[a_:b_]; FR.append(line(q, w[3], C[3], .02)); ww = wd[a_:b_]; t = np.gradient(q, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9; n = np.c_[-t[:, 1], t[:, 0]]
                if ww.mean() > .7:
                    for s_ in (-1, 1): FR.append(line(q + n * (s_ * np.maximum(ww * .5 - .15, .05))[:, None], w[3], C[3], .02))
    return trim([q for q in FR + S if along(q['p'])[-1] > .8], size, 4, .13), size, boxes
B_ = ((250, 170), (400, 100), (350, 300))
def x1(): return cloth(boxes=B_)
def x2(): return cloth(crack=True, boxes=((250, 170), (400, 60), (190, 330)))
if __name__ == "__main__": main(globals())
