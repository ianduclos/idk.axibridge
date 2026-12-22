"""xray generator 2: the sheet is a cut that bends and turns through overlapping solids. Each solid has a grain inside it;
where solids share the same place the grains do something neither does alone.

    .local/gesture/.venv/bin/python tools/matter/xray_cut_gen.py --seed 1 --count 12 --set overlap=fight
Offline, deterministic. A parameter left at "seed" is chosen by the seed.
"""
from xray_gen import *
PARAMS = {
    "things": dict(default="seed", choices=["real", "nothing", "mixed"], says="What is cut: distorted real objects, solids made from nothing, or both."),
    "count": dict(default="seed", min=1, max=9, says="How many solids overlap."),
    "turns": dict(default="seed", min=0., max=4., says="How far the cut turns while it crosses the bag; 0 is a flat slice, 1 meets everything twice."),
    "travel": dict(default="seed", min=0., max=1.2, says="How far the cut moves sideways while it turns; low values stretch things across the whole sheet."),
    "buckle": dict(default="seed", min=0., max=1., says="How much the cut dives up and down like a warped plate."),
    "scale": dict(default="seed", min=.5, max=3., says="Size of the solids: small ones float, large ones run off the sheet."),
    "gap": dict(default="seed", min=.6, max=3., says="Average distance between grain lines."),
    "overlap": dict(default="seed", choices=["sum", "fight", "beat", "empty"], says="Where solids share a place: grains add into a new one, are drawn over each other, multiply, or cancel to bare paper."),
    "bare": dict(default="seed", min=0., max=1., says="Share of regions left without grain."),
    "frames": dict(default="seed", min=1, max=8, says="Frames per side: 1 is a single cut, more is a series in which the cut moves on a little each time."),
}
def draws2(r):
    return dict(things=pick(r, ["real", "nothing", "mixed"], [.35, .2, .45]), count=int(r.integers(3, 9)), turns=float(r.choice([0, .3, .7, 1.2, 2.4], p=[.1, .25, .3, .2, .15]) * r.uniform(.8, 1.2)), travel=float(r.uniform(.05, .9)), buckle=float(r.random() ** 2), scale=float(np.exp(r.uniform(np.log(1.1), np.log(2.8)))),
                gap=float(r.uniform(.9, 2.2)), overlap=pick(r, ["sum", "fight", "beat", "empty"], [.4, .2, .25, .15]), bare=float(r.uniform(0, .7)), frames=1 if r.random() < .82 else int(r.integers(3, 8)))
def generate(seed, **params):
    """-> strokes, size"""
    best = (-1,)
    for go in range(14):
        r = np.random.default_rng((seed, go, 2)); p = settle(PARAMS, params, draws2(r)); f = p["frames"]; size = [(300, 218), (218, 300), (260, 260)][int(r.choice(3, p=[.6, .15, .25]))] if f == 1 else (300, 300); cell = size if f == 1 else (276 / f * .92,) * 2; k0 = min(cell) / 218; kb = 48 * p["scale"] * k0; ns, sg = [], []
        for i in range(p["count"]):
            real = p["things"] == "real" or (p["things"] == "mixed" and r.random() < .55); nd = REAL[str(r.choice(list(REAL)))](r) if real else nothing(np.random.default_rng(int(r.integers(10 ** 6))))
            ns.append(nd.scale(np.exp(r.normal(size=3) * .25)).scale(kb * r.uniform(.6, 1.4)).at(r.normal(size=3) * np.array([20 + 45 * p["travel"], 42, 16]) * k0 * (.7 + .3 * p["scale"]), rrot(r)))
            sg.append((int(r.integers(4)), unit(r), unit(r), r.normal(size=3) * 25 * k0, p["gap"] * r.choice([.7, 1, 1.5, 2.4]) * max(k0, .4), r.choice([0, 0, .015])))
        ax = np.array([0, 1, 0]) + r.normal(size=3) * .3; ph, w1, w2 = r.uniform(0, 6.28, 3); salt = int(r.integers(1 << 30)); z0 = r.normal() * 6 * k0; o = []; cover = 0; px = .3 if f == 1 else max(.14, .3 * k0 ** .6); step = r.uniform(1.2, 3.4) * k0 * 36 / max(f * f, 1) if f > 1 else 0
        W, H = int(cell[0] / px), int(cell[1] / px); u = np.linspace(0, 1, W); Rs = np.stack([turn(ax, ph + a * p["turns"] * 6.283) for a in u]); y = np.arange(H) * px - cell[1] / 2
        for k in range(f * f):
            q = np.stack([np.broadcast_to((u - .5) * cell[0] * p["travel"], (H, W)), np.broadcast_to(y[:, None], (H, W)), z0 + step * (k - f * f / 2) + 38 * k0 * p["buckle"] * np.sin(u[None] * 7 + y[:, None] / (45 * k0) + w1) * np.cos(y[:, None] / (60 * k0) - u[None] * 3 + w2)], -1)
            P = np.einsum("yxi,xij->yxj", q, Rs).astype(np.float32); X = P.reshape(-1, 3); code = np.zeros((H, W), int); tot = np.zeros((H, W)); mul = np.ones((H, W)); cnt = np.zeros((H, W), int); c = []; G = []
            for i, n in enumerate(ns):
                d = n.d(X).reshape(H, W); m = d < 0
                if not m.any(): continue
                kd, a, b, ce, gp, cv = sg[i]; g = d.astype(float) if kd == 3 else grainof(None, P, kd, a, b, ce); g = g / gp; g = g + cv * g * np.abs(g); c += st(rim(d, px), .38 if f == 1 else .3); code += m.astype(int) << i; cnt += m; tot = np.where(m, tot + g, tot); mul = np.where(m, mul * np.sin(g * 1.1), mul); G.append((m, g, i))
            cover += (cnt > 0).mean() / f / f; bare = {int(q) for q in np.unique(code) if np.random.default_rng((int(q), salt)).random() < p["bare"]}; ma = 8 * k0 ** 2; lw = .22 if f == 1 else .17
            if p["overlap"] == "fight":
                for m, g, i in G:
                    if np.random.default_rng((i, salt)).random() >= p["bare"]: c += grain(g, m.astype(int), px, lw, ma)
            elif p["overlap"] == "beat": c += grain(np.where(cnt > 1, mul * 3.0 + .5, tot), code, px, lw, ma, skip=bare)
            else: c += grain(tot, np.where(cnt % 2 == 0, 0, code) if p["overlap"] == "empty" else code, px, lw, ma, skip=bare)
            o += [{**s, "p": s["p"] + ([0, 0] if f == 1 else [12 + 276 / f * (k % f), 12 + 276 / f * (k // f)])} for s in crop(c, cell)]
        if cover > best[0]: best = (cover, o, size, p)
        if cover > (.25 if f == 1 else .1): break   # a cut that misses nearly everything is made again; the fullest try is kept
    _, o, size, generate.last = best; return o, size
if __name__ == "__main__": main(generate, PARAMS, "cut")
