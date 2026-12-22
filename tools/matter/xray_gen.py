"""xray generator 1: a camera with one slit looks into turning solids. Every part of the sheet sees its own moment.

    .local/gesture/.venv/bin/python tools/matter/xray_gen.py --seed 1 --count 12 --set grain=0.6 --set time=rings
Offline, deterministic. A parameter left at "seed" is chosen by the seed. Nothing is picked or repaired by hand.
"""
from xray_f import *
from xray_things import _solid
PARAMS = {
    "things": dict(default="seed", choices=["real", "nothing", "mixed"], says="What is in the bag: distorted real objects, solids made from nothing, or both."),
    "count": dict(default="seed", min=1, max=6, says="How many solids share the space."),
    "turns": dict(default="seed", min=.2, max=9., says="How often everything turns round while the sheet is exposed; under 1 gives one bent thing, over 4 a repeating frieze."),
    "travel": dict(default="seed", min=0., max=1., says="How far the slit walks across the things; 0 stares at one line, 1 is nearly an ordinary view."),
    "lean": dict(default="seed", min=0., max=1., says="Turning axis: 0 upright (things smear and repeat), 1 along the sheet (things become screws and blades)."),
    "drift": dict(default="seed", min=0., max=1., says="How much axis, height and size creep during the exposure, so that repeats slowly change."),
    "time": dict(default="seed", choices=["slit", "rings", "folds"], says="How time lies on the sheet: left to right, from the middle outwards, or in rolling folds."),
    "skins": dict(default="seed", choices=["whole", "peeled", "lens"], says="Outer skin left on, taken off everywhere, or taken off only inside one more object that is itself never drawn."),
    "grain": dict(default="seed", min=0., max=1., says="Share of the faces that are filled with their solid's own grain."),
    "behind": dict(default="seed", choices=["no", "thin", "red"], says="Whether the hidden layers show: not at all, thin, or as a second ink. Hidden layers carry their own grain, so fills lie over fills."),
    "frames": dict(default="seed", min=1, max=6, says="Frames per side: 1 is a single picture, 2 to 6 a grid in which the exposure moves on a little each time."),
}
def settle(PARAMS, given, draw):
    for k in given:
        if k not in PARAMS: raise KeyError(f"unknown parameter {k}; choose from {', '.join(PARAMS)}")
    out = {}
    for k, d in PARAMS.items():
        v = given.get(k, d["default"]); v = draw[k] if v == "seed" else v
        if "choices" in d:
            if v not in d["choices"]: raise ValueError(f"{k} must be one of {d['choices']}")
        else: v = type(d["max"])(min(max(float(v), d["min"]), d["max"]))
        out[k] = v
    return out
def pick(r, opts, p): return opts[int(r.choice(len(opts), p=p))]
def draws(r):
    fr = r.random(); d = dict(things=pick(r, ["real", "nothing", "mixed"], [.4, .2, .4]), count=int(r.choice([1, 2, 3, 4, 5], p=[.15, .25, .3, .2, .1])), turns=float(np.exp(r.uniform(np.log(.4), np.log(8 if r.random() < .5 else 2)))),
                travel=float(r.uniform(0, 1) ** 1.3), lean=pick(r, [0., 1.], [.7, .3]) * 1. if r.random() < .6 else float(r.random()), drift=float(r.random() ** 1.5), time=pick(r, ["slit", "rings", "folds"], [.7, .16, .14]),
                skins=pick(r, ["whole", "peeled", "lens"], [.45, .2, .35]), grain=float(pick(r, [0., .35, .8], [.3, .35, .35]) * r.uniform(.6, 1.2)), behind=pick(r, ["no", "thin", "red"], [.45, .35, .2]), frames=1 if fr < .84 else int(r.integers(2, 7)))
    if d["frames"] > 3: d["count"] = min(d["count"], 2)
    return d
def things(r, kind, n, size):
    out = []
    for _ in range(n):
        real = kind == "real" or (kind == "mixed" and r.random() < .55); nm = str(r.choice(list(REAL))) if real else "nothing"
        s = solid(nm, int(r.integers(3))) if real else _solid("nothing", int(r.integers(10 ** 6)), 100); out.append((s, real, nm))
    return out
def body(r, s, real, size):
    st_ = np.exp(r.normal(size=3) * (.28 if real else .15)); st_ /= st_.prod() ** (1 / 3); return rrot(r) @ np.diag(st_) @ rrot(r) if r.random() < .7 else rrot(r)
def grainof(r, P, k, a, b, c):
    f = P @ a if k == 0 else np.linalg.norm((P - c) - ((P - c) @ a)[..., None] * a, axis=-1) if k == 1 else P @ a + 4 * np.sin(P @ b / 6)
    return f
def expose(seed, p, size, g, lg, W, px, w, shift=0.):
    """one picture. W holds every choice already made, so frames differ only by shift"""
    d, tn = p["drift"], p["turns"]; ax = np.array([p["lean"], 1 - p["lean"] + .02, 0]) + W["ax"] * .22; tm = lambda u: u + d * .16 * np.sin(2 * np.pi * 1.3 * u + W["w"]); k0 = min(size) / 218
    Rt = lambda u: turn(ax + W["dax"] * d * u * .8, W["ph"] + shift + 2 * np.pi * tn * tm(u))
    if p["time"] == "slit":
        a = (Rt, lambda u: ((u - .5) * size[0] * p["travel"] + W["s0"] * k0 * (1 - p["travel"])), lambda u: size[1] / 2 + W["dy"] * d * k0 * (u - .5) * 60, lambda u: 1 + d * W["dk"] * (u - .5)); h = Slit(g, size, *a, px=px, K=14); l = Slit(lg, size, *a, px=px, K=14) if lg else None
    else:
        c = np.array(size) / 2 + W["c"] * min(size) * .3; q = W["w"]; s = min(size)
        T = (lambda x, y: np.hypot(x - c[0], y - c[1]) / np.hypot(*size)) if p["time"] == "rings" else (lambda x, y: .5 + .28 * np.sin(x / s * 7 + y / s * 2.5 + q) + .2 * np.sin(y / s * 8 - x / s * 2.2 - q))
        Rq = lambda u: Rt(u * min(1, 2.5 / tn)); h = timed(g, size, Rq, T, px=max(px, .4) if min(size) > 100 else px, n=200, K=8); l = timed(lg, size, Rq, T, px=h.px, n=200, K=8) if lg else None
    ownof = np.zeros(g["lab"].max() + 1, int); ownof[g["lab"]] = g["own"] + 1; A = h.lab(0); lay = np.zeros(A.shape, int)
    if p["skins"] == "peeled": lay[:] = W["deep"]
    if l is not None: lay = np.where(despeck(l.C > 0, 7), np.clip(l.C // 2, 1, 2) * W["deep"], 0)
    P = h.point(0)
    for q in range(1, 5): m = lay == q; A = np.where(m, h.lab(q), A); P = np.where(m[..., None], h.point(q), P)
    A = despeck(A); o = st(seams(A, h.px, 2.5), w)
    def fillit(L, P, salt, ink, lw):
        ph = np.zeros(L.shape); own = ownof[L]
        for i in range(1, own.max() + 1):
            z = np.random.default_rng((seed, salt, i)); f = grainof(z, P, int(z.integers(3)), unit(z), unit(z), z.normal(size=3) * 25 * k0) / (z.choice([1.2, 1.7, 2.5, 3.8]) * max(k0, .45)); ph = np.where(own == i, f + z.choice([0, 0, .012]) * f * np.abs(f), ph)
        z = np.random.default_rng((seed, salt)); on = np.r_[False, z.random(len(ownof)) < p["grain"]]; return grain(ph, np.where(on[L], L, 0), h.px, lw, 15 * k0 ** 2, ink)
    if p["grain"] > 0: o += fillit(A, P, 1, INK, w * .55)
    if p["behind"] != "no":
        B = despeck(h.lab(min(W["back"], 4))); ink = RED if p["behind"] == "red" else INK; e = np.zeros(A.shape, bool); e[:, 1:] |= A[:, 1:] != A[:, :-1]; e[1:] |= A[1:] != A[:-1]
        from scipy.ndimage import binary_dilation
        free = ~binary_dilation(e, iterations=2)
        for c in seams(B, h.px, 2.5): o += st(clip(c, free, h.px, .3, 1.), w * (.75 if ink == RED else .5), ink)
        if ink == RED or p["grain"] > 0: o += fillit(np.where(np.isin(B, np.unique(B)[::2]) | (ink != RED), B, 0), h.point(min(W["back"], 4)), 2, ink, w * .5)
    return crop(o, size)
def generate(seed, **params):
    """-> strokes, size"""
    for go in range(6):   # an empty exposure is taken again
        r = np.random.default_rng((seed, go)); p = settle(PARAMS, params, draws(r)); n = p["count"]; f = p["frames"]; size = [(300, 218), (218, 300), (260, 260)][int(r.choice(3, p=[.6, .15, .25]))] if f == 1 else (300, 300)
        cell = size if f == 1 else (276 / f,) * 2; k0 = min(cell) / 218; big = r.uniform(55, 95) / (1 + .1 * n) * 1.15 * k0; sp = np.array([12, 24, 12]) * k0 * (n > 1) * (1 + .15 * n)
        if p["lean"] > .5: sp = sp[[1, 0, 2]]
        parts = [(s, body(r, s, re, big), big * r.uniform(.7, 1.3), r.normal(size=3) * sp) for s, re, _ in things(r, p["things"], n, big)]; g = group(parts); lg = None
        if p["skins"] == "lens": s, re, _ = things(r, "mixed", 1, big)[0]; lg = group([(s, body(r, s, re, big), big * 1.25, r.normal(size=3) * sp * .5)])
        W = dict(ax=r.normal(size=3), dax=r.normal(size=3), w=r.uniform(0, 6.28), ph=r.uniform(0, 6.28), s0=r.normal() * 14, dy=r.normal(), dk=r.uniform(-.9, .9), c=r.normal(size=2) * .5, deep=int(r.integers(1, 3)), back=int(r.integers(1, 4)))
        if f == 1: o = expose(seed, p, size, g, lg, W, .3, .38)
        else:
            o = []; step = r.uniform(.06, .3)
            for k in range(f * f):
                q = {**p, "travel": min(1, p["travel"] + k / f / f * p["drift"] * .5)}; o += [{**s, "p": s["p"] + [12 + cell[0] * (k % f), 12 + cell[1] * (k // f)]} for s in expose(seed, q, (cell[0] * .94,) * 2, g, lg, W, max(.14, .3 * k0 ** .6), .3, k * step)]
        if sum(np.linalg.norm(np.diff(s["p"], axis=0), axis=1).sum() for s in o) > 700: break
    generate.last = p; return o, size
def main(gen, PARAMS, tag):
    import argparse, time
    a = argparse.ArgumentParser(description=gen.__doc__, epilog="\n".join(f"{k}: {v['says']} {v.get('choices') or (v['min'], v['max'])}" for k, v in PARAMS.items()), formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value"); a.add_argument("--tag", default=tag); a = a.parse_args(); kv = {}
    for s in a.set:
        k, v = s.split("=", 1)
        try: kv[k] = float(v)
        except ValueError: kv[k] = v
    for sd in range(a.seed, a.seed + a.count):
        t = time.time(); o, size = gen(sd, **kv); f = save("xray", f"{a.tag}-{sd}", o, size, sd, gen.last); print(f.name, len(o), f"{time.time() - t:.1f}s", {k: round(v, 2) if isinstance(v, float) else v for k, v in gen.last.items()}, flush=True)
if __name__ == "__main__": main(generate, PARAMS, "gen")
