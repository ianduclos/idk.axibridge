from under_gen import *
MECH = [n for n in ("mechanism2/mechanism2_f_gen-006", "contraption/a04-splints", "tool/tool-1", "tool/p1-wheel_boxes") if list((OUT / n.split("/")[0]).rglob(n.split("/")[1] + ".json"))]
def land(seed, W, H, part=.35, blur=26, soft=.12):
    "A territory: 1 inside, 0 outside, covering about `part` of the paper, its border drawn by a blurred hand."
    g = weather(seed, W, H, blur); a = g.a[int(.12 * g.a.shape[0]):int(.88 * g.a.shape[0]), int(.12 * g.a.shape[1]):int(.88 * g.a.shape[1])]; c = np.quantile(a, 1 - part); return lambda q: ease((g.at(q) - c) / soft + .5)
def tremor(seed, n):
    "One long signal in -1..1 taken from the sideways moves of a Gesture hand. The roughness of a line."
    p = res(hand(HANDS[seed % len(HANDS)], 3 + seed, 12, (0, 0, 3000, 3000))[0], 1.)[:, 1]; p = p - nd.gaussian_filter1d(p, 18); p = p / (np.abs(p).max() * .6 + 1e-9); return np.tile(np.r_[p, p[::-1]], int(np.ceil(n / len(p) / 2)))[:n]
def texture(s, regimes, seed=1):
    """Change what kind of line a line is, place by place. regimes: (where(xy) -> 0..1, kind, size in mm, amount).
    coil loops | mark rows of a mark | rough a hand's tremor | zig a dense zigzag | thin lines drop out | broken pen lifts | knots clots of tremor"""
    r = np.random.default_rng(seed); n = [len(p) for p in s]; q = np.vstack(s); idx = np.repeat(np.arange(len(s)), n); t = np.vstack([np.gradient(p, axis=0) for p in s]); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; nn = np.c_[-t[:, 1], t[:, 0]]
    L = np.concatenate([np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))] for p in s]) + r.uniform(0, 50, len(s))[idx]; add = np.zeros_like(q); on = np.ones(len(q), bool); rank = A([0, 4, 2, 6, 1, 5, 3, 7])[idx % 8] / 8.
    for j, (where, kind, z, amt) in enumerate(regimes):
        w = where(q); u = L / z
        if kind == "coil": a = 2 * np.pi * u; o = np.c_[np.sin(a), 1 - np.cos(a)] * amt * z * .5
        elif kind in MARKS: m = res(MARKS[kind], .01); k = (u % 1) * (len(m) - 1); o = np.c_[np.interp(k, np.arange(len(m)), m[:, 0]) - u % 1, np.interp(k, np.arange(len(m)), m[:, 1])] * z * [1, amt]
        elif kind == "rough": e = tremor(seed + j, len(q)); o = np.c_[np.roll(e, 97) * .5, e] * amt * z
        elif kind == "zig": o = np.c_[0 * u, (2 * abs((u % 1) * 2 - 1) - 1)] * amt * z * (.6 + .4 * r.random(len(s))[idx])[:, None]
        elif kind == "knots": e = tremor(seed + j + 5, len(q)); b = np.clip(np.sin(L / z * .7 + idx * 1.7) * 3 - 2, 0, 1); o = np.c_[np.roll(e, 41), e] * (b * amt * z)[:, None]
        elif kind == "thin": on &= ~(rank < w * amt); continue
        elif kind == "broken": on &= ~((((u + r.random(len(s))[idx]) % 1) < amt * w)); continue
        add += w[:, None] * (t * o[:, :1] + nn * o[:, 1:])
    q = q + add; out = []; e0 = 0
    for m in n:
        x = q[e0:e0 + m]; k = np.flatnonzero(np.diff(np.r_[0, on[e0:e0 + m].astype(int), 0])); out += [x[a:b] for a, b in zip(k[::2], k[1::2]) if b - a > 3]; e0 += m
    return out
def stray(s, seed, n, where, big=(70, 240)):
    "Off script: some lines, on reaching a place, stop following the sheet and go off as a Gesture hand."
    r = np.random.default_rng(seed); s = list(s); order = r.permutation(len(s)); done = 0
    for i in order:
        w = np.flatnonzero(where(s[i]) > .5)
        if len(w) < 5: continue
        k = int(r.choice(w)); z = r.uniform(*big); h = hand(r.choice(HANDS), int(r.integers(1, 60)), r.uniform(.8, 2.4), (0, 0, z, z))[0]; s[i] = np.vstack([s[i][:k + 1], res(h - h[0] + s[i][k], .4)]); done += 1
        if done == n: break
    return s
def insect(seed, W, H, k=1.):
    "A body between a machine and an insect: a spine, paired limbs with joints that do not quite match, feelers, and a piece of an old mechanism as its middle."
    r = np.random.default_rng(seed); z = min(W, H) * k; sp = hand(r.choice(["ingres", "matisse", "river_oxbow"]), int(r.integers(1, 40)), .8, (W / 2 - z * .5, H / 2 - z * .16, z, z * .32), "smooth")[0]; sp = np.c_[nd.gaussian_filter1d(sp[:, 0], 25), nd.gaussian_filter1d(sp[:, 1], 25)]; o = [sp]; m = int(r.integers(5, 9)); sn = [res(x, .02) for x in snips("mime_mantis", seed, 24, 12)]
    for i, u in enumerate(np.linspace(.08, .92, m)):
        c = sp[int(u * (len(sp) - 1))]; a0 = np.arctan2(*(sp[-1] - sp[0])[::-1]); l = z * (.12 + .16 * np.sin(np.pi * u)) * r.uniform(.8, 1.25)
        for sd in (1, -1):
            p, a = c, a0 + sd * (1.5 + (u - .5) * 1.1 + r.normal(0, .12)); w = l
            for j in range(int(r.integers(2, 5))):
                v = A([np.cos(a), np.sin(a)]) * w; q = sn[r.integers(len(sn))] * [1, r.uniform(.05, .35)]; o.append(p + q[:, :1] * v + q[:, 1:] * A([-v[1], v[0]])); p = p + v
                th = np.linspace(0, 6.6, 40); o.append(p + np.c_[np.cos(th), np.sin(th)] * r.uniform(1.5, 5.5)); a += sd * r.choice([-1, 1], p=[.3, .7]) * r.uniform(.5, 1.7); w *= r.uniform(.55, 1.05)
    c = sp[len(sp) // 2]; y = z * r.uniform(.35, .5)
    if MECH: o += fit(old(r.choice(MECH)), (c[0] - y / 2, c[1] - y / 2, y, y), r.uniform(-.6, .6))
    return o + [p for i in (0, 1) for p in hand("fly_" if False else "marden", seed + i, .5, (sp[0][0] - z * .3, sp[0][1] - z * (.25 - .3 * i), z * .3, z * .22))]
def gatherer(Z): Q = Wire(Z); return lambda q, z, R: (lambda d, t, n, k, u: (-n * k[:, None]) * (z * d * np.exp(-(d / R) ** 2))[:, None])(*Q.near(q))

def g01_regimes_in_one_rope():
    "The melting rope, and now the lines change kind on the way: plain, coils, marks, rough, half of them gone."
    W, H = 820, 580; p = 2.6; an = .06; w = weather(3, W, H); f = melt(old("rope/h-scale-1", (-20, 10, 860, 560)), W, H, 9, 3, 34, lambda z: (z[:, 0] - 160) / 480 + .3 * w.at(z))
    s = texture(lines(W + 80, H + 80, p, an, m=-60, d=.35), [(land(61, W, H, .22, 30, .05), "coil", 5, .9), (land(62, W, H, .2, 26, .04), "crook", 7, .55), (land(63, W, H, .3, 34, .4), "rough", 3, 1.2), (land(64, W, H, .35, 40, .5), "thin", 1, .8), (land(65, W, H, .2, 30, .3), "broken", 9, .55)], 4); s = bend(s, along(an, lambda z: 9 * w.at(z)))
    return trim(pen(s, YELLOW, .75, along(an, lambda z: 7 * p * f(z))) + pen(s, RED, alive(5, W, H, .4, .95), along(an, lambda z: -4 * p * f(z) + p * w.at(z) * 1.5)) + pen(s, BLUE, .6), W, H), (W, H)

def g02_insect_in_the_weather():
    "Sheets without edges again. The grounds run off the paper, and what is in the middle is part machine, part insect."
    W, H = 820, 600; Z = insect(12, W, H, .95); g = gatherer(Z); out = []; w = [weather(k, W, H, 55) for k in (2, 14, 31)]; near = haze(Z, W, H, 16, 14)
    for i, (an, cs) in enumerate(((.12, (RED, GREEN)), (1.25, (BLUE, ORANGE)))):
        s = lines(W + 120, H + 120, 2.6, an, m=-90, d=.4); s = texture(s, [(lambda q: ease(near.at(q) * 2.2 - .4), "rough", 2, .9), (land(71 + i, W, H, .4, 40, .4), "thin", 1, .75)], 6 + i); s = bend(s, along(an, lambda q: 16 * w[i].at(q)))
        out += pen(s, cs[0], alive(20 + i, W, H, .35, .95), lambda q: g(q, .85, 24)) + pen(s, cs[1], alive(24 + i, W, H, .3, .9), lambda q: g(q, -.75, 18) + side(an) * (5 * w[2].at(q))[:, None])
    return trim(out, W, H), (W, H)

def g03_your_picture_with_air():
    "Your picture again, less busy. Lines drop out where nothing happens, and each dark thing gets its own kind of line."
    W, H = 820, 580; im = Image.open(ROOT / ".local/gesture/ref/ian-regimes-sd-2024.png").convert("L").crop((330, 900, 830, 1609)).rotate(90, expand=True); a = np.clip((225 - np.array(im, float)) / 190, 0, 1); G = [norm(Grid(a, W, H, b)) for b in (2., 9., 26.)]; w = weather(17, W, H, 40); p = 2.5; an = -.1; hot = lambda q: ease(G[1].at(q) * 2.4 - .3)
    s = texture(lines(W + 80, H + 80, p, an, m=-60, d=.35), [(lambda q: hot(q) * land(81, W, H, .5, 30, .1)(q), "coil", 4.5, .9), (lambda q: hot(q) * (1 - land(81, W, H, .5, 30, .1)(q)), "rough", 3, 1.1), (lambda q: 1 - ease(G[2].at(q) * 2.6), "thin", 1, .88)], 9); s = bend(s, along(an, lambda z: 10 * w.at(z)))
    return trim(pen(s, YELLOW, .85, along(an, lambda z: 6 * p * G[1].at(z))) + pen(s, MAGENTA, alive(3, W, H, .3, 1.), along(an, lambda z: -4 * p * G[0].at(z))) + pen(s, BLUE, alive(8, W, H, .25, .8), along(an, lambda z: 2 * p * G[2].at(z))), W, H), (W, H)

def g04_three_quiet_rooms():
    "Muddy rooms with almost nothing in them: a few large pieces of a solid, cut by the paper, filled by lines that stop unevenly."
    W, H = 720, 560; Z = [turn(q, A([W / 2, H / 2]), -.5) + q for q in old("solids/f-08", (-330, -300, 1500, 1100))]; L, n = faces(Z, W, H, 7, .5, 900); r = np.random.default_rng(6); w = weather(40, W, H, 45); sz = sorted([(int(np.sum(L.a == j)), j) for j in range(1, n + 1)])[::-1]; out = []
    for i, (_, j) in enumerate([sz[k] for k in (1, 2, 4, 6) if k < len(sz)]):
        an = [.05, 1.5, -.3, .8][i]; p = [2.6, 2.2, 3., 2.4][i]; s = lines(W, H, p, an, m=-20, d=.5); s = [q for q in s]; cut = []
        for q in s: k = r.normal(0, 5); cut += [x["p"] for x in keep([dict(p=q)], lambda z: L.at(z + A([np.cos(an), np.sin(an)]) * k, 0) == j)]
        if not cut: continue
        s = texture(cut, [(land(90 + i, W, H, .5, 40, .4), "rough", 1.6, .9)], i); C = [(YELLOW, BLUE, RED), (GREEN, MAGENTA), (ORANGE, BLUE), (YELLOW, MAGENTA, CYAN)][i]
        for m, c in enumerate(C): out += pen(s, c, .34 * p, along(an, lambda q: ([0, 2.2, -2.6][m] * p * w.at(q) + m * .3 * p)))
    return trim(out, W, H), (W, H)

def g05_off_script():
    "A calm sheet whose lines, on reaching one place, stop following it and go off on their own. Three pens still agree about where each one went."
    W, H = 820, 580; p = 3.; an = .35; w = weather(27, W, H, 50); s = texture(lines(W + 100, H + 100, p, an, m=-70, d=.4), [(land(101, W, H, .35, 40, .3), "thin", 1, .7)], 3); s = stray(s, 8, 34, land(102, W, H, .22, 34, .1)); s = bend(s, along(an, lambda q: 14 * w.at(q))); v = weather(33, W, H, 35)
    return trim(pen(s, RED, .7, along(an, lambda q: 3 * p * v.at(q))) + pen(s, CYAN, alive(9, W, H, .3, 1.1), along(an, lambda q: -2.5 * p * w.at(q))) + pen(s, INK, .34), W, H), (W, H)

def g06_gathered_marks_pushed():
    "Seed 3 pushed: marks gathered around a body, but the marks open into coils, thin out, and turn back into plain lines."
    W, H = 900, 580; p = 3.; Z = insect(5, W, H, 1.15); g = gatherer(Z); w = weather(12, W, H, 45); s = texture(lines(W + 100, H + 100, p, 0, m=-70, d=.3), [(land(111, W, H, .45, 34, .06), "latch", 5.4, .75), (land(112, W, H, .2, 28, .05), "coil", 6, 1.), (land(113, W, H, .3, 40, .5), "thin", 1, .75), (land(114, W, H, .15, 25, .1), "zig", 2.4, 1.6)], 5); s = bend(s, YN(lambda q: 10 * w.at(q)))
    return trim(pen(s, YELLOW, .62, lambda q: g(q, .85, 32)) + pen(s, RED, alive(6, W, H, .25, .75), lambda q: g(q, -.7, 24)) + pen(s, BLUE, .5, lambda q: g(q, .4, 55) + YN(lambda q: 5 * w.at(q))(q)), W, H), (W, H)
if __name__ == "__main__": main(globals(), "between-g")
