"""UNDER 2: the first generator, plus regimes. The line itself changes kind from place to place, two reactions share a sheet, some lines go off script.

make2(seed, **choices) -> strokes, size, what was chosen. python under_gen2.py 13 14 ... draws into out/under2/all
"""
from between_g import *
PAL2 = dict(PAL, blood=(INK, RED, YELLOW), sea=(CYAN, BLUE, RED), bruise=(MAGENTA, BLUE, GREEN), two=(RED, CYAN), ink=(INK, INK, RED))
def make2(seed, **ch):
    r = np.random.default_rng(9000 + seed); got = {}
    def pick(k, *o, p=None): v = o[r.choice(len(o), p=p)]; got[k] = ch.get(k, v); return got[k]
    def num(k, a, b): v = round(float(r.uniform(a, b)), 3); got[k] = ch.get(k, v); return got[k]
    W, H = pick("paper", (820, 580), (580, 820), (700, 700), (940, 540)); body = pick("body", "chimera", "insect", "rope", "hand", p=[.35, .3, .2, .15]); one, two = r.permutation(["melt", "gather", "vertigo"])[:2]; one, two = got["reacts"] = ch.get("reacts", (str(one), str(two)))
    C = PAL2[pick("colours", *PAL2)]; pitch = num("pitch", 2.3, 3.6); storm = num("storm", 3, 16); drift = num("drift", 0, 4); deep = num("depth", 2.5, 6.5); size = num("size", .85, 1.5); an = num("angle", -np.pi / 2, np.pi / 2); sheet = pick("sheet", "lines", "spiral", p=[.72, .28]); strays = pick("strays", 0, 6, 25, p=[.5, .25, .25]); k = seed * 211
    if body == "chimera": Z = chimera(k + 7, W, H, int(r.integers(2, 5)), size)
    elif body == "insect": Z = insect(k + 3, W, H, size * .95)
    else: Z = fit(old(r.choice(POOL[:4])) if body == "rope" else hand(r.choice(HANDS), int(r.integers(1, 60)), r.uniform(1.5, 4)), (W / 2 - W * size / 2, H / 2 - H * size / 2, W * size, H * size), r.uniform(-.4, .4))
    w = [weather(k + i, W, H, b) for i, b in enumerate((r.uniform(35, 60), r.uniform(25, 45), 60))]; core = haze(Z, W, H, 14, 13); inside = lambda q: ease(core.at(q) * 2.2 - .35)
    s = lines(W + 120, H + 120, pitch, an, m=-90, d=.35) if sheet == "lines" else spiral(A([r.choice([-.15, 1.15]) * W, r.uniform(-.2, 1.2) * H]), pitch, W, H, m=-40, d=.35)
    kinds = [str(x) for x in r.permutation(["coil", "latch", "crook", "rough", "zig", "knots", "broken", "tooth"])[:int(r.integers(1, 5))]]; kinds = got["regimes"] = ch.get("regimes", kinds); air = num("air", 0, .95); reg = []
    for i, n in enumerate(kinds):
        t = land(k + 20 + i, W, H, r.uniform(.12, .42), r.uniform(22, 42), r.choice([.04, .12, .45])); how = r.integers(3); f = [t, lambda q, t=t: t(q) * inside(q), lambda q, t=t: t(q) * (1 - inside(q))][how]
        z, a = dict(coil=(r.uniform(3.5, 8), 1.), latch=(r.uniform(4, 9), .7), crook=(r.uniform(4, 9), .6), rough=(r.uniform(1.5, 4), 1.1), zig=(r.uniform(1.6, 3.5), r.uniform(.8, 2.2)), knots=(r.uniform(5, 10), 1.1), broken=(r.uniform(5, 16), r.uniform(.3, .65)), tooth=(r.uniform(3, 8), .8))[n]; reg.append((f, n, z, a))
    if air > .25: q0 = land(k + 30, W, H, r.uniform(.2, .55), r.uniform(28, 48), r.choice([.05, .4])); reg.append((q0 if r.random() < .5 else (lambda q: q0(q) * (1 - inside(q))), "thin", 1, air))
    s = texture(s, reg, k + 5)
    if strays: s = stray(s, k + 9, strays, land(k + 31, W, H, .25, 34, .1))
    nn = side(an if sheet == "lines" else r.uniform(0, 3.1)); s = bend(s, lambda q: (storm * w[0].at(q))[:, None] * nn + (storm * .4 * w[2].at(q))[:, None] * nn[::-1]); dr = r.permutation([0, 1, -1]) * drift; sg = r.permutation([1, -.55, .15])
    d = r.uniform(0, 2 * np.pi); half = A([np.cos(d), np.sin(d)]) / np.hypot(W, H); M = melt(Z, W, H, r.uniform(6, 13), 2.5, r.uniform(20, 38), lambda q: .5 + 1.5 * ((q - [W / 2, H / 2]) @ half) + .45 * w[1].at(q)); G = gatherer(Z) if "gather" in (one, two) else None; T = land(k + 33, W, H, .5, 45, .35)
    def re(kind, i): return dict(melt=lambda q: (sg[i] * deep * pitch * M(q))[:, None] * nn, gather=lambda q: G(q, [.85, -.7, .4][i], [32, 24, 55][i]), vertigo=lambda q: [1, -1, .3][i] * deep * np.c_[w[1].at(q), w[2].at(q)])[kind]
    out = []
    for i, c in enumerate(C):
        a, b = re(one, i), re(two, i); f = lambda q, a=a, b=b, i=i: (dr[i] * pitch * w[(i + 1) % 3].at(q))[:, None] * nn + a(q) * (1 - T(q))[:, None] + b(q) * T(q)[:, None]
        g = weather(k + 40 + i, W, H, 32); out += pen(s, c, lambda q: pitch * .26 * (1 + .6 * g.at(q)), f)
    return trim(out, W, H), (W, H), got
if __name__ == "__main__":
    for n in sys.argv[1:]:
        f = OUT / "under2/all" / f"seed-{int(n):03d}.jpg"
        if f.exists(): continue
        t = time.time(); s, z, g = make2(int(n)); save(f.stem, s, z, seed=int(n), params=g, thread="under2"); print(n, round(time.time() - t, 1), "s", {k: g[k] for k in ("body", "reacts", "colours", "regimes", "air", "strays")}, flush=True)
