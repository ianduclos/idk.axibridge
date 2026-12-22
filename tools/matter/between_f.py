from between_e import *
POOL = ["rope/final-run-past-25", "rope/h-scale-1", "rope/c-page", "rope/final-f-past-7", "xray/e05", "xray/c01", "xray/d02", "solids/f-06", "solids/f-12", "solids/f-gb-101", "solids/f-s02-13", "edge/a-solids-2"]
HANDS = ["marden", "matisse", "river_oxbow", "dance_thrusting", "mime_mantis", "hokusai", "ingres", "aaron"]
def chimera(seed, W, H, n=3, big=1.):
    "One body out of unlike kept drawings: a piece of each, at different sizes, every piece hung on an end of the one before, sometimes joined by a Gesture hand."
    r = np.random.default_rng(seed); out = []; at = A([W * r.uniform(.2, .45), H * r.uniform(.25, .6)])
    for i, name in enumerate(r.choice(POOL, n, replace=False)):
        k = min(W, H) * big * [1.05, .55, .8, .35, .6][i % 5] * r.uniform(.8, 1.2); q = fit(old(name), (-k / 2, -k / 2, k, k), r.uniform(-1.2, 1.2)); c = q[r.integers(len(q))]; c = c[r.integers(len(c))]; R = k * r.uniform(.42, .7)
        q = [x["p"] - c + at for x in keep([dict(p=res(p, .5)) for p in q], lambda z: np.hypot(*(z - c).T) < R)]
        if not q: continue
        out += q; a = np.vstack(q); d = A([W * .55, H * .5]) - at; far = a[np.argsort(a @ (d + r.normal(0, 60, 2)))[-1 - int(len(a) * .02)]]; at = np.clip(far, [W * .1, H * .1], [W * .9, H * .9])
    if r.random() < .6: out += hand(r.choice(HANDS), int(r.integers(1, 30)), 1.6, (W * .1, H * .15, W * .8, H * .7))
    return out
def norm(g): g.a = (g.a - g.a.min()) / max(1e-9, np.ptp(g.a)); g.g = np.gradient(g.a); return g
def haze(q, W, H, w, blur): return norm(raster(q, W, H, w, 1., blur))
def weather(seed, W, H, blur=45): r = np.random.default_rng(seed); g = haze(hand(r.choice(HANDS), int(r.integers(1, 40)), 3, (-W * .2, -H * .2, W * 1.4, H * 1.4)), W, H, 14, blur); g.a = g.a * 2 - 1; g.g = np.gradient(g.a); return g
def melt(q, W, H, w=8, sharp=2.5, soft=26, where=None):
    "The same drawing sharp in one place and dissolved in another. where(xy): 0 sharp .. 1 dissolved."
    a, b, c = haze(q, W, H, w, sharp), haze(q, W, H, w, soft / 3), haze(q, W, H, w * 1.6, soft)
    def f(z): m = np.clip(where(z), 0, 1) * 2; return a.at(z) * np.clip(1 - m, 0, 1) + b.at(z) * (1 - abs(m - 1)).clip(0, 1) + c.at(z) * np.clip(m - 1, 0, 1)
    return f
def bend(s, f): return [x["p"] for x in pen(s, move=f)]
def side(ang): return A([-np.sin(ang), np.cos(ang)])
def along(ang, v): n = side(ang); return lambda q: v(q)[:, None] * n
def trim(s, W, H, m=9): return keep(s, lambda q: (q[:, 0] > m) & (q[:, 0] < W - m) & (q[:, 1] > m) & (q[:, 1] < H - m))
def alive(seed, W, H, a, b): g = weather(seed, W, H, 30); return lambda q: a + (b - a) * (.5 + .5 * g.at(q))

def f01_melting_rope():
    "The rope is sharp on the left and dissolves to the right, until it is only a disturbance in the ground. Shape and ground are one field."
    W, H = 780, 560; p = 2.1; an = .06; q = old("rope/h-scale-1", (-20, 10, 820, 540)); w = weather(3, W, H); f = melt(q, W, H, 9, 3, 34, lambda z: (z[:, 0] - 120) / 480 + .3 * w.at(z)); s = bend(lines(W + 80, H + 80, p, an, m=-60, d=.6), along(an, lambda z: 9 * w.at(z)))
    return trim(pen(s, YELLOW, .75, along(an, lambda z: 7 * p * f(z))) + pen(s, RED, alive(5, W, H, .4, .95), along(an, lambda z: -4 * p * f(z) + p * w.at(z) * 1.5)) + pen(s, BLUE, .62), W, H), (W, H)

def f02_muddy_rooms_bent():
    "The muddy rooms again. No straight ground: the lines of every room are bent by the same slow weather, and each pen feels it a little differently."
    W, H = 780, 580; Z = chimera(11, W, H, 3, 1.25); L, n = faces(Z, W, H, 8, .5, 250); L.a[L.a == 0] = n + 1; r = np.random.default_rng(3); w = [weather(k, W, H, b) for k, b in ((7, 40), (12, 60), (21, 28))]; C = [[YELLOW, RED, BLUE], [GREEN, MAGENTA, YELLOW], [ORANGE, BLUE, GREEN], [CYAN, RED, ORANGE]]; out = []
    for j in range(1, n + 2):
        an = r.uniform(0, np.pi); p = r.choice([2., 2.4, 2.9]); s = lines(W + 80, H + 80, p, an, m=-60, d=.7)
        for i, c in enumerate(C[j % 4]): out += keep(pen(s, c, .33 * p, lambda q, i=i: side(an) * ((14 * w[0].at(q) + [0, 4, -5][i] * p * w[i].at(q)))[:, None]), lambda q, j=j: L.at(q, 0) == j)
    return trim(out, W, H), (W, H)

def f03_gathered_chimera():
    "The gathered lines you loved, now around a body made of three kept drawings, in colours that go muddy where the pens crowd."
    W, H = 780, 560; p = 2.5; r = Wire(chimera(23, W, H, 3, 1.1)); w = weather(9, W, H, 50); s = bend(lines(W + 60, H + 60, p, 1.35, m=-40, d=.6), along(1.35, lambda z: 12 * w.at(z)))
    def f(z, R): return lambda q: (lambda d, t, n, k, u: (-n * k[:, None]) * (z * d * np.exp(-(d / R) ** 2))[:, None])(*r.near(q))
    return trim(pen(s, ORANGE, .8, f(.85, 34)) + pen(s, GREEN, .7, f(-.7, 26)) + pen(s, MAGENTA, alive(4, W, H, .3, .9), f(.45, 60)) + pen(s, INK, .26, f(.2, 40)), W, H), (W, H)

def f04_your_picture_further():
    "Your 2024 picture, very close and turned on its side. Each pen reads it at another blur, so it is part drawing, part weather."
    W, H = 800, 560; im = Image.open(ROOT / ".local/gesture/ref/ian-regimes-sd-2024.png").convert("L").crop((330, 640, 830, 1354)).rotate(90, expand=True); a = np.clip((225 - np.array(im, float)) / 190, 0, 1); G = [norm(Grid(a, W, H, b)) for b in (2., 9., 26.)]; w = weather(17, W, H, 40); m = lambda z: np.clip(.5 + .9 * w.at(z), 0, 1); p = 2.; an = -.1; s = bend(lines(W + 80, H + 80, p, an, m=-60, d=.6), along(an, lambda z: 10 * G[2].at(z)))
    return trim(pen(s, YELLOW, .8, along(an, lambda z: 6 * p * G[1].at(z))) + pen(s, MAGENTA, .7, along(an, lambda z: -3 * p * (G[0].at(z) * (1 - m(z)) + G[2].at(z) * m(z) * 2))) + pen(s, BLUE, alive(8, W, H, .3, .85), along(an, lambda z: 2 * p * G[0].at(z) * m(z)))+ pen(s, INK, .25, along(an, lambda z: 1.5 * p * G[1].at(z))), W, H), (W, H)

def f05_sheets_without_edges():
    "Three sheets that overlap, with no edges to see: each one thins out to nothing. One hand disturbs all of them."
    W, H = 820, 580; out = []; r = Wire(hand("dance_thrusting", 6, 3.4, (60, 30, 700, 510))); ph = [(200, 210), (470, 330), (690, 190)]; w = [weather(k, W, H, 55) for k in (2, 14, 31)]
    for i, (an, cs) in enumerate(((.12, (RED, GREEN)), (.3, (BLUE, ORANGE)), (1.2, (MAGENTA, CYAN)))):
        s = bend(lines(W + 80, H + 80, 2.3, an, m=-60, d=.6), along(an, lambda q: 16 * w[i].at(q))); wt = lambda q, i=i: .95 * ease(1.25 - np.hypot(*((q - ph[i]) / [1.15, 1.]).T) / 290 + .55 * w[(i + 1) % 3].at(q)); out += pen(s, cs[0], wt, shove(r, 34, 0, 4)) + pen(s, cs[1], lambda q: .9 * wt(q), lambda q: shove(r, 34, 1.5, -3)(q) + side(an) * (5 * w[i].at(q))[:, None])
    return trim(out, W, H), (W, H)

def f06_vertigo_in_marks():
    "Vertigo in a sheet of marks. The three sizes agree along a wandering line instead of at a point."
    W, H = 720, 620; s = rows("crook", W + 120, H + 120, 6, 4.4, x0=-50, x1=W + 60, y0=-50, y1=H + 60, d=.5); w = weather(6, W, H, 50); v = weather(19, W, H, 60); s = bend(s, lambda q: np.c_[14 * v.at(q), 14 * w.at(q)]); h = melt(chimera(5, W, H, 3, 1.1), W, H, 12, 3, 30, lambda z: .5 + .8 * v.at(z)); f = lambda z: lambda q: z * np.c_[w.at(q) * 7, v.at(q) * 6] * (1 - .95 * h(q))[:, None]
    return trim(pen(s, RED, alive(2, W, H, .3, .95), f(1)) + pen(s, BLUE, alive(13, W, H, .3, .95), f(-1)) + pen(s, YELLOW, .7, lambda q: f(.5)(q)[:, ::-1]), W, H), (W, H)

def f07_two_layers():
    "The breathing spiral as a ground, with its turns bent, and the gathered lines over it. The body belongs to both."
    W, H = 780, 560; c = A([850., -120.]); Z = chimera(31, W, H, 4, 1.); r = Wire(Z); g = haze(Z, W, H, 10, 12); w = weather(22, W, H, 40); s = bend(spiral(c, 3., W, H, m=-20, d=.6), lambda q: np.c_[0 * q[:, 0], 14 * w.at(q)]); v = lambda q: np.sin(np.hypot(*(q - c).T) / 60 + 7 * w.at(q) + 6 * g.at(q)); t = lines(W + 40, H + 40, 3.1, -.5, m=-20, d=.6)
    f = lambda q: (lambda d, t_, n, k, u: (-n * k[:, None]) * (.8 * d * np.exp(-(d / 30) ** 2))[:, None])(*r.near(q))
    return trim(pen(s, ORANGE, lambda q: .85 + .7 * v(q)) + pen(s, CYAN, lambda q: .8 - .7 * v(q)) + pen(t, INK, lambda q: .12 + .5 * g.at(q), f), W, H), (W, H)

def f08_wrong_body():
    "A body from kept drawings: every line gets its own thickness and height, so a rope runs into a box and out as a tube. Three pens read height and slopes."
    W, H = 780, 580; p = 2.; Z = chimera(17, W, H, 4, 1.15); r = np.random.default_rng(2); z = np.zeros((H * 2, W * 2))
    for q in Z: R = r.choice([5, 9, 16, 30], p=[.4, .3, .2, .1]); L = r.uniform(0, 40); z = np.maximum(z, tubes([q], W, H, lambda u: R, lambda u: L))
    D = Grid(z / 70, W, H, 1.); E = Grid(z / 70, W, H, 5.); w = weather(4, W, H, 45); T = lambda q: np.clip(E.slope(q) * 40, -1.3, 1.3); s = bend(lines(W + 60, H + 60, p, 0, m=-40, d=.6), YN(lambda q: 12 * w.at(q)))
    return trim(pen(s, YELLOW, .75, YN(lambda q: T(q)[:, 1] * p + 2 * p * w.at(q))) + pen(s, RED, .7, YN(lambda q: -D.at(q) * 8 * p)) + pen(s, BLUE, .66, YN(lambda q: T(q)[:, 0] * p - p * w.at(q))), W, H), (W, H)
if __name__ == "__main__": main(globals(), "between-f")
