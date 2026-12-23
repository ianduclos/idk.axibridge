"A pale skin of fat strokes with some strokes missing, and a packed thing in the gap."
from r17_skin_lib import *
import sys, shapely.affinity as F
from r17_skin_q5 import loop
def packed(Ln, H, seed=0):
    "Stiff parts crowded into a slot Ln long, H high (local axes, slot along x, centred on y=0): long rods first, then plates over them."
    g = np.random.default_rng(seed); P = Pile(); bx = lambda a, b, c, d: shapely.box(min(a, b), min(c, d), max(a, b), max(c, d))
    for k in range(9):
        a = g.uniform(-.02, .7) * Ln; l = g.uniform(.2, .6) * Ln; y = (k - 4) * H / 9; h = (.5, .9, 1.3)[k % 3]; b = bx(a, a + l, y - h / 2 - .1, y + h / 2 + .1); P.put(b, ring(b, .3, K), .15)
    x = 0.
    while x < Ln:
        w = float(g.choice([.7, 1.1, 1.6, 2.4, 4.2, 7.], p=[.24, .24, .2, .16, .1, .06])); t = H / 2 * g.uniform(.45, .98); bt = -H / 2 * g.uniform(.45, .98); kind = g.random()
        if kind < .2: x += w * 1.3; continue
        if w > 3 and kind < .75: t, bt = H / 2 * .9, H / 2 * .1 if kind < .5 else -H / 2 * .3
        b = bx(x, x + w, bt, t)
        if w > 1.4 and g.random() < .3: b = b.difference(bx(x + w * .35, x + w * 2, (t + bt) / 2 - .7, (t + bt) / 2 + .8))
        s = (inside(rows((x - 1, bt - 1, w + 2, t - bt + 2), .37, .4, K, np.pi / 2), b) + ring(b, .3, K)) if g.random() < .52 or w < 1.2 else ring(b, .3, K); P.put(b, s, .18); x += w + float(g.choice([.35, .5, 1.1]))
    return P.S
def t1():
    sz = (420, 594); form = loop((60, 70), (190, 22), (340, 60), (392, 200), (330, 330), (376, 470), (250, 566), (110, 520), (44, 380), (76, 220)).intersection(sheet(sz)); a = np.radians(-63); u, m = A([np.cos(a), np.sin(a)]), A([-np.sin(a), np.cos(a)]); c = A([210, 300.]); g = np.random.default_rng(2); S = []; G = "#CECDC3"
    for v in np.arange(-60, 61):
        p = shapely.LineString([c + m * v * 4.7 - u * 500, c + m * v * 4.7 + u * 500]).intersection(form.buffer(-2.5))
        for q in shapely.get_parts(p):
            if q.length < 14: continue
            z = shapely.get_coordinates(q); s = (z - c) @ u; lo, hi = sorted((s[0], s[-1])); lo += 34 * g.random() ** 2.2
            segs = [(lo, hi)] if v not in (7, 8, 9) else [(lo, -62.), (96., hi)]
            for x0, x1 in segs:
                if x1 - x0 > 6: S.append(dict(p=A([c + m * v * 4.7 + u * x0, c + m * v * 4.7 + u * x1]), w=5., c=G))
    o = c + m * 8 * 4.7 + u * (-58.); R = lambda p: o + p[:, :1] * u + p[:, 1:] * m
    S += [dict(s, p=R(s["p"])) for s in packed(150, 13.2, 5)]
    return L.crop(S, (9, 9, 402, 576)), [(215, 230, 80, 80), (30, 30, 130, 100)], sz
def folded(Ln, H, out, seed=0):
    "One unlifted line folded into a slot (x along it): pitch grows from packed to loose, folds lean and miss the walls by unequal amounts; it leaves along `out` (local points)."
    g = np.random.default_rng(seed); x = 0.; P_ = []; k = 0
    while x < Ln:
        f = x / Ln; pitch = .43 + 9 * f ** 3.4 + (.8 * g.random() if g.random() < .08 else 0); hi = H / 2 * (1 - (.04 + .5 * g.random() ** 5 + .25 * f * g.random())); lean = (1.4 + 3 * f) * np.sin(x / 11.) + 2.4 * np.sin(x / 31. + 1); sgn = 1 if k % 2 else -1
        for t in (-.92, -.5, 0, .5, .92): P_.append((x + pitch * (t + 1) / 2 + lean * (1 - t * t) + .35 * lean * sgn * t, sgn * hi * t))
        x += pitch; k += 1
    p = np.vstack([P_, out]); d = np.r_[0, np.cumsum(np.maximum(np.hypot(*np.diff(p, axis=0).T), 1e-3) ** .5)]
    from scipy.interpolate import PchipInterpolator as PI
    t = np.linspace(0, d[-1], 60000); return res(np.c_[PI(d, p[:, 0])(t), PI(d, p[:, 1])(t)], .12)
def t2():
    sz = (420, 594); form = loop((66, 96), (180, 26), (322, 34), (394, 150), (386, 330), (326, 486), (200, 562), (84, 500), (34, 320)).intersection(sheet(sz)); a = np.radians(-63); u, m = A([np.cos(a), np.sin(a)]), A([-np.sin(a), np.cos(a)]); c = A([210, 300.]); g = np.random.default_rng(2); S = []; G = "#CECDC3"; gap = (6, 7, 8); x0 = -118.; top = None
    for v in np.arange(-60, 61):
        p = shapely.LineString([c + m * v * 4.7 - u * 500, c + m * v * 4.7 + u * 500]).intersection(form.buffer(-2.5))
        for q in shapely.get_parts(p):
            if q.length < 14: continue
            z = shapely.get_coordinates(q); s = (z - c) @ u; lo, hi = sorted((s[0], s[-1])); lo += 40 * g.random() ** 2.2
            if v in gap: top = hi if top is None else top; hi = x0 - 3 + 3 * (v == 7)
            if hi - lo > 6: S.append(dict(p=A([c + m * v * 4.7 + u * lo, c + m * v * 4.7 + u * hi]), w=5., c=G))
    o = c + m * 7 * 4.7 + u * x0; Ln = top - x0 - 26; loc = lambda P: np.c_[(A(P) - o) @ u, (A(P) - o) @ m]; end = o + u * Ln
    out = loc([end + u * 14 + m * 1, end + u * 30 + m * 9, (372, 34), (398, 96), (372, 190), (330, 262), (352, 340), (402, 372)]); f = folded(Ln, 12.4, out, 4); S.append(line(o + f[:, :1] * u + f[:, 1:] * m, .4, K, .004)); print("slot", Ln, "line m", along(f)[-1] / 1000)
    return L.crop(S, (9, 9, 402, 576)), [(130, 330, 90, 90), (230, 90, 110, 110)], sz
def meander(Ln, H, seed=0):
    "Round folds: across the slot by a sine, along it by a pitch that grows; the turns overhang."
    g = np.random.default_rng(seed); n = 400000; x = np.zeros(1); X = [0.]; hs = []
    while X[-1] < Ln: f = X[-1] / Ln; X.append(X[-1] + .47 + 13 * f ** 3. + (1.1 * g.random() if g.random() < .06 else 0)); hs.append(H / 2 * (1 - .06 - .45 * g.random() ** 4 - .25 * f * g.random()))
    k = np.arange(len(X)); t = np.linspace(0, len(X) - 1.5, max(60000, 60 * len(X))); hs = A(hs + [hs[-1]]); i = np.clip(np.round(t).astype(int), 0, len(hs) - 1)
    from scipy.interpolate import PchipInterpolator as PI
    b = PI(k, X)(t); pt = PI(k, X).derivative()(t); hh = PI(k, hs)(t); ph = np.pi * t; y = hh * np.sin(ph - np.pi / 2); lean = 2.6 * np.sin(b / 17.) + 1.6 * np.sin(b / 41. + 1)
    return res(np.c_[b + np.minimum(.42 * pt, 3.2) * np.sin(2 * ph) + lean * np.cos(ph - np.pi / 2) ** 2, y], .12)
def t3():
    sz = (420, 594); form = shapely.Polygon(curve((-60, 60), (120, 8), (300, 22), (384, 130), (352, 300), (330, 430), (232, 560), (90, 640), (-80, 560), (-90, 300), (-60, 60))).buffer(0).intersection(shapely.box(13, 13, 407, 581)); a = np.radians(-61); u, m = A([np.cos(a), np.sin(a)]), A([-np.sin(a), np.cos(a)]); c = A([190, 300.]); g = np.random.default_rng(2); S = []; G = "#CECDC3"; gap = (5, 6, 7); x0 = -128.; top = None
    for v in np.arange(-70, 71):
        p = shapely.LineString([c + m * v * 4.7 - u * 600, c + m * v * 4.7 + u * 600]).intersection(form.buffer(-2.5))
        for q in shapely.get_parts(p):
            if q.length < 14: continue
            z = shapely.get_coordinates(q); s = (z - c) @ u; lo, hi = sorted((s[0], s[-1])); lo += 46 * g.random() ** 2.2
            if v in gap: top = hi if top is None else top; hi = x0 - 3 + 3 * (v == 6)
            if hi - lo > 6: S.append(dict(p=A([c + m * v * 4.7 + u * lo, c + m * v * 4.7 + u * hi]), w=5., c=G))
    o = c + m * 6 * 4.7 + u * x0; Ln = top - x0 - 34; f = meander(Ln, 12.6, 4); f = o + f[:, :1] * u + f[:, 1:] * m; d = f[-1] - f[-12]; d /= np.hypot(*d); e = f[-1]
    tail = curve(f[-1], e + d * 9, (366, 52), (400, 96), (378, 214), (262, 330), (268, 420), (376, 446), (398, 540), (322, 566), (300, 520), (346, 500)); w = 120
    L_ = np.vstack([f, tail[1:]]); k = len(f); z = gaussian_filter1d(L_, 5, axis=0, mode="nearest"); mix = np.exp(-((np.arange(len(L_)) - k) / 60.) ** 2)[:, None]; L_ = L_ * (1 - mix) + z * mix
    S.append(line(res(L_, .15), .4, K, .004)); print("slot", Ln, "line m", along(L_)[-1] / 1000); return L.crop(S, (9, 9, 402, 576)), [(120, 330, 90, 90), (250, 60, 130, 130)], sz
def t4():
    sz = (420, 594); form = shapely.Polygon(curve((-60, 60), (120, 8), (300, 22), (384, 130), (352, 300), (330, 430), (232, 560), (90, 640), (-80, 560), (-90, 300), (-60, 60))).buffer(0).intersection(shapely.box(13, 13, 407, 581)); a = np.radians(-61); u, m = A([np.cos(a), np.sin(a)]), A([-np.sin(a), np.cos(a)]); c = A([190, 300.]); g = np.random.default_rng(2); S = []; G = "#CECDC3"; gap = (5, 6, 7); x0 = -128.; top = None
    for v in np.arange(-70, 71):
        p = shapely.LineString([c + m * v * 4.7 - u * 600, c + m * v * 4.7 + u * 600]).intersection(form.buffer(-2.5))
        for q in shapely.get_parts(p):
            if q.length < 14: continue
            z = shapely.get_coordinates(q); s = (z - c) @ u; lo, hi = sorted((s[0], s[-1])); lo += 46 * g.random() ** 2.2
            if v in gap: top = hi if top is None else top; hi = x0 - 3 + 3 * (v == 6)
            if hi - lo > 6: S.append(dict(p=A([c + m * v * 4.7 + u * lo, c + m * v * 4.7 + u * hi]), w=5., c=G))
    o = c + m * 6 * 4.7 + u * x0; Ln = top - x0 - 34; f = meander(Ln, 12.6, 4); f = o + f[:, :1] * u + f[:, 1:] * m; d = f[-1] - f[-12]; d /= np.hypot(*d); e = f[-1]
    o2 = A([318, 566.]); f2 = meander(118, 12.6, 9)[::-1]; f2 = o2 + f2[:, :1] * u + f2[:, 1:] * m; d2 = f2[12] - f2[0]; d2 /= np.hypot(*d2)
    tail = curve(e, e + d * 9, (362, 50), (401, 104), (384, 214), (318, 306), (330, 392), f2[0] - d2 * 26, f2[0] - d2 * 8, f2[0]); L_ = np.vstack([f, tail[1:-1], f2]); z = gaussian_filter1d(L_, 5, axis=0, mode="nearest"); ks = (len(f), len(f) + len(tail) - 2)
    mix = np.maximum(*[np.exp(-((np.arange(len(L_)) - k) / 60.) ** 2) for k in ks])[:, None]; L_ = L_ * (1 - mix) + z * mix
    S.append(line(res(L_, .15), .4, K, .004)); print("slot", Ln, "line m", along(L_)[-1] / 1000); return L.crop(S, (9, 9, 402, 576)), [(120, 330, 90, 90), (290, 450, 110, 125)], sz
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(show("q7-" + n, r[0], T, *([r[2]] if len(r) > 2 else []), boxes=r[1]))
