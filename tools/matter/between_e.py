from between_d import *
YN = lambda v: (lambda q: np.c_[0 * q[:, 0], v(q)]); XN = lambda v: (lambda q: np.c_[v(q), 0 * q[:, 0]])
def raster(strokes, W, H, w=3., step=.5, blur=0.):
    "Any strokes as a Grid, 1 on the line and 0 off it."
    im = Image.new("L", (int(W / step), int(H / step)), 0); d = ImageDraw.Draw(im); [d.line([tuple(v) for v in p / step], fill=255, width=max(1, int(w / step)), joint="curve") for p in strokes]; return Grid(np.array(im) / 255., W, H, blur)
def tubes(strokes, W, H, r, lift, step=.5):
    "Lines as round bodies that pass over and under each other. Height in mm. r(u), lift(u) along the whole length."
    h, w = int(H / step), int(W / step); z = np.zeros((h, w)); q = np.vstack([res(p, 1.) for p in strokes]); n = len(q)
    for i, (x, y) in enumerate(q):
        R = r(i / n); L = lift(i / n); a, b, c, d = int((x - R) / step), int((x + R) / step) + 1, int((y - R) / step), int((y + R) / step) + 1; a, c = max(a, 0), max(c, 0)
        if a >= min(b, w) or c >= min(d, h): continue
        X, Y = np.meshgrid(np.arange(a, min(b, w)) * step - x, np.arange(c, min(d, h)) * step - y); t = R * R - X * X - Y * Y; z[c:min(d, h), a:min(b, w)] = np.maximum(z[c:min(d, h), a:min(b, w)], np.where(t > 0, np.sqrt(np.maximum(t, 0)) + L, 0))
    return z

def e01_only_the_weight():
    "One black spiral that never leaves its path. Only its thickness changes, and it knows your 2024 picture."
    W, H = 460, 800; G = picture(W, H, .5); s = spiral((-60, 300), 3., W, H, d=.5); return pen(s, INK, lambda q: .16 + 2.3 * G.at(q) ** 1.2), (W, H)
def picture(W, H, blur):
    im = np.array(Image.open(ROOT / ".local/gesture/ref/ian-regimes-sd-2024.png").convert("L").crop((40, 64, 1030, 1862)), float); return Grid(np.clip((225 - im) / 190, 0, 1), W, H, blur)

def e02_your_picture_three_pens():
    "The same picture. Red gets thick where it is dark, blue is pushed by its edges, black goes thin and lets them through."
    W, H = 460, 800; p = 2.3; G = picture(W, H, 1.); B = picture(W, H, 5.); s = lines(W, H, p, .05, d=.5)
    return pen(s, RED, lambda q: .2 + 1.2 * G.at(q), YN(lambda q: B.at(q) * 3 * p)) + pen(s, BLUE, lambda q: .2 + 1. * B.at(q), YN(lambda q: -G.at(q) * 1.2 * p)) + pen(s, INK, lambda q: .5 - .5 * B.at(q)), (W, H)

def e03_ridges_lit():
    "The dense ridges, lit from one side. The lines swell in the shade and nearly vanish in the light, and each colour has its own lamp."
    W, H = 760, 560; p = 1.9; h = Grid(tubes(old("rope/h-scale-1", (30, 30, 700, 500)), W, H, lambda u: 13, lambda u: 0) / 13, W, H, 1.6); s = lines(W, H, p, 0, d=.5)
    lamp = lambda a: lambda q: .1 + .95 * np.clip(.35 + (h.slope(q) @ A([np.cos(a), np.sin(a)])) * 7, 0, 1)
    return pen(s, RED, lamp(2.4), YN(lambda q: -4 * p * h.at(q))) + pen(s, BLUE, lamp(-.6), YN(lambda q: -4 * p * h.at(q) + .5)) + pen(s, INK, lamp(1.2), YN(lambda q: -4 * p * h.at(q))), (W, H)

def e04_gathered():
    "The lines are pulled towards a hidden hand, red hard, blue the other way. Tone comes only from how close the lines stand."
    W, H = 700, 520; p = 2.4; r = Wire(hand("marden", 4, 2.6, (50, 40, 600, 440))); s = lines(W, H, p, np.pi / 2, d=.5)
    def f(z, R): return lambda q: (lambda d, t, n, k, u: (-n * k[:, None]) * (z * d * np.exp(-(d / R) ** 2))[:, None])(*r.near(q))
    return pen(s, RED, .5, f(.85, 26)) + pen(s, BLUE, .5, f(-.8, 20)) + pen(s, INK, .34, f(.4, 40)), (W, H)

def e05_only_the_moire_breaks():
    "Two sheets of straight lines, almost parallel. Inside the hidden thing one of them slips by half a step: the lines hardly change, the big bands jump."
    W, H = 720, 540; p = 2.; g = blob(hand("dance_thrusting", 6, 2.6, (70, 40, 580, 460)), 17); a = lines(W, H, p, .0, d=.5); b = lines(W, H, p * 1.012, .022, d=.5); f = lambda z: YN(lambda q: z * p * g.inside(q, 1.))
    return pen(a, INK, .75) + pen(b, RED, .7, f(.5)) + pen(lines(W, H, p * .985, -.018, d=.5), YELLOW, .8, f(-.5)), (W, H)

def e06_muddy_rooms():
    "The filled faces, so close that they run off the paper. Four pens per face, each a little off in angle and pitch. No outline."
    W, H = 720, 540; Z = [turn(p, A([W / 2, H / 2]), .35) + p for p in old("solids/f-08", (-190, -130, 1100, 800))]; L, n = faces(Z, W, H, 7); L.a[L.a == 0] = n + 1; rng = np.random.default_rng(8); out = []; C = [YELLOW, RED, BLUE, GREEN, MAGENTA, ORANGE, CYAN]
    for j in range(1, n + 2):
        ang = rng.uniform(0, np.pi); p = rng.choice([1.9, 2.3, 2.8]); k = rng.choice(4) if j <= n else 0; use = [[YELLOW, RED, BLUE], [GREEN, MAGENTA, YELLOW], [ORANGE, BLUE, GREEN], [CYAN, RED, ORANGE]][k]
        for i, c in enumerate(use): out += keep(pen(lines(W, H, p * (1 + .02 * i * rng.choice([-1, 1])), ang + .045 * i * rng.choice([-1, 1]), d=.5), c, .3 * p), lambda q, j=j: L.at(q, 0) == j)
    return out, (W, H)

def e07_vertigo_with_weight():
    "Vertigo again, on a slanted grid. The lines grow heavy towards one corner and the solid holds still without them."
    W, H = 640, 640; s = lines(W, H, 3., .5, d=.5) + lines(W, H, 3., .5 + 2.1, d=.5); c = A([-70., 520.]); r = blob(old("xray/e05", (90, 40, 470, 560)), 8); hold = lambda q: 1 - ease((r.d(q) + 3) / 3); far = lambda q: np.hypot(*(q - c).T) / 800
    return pen(s, RED, lambda q: .12 + .8 * far(q) ** 2, lambda q: (q - c) * .017 * hold(q)[:, None]) + pen(s, BLUE, lambda q: .75 - .6 * far(q), lambda q: (q - c) * -.017 * hold(q)[:, None]) + pen(s, INK, lambda q: .16 + .4 * hold(q) * far(q)), (W, H)

def e08_knotted_body():
    "A line by one of the hands, given a body that swells and passes over itself. Three pens read its height and its two slopes, as in the depth sheet."
    W, H = 760, 560; p = 2.; z = tubes(hand("river_oxbow", 8, 3, (90, 80, 580, 400)), W, H, lambda u: 20 + 15 * np.sin(u * 23) + 8 * np.sin(u * 61), lambda u: 34 + 30 * np.sin(u * 37)); D = Grid(z / 90, W, H, .4); E = Grid(z / 90, W, H, 2.2); T = lambda q: np.clip(E.slope(q) * 32, -1, 1); s = lines(W, H, p, 0, d=.5)
    return pen(s, YELLOW, .72, YN(lambda q: T(q)[:, 1] * p)) + pen(s, RED, .66, YN(lambda q: -D.at(q) * 9 * p)) + pen(s, BLUE, .66, YN(lambda q: T(q)[:, 0] * p)), (W, H)

def e09_sheets_that_overlap():
    "Three sheets again, but too large for the paper and lying over each other. Where two overlap they beat; the hand is drawn only where there is no sheet."
    W, H = 820, 580; r = Wire(hand("dance_thrusting", 6, 3.4, (70, 40, 690, 500))); G = [Shape(affinity.rotate(sb(-80, 60, 470, 430), -11)), Shape(affinity.rotate(sb(330, -90, 640, 640), 7)), Shape(affinity.rotate(sb(420, 330, 1000, 520), -4))]; bg = Shape(sb(8, 8, W - 8, H - 8)); out = []
    for i, (g, ang, cs) in enumerate(zip(G, (-.19, -.12, -.07 + np.pi / 2), ((RED, GREEN), (BLUE, ORANGE), (MAGENTA, CYAN)))):
        s = [x["p"] for x in keep(pen(lines(W, H, [2.1, 2.2, 2.6][i], ang, m=8, d=.5)), lambda q, g=g: g.d(q) > 0)]; out += pen(s, cs[0], .6, shove(r, 30, 0, 3.2)) + pen(s, cs[1], .6, shove(r, 30, 1.5, -2.2))
    return out + keep(pen(r.q, INK, lambda q: 1.2 + .9 * np.sin(q[:, 0] / 31)), lambda q: np.max([g.d(q) for g in G], 0) < 0), (W, H)

def e10_marks_that_grow():
    "No black pen, and the marks themselves change size down the sheet, from grain to letters. The rope is under all of it at one size."
    W, H = 560, 800; s = []; y = 14.
    while y < H - 14: c = 2.6 + 10 * (y / H) ** 2.2; s += [x for x in rows("latch", W, H, c, c * .74, x0=10, x1=W - 10, y0=y, y1=y + .1, d=.4)]; y += c * .86
    r = Wire(old("rope/final-run-past-25", (10, 30, 540, 740))); f = lambda z: lambda q: (lambda d, t, n, k, u: (t * 1.5 + n * k[:, None]) * (z * ease(1 - d / 13))[:, None])(*r.near(q)); w = lambda q: .34 + .7 * (q[:, 1] / H) ** 2
    return pen(s, RED, w, f(1)) + pen(s, BLUE, w, f(-1)), (W, H)

def e11_lines_that_change_partner():
    "Every face slips its lines by a different part of a step, so a line ends against its neighbour. Heavy on one side of each face, faint on the other."
    W, H = 720, 560; p = 3.2; L, n = faces(old("solids/f-12", (-60, -50, 840, 660)), W, H, 9, .5, 200); rng = np.random.default_rng(5); ph = np.r_[0, rng.permutation(n) + 1] / (n + 1); an = np.r_[.6, rng.uniform(0, 6.3, n)]; s = lines(W, H, p, .32, d=.5); nn = A([-np.sin(.32), np.cos(.32)]); J = lambda q: L.at(q, 0).astype(int)
    wt = lambda k: lambda q: (lambda j: .15 + 1.15 * (.5 + .5 * np.sin((q[:, 0] * np.cos(an[j]) + q[:, 1] * np.sin(an[j])) / 48 + k)) ** 1.6)(J(q)); out = []
    for c, m, k in ((INK, 1, 0), (RED, 2, 1.3), (BLUE, -1, 2.6)):
        for j in range(n + 1): out += keep(pen(s, c, wt(k)), lambda q, j=j: J(q) == j) if j == 0 else [{**x, "p": x["p"] + nn * p * ((ph[j] * m) % 1)} for x in keep(pen(s, c, wt(k)), lambda q, j=j: J(q) == j)]
    return out, (W, H)

def e12_breathing_spiral():
    "The spiral from outside, where red and blue take turns: when one is thick the other is thin. The x-ray changes whose turn it is."
    W, H = 760, 540; c = A([830., -110.]); s = spiral(c, 3., W, H, d=.5); r = blob(old("xray/d02", (20, 60, 720, 420)), 5); v = lambda q: np.sin(np.hypot(*(q - c).T) / 37 + np.arctan2(*(q - c).T) * 9 + np.pi * r.inside(q, 2))
    return pen(s, RED, lambda q: .75 + .62 * v(q)) + pen(s, BLUE, lambda q: .75 - .62 * v(q), lambda q: r.inside(q, 2)[:, None] * [.6, .5]) + pen(s, INK, .22), (W, H)
if __name__ == "__main__": main(globals(), "between-e")
