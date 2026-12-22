from r13_eye_b import *
from r13_eye_crowd import *
from r13_eye_d import film
from skimage.morphology import skeletonize, remove_small_objects
from skimage.measure import find_contours
def pull_strokes(mask, k, least=8, stout=.8):
    "Middle lines of a mask with their widths. k: mm per pixel."
    d = nd.distance_transform_edt(mask); s = skeletonize(mask); n = nd.convolve(s.astype(int), np.ones((3, 3), int), mode="constant") - 1; s2 = s & ~(nd.binary_dilation(s & (n > 2))); lab, m = nd.label(s2, np.ones((3, 3))); o = []
    for i, sl in enumerate(nd.find_objects(lab)):
        y, x = np.nonzero(lab[sl] == i + 1)
        if len(y) < least: continue
        p = np.c_[x + sl[1].start, y + sl[0].start].astype(float); D = np.hypot(*(p - p.mean(0)).T); c = int(D.argmax()); left = np.ones(len(p), bool); q = [c]; left[c] = False
        while left.any():
            e = np.where(left, np.hypot(*(p - p[q[-1]]).T), 9e9); j = int(e.argmin())
            if e[j] > 3: break
            q.append(j); left[j] = False
        q = p[q]; w = 2 * d[q[:, 1].astype(int), q[:, 0].astype(int)] * k; z = min(3, len(q) / 6); q = np.c_[nd.gaussian_filter1d(q[:, 0], z, mode="nearest"), nd.gaussian_filter1d(q[:, 1], z, mode="nearest")] * k; o.append((q, float(np.median(w)))) if len(q) * k > stout * np.median(w) else None
    return o
def regimes(H=960.):
    "Ian's own picture (his to use) as strokes of four colours with widths."
    im = Image.open(ROOT / ".local/gesture/ref/ian-regimes-sd-2024.png").convert("RGB").crop((36, 56, 1040, 1870)); a = np.array(im, float); k = H / a.shape[0]; W = a.shape[1] * k; lo, hi = a.min(-1), a.max(-1); sat = hi - lo
    dark = remove_small_objects((hi < 95), 60); red = remove_small_objects((sat > 95) & (a[..., 0] > 170) & (a[..., 1] < 130) & (a[..., 0] - a[..., 2] > 80), 80); pink = remove_small_objects((a[..., 0] - a[..., 1] > 42) & ~red & (a[..., 0] > 190) & (a[..., 2] > a[..., 1] + 5), 80); yel = remove_small_objects((a[..., 1] - a[..., 2] > 75) & (a[..., 0] > 190), 80)
    return [(pull_strokes(m, k), c, n) for m, c, n in ((yel, "#E8C200", 1.2), (pink, "#E58FB0", 1.2), (red, "#D14D41", 3.), (dark, INK, None))], W, H
def whole(H=960.):
    R, W, H = regimes(H); o = []
    for S, c, nib in R:
        for p, w in S:
            q = res(p, .7); n = nib or (3. if w > 3.2 else 2. if w > 1.6 else .8); o += [{**t, "c": c} for t in nibs([dict(p=q, w=w, v=np.full(len(q), max(w, n)), c=c)], n, 1)] if len(q) > 4 else []
    return o, W, H
def h01(g=(215., 330.), H=960.):
    "Ian's picture out of the corner of the eye: true at one place, elsewhere every piece is there and none is where it was."
    R, W, H = regimes(H)
    o = []; scale, clear = .5, 85.; lab = lambda q: patches(q, g, scale, clear, 1); far = lambda m: max(10., .4 * scale * np.hypot(*(m - A(g))))
    for S, c, nib in R:
        ps = []; ws = []
        for p, w in S:
            for l, q in cut([p], lab, lambda m: max(far(m), 3.2 * w)) if w < 60 else [(0, p)]: ps.append((l, q)); ws.append(w)
        tag = {id(q): w for (l, q), w in zip(ps, ws)}; by = {}
        for (l, q), w in zip(ps, ws): by.setdefault(l, []).append((q, w))
        r = np.random.default_rng(3); fine = []
        for l, z in by.items():
            m = A([q.mean(0) for q, _ in z]); s = m.std(0).mean() if len(z) > 1 else 10.; to = m[r.permutation(len(z))] if l else m
            for (q, w), a0, b0 in zip(z, m, to):
                q = q - a0 + b0 + (r.normal(0, .2 * s, 2) if l else 0)
                if c == INK and w < 3.2: fine.append((q, w))
                else: n_ = nib or 3.; o += [{**t, "c": c} for t in nibs([dict(p=res(q, .7), w=w, v=np.full(len(res(q, .7)), max(w, n_)), c=c)], n_, 1)]
        for w0, w1, nb_ in ((0, 1.6, .8), (1.6, 3.2, 2.)):
            z = [q for q, w in fine if w0 <= w < w1]
            if z: o += [dict(p=p, w=nb_, c=INK) for p in rejoin([res(q, .7) for q in z if len(res(q, .7)) > 4], lambda q: np.clip(.16 * np.hypot(*(np.atleast_2d(q) - A(g)).T), 2., 40.), .3)]
    return [{**s, "p": q} for s in o for q in inside([s["p"]], (W, H), 3.)], (W, H)
def h02():
    "Drawn, looked at, drawn as it was seen, looked at again somewhere else."
    S = (720., 480.); q = hand("river_threads", 9, 7., (70, 50, 580, 380)); gs = [(180, 160), (560, 330), (330, 100), (600, 120), (120, 380)]; o = []; keep_ = [q]
    for i, g in enumerate(gs): q = [p for p in crowded(q, g, scale=.40, clear=40., seed=i, loose=.6, fit=.45, look=.5) if len(p) > 14]; keep_.append(q)
    for j, (c, w) in {0: (YELLOW, 3.), 2: (RED, 1.2), 5: (INK, .5)}.items(): o += st(inside(keep_[j], S), w, c)
    return o, S
def h03(r=4.):
    "Lines whose spacing passes, along a hidden drawing, the point where a defocused eye turns black into white."
    S = (520., 640.); W, H = map(int, S); q = hand("trail_slime", 3, 5., (60, 90, 400, 440)); wi = Wire(q); Y, X = np.mgrid[:H, :W]; d = wi.near(np.c_[X.ravel() + .5, Y.ravel() + .5])[0].reshape(H, W); v = nd.gaussian_filter((d < 30).astype(float), 5); per = 9.4 * (1 - v) + 4.9 * v
    lean = 40 * nd.gaussian_filter(np.random.default_rng(3).normal(size=(H, W)), 60); lean = lean / lean.std() * 3.; f = np.cumsum(1 / per, 0); f = f - f[H // 2:H // 2 + 1]; f = f + lean / 9.; o = []
    for c in np.arange(np.floor(f.min()), f.max() + 1): o += [z[:, ::-1] for z in find_contours(f, c) if len(z) > 25]
    s = [dict(p=np.c_[nd.gaussian_filter1d(p[:, 0], 2), nd.gaussian_filter1d(p[:, 1], 2)], w=2.4, c=INK) for p in o]; L = light(s, S, 1000); show("h03-far", see(L, S, 1., dioptres=2.), h=1000); return s, S
def h04(seed=11):
    "The aura crosses Ian's picture."
    b, W, H_ = whole(); S = (W, H_); H = Half(1, (150., 640.), 860., a=30., h=.0125, reach=5., hat=1.6, iso=.3, beta=.5); T = aura(H, seed, rough=.5, blob=18., start=(.1, .0)); o = []; blind = np.zeros(H.ok.shape, bool)
    for t0, t1, c, w in ((.16, .30, BLUE, .8), (.44, .63, RED, .8)):
        g_ = 1.45 * ease((T - t0) / .02) * ease((t1 - T) / .02); a = H.c.run(0., gain=g_ * H.ok, steps=170, seed=seed, noise=.05); o += st(inside(H.out(a, (T > t0) & (T < t1), gap=1.35, least=4.), S), w, c); blind |= (T > t0 - .09) & (T < t1)
    B = nd.gaussian_filter((blind & H.ok).astype(float), .7)
    def seen(p): z = H.to(p); return (nd.map_coordinates(B, [z[:, 1] - .5, z[:, 0] - .5], order=1) < .5) | (p[:, 0] < H.g[0])
    return keep([{**s, "p": res(s["p"], .5)} for s in b], seen) + o, S
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); s, size = globals()[n](); quick(n, s, size); print(n, len(s), ink_time(s), round(time.time() - t), "s", flush=True)
