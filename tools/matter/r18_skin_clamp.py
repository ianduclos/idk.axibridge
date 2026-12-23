"""Clamped. Stacks of sheets under one bar: each page leaves the bar straight and bends by its own amount; the block was trimmed with straight cuts. Between two pages that drift apart further ones begin, so the tone holds."""
from r18_skin_wax import *
def fan(c, d, n, gap, b0, b1, lam, L_, r, jump=.05):
    "Pages i at c + offset, direction d, turning by b_i. Returns b per page, and a function (float index, s) -> points."
    inc = np.exp(r.normal(size=n) * .55); inc[r.random(n) < jump] *= 5.; b = np.cumsum(inc); b = b0 + (b1 - b0) * (b - b[0]) / (b[-1] - b[0]); m = A([-np.sin(d), np.cos(d)]); s = np.arange(0, L_, 1.)
    def page(i):
        th = d + np.interp(i, np.arange(n), b) * (1 - np.exp(-s / lam)); st = np.c_[np.cos(th), np.sin(th)]; return A(c) + m * (i - (n - 1) / 2) * gap + np.vstack([[0, 0], np.cumsum(st[:-1], 0)])
    return s, page
def stack(c, d, n, gap, side, cut, C, W, r, most=1.05, soft_=.03):
    "side: for each way out (b0, b1, lam, length); cut: area that is kept."
    S = []; shapely.prepare(cut); e_ = np.sort(r.uniform(.08, .92, 3)); o_ = r.permutation(len(C)); zone = o_[np.searchsorted(e_, np.clip(np.arange(n) / n + r.normal(size=n) * soft_, 0, .999)) % len(C)]
    half = [{}, {}]; whole_ = [0]
    for q, (b0, b1, lam, L_) in enumerate(side):
        dd = d + np.pi * q; s, page = fan(c, dd, n, gap, b0, b1, lam, L_, r); P = [page(i) for i in range(n)]
        def put(p, k, lo=0):
            on = shapely.contains_xy(cut, *p.T); on[:lo] = False; e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
            if len(e) and e[1] - e[0] > 4:
                if lo == 0 and e[0] == 0: half[q][whole_[0]] = (p[:e[1]], k)
                else: S.append(line(p[e[0]:e[1]], W[k], C[k], .02))
        def between(i, j, pi, pj, lev):
            ds = np.hypot(*(pi - pj).T); f = np.flatnonzero(ds > most * 2 * (1 + .5 * r.random()))
            if not len(f) or lev > 5 or ds[f[0]] == ds[0]: return
            if ds[-1] > 26 and lev == 0 and r.random() < .55: return
            m = (i + j) / 2; pm = page(m); k = zone[int(i)] if q == 0 else zone[n - 1 - int(i)]; put(pm, k, max(2, f[0])); between(i, m, pi, pm, lev + 1); between(m, j, pm, pj, lev + 1)
        for i in range(n): whole_[0] = i if q == 0 else n - 1 - i; put(P[i], zone[whole_[0]])
        for i in range(n - 1): between(i, i + 1, P[i], P[i + 1], 0)
    for i in range(n):
        a, b = half[0].get(i), half[1].get(i); g = [h for h in (a, b) if h is not None]
        if g: S.append(line(np.vstack([a[0][::-1], b[0][1:]]) if len(g) == 2 else g[0][0], W[g[0][1]], C[g[0][1]], .02))
    return S
C6 = ("#C7B8A0", "#3E7C8F", "#C25B77", "#2C2A4A"); W6 = (.7, .4, .4, .3)
def clamp(seed, size, C=C6, W=W6, n=5, boxes=()):
    r = np.random.default_rng(seed); th = r.uniform(-.5, .5) + (0 if size[0] < size[1] else 1.2); u = A([np.cos(th), np.sin(th)]); m = A([-u[1], u[0]]); mid = A(size) * [r.uniform(.4, .6), r.uniform(.36, .62)]; L_ = min(size) * .5; t = np.linspace(-1, 1, n) * L_ * .86 + r.normal(size=n) * 22; big = r.permutation(np.r_[r.uniform(150, 200), r.uniform(60, 90), r.uniform(26, 50, n - 3), 14]).astype(int); S = []; B = []
    for k in range(n):
        c = mid + u * t[k]; d = th + np.pi / 2 + r.normal() * .16; rr = lambda: (lambda a, w: (a - w / 2, a + w / 2))(r.normal() * .45, r.uniform(.25, 1.5) * (.55 + big[k] / 190)); ln = [r.uniform(50, 110) + big[k] * r.uniform(.6, 1.5) for _ in (0, 1)]; hp = shapely.box(-900, -900, 900, 900); keep = None
        for q in (0, 1):
            e = d + np.pi * q; a = e + r.normal() * .5; o = c + A([np.cos(e), np.sin(e)]) * ln[q] * r.uniform(.6, .95); v = A([np.cos(a), np.sin(a)]); w = A([-v[1], v[0]]); h = shapely.Polygon([o + w * 900, o - w * 900, o - w * 900 - v * 1500, o + w * 900 - v * 1500]); keep = h if keep is None else keep.intersection(h)
        S += stack(c, d, max(4, big[k]), .40, [rr() + (r.uniform(35, 130), ln[0] * 1.5), rr() + (r.uniform(35, 130), ln[1] * 1.5)], keep, C, W, r)
    al = unary_union([shapely.LineString(q['p']).buffer(1.5) for q in S]).buffer(-2.).buffer(2.4); shapely.prepare(al); S = [q for q in S if shapely.contains_xy(al, *q['p'].T).mean() > .6]
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .3), size, boxes
D6 = ("#C3D2AE", "#DE9B3A", "#8B4079", "#25343D")
def m1(): return clamp(27, (420., 594.), D6, boxes=((230, 170), (100, 60), (120, 360)))
def m2(): return clamp(32, (420., 594.), D6, boxes=((80, 240), (60, 200), (240, 420)))
E6 = ("#CDBFD6", "#5A9A8C", "#B23A5C", "#2B2D4F")
def m3(): return clamp(32, (420., 594.), E6, boxes=((80, 280), (200, 310), (240, 420)))
def m4(): return clamp(32, (420., 594.), ("#D9CF9A", "#7C93C4", "#2F6E5B", "#5A2A4E"), boxes=((80, 280), (200, 310), (240, 420)))
def look(first, size, cnt=12):
    from PIL import Image, ImageDraw
    k_ = 1.0; w, h = int(size[0] * k_) + 8, int(size[1] * k_) + 8; c = 6 if size[0] < size[1] else 4; Z = Image.new("RGB", (c * w, (cnt // c) * h), "#888")
    for k in range(cnt):
        S, _, _ = clamp(first + k, size); im = Image.new("RGB", (w - 8, h - 8), "#FFFCF0"); d = ImageDraw.Draw(im)
        for q in S: d.line([tuple(p) for p in q["p"] * k_], fill=q["c"], width=1)
        d.text((5, 5), str(first + k), fill="red"); Z.paste(im, (k % c * w, k // c * h))
    o = L8.OUT / T8 / "work" / f"clamp-{first}.png"; Z.save(o); print(o)
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__":
    if sys.argv[1] == "look": look(int(sys.argv[2]), (420., 594.))
    else: [go(n) for n in sys.argv[1:]]
