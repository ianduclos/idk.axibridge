"""UNDER, first generator of the 'between' line: a bent sheet, one hidden body, three or four pens that each feel it differently.

make(seed, **choices) -> strokes, size, what was chosen. Any choice left out is drawn from the seed, so a sheet can be re-made with one thing changed.
  python under_gen.py 1 2 3            draws seeds 1, 2, 3 into out/under/all
"""
from between_f import *
PAL = dict(earth=(YELLOW, RED, BLUE), moss=(GREEN, MAGENTA, YELLOW), rust=(ORANGE, BLUE, GREEN), teal=(CYAN, RED, ORANGE), plain=(RED, BLUE, INK), cold=(BLUE, MAGENTA, CYAN), night=(INK, BLUE, ORANGE), sour=(YELLOW, CYAN, MAGENTA))
def make(seed, **ch):
    r = np.random.default_rng(seed); got = {}
    def pick(k, *o, p=None): v = o[r.choice(len(o), p=p)]; got[k] = ch.get(k, v); return got[k]
    def num(k, a, b): v = round(float(r.uniform(a, b)), 3); got[k] = ch.get(k, v); return got[k]
    W, H = pick("paper", (780, 560), (560, 780), (680, 680), (900, 520)); body = pick("body", "chimera", "rope", "hand", p=[.55, .2, .25]); sheet = pick("sheet", "lines", "spiral", "marks", "crossed", p=[.45, .2, .2, .15])
    react = pick("react", "melt", "gather", "relief", "vertigo", p=[.4, .2, .15, .25]); C = PAL[pick("colours", *PAL)]; pitch = num("pitch", 1.9, 3.); storm = num("storm", 4, 18); drift = num("drift", 0, 4.5); deep = num("depth", 2.5, 8); size = num("size", .8, 1.5); veil = pick("veil", False, True, p=[.7, .3])
    k = int(seed) * 101; an = num("angle", -np.pi / 2, np.pi / 2); w = [weather(k + i, W, H, b) for i, b in enumerate((r.uniform(35, 60), r.uniform(25, 45), 60))]
    if body == "chimera": Z = chimera(k + 7, W, H, int(r.integers(2, 5)), size)
    elif body == "rope": Z = fit(old(r.choice(POOL[:4])), (W / 2 - W * size / 2, H / 2 - H * size / 2, W * size, H * size), r.uniform(-.5, .5))
    else: Z = hand(r.choice(HANDS), int(r.integers(1, 60)), r.uniform(1.5, 4.5), (W / 2 - W * size / 2, H / 2 - H * size / 2, W * size, H * size))
    if sheet == "lines": s = lines(W + 120, H + 120, pitch, an, m=-90, d=.65)
    elif sheet == "crossed": s = lines(W + 120, H + 120, pitch * 1.4, an, m=-90, d=.65) + lines(W + 120, H + 120, pitch * 1.4, an + r.uniform(.8, 2.), m=-90, d=.65)
    elif sheet == "spiral": s = spiral(A([r.choice([-.15, 1.15]) * W, r.uniform(-.2, 1.2) * H]), pitch, W, H, m=-40, d=.65)
    else: c = pitch * 2.6; s = rows(r.choice(["latch", "crook", "step", "key"]), W + 100, H + 100, c, c * .73, x0=-50, y0=-50, y1=H + 60, d=.5)
    nn = side(an if sheet in ("lines", "crossed") else r.uniform(0, 3.1)); s = bend(s, lambda q: (storm * w[0].at(q))[:, None] * nn + (storm * .4 * w[2].at(q))[:, None] * nn[::-1]); out = []; dr = r.permutation([0, 1, -1]) * drift; sg = r.permutation([1, -.55, .15])
    d = r.uniform(0, 2 * np.pi); half = A([np.cos(d), np.sin(d)]) / np.hypot(W, H); where = lambda q: .5 + 1.5 * ((q - [W / 2, H / 2]) @ half) + .45 * w[1].at(q); M = melt(Z, W, H, r.uniform(6, 13), 2.5, r.uniform(20, 38), where)
    if react == "gather": Q = Wire(Z); near = lambda q, z, R: (lambda d, t, n, k, u: (-n * k[:, None]) * (z * d * np.exp(-(d / R) ** 2))[:, None])(*Q.near(q))
    if react == "relief":
        z = np.zeros((H * 2, W * 2))
        for q in Z: R = r.choice([5, 9, 16, 28], p=[.4, .3, .2, .1]); L = r.uniform(0, 40); z = np.maximum(z, tubes([q], W, H, lambda u: R, lambda u: L))
        D, E = Grid(z / 70, W, H, 1.), Grid(z / 70, W, H, 5.); T = lambda q: np.clip(E.slope(q) * 40, -1.3, 1.3)
    for i, c in enumerate(C):
        base = lambda q, i=i: (dr[i] * pitch * w[(i + 1) % 3].at(q))[:, None] * nn
        if react == "melt": f = lambda q, i=i: base(q) + (sg[i] * deep * pitch * M(q))[:, None] * nn
        elif react == "gather": f = lambda q, i=i: base(q) + near(q, [.85, -.7, .4][i], [32, 24, 55][i])
        elif react == "relief": f = lambda q, i=i: base(q) + (pitch * [-deep * D.at(q), T(q)[:, 0], T(q)[:, 1]][i])[:, None] * nn if i == 0 else base(q) + (pitch * T(q)[:, i - 1])[:, None] * nn
        else: f = lambda q, i=i: base(q) + [1, -1, .3][i] * deep * np.c_[w[1].at(q), w[2].at(q)] * (1 - .95 * M(q))[:, None]
        g = weather(k + 40 + i, W, H, 32); fade = weather(k + 60, W, H, 70) if veil else None; a = pitch * (.33 if sheet in ("lines", "spiral") else .2)
        out += pen(s, c, lambda q: a * (1 + .5 * g.at(q)) * (ease(1.1 + 1.5 * fade.at(q)) if veil else 1), f)
    return trim(out, W, H), (W, H), got
if __name__ == "__main__":
    for n in sys.argv[1:]:
        f = OUT / "under/all" / f"seed-{int(n):03d}.jpg"
        if f.exists(): continue
        t = time.time(); s, z, g = make(int(n)); save(f.stem, s, z, seed=int(n), params=g, thread="under"); print(n, round(time.time() - t, 1), "s", g, flush=True)
