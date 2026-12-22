from between_b import *
def shove(r, R, a, n_, sided=True): return lambda q: (lambda d, t, n, k, u: (t * a + n * ((k if sided else 1 + 0 * k) * n_)[:, None]) * ease(1 - d / R)[:, None])(*r.near(q))

def c01_one_line_becomes_the_sheet():
    "One line per pen, start to end. It wanders in, becomes rows, forgets, and wanders out. The pens agree while it wanders."
    W, H = 300, 218; m = snips("matisse", 6, 40); rng = np.random.default_rng(2); a = hand("matisse", 21, 1.4, (8, 8, 120, 84))[0]; b = hand("dance_levitation", 4, 1.5, (186, 128, 106, 82))[0]; R = []
    for j in range(24):
        y = 58 + j * 5.2; n = 13 + int(5 * np.sin(j * .5)) ; x = np.arange(n) * 7.5 + 92 + 10 * np.sin(j * .23); q = np.vstack([m[(i + j // 6) % 6] * [7.5, 5] + [xx, y] for i, xx in enumerate(x)]); R.append(q if j % 2 == 0 else q[::-1])
    p = res(np.vstack([a if a[-1, 1] > a[0, 1] else a[::-1], *R, b if np.hypot(*(b[0] - R[-1][-1])) < np.hypot(*(b[-1] - R[-1][-1])) else b[::-1]]), .35); g = blob(hand("river_oxbow", 2, 1.6, (96, 50, 130, 140)), 10); h = Shape(Point(196, 150).buffer(40))
    return pen([p], RED, .5, lambda q: g.inside(q, 5)[:, None] * [2.4, 1.6]) + pen([p], BLUE, .5, lambda q: h.inside(q, 5)[:, None] * [-2., 2.4]) + pen([p], INK, .5), (W, H)

def c02_strata():
    "One long row in Hokusai's hand, sixty times, each a little lower. Under two of the pens lies a stone."
    W, H = 300, 218; m = snips("hokusai", 12, 12, long=(.05, .1)); row = np.vstack([m[i % 9] * [44, 24] + [44 * i - 6, 0] for i in range(7)]); row = res(row, .4); s = [row + [j * .5, 34 + j * 2.7] for j in range(64)]
    g = Shape(Polygon(res(hand("ingres", 5, 1., (90, 30, 150, 160))[0], 1)).buffer(0).buffer(6)); s = [x["p"] for x in keep(pen(s), lambda q: (q[:, 0] > 7) & (q[:, 0] < W - 7) & (q[:, 1] < H - 7))]
    return pen(s, RED, .42, lambda q: g.inside(q, 22)[:, None] * [0, -5.4]) + pen(s, BLUE, .42, lambda q: g.inside(q, 22)[:, None] * [0, 2.7]) + pen(s, INK, .36), (W, H)

def c03_one_point_in_focus():
    "The same written page at three sizes. They agree at one point and nowhere else."
    W, H = 300, 218; m = snips("dance_thrusting", 5, 60); rng = np.random.default_rng(4); k = rng.integers(0, len(m), (60, 60)); s = rows(lambda i, j, u, v: m[k[j, i]], W, H, 8, 5, rowh=6.4, x0=16, y0=18, x1=W - 14, y1=H - 12); c = A([206, 82])
    return pen(s, RED, .5, lambda q: (q - c) * .035) + pen(s, BLUE, .5, lambda q: (q - c) * -.035) + pen(s, INK, .42), (W, H)

def c04_a_whole_gesture_study():
    "The arch study you called excellent, drawn by three pens. A tall plate and a disc nobody drew move two of them."
    from gesture import kit
    W, H = 300, 200; z = kit.run(json.loads((ROOT / "tools/gesture/results/arch-2-15002.recipe.json").read_text())); s = [(res(A(i.points, float), .4), i.pen, i.filled) for i in z.inks if len(i.points) > 2]
    a = Shape(affinity.rotate(sb(150, -20, 226, 220), 11)); b = Shape(Point(84, 74).buffer(58)); out = []
    for c, f in ((RED, lambda q: a.inside(q, 2)[:, None] * [5, 3.4]), (BLUE, lambda q: b.inside(q, 2)[:, None] * [-3.6, 4.4]), (INK, None)):
        for p, w, fl in s:
            q = p + f(p) if f else p; out.append(dict(p=q, w=max(w, .4), c=c))
            if fl and Polygon(q).is_valid:
                g = Polygon(q); y0, y1 = q[:, 1].min(), q[:, 1].max()
                for y in np.arange(y0, y1, .38):
                    l = g.intersection(shapely.LineString([(-9, y), (W + 9, y)])); out += [dict(p=A(t.coords), w=.42, c=c) for t in getattr(l, "geoms", [l]) if t.geom_type == "LineString" and len(t.coords) > 1]
    return out, (W, H)

def c05_a_solid_too_big():
    "The first solid, larger than the sheet, by three pens. A hand crosses it and takes two of them along."
    W, H = 300, 218; s = [res(p, .4) for p in old("edge/a-solids-2", (-30, -60, 330, 330))]; r = Wire(hand("river_bend", 3, 2, (30, 10, 250, 200)))
    return pen(s, RED, .75, shove(r, 40, 9, 2)) + pen(s, BLUE, .75, shove(r, 40, -7, -4)) + pen(s, INK, .6), (W, H)

def c06_three_copyists():
    "Nothing is hidden. Three people copy one page and each starts from their own row above, so small slips add up."
    W, H = 218, 300; m = snips("shikasta", 3, 40) if False else snips("ingres", 8, 40); out = []; s = rows(lambda i, j, u, v: m[(i * 3) % 7], W, H, 8, 5, rowh=5.4, x0=12, y0=16, x1=W - 14)
    from scipy.ndimage import gaussian_filter1d
    for c, seed in ((RED, 1), (BLUE, 6)):
        r = np.random.default_rng(seed); X = np.linspace(0, W, 120); o = np.zeros((120, 2))
        for p in s:
            o = o * 1.012 + np.c_[gaussian_filter1d(r.normal(size=120), 9), gaussian_filter1d(r.normal(size=120), 9)] * [1.5, 1.5]; out.append(dict(p=p + np.c_[np.interp(p[:, 0], X, o[:, 0]), np.interp(p[:, 0], X, o[:, 1])], w=.45, c=c))
    return out + pen(s, INK, .4), (W, H)

def c07_four_loops():
    "Your four loops from round 1. Three pens, one slab."
    W, H = 300, 218; s = [res(p, .4) for p in old("tool/p1-wheel_boxes")]; g = Shape(affinity.rotate(sb(96, 20, 214, 150), 27))
    return pen(s, RED, .8, lambda q: g.inside(q, 1.5)[:, None] * [7, -5]) + pen(s, BLUE, .8, lambda q: g.inside(q, 1.5)[:, None] * [-5, 8]) + pen(s, INK, .55), (W, H)

def c08_calm_figure():
    "The pens disagree everywhere, each in its own weather. One figure is the only place where they are quiet."
    W, H = 218, 300; from fill_core import nz
    m = snips("marden", 5, 30); s = rows(lambda i, j, u, v: m[j % 3], W, H, 9, 6, rowh=4.6, x0=8, x1=W - 8); g = blob(hand("dance_thrusting", 9, 2, (24, 30, 170, 240)), 9); f = [nz(k, 4, 2.) for k in (3, 4, 5, 6)]
    def away(i): return lambda q: np.c_[f[i](q[:, 0] / W, q[:, 1] / H), f[i + 1](q[:, 0] / W, q[:, 1] / H)] * 3.4 * (1 - ease((g.d(q) + 5) / 5))[:, None]
    return pen(s, RED, .5, away(0)) + pen(s, BLUE, .5, away(2)) + pen(s, INK, .36, None), (W, H)

def c09_a_metre():
    "A metre wide, the pen at its real size. The writing keeps to its own ragged field; what lies under it goes on past the field's edge."
    W, H = 1000, 640; m = snips("matisse", 14, 60) ; n = snips("fly_open", 4, 20); rng = np.random.default_rng(12); ph = rng.uniform(0, 6, 4); k = rng.integers(0, 9, (200, 200))
    L = lambda j, y: (70 + 60 * np.sin(y / 90 + ph[0]) + rng.uniform(0, 22), 560 + 170 * np.sin(y / 130 + ph[1]) + rng.exponential(60)); s = rows(lambda i, j, u, v: (m if j % 23 < 17 else n)[(k[j // 6, i] + i) % 20], W, H, 13, 8, rowh=8.6, x0=20, y0=70, y1=560, span=L)
    r = Wire(hand("dance_levitation", 12, 3, (180, 40, 760, 560))); near = lambda q: (r.near(q)[0] < 44); t = rows(lambda i, j, u, v: (m if j % 23 < 17 else n)[(k[j // 6, i] + i) % 20], W, H, 13, 8, rowh=8.6, x0=20, y0=70, y1=560)
    return keep(pen(t, RED, .6, shove(r, 44, 6, 0)) + pen(t, BLUE, .6, shove(r, 44, 0, 5)), near) + pen(s, INK, .55), (W, H)

def c10_lines_that_end():
    "Only straight lines, and they stop when they like. Red rises over the hand, blue sinks. Where the lines run out the relief simply ends."
    W, H = 300, 218; p = 2.4; rng = np.random.default_rng(3); X = np.arange(12, W - 10, p); w = 60 + 40 * np.sin(X / 31) + rng.exponential(22, len(X)); y = 24 + 26 * np.cos(X / 47); s = [res(A([[x, a], [x, min(H - 8, a + b)]]), .5) for x, a, b in zip(X, y, w + 40)]
    r = Wire(hand("dance_thrusting", 2, 2.4, (24, 20, 250, 170))); h = lambda q: 3.5 * p * np.exp(-(r.near(q)[0] / 12) ** 2)
    return pen(s, RED, .5, O(h)) + pen(s, BLUE, .5, O(lambda q: -h(q))), (W, H)
if __name__ == "__main__": main(globals())
