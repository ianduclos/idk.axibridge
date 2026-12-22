from between_c import *
def lines(W, H, p, ang=0., m=10, d=.6):
    "Straight lines at an angle over the whole sheet, inside a margin."
    L = np.hypot(W, H); c, s = np.cos(ang), np.sin(ang); b = sb(m, m, W - m, H - m); out = []
    for o in np.arange(-L / 2, L / 2, p):
        g = b.intersection(shapely.LineString([(W / 2 - s * o - c * L, H / 2 + c * o - s * L), (W / 2 - s * o + c * L, H / 2 + c * o + s * L)]))
        if g.length > 2: out.append(res(A(g.coords), d))
    return out
def spiral(c, p, W, H, m=10, d=.6):
    R = max(np.hypot(x - c[0], y - c[1]) for x in (0, W) for y in (0, H)); t = np.arange(0, 1, 1e-7) ; N = int(R / p); th = np.sqrt(np.linspace(0, 1, int(np.pi * R * R / p / .8))) * N * 2 * np.pi; q = np.c_[np.cos(th), np.sin(th)] * (th / 2 / np.pi * p)[:, None] + c
    ok = (q[:, 0] > m) & (q[:, 0] < W - m) & (q[:, 1] > m) & (q[:, 1] < H - m); e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])); return [res(q[a:b], d) for a, b in zip(e[::2], e[1::2]) if b - a > 4]
def ridge(r, w): return lambda q: np.exp(-(r.near(q)[0] / w) ** 2)
def inbox(g, W, H, m=10): return lambda q: (q[:, 0] > m) & (q[:, 0] < W - m) & (q[:, 1] > m) & (q[:, 1] < H - m)

def d01_dense_ridges():
    "b05 again, five times the lines. Your rope sheet lies under it as ridges four lines high."
    W, H = 560, 760; p = 1.7; s = lines(W, H, p, np.pi / 2); r = Wire(old("rope/final-run-past-25", (20, 60, 520, 640))); h = ridge(r, 13)
    return pen(s, RED, .42, O(lambda q: 4 * p * h(q))) + pen(s, BLUE, .42, O(lambda q: -4 * p * h(q))), (W, H)

def d02_spiral_from_outside():
    "The spiral, with its centre far off the sheet. The x-ray you called wtf is under it."
    W, H = 700, 520; s = spiral((-90, 640), 2.3, W, H); r = Wire(old("xray/e05", (150, 14, 420, 494))); a = blob(hand("marden", 4, 1.6, (330, 40, 350, 440)), 20)
    return pen(s, RED, .5, shove(r, 15, 2.6, 1.5)) + pen(s, BLUE, .5, lambda q: a.inside(q, 1)[:, None] * [-1.3, -.9]) + pen(s, INK, .42), (W, H)

def d03_no_black_large():
    "a07 on a sheet five times larger, over the rack of parts. No black pen."
    W, H = 700, 500; s = rows("latch", W, H, 5, 3.6, x0=10, x1=W - 10, y0=16, y1=H - 8); r = Wire(old("xray/c01", (-60, -70, 860, 640)))
    f = lambda z: lambda q: (lambda d, t, n, k, u: (t * 1.3 + n * k[:, None] * .9) * (z * ease(1 - d / 11))[:, None])(*r.near(q))
    return pen(s, RED, .55, f(1)) + pen(s, BLUE, .55, f(-1)), (W, H)

def pixels(q, p, cell, z, W): return np.c_[0 * q[:, 0], z]
def d04_blurred_pixels():
    "Colour is a position again, with no plates. A solid drawing out of focus tells three pens where to stand, cell by cell."
    W, H = 600, 440; p = 2.2; c = 5.; s = lines(W, H, p, 0, d=.5); im = Image.new("L", (1200, 880), 0); d = ImageDraw.Draw(im); [d.line([tuple(v) for v in z * 2], fill=255, width=26) for z in old("solids/f-gb-101", (-20, -30, 640, 500))]
    a = np.array(im) / 255.; G = [Grid(a, W, H, b) for b in (7, 17, 36)]
    def f(i): return lambda q: np.c_[0 * q[:, 0], np.round(G[i].at((np.floor(q / c) + .5) * c) * [1., 1.7, 2.6][i] * 6) / 6 * p]
    return pen(s, YELLOW, .72, f(0)) + pen(s, RED, .72, f(1)) + pen(s, BLUE, .72, f(2)), (W, H)

def _thing(x, y, z):
    tor = np.hypot(np.hypot(x + .25, z) - .52, y) - .17; bx = lambda x, y, z, a, b, c: np.maximum(np.maximum(abs(x) - a, abs(y) - b), abs(z) - c); b = bx(x - .45, y - .1, z - .1, .16, .72, .3); cyl = np.maximum(np.hypot(x - .1, y + .35) - .15, abs(z) - .8)
    return np.minimum(np.minimum(tor, np.maximum(b, -(np.hypot(y - .35, z - .1) - .17))), cyl)

def d05_depth_in_three_pens():
    "A solid thing as a depth map. Red knows how near it is, blue how it leans sideways, yellow how it leans up. Nobody knows its outline."
    W, H = 640, 480; p = 2.; s = lines(W, H, p, 0, d=.5); D = Grid(solid_depth(_thing, W, H, 900, (.7, .5), .95), W, H); E = Grid(D.a, W, H, 1.6); S = lambda q: np.clip(E.slope(q) * 260, -1, 1)
    return pen(s, YELLOW, .62, lambda q: np.c_[0 * q[:, 0], S(q)[:, 1] * p]) + pen(s, RED, .62, lambda q: np.c_[0 * q[:, 0], -D.at(q) * 9 * p]) + pen(s, BLUE, .62, lambda q: np.c_[0 * q[:, 0], S(q)[:, 0] * p]), (W, H)

def d06_a_print_underneath():
    "A Hokusai print lies under a spiral sheet. Where it is dark, red and blue step aside."
    W, H = 640, 480; f = sorted((ROOT / ".local/gesture/corpus/hokusai").rglob("*.jpg"), key=lambda z: -z.stat().st_size)[0]; im = Image.open(f).convert("L"); w, h = im.size; k = min(w / W, h / H) * .82; im = im.crop((int(w / 2 - W * k / 2), int(h / 2 - H * k / 2), int(w / 2 + W * k / 2), int(h / 2 + H * k / 2))).resize((1280, 960), Image.LANCZOS)
    a = 255. - np.array(im); lo, hi = np.percentile(a, [20, 97]); G = Grid(np.clip((a - lo) / (hi - lo), 0, 1), W, H, .6); s = spiral((760, -140), 1.9, W, H, d=.5)
    return pen(s, RED, .45, lambda q: G.at(q)[:, None] * [.75, .6]) + pen(s, BLUE, .45, lambda q: G.at(q)[:, None] * [-.75, -.6]) + pen(s, INK, .3), (W, H)

def d07_filled_faces():
    "Fills used as fills. Each face of a solid gets its own sheet and its own quarrel. The outline is not drawn."
    W, H = 600, 480; L, n = faces(old("solids/f-08", (60, 20, 480, 440)), W, H, 7); rng = np.random.default_rng(4); out = []; P = [(RED, BLUE), (BLUE, YELLOW), (GREEN, MAGENTA), (RED, GREEN)]
    for j in range(1, n + 1):
        here = lambda q, j=j: L.at(q, 0) == j; ang = [0, np.pi / 2, .5, -.7][j % 4]; p = [2., 2.6, 1.7, 3.2][(j * 7) % 4]; s = [x["p"] for x in keep(pen(lines(W, H, p, ang)), here)]; c = A([rng.uniform(150, 450), rng.uniform(120, 360)]); a, b = P[j % 4]; v = [.045, -.03, .06, -.05][j % 4]
        out += pen(s, a, .45, lambda q: turn(q, c, v)) + (pen(s, b, .45, lambda q: (q - c) * v) if j % 3 else []) + pen(s, INK, .38)
    return out, (W, H)

def d08_loops_that_hold():
    "One Gesture hand, drawn. Four of the rooms it closes hold a dense sheet that has slipped; the rest of the paper is left alone."
    W, H = 640, 460; z = hand("mime_mantis", 5, 7, (40, 26, 560, 410)); L, n = faces(z, W, H, 1.2, .4, 200); r = Wire(hand("river_oxbow", 8, 3, (60, 30, 520, 400))); out = []; sz = [(np.sum(L.a == j), j) for j in range(1, n + 1)]; pick = [j for _, j in sorted(sz)[::-1][:4]]
    for i, j in enumerate(pick):
        s = [x["p"] for x in keep(pen(rows("latch", W, H, 4.6, 3.3, d=.3) if i % 2 else lines(W, H, 1.9, np.pi / 2)), lambda q, j=j: L.at(q, 0) == j)]; out += pen(s, RED, .45, shove(r, 60, 2.2, 1.2)) + pen(s, BLUE, .45, shove(r, 60, -1.2, 1.6))
    return out + pen([res(p, .5) for p in z], INK, .9), (W, H)

def d09_fill_that_leaves():
    "A sewn cloth from round 3 as the place. Its fill is held in some parts and has slid out of others, all in one piece."
    W, H = 640, 500; z = old("solids/f-s02-13", (150, 18, 330, 464)); L, n = faces(z, W, H, 4, .5, 80); s = rows("crook", W, H, 4.4, 3.2); out = []; rng = np.random.default_rng(3)
    for j in range(1, n + 1):
        t = [x["p"] for x in keep(pen(s), lambda q, j=j: L.at(q, 0) == j)]
        if not t: continue
        go = j % 2 == 0; v = A([rng.uniform(60, 130) * rng.choice([-1, 1]), rng.uniform(-30, 40)]) if go else A([0, 0]); a = rng.uniform(-.2, .2) if go else 0; c = np.vstack(t).mean(0); m = lambda q: turn(q, c, a) + v
        out += pen(t, INK, .42, m) + pen(t, RED if j % 3 else BLUE, .45, lambda q: m(q) + [1.5, 1.3])
    return out + pen(z, INK, .55), (W, H)

def d10_three_sheets_one_hand():
    "Three sheets with their own edges on a large bare paper. One long hand passes under all of them and shows as a line only between them."
    W, H = 760, 520; r = Wire(hand("dance_thrusting", 6, 3.4, (40, 40, 680, 440))); G = [Shape(affinity.rotate(sb(50, 90, 250, 420), -7)), Shape(affinity.rotate(sb(330, 40, 560, 210), 5)), Shape(affinity.rotate(sb(470, 270, 700, 470), 12))]
    T = [rows("crook", W, H, 4.2, 3.1), lines(W, H, 1.9, np.pi / 2 + .09), rows("latch", W, H, 5, 3.6)]; C = [(RED, BLUE), (RED, BLUE), (RED, BLUE)]; out = []
    for g, t, (a, b) in zip(G, T, C):
        s = [x["p"] for x in keep(pen(t), lambda q, g=g: g.d(q) > 0)]; out += pen(s, a, .45, shove(r, 26, 0, 2.6)) + pen(s, b, .45, shove(r, 26, 2.4, 0)) + pen(s, INK, .4)
    return out + keep(pen(r.q, INK, .8), lambda q: np.max([g.d(q) for g in G], 0) < 0), (W, H)

def d11_arch_with_weather():
    "The arch study again, stranger: the rooms it closes are filled, and something large turns under half of it."
    from gesture import kit
    W, H = 720, 480; z = kit.run(json.loads((ROOT / "tools/gesture/results/arch-2-15002.recipe.json").read_text())); k = 2.4; q0 = [(res(A(i.points, float) * k, .6), i.pen, i.filled) for i in z.inks if len(i.points) > 2]; Z = [p for p, _, f in q0 if not f]
    L, n = faces(Z, W, H, 1.4, .5, 160); g = Shape(affinity.rotate(sb(330, -60, 560, 560), 14)); t = lines(W, H, 1.8, .3); out = []
    s = [x["p"] for x in keep(pen(t), lambda q: (L.at(q, 0) > 0) & (L.at(q, 0) % 3 != 0))]; mv = lambda q: turn(q, g.c, .05) * g.inside(q, 2)[:, None]
    out += pen(s, RED, .45, lambda q: mv(q) + g.inside(q, 2)[:, None] * [.0, .9]) + pen(s, INK, .4)
    for p, w, f in q0: out += [dict(p=p + mv(p), w=max(.6, w * 1.6), c=RED), dict(p=p, w=max(.6, w * 1.6), c=INK)]
    return out, (W, H)

def d12_vertigo():
    "c03's three sizes with straight lines both ways, and the point where they agree is off the paper. A solid holds part of it still."
    W, H = 600, 600; s = lines(W, H, 2.6, .12) + lines(W, H, 2.6, .12 + np.pi / 2); c = A([660., 180.]); r = Shape(shapely.buffer(shapely.geometry.MultiLineString(old("solids/f-12", (60, 80, 460, 450))), 9)); hold = lambda q: 1 - ease((r.d(q) + 3) / 3)
    return pen(s, RED, .42, lambda q: (q - c) * .02 * hold(q)[:, None]) + pen(s, BLUE, .42, lambda q: (q - c) * -.02 * hold(q)[:, None]) + pen(s, INK, .34), (W, H)

def d13_rope_below_large():
    "a01 at more than twice the size, over the rope you kept with the four bones. Marks stay small."
    W, H = 720, 540; s = rows("crook", W, H, 4, 3, x0=10, x1=W - 10, y0=14, y1=H - 8); r = Wire(old("rope/h-scale-1", (20, 20, 680, 500)))
    return pen(s, RED, .42, shove(r, 13, 2.2, 0)) + pen(s, BLUE, .42, shove(r, 9, 0, 1.7)) + pen(s, INK, .4), (W, H)
if __name__ == "__main__": main(globals(), "between-d")
