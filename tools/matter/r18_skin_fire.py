"What a fire left. Arrival time of the front from a few sparks over uneven cloth (fast sweeping); whatever it had not reached when it went out is the sheet."
from r18_skin_cut import *
import numba as nb
@nb.njit(cache=True)
def front(T, slow, h, n):
    J, I = T.shape
    for q in range(n):
        for d in range(4):
            js = range(J) if d < 2 else range(J - 1, -1, -1); 
            for j in js:
                for k in range(I):
                    i = k if d % 2 == 0 else I - 1 - k; a = min(T[j, i - 1] if i > 0 else 1e9, T[j, i + 1] if i < I - 1 else 1e9); b = min(T[j - 1, i] if j > 0 else 1e9, T[j + 1, i] if j < J - 1 else 1e9); f = slow[j, i] * h
                    if f > 1e6: continue
                    c = min(a, b) + f if abs(a - b) >= f else (a + b + np.sqrt(2 * f * f - (a - b) ** 2)) / 2
                    if c < T[j, i]: T[j, i] = c
    return T
def burn(size, seed, sparks=9, pad=70, h=2., ruler=None, uneven=.13):
    "Arrival time on a coarse grid (mm-like units) reaching pad mm beyond the paper."
    r = np.random.default_rng(seed); J, I = int((size[1] + 2 * pad) / h), int((size[0] + 2 * pad) / h); y, x = np.mgrid[0:J, 0:I] * h - pad; n = PL.cloud((J, I), 60, seed + 5, 3); slow = np.exp(uneven * n + .02 * PL.cloud((J, I), 7, seed + 9, 2))
    if ruler is not None: slow[shapely.contains_xy(ruler, x, y)] = 1e9
    T = np.full((J, I), 1e8); p = np.c_[r.uniform(-pad, size[0] + pad, sparks), r.uniform(-pad, size[1] + pad, sparks)]; t0 = r.uniform(0, 95, sparks) * (r.random(sparks) < .8)
    for (a, b), t in zip(p, t0): T[int((b + pad) / h), int((a + pad) / h)] = t
    return front(T, slow, h, 3), x, y, h, pad
def left(T, when, x, y, h, pad, size, round_=0.):
    from contourpy import contour_generator
    q = contour_generator(x[0], y[:, 0], np.minimum(T, 5e3), fill_type="OuterOffset").filled(when, 1e9); out = []
    for v, o in zip(*q): R = [v[a:b] for a, b in zip(o[:-1], o[1:])]; g = shapely.Polygon(R[0], R[1:]).buffer(0); out += [a for a in shapely.get_parts(g)]
    if round_: out = [shapely.Polygon(soft(shapely.get_coordinates(q.exterior.simplify(round_)), 2), [soft(shapely.get_coordinates(i.simplify(round_)), 2) for i in map(shapely.LineString, q.interiors) if i.length > 12]).buffer(0) for q in out]
    b = shapely.box(9, 9, size[0] - 9, size[1] - 9); return [c for a in out for c in shapely.get_parts(a.intersection(b)) if c.geom_type == "Polygon" and c.area > 14]
def choose(first, n=40, size=L.A2):
    "Search: four to seven pieces, one very large, one tiny, about a third of the paper; a contact sheet of the best, for my eyes only."
    from PIL import Image, ImageDraw
    best = []
    for s in range(first, first + n):
        r = np.random.default_rng(s); a = r.uniform(0, np.pi); c = A([r.uniform(.25, .75) * size[0], r.uniform(.25, .75) * size[1]]); u = A([np.cos(a), np.sin(a)]); l = r.uniform(110, 190); ru = shapely.LineString([c - u * l, c + u * l]).buffer(r.uniform(16, 60), cap_style="flat"); T = burn(size, s, int(r.integers(7, 14)), ruler=ru)
        for w in np.quantile(T[0][T[0] < 1e7], (.34, .42, .5, .58)):
            g = left(T[0], w, *T[1:], size); A_ = np.sort([q.area for q in g])[::-1]
            if not 4 <= len(g) <= 7: continue
            f = sum(A_) / (size[0] * size[1]); hol = sum(len(q.interiors) for q in g); sc = -abs(f - .50) * 3 + min(1., A_[0] / 4e4) + .5 * (A_[-1] < 700) + .35 * (A_[1] > 6000) - .3 * hol - .4 * (A_[0] / sum(A_) > .8); best.append((sc, s, float(w), g, ru))
    best = sorted(best, key=lambda q: -q[0]); seen = set(); pick = []
    for b in best:
        if b[1] not in seen: seen.add(b[1]); pick.append(b)
    W, H_ = int(size[0] * .75) + 8, int(size[1] * .75) + 8; Z = Image.new("RGB", (4 * W, 3 * H_), "#888")
    for k, (sc, s, w, g, ru) in enumerate(pick[:12]):
        im = Image.new("RGB", (W - 8, H_ - 8), "#FFFCF0"); d = ImageDraw.Draw(im)
        for q in g:
            d.polygon([(a * .75, b * .75) for a, b in q.exterior.coords], fill="#343331")
            for i in q.interiors: d.polygon([(a * .75, b * .75) for a, b in i.coords], fill="#FFFCF0")
        d.text((5, 5), f"{s} {w:.0f}", fill="red"); Z.paste(im, (k % 4 * W, k // 4 * H_))
    o = L8.OUT / T8 / "work" / f"fire-{first}-{int(size[0])}.png"; Z.save(o); print(o)
if __name__ == "__main__" and sys.argv[1] == "choose": choose(int(sys.argv[2]), int(sys.argv[3]), L.A2 if len(sys.argv) < 5 else (420., 594.))
def ruler_of(seed, size):
    r = np.random.default_rng(seed); a = r.uniform(0, np.pi); c = A([r.uniform(.25, .75) * size[0], r.uniform(.25, .75) * size[1]]); u = A([np.cos(a), np.sin(a)]); l = r.uniform(110, 190); return shapely.LineString([c - u * l, c + u * l]).buffer(r.uniform(16, 60), cap_style="flat"), int(r.integers(7, 14))
F4 = ("#E6D67A", "#57AFA8", "#B5386F", "#22304A")
def scorched(seed, when, size=L.A2, C=F4, drop=30, reach=46., cloth=None, sd=0):
    "Body: the cloth had a painting; the nearer to where the front stopped, the deeper it was cooked."
    ru, n = ruler_of(seed, size); T = burn(size, seed, n, ruler=ru); g = [q for q in left(T[0], when, *T[1:], size) if q.area > drop]; rag = np.random.default_rng(3)
    g = [shapely.Polygon(soft(shapely.get_coordinates(q.exterior.simplify(.8)), 3)).buffer(0) for q in g]; M = Mat(size, 9.); x, y = M.x, M.y; al = unary_union(g); on = M.inside(al); shapely.prepare(al); paper = shapely.box(8, 8, size[0] - 8, size[1] - 8); from scipy.ndimage import distance_transform_edt as E_
    full = [q for q in left(T[0], when, *T[1:], (size[0] + 120, size[1] + 120))]; T_, h, pad = T[0], T[3], T[4]; Tm = map_coordinates(np.minimum(T_, when + 160), [(y + pad) / h, (x + pad) / h], order=1, mode="nearest"); deep = gaussian_filter(np.clip(Tm - when, 0, 160), 1.6); cold = shapely.contains_xy(ru, x, y)
    edge_ = E_(np.where((x > 11) & (x < size[0] - 11) & (y > 11) & (y < size[1] - 11), on > .5, True)) * .5; u = np.minimum(np.where(cold, edge_ * 2.2, deep), edge_ * 1.25 + 2); gy, gx = np.gradient(gaussian_filter(u, 5)); out_ = np.arctan2(gy, gx); low, mid, fine = M.fract(120, 1 + sd, 3), M.fract(30, 11 + sd, 4), M.fract(5, 21 + sd, 3); flare = M.fract(26, 41 + sd, 3)
    v = u * np.exp(-.30 * flare) ; char = np.exp(-(v / 3.4) ** 1.6); brown = np.exp(-((v - 7) / 8.) ** 2); glow = np.exp(-((v - 17) / 13.) ** 2) * (v > 5) + .5 * np.exp(-(v / reach) ** 2); live = sig((v - 24 - 8 * mid) / 6.)
    band = sig((22 - np.abs(x * .5 + y * .87 - (.56 * size[1] + 46) + 10 * low)) / 1.6); nap = .52 + .35 * M.noise(70, 5) if cloth is None else cloth
    W = []; add = lambda t, a, w, c, long, turn: W.append((np.clip(t, 0, 1.15) * on, a, w, c, long, turn))
    add(.86 * np.exp(-((v - 20) / 24.) ** 2) * (.8 + .2 * mid) + .30 * live * (1 - band) * sig((low + .5 * mid) / .4), mix(nap, out_, .5 * np.exp(-(v / 14) ** 2)), 1.5, C[0], (10, 54), .35)
    add(live * (.16 + .72 * band * (1 + .15 * mid) + .34 * sig((.7 * low - mid + .3) / .35)) + .35 * brown * band, nap + .2 * mid, .7, C[1], (8, 46), .4)
    add(.95 * glow * (1 - .8 * char) * (.72 + .3 * fine) * (1 - .55 * live) + .5 * brown, mix(out_, nap, np.clip(v / 30, 0, 1)) + .25 * fine, .7, C[2], (3, 15), .5)
    add(1.05 * char + .55 * brown * sig((fine + .6 * mid) / .4) + .10 * np.exp(-((v - 20) / 11) ** 2) * (fine > .9), out_ + .5 * M.noise(5, 77), .5, C[3], (1.4, 7), .7); S = []
    tot = sum(q[0] for q in W); sc = np.minimum(1, 2.5 / np.maximum(tot, 1e-6))
    for k, (t, a, w, c, long, turn) in enumerate(W): S += clip(lay(t * sc, a, w, c, 400000, long, turn, 60 + k), al.buffer(-w * .35))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .15), size, g
def f1(): S, z, g = scorched(43, 149); print("pieces", [round(q.area) for q in g]); return S, z, [(120, 130), (350, 290), (40, 60)]
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
P4 = ("#CFC8DA", "#8DB5A4", "#CB6F7C", "#35223A")
def ashen(seed, when, size, C=P4, drop=20, W_=(1.5, .5, .5, .4), sd=0):
    "Pale: loose threads both ways, thin in the middle, one dyed band; a breath of rose where it got warm, the lip charred and brittle."
    ru, n = ruler_of(seed, size); T = burn(size, seed, n, ruler=ru); g = [q for q in left(T[0], when, *T[1:], size) if q.area > drop]; g = [shapely.Polygon(soft(shapely.get_coordinates(q.exterior.simplify(1.1)), 2)).buffer(0) for q in g]; M = Mat(size, 9.); x, y = M.x, M.y; al = unary_union(g); on = M.inside(al); from scipy.ndimage import distance_transform_edt as E_
    h, pad = T[3], T[4]; inner = (x > 11) & (x < size[0] - 11) & (y > 11) & (y < size[1] - 11); u = E_(np.where(inner, on > .5, True)) * .5; far = map_coordinates(np.clip(T[0] - when, 0, 90), [(y + pad) / h, (x + pad) / h], order=1, mode="nearest"); u = np.where(shapely.contains_xy(ru, x, y), u, np.minimum(u, far * .9 + .6)); u = gaussian_filter(u, 1.2)
    gy, gx = np.gradient(gaussian_filter(u, 4)); out_ = np.arctan2(gy, gx); low, mid, fine = M.fract(130, 1 + sd, 3), M.fract(34, 11 + sd, 4), M.fract(4, 21 + sd, 3); v = u * np.exp(-.42 * M.fract(30, 41 + sd, 3)); lip = np.exp(-(v / 2.1) ** 1.5); warm = np.exp(-(v / 15) ** 1.25) * (1 - .75 * lip); warp_ = 1.12 + .10 * M.noise(90, 5); weft = -.42 + .10 * M.noise(90, 6); band = sig((24 - np.abs(x * -.41 + y * .91 - .43 * size[1] + 6 * low)) / 1.2); worn = sig((low + .55 * mid + .2) / .45)
    S = []; q = [(.44 * worn + .20 + .35 * warm, warp_, W_[0], C[0], (30, 170), .10), (.34 * (1 - worn) + .10 + .15 * warm, weft, W_[0], C[0], (24, 150), .10), (band * (.62 + .2 * mid) * (1 - warm) + .04 * worn, weft, W_[1], C[1], (20, 120), .12), (band * (.30 + .1 * mid) * (1 - warm), warp_, W_[1], C[1], (14, 60), .12),
        (.85 * warm * (.65 + .35 * fine), mix(out_, weft, np.clip(v / 16, 0, 1)), W_[2], C[2], (3, 20), .45), (1.1 * lip + .30 * np.exp(-((v - 5) / 2.6) ** 2) * (fine > .5), out_ + .55 * M.noise(3, 77), W_[3], C[3], (1.2, 5), .8)]
    for k, (t, a, w, c, l, turn) in enumerate(q): S += clip(lay(np.clip(t, 0, 1.12) * on, a, w, c, 400000, l, turn, 60 + k), al.buffer(-w * .35))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .15), size, g
def ashen2(seed, when, size, C=P4, drop=20, W_=(1.5, .5, .5, .4), sd=0, heat=(300., 420.), bands=(96., 176.), hole=1.):
    "Pale: loose threads both ways, thin in the middle, one dyed band; a breath of rose where it got warm, the lip charred and brittle."
    ru, n = ruler_of(seed, size); T = burn(size, seed, n, ruler=ru); g = [q for q in left(T[0], when, *T[1:], size, 1.) if q.area > drop]; M = Mat(size, 9.); x, y = M.x, M.y; al = unary_union(g); on = M.inside(al); from scipy.ndimage import distance_transform_edt as E_
    h, pad = T[3], T[4]; inner = (x > 11) & (x < size[0] - 11) & (y > 11) & (y < size[1] - 11); u = E_(np.where(inner, on > .5, True)) * .5; far = map_coordinates(np.clip(T[0] - when, 0, 90), [(y + pad) / h, (x + pad) / h], order=1, mode="nearest"); u = np.where(shapely.contains_xy(ru, x, y), u, np.minimum(u, far * .9 + .6)); u = gaussian_filter(u, 1.2)
    gy, gx = np.gradient(gaussian_filter(u, 4)); out_ = np.arctan2(gy, gx); low, mid, fine = M.fract(130, 1 + sd, 3), M.fract(34, 11 + sd, 4), M.fract(4, 21 + sd, 3); v = u * np.exp(-.42 * M.fract(30, 41 + sd, 3)); lip = np.exp(-(v / 2.1) ** 1.5); near = np.exp(-(np.hypot(x - heat[0], y - heat[1]) / 190) ** 2); reach = 3.5 + 62 * near * sig(M.fract(60, 71 + sd, 3) + .6); warm = np.exp(-(v / reach) ** 1.3) * (1 - .75 * lip); warp_ = 1.12 + .10 * M.noise(90, 5); weft = -.42 + .10 * M.noise(90, 6); ac = x * -.41 + y * .91 + 5 * low; band = np.maximum(sig((21 - np.abs(ac - bands[0])) / 1.), sig((3.2 - np.abs(ac - bands[0] - 34)) / .6)) + sig((9 - np.abs(ac - bands[1])) / .8) + sig((13 - np.abs(ac - 338)) / .9); band = np.clip(band, 0, 1); bare = 1 - sig((M.fract(46, 81 + sd, 4) - 1.25) / .10) * (1 - warm) * hole; worn = sig((low + .55 * mid + .2) / .45)
    S = []; q = [((.46 * worn + .16 + .4 * warm) * bare, warp_ + .16 * mid, W_[0], C[0], (30, 170), .10), ((.40 * (1 - worn) + .14 + .2 * warm) * bare, weft + .14 * M.noise(24, 88), W_[0], C[0], (24, 150), .10), (band * (.80 + .2 * mid) * (1 - .62 * warm), weft + .1 * mid, W_[1], C[1], (20, 120), .12), (band * (.42 + .2 * mid) * (1 - .8 * warm), warp_, W_[1], C[1], (14, 60), .12),
        ((1.0 * warm * (.62 + .30 * fine + .2 * mid)).clip(0) * sig((warm - .10 - .05 * fine) / .05), mix(out_, weft, np.clip(v / 22, 0, 1)), W_[2], C[2], (3, 26), .45), (1.1 * lip + .75 * near * np.exp(-(v / (.34 * reach + .1)) ** 2) * sig((fine + mid) / .3), out_ + .55 * M.noise(3, 77), W_[3], C[3], (1.2, 5), .8)]
    for k, (t, a, w, c, l, turn) in enumerate(q): S += clip(lay(np.clip(t, 0, 1.12) * on, a, w, c, 400000, l, turn, 60 + k), al.buffer(-w * .35))
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .15), size, g
def f2(): S, z, g = ashen(100, 131, (420., 594.)); print("pieces", [round(q.area) for q in g]); return S, z, [(120, 290), (30, 40), (300, 180)]
def f3(): S, z, g = ashen2(100, 131, (420., 594.)); print("pieces", [round(q.area) for q in g]); return S, z, [(150, 270), (60, 60), (280, 190)]
if __name__ == "__main__" and sys.argv[1] != "choose": [go(n) for n in sys.argv[1:]]
