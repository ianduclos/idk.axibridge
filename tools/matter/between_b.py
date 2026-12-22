from between_a import *
O = lambda f: (lambda q: np.c_[f(q), 0 * q[:, 0]])

def nib(p, n, w, k=1.):
    "A line drawn with n nibs side by side, w mm in all; k scales the nib."
    p = res(p, .4); t = np.gradient(p, axis=0); m = 9; g = np.hanning(m * 2 + 1); g /= g.sum(); t = np.c_[[np.convolve(np.pad(t[:, i], m, "edge"), g, "valid") for i in (0, 1)]].T
    t /= np.maximum(1e-6, np.hypot(*t.T))[:, None]; return [p + np.c_[-t[:, 1], t[:, 0]] * o * k for o in np.linspace(-w / 2, w / 2, n)]

def b01_sheet_with_an_edge():
    "The sheet has its own outline and most of the paper is left alone. What's hidden hangs half off it. The marks are cut from Hokusai's hand."
    W, H = 300, 218; m = snips("hokusai", 4); g = affinity.rotate(sb(24, 60, 152, 196), -8); s = rows(lambda i, j, u, v: m[i % 5], W, H, 7, 4.6, rowh=4.4, x0=10)
    a = Shape(g); s = [x["p"] for x in keep(pen(s), lambda q: a.d(q) > 0)]; r = Wire(hand("dance_thrusting", 6, 3, (70, 14, 220, 180)))
    return pen(s, RED, .42, lambda q: r.near(q)[2] * (r.near(q)[3] * 2.6 * ease(1 - r.near(q)[0] / 20))[:, None]) + pen(s, INK, .4) + pen(r.q, RED, .42), (W, H)

def b02_broad_nibs():
    "One line, one hand, two broad nibs. Red's is a twentieth wider than black's."
    W, H = 300, 218; p = hand("dance_levitation", 12, 4, (34, 34, 232, 150))[0]
    return [dict(p=q, w=.38, c=RED) for q in nib(p, 24, 34, 1.07)] + [dict(p=q, w=.38, c=INK) for q in nib(p, 24, 34)], (W, H)

def b03_rope_turned():
    "The rope sheet drawn by three pens. A big leaning plate turns blue, a disc turns red."
    W, H = 300, 218; s = [res(p, .4) for p in old("rope/final-f-past-7", (14, 16, 272, 186))]; a = Shape(affinity.rotate(sb(30, -10, 150, 230), 12)); b = Shape(Point(214, 112).buffer(66))
    return pen(s, BLUE, .6, lambda q: turn(q, a.c, .05) * a.inside(q, 8)[:, None]) + pen(s, RED, .6, lambda q: turn(q, b.c, -.09) * b.inside(q, 8)[:, None]) + pen(s, INK, .55), (W, H)

def b04_few_and_large():
    "Seven rows, marks as big as a thumb. Three pens can't agree over one plain slab."
    W, H = 218, 300; m = snips("matisse", 9, 9); s = rows(lambda i, j, u, v: m[(i + j) % 3], W, H, 33, 30, rowh=39, x0=10, y0=44, x1=226); g = Shape(affinity.rotate(sb(74, 60, 250, 196), -19))
    f = lambda v: lambda q: g.inside(q, 14)[:, None] * v
    return pen(s, RED, 1.1, f([5, 3.5])) + pen(s, BLUE, 1.1, f([-4, 5.5])) + pen(s, INK, .9), (W, H)

def b05_height_in_lines():
    "Straight lines only. A hand lies under them as a ridge three lines high, for red; for blue it's a valley."
    W, H = 218, 300; p = 2.6; s = [res(A([[x, 8], [x, H - 8]]), .5) for x in np.arange(9, W - 8, p)]; r = Wire(hand("river_oxbow", 8, 3, (30, 40, 160, 220))); h = lambda q: 3 * p * np.exp(-(r.near(q)[0] / 15) ** 2)
    return pen(s, RED, .55, O(h)) + pen(s, BLUE, .55, O(lambda q: -h(q))), (W, H)

def b06_colour_is_a_position():
    "One yellow, one red, one blue sheet, no black. Each of six overlapping plates puts the three pens in different places, and that alone makes its colour."
    W, H = 300, 218; r = np.random.default_rng(5); s = [res(A([[6, y], [W - 6, y]]), .5) for y in np.arange(7, H - 5, 1.9)]
    G = [Shape(g) for g in (affinity.rotate(sb(20, 30, 120, 190), 8), Point(150, 84).buffer(58), affinity.rotate(sb(110, 110, 290, 178), -13), affinity.rotate(sb(196, -20, 250, 150), 20), Point(66, 168).buffer(36), affinity.rotate(sb(150, 20, 280, 60), 31))]
    f = lambda i: lambda q: np.c_[0 * q[:, 0], sum(((k * (i + 1) * .37 + .2 * i) % 1.9) * (g.d(q) > 0) for k, g in enumerate(G, 1))]
    return pen(s, YELLOW, .62, f(0)) + pen(s, RED, .62, f(1)) + pen(s, BLUE, .62, f(2)), (W, H)

def b07_held_in_place():
    "Red drifts slowly out of step over the whole sheet. Only the hidden hand holds it still."
    W, H = 300, 218; s = rows("tooth", W, H, 3.3, 2.6, rowh=3.3); r = Wire(hand("aaron", 5, 2.6, (24, 14, 250, 190)))
    return pen(s, RED, .44, lambda q: (q - [150, 109]) * [.03, .05] * (1 - ease((17 - r.near(q)[0]) / 5))[:, None]) + pen(s, INK, .4), (W, H)

def b08_one_spiral():
    "The sheet is one line wound around a point near the corner. A plate crosses it."
    W, H = 300, 218; t = np.sqrt(np.linspace(1, (150 * 2 * np.pi) ** 2, 220000)); q = np.c_[np.cos(t), np.sin(t)] * (t / 2 / np.pi * 2.1)[:, None] + [86, 152]
    ok = (q[:, 0] > 7) & (q[:, 0] < W - 7) & (q[:, 1] > 7) & (q[:, 1] < H - 7); e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])); s = [res(q[a:b], .5) for a, b in zip(e[::2], e[1::2]) if b - a > 3]
    g = Shape(affinity.rotate(sb(96, 24, 268, 120), 14)); h = blob(hand("marden", 4, 1.6, (20, 30, 200, 170)), 8)
    return pen(s, RED, .5, lambda q: (g.d(q) > 0)[:, None] * [7., 4.]) + pen(s, BLUE, .5, lambda q: (h.d(q) > 0)[:, None] * [-1.1, .8]) + pen(s, INK, .4), (W, H)

def b09_black_gives_up():
    "Black covers the thing on the left and slowly stops coming. The colours go on without it."
    W, H = 300, 218; m = snips("ingres", 2); s = rows(lambda i, j, u, v: m[j % 7], W, H, 6, 4, rowh=4.1); rng = np.random.default_rng(3); r = Wire(hand("mime_mantis", 8, 3, (30, 10, 250, 200))); ends = {}
    f = lambda z: lambda q: (lambda d, t, n, k, u: (t * z[0] + n * (z[1] * k)[:, None]) * ease(1 - d / 16)[:, None])(*r.near(q))
    near = lambda q: r.near(q)[0] < 17; col = keep(pen(s, RED, .42, f((2.2, 0))) + pen(s, BLUE, .42, f((0, 1.9))), near); k = []
    for p in s: e = 95 + rng.exponential(48); q = p[p[:, 0] < e]; k += [dict(p=q, w=.4, c=INK)] if len(q) > 3 else []
    return col + k, (W, H)

def b10_wake():
    "Things that were pulled down through the wet sheet. Red is still being dragged below each of them."
    W, H = 218, 300; m = snips("fly_fru", 3); s = rows(lambda i, j, u, v: m[i % 4], W, H, 5, 3.8, rowh=4); yy, xx = np.mgrid[0:H + 1, 0:W + 1]; q = np.c_[xx.ravel(), yy.ravel()].astype(float)
    g = [Shape(affinity.rotate(sb(40, 30, 104, 58), 21)), Shape(Point(158, 92).buffer(21)), Shape(affinity.rotate(sb(60, 150, 74, 206), 40))]; M = np.max([z.inside(q, 3) for z in g], 0).reshape(xx.shape); F = np.zeros_like(M); c = np.zeros(W + 1)
    for y in range(H + 1): c = np.maximum(c * .986, M[y]); c = np.r_[c[0], (c[:-2] + 6 * c[1:-1] + c[2:]) / 8, c[-1]]; F[y] = c
    from scipy.ndimage import map_coordinates as mc
    return pen(s, RED, .42, lambda q: np.c_[1.0 * mc(F, [q[:, 1], q[:, 0]], order=1, mode="nearest"), 4.2 * mc(F, [q[:, 1], q[:, 0]], order=1, mode="nearest") ** 2]) + pen(s, INK, .4), (W, H)

def b11_rows_of_a_thing():
    "The mark is one of the first solids, twenty times. Red and blue were moved by a hand nobody drew."
    W, H = 300, 218; z = [p for p in old("edge/a-solids-6b")]; r = Wire(hand("river_threads", 3, 3, (10, 10, 280, 200))); s = []
    for j in range(4):
        for i in range(5): s += [res(p, .4) for p in fit(z, (16 + i * 55, 14 + j * 50, 46, 40))]
    f = lambda v, R: lambda q: r.band(q, R)[:, None] * v
    return pen(s, RED, .5, f([4.5, -1.5], 24)) + pen(s, BLUE, .5, f([-3, 3.5], 40)) + pen(s, INK, .42), (W, H)

def b12_written():
    "Rows of nothing written, every one different, in Matisse's hand. The three pens wrote the same page, and something big lay under two of them."
    W, H = 218, 300; m = snips("matisse", 3, 80); rng = np.random.default_rng(8); L = [(rng.uniform(16, 30), rng.uniform(120, 206)) for _ in range(60)]; k = rng.integers(0, 80, (60, 60)); s = rows(lambda i, j, u, v: m[k[j, i]], W, H, 7.5, 4.8, rowh=8.4, y0=16, x0=16, span=lambda j, y: L[j])
    g = blob(hand("river_bend", 9, 2, (20, 30, 190, 230)), 14); h = Shape(affinity.rotate(sb(30, 170, 190, 236), 15))
    return pen(s, RED, .5, lambda q: g.inside(q, 4)[:, None] * [2.3, 1.2]) + pen(s, BLUE, .5, lambda q: h.inside(q, 4)[:, None] * [-1.6, 2.2]) + pen(s, INK, .45), (W, H)
if __name__ == "__main__": main(globals())
