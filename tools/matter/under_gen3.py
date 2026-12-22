"""UNDER 3: a coloured ground that melts and empties, and a black drawing that comes out of it.

make3(seed, **choices) -> strokes, size, what was chosen. python under_gen3.py 1 2 ... draws into out/under3/all
"""
from under_gen2 import *
GROUND = {k: PAL2[k] for k in ("earth", "moss", "rust", "teal", "cold", "sour", "sea", "bruise", "two")}
def leave(s, seed, n, where, big, run=(40, 160)):
    "The black drawing: n lines of the sheet, each followed for a while and then gone off as a Gesture hand."
    r = np.random.default_rng(seed); out = []
    for i in r.permutation(len(s)):
        w = np.flatnonzero(where(s[i]) > .5)
        if len(w) < 5: continue
        k = int(r.choice(w)); a = max(0, k - int(r.uniform(*run) / .35)); z = r.uniform(*big); h = res(hand(r.choice(HANDS + ["mime_mantis", "dance_thrusting"]), int(r.integers(1, 60)), r.uniform(1., 3.), (0, 0, z, z))[0], .4); out.append(np.vstack([s[i][a:k + 1], h - h[0] + s[i][k]]))
        if len(out) == n: break
    return out
def make3(seed, **ch):
    r = np.random.default_rng(31000 + seed); got = {}
    def pick(k, *o, p=None): v = o[r.choice(len(o), p=p)]; got[k] = ch.get(k, v); return got[k]
    def num(k, a, b): v = round(float(r.uniform(a, b)), 3); got[k] = ch.get(k, v); return got[k]
    W, H = pick("paper", (820, 580), (580, 820), (720, 720), (940, 560)); body = pick("body", "chimera", "insect", "rope", "hand", p=[.35, .3, .2, .15]); one, two = r.permutation(["melt", "gather", "vertigo"])[:2]; one, two = got["reacts"] = ch.get("reacts", (str(one), str(two)))
    black = pick("black", "leaves", "body", "both", "none", p=[.45, .2, .25, .1]); C = GROUND[pick("colours", *GROUND)]; pitch = num("pitch", 2.2, 3.2); storm = num("storm", 4, 16); drift = num("drift", 1, 4.5); deep = num("depth", 2.5, 6.5); size = num("size", .8, 1.4); an = num("angle", -np.pi / 2, np.pi / 2); sheet = pick("sheet", "lines", "spiral", p=[.7, .3]); empty = num("empty", 0, .5); under = pick("layer", False, True, p=[.6, .4]); k = seed * 307
    if body == "chimera": Z = chimera(k + 7, W, H, int(r.integers(2, 4)), size)
    elif body == "insect": Z = insect(k + 3, W, H, size * .9)
    else: Z = fit(old(r.choice(POOL[:4])) if body == "rope" else hand(r.choice(HANDS), int(r.integers(1, 60)), r.uniform(1.5, 4)), (W / 2 - W * size / 2, H / 2 - H * size / 2, W * size, H * size), r.uniform(-.4, .4))
    off = A([r.uniform(-.16, .16) * W, r.uniform(-.14, .14) * H]); Z = [q + off for q in Z]; w = [weather(k + i, W, H, b) for i, b in enumerate((r.uniform(35, 60), r.uniform(25, 45), 60))]; core = haze(Z, W, H, 14, 13); inside = lambda q: ease(core.at(q) * 2.2 - .35)
    sheetof = lambda p, a, d: lines(W + 120, H + 120, p, a, m=-90, d=d); s0 = sheetof(pitch, an, .35) if sheet == "lines" else spiral(A([r.choice([-.15, 1.15]) * W, r.uniform(-.2, 1.2) * H]), pitch, W, H, m=-40, d=.35)
    kinds = [str(x) for x in r.permutation(["coil", "latch", "crook", "rough", "zig", "knots", "tooth", "rough"])[:int(r.choice([0, 1, 2], p=[.15, .5, .35]))]]; kinds = got["regimes"] = ch.get("regimes", kinds); reg = []
    for i, n in enumerate(kinds):
        t = land(k + 20 + i, W, H, r.uniform(.15, .4), r.uniform(26, 44), r.choice([.08, .4])); f = t if r.random() < .5 else (lambda q, t=t: t(q) * inside(q)); z, a = dict(coil=(r.uniform(3.5, 7), 1.), latch=(r.uniform(4, 9), .7), crook=(r.uniform(4, 9), .6), rough=(r.uniform(1.5, 4), 1.1), zig=(r.uniform(1.6, 3.5), r.uniform(.8, 2.)), knots=(r.uniform(5, 10), 1.1), tooth=(r.uniform(3, 8), .8))[n]; reg.append((f, n, z, a))
    s = texture(s0, reg, k + 5) if reg else s0; nn = side(an if sheet == "lines" else r.uniform(0, 3.1)); bd = lambda q: (storm * w[0].at(q))[:, None] * nn + (storm * .4 * w[2].at(q))[:, None] * nn[::-1]; s = bend(s, bd); dr = r.permutation([0, 1, -1]) * drift; sg = r.permutation([1, -.55, .15])
    d = r.uniform(0, 2 * np.pi); half = A([np.cos(d), np.sin(d)]) / np.hypot(W, H); M = melt(Z, W, H, r.uniform(6, 13), 2.5, r.uniform(20, 38), lambda q: .5 + 1.5 * ((q - [W / 2, H / 2]) @ half) + .45 * w[1].at(q)); G = gatherer(Z) if "gather" in (one, two) else None; T = land(k + 33, W, H, .5, 45, .35)
    def re(kind, i): return dict(melt=lambda q: (sg[i] * deep * pitch * M(q))[:, None] * nn, gather=lambda q: G(q, [.85, -.7, .4][i], [32, 24, 55][i]), vertigo=lambda q: [1, -1, .3][i] * deep * np.c_[w[1].at(q), w[2].at(q)])[kind]
    hole = land(k + 30, W, H, max(empty, .02), r.uniform(38, 60), .5); full = (lambda q: 1 - hole(q)) if empty > .12 else (lambda q: 1.); out = []; both = lambda i: (lambda q, a=re(one, i), b=re(two, i): (dr[i] * pitch * w[(i + 1) % 3].at(q))[:, None] * nn + a(q) * (1 - T(q))[:, None] + b(q) * T(q)[:, None])
    if under:
        a2 = an + r.uniform(.5, 1.4); v = land(k + 50, W, H, .45, 55, .6); g2 = weather(k + 51, W, H, 40); c2 = r.choice([YELLOW, CYAN, MAGENTA, ORANGE, BLUE]); out += pen(bend(sheetof(pitch * 1.25, a2, .6), lambda q: (20 * g2.at(q))[:, None] * side(a2)), str(c2), lambda q: pitch * .34 * v(q))
    for i, c in enumerate(C): g = weather(k + 40 + i, W, H, 32); out += pen(s, c, lambda q: pitch * .27 * (1 + .6 * g.at(q)) * full(q), both(i))
    beat = weather(k + 60, W, H, 24); ink = lambda a: (lambda q: a * (1 + .55 * beat.at(q)))
    if black in ("leaves", "both"): spot = land(k + 61, W, H, .16, 40, .1); b = leave(bend(s0, bd), k + 62, int(r.integers(6, 26)), spot, (min(W, H) * .15, min(W, H) * r.uniform(.3, .55))); out += pen(b, INK, ink(r.uniform(.6, 1.05)))
    if black in ("body", "both"): v = land(k + 63, W, H, .45, 40, .3); out += pen([res(q, .4) for q in Z], INK, lambda q: ink(.95)(q) * v(q))
    return trim(out, W, H), (W, H), got
if __name__ == "__main__":
    for n in sys.argv[1:]:
        f = OUT / "under3/all" / f"seed-{int(n):03d}.jpg"
        if f.exists(): continue
        t = time.time(); s, z, g = make3(int(n)); save(f.stem, s, z, seed=int(n), params=g, thread="under3"); print(n, round(time.time() - t, 1), "s", {k: g[k] for k in ("body", "black", "reacts", "colours", "regimes", "empty", "layer")}, flush=True)
