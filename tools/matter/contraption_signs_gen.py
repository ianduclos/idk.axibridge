"""contraption signs: a table of small parts, each the stiffest piece that can do its job. From one to the next
only the job moves a little (where the load pulls, which way, where it may hold on, what it must go round).
Nobody designs the shapes. Anchors the load does not need stay behind as dots. Some of the parts can be let go.

    .local/gesture/.venv/bin/python tools/matter/contraption_signs_gen.py --seed 1 --count 12 --set loose=.5
"""
from contraption_gen import *
from contraption_gen import main

PARAMS = {
    "across": dict(default=0, min=0, max=16, help="Signs in a row (0: the seed decides)."),
    "weight": dict(default=.26, min=.08, max=.6, help="How much of its square each sign may use: from wire to slab."),
    "drift": dict(default=1.5, min=0, max=3, help="How far the job has moved between the first sign and the last."),
    "order": dict(default="any", choices=["any", "reading", "table"], help="One change read line by line, or one thing changing across and another down."),
    "loads": dict(default=0, min=0, max=4, help="How many things pull on each sign (0: the seed decides)."),
    "holds": dict(default=0, min=0, max=5, help="How many places it may hold on to (0: the seed decides)."),
    "loose": dict(default=-1.0, min=-1, max=1, help="Share of the signs, from the bottom, that have been let go and lie in a heap (below 0: the seed decides)."),
    "grain": dict(default="any", choices=["any", "none", "last", "all"], help="Fill the signs with the lines of their load: none, only the fallen or final ones, or all."),
    "format": dict(default="any", choices=["any", "tall", "wide", "square"], help="The sheet."),
}

def walk(r, n, lo, hi, k=5):
    p = smooth(r.uniform(lo, hi, (k, 2)), 30); return lambda u: p[int(np.clip(u, 0, 1) * (len(p) - 1))]
def ring(k, s=1.7, d=.3):
    from scipy.ndimage import gaussian_filter1d as g1
    q = rs(np.asarray(k.coords)[:-1], d, True); return Polygon(np.c_[g1(q[:, 0], s, mode="wrap"), g1(q[:, 1], s, mode="wrap")]).buffer(0)

def generate(seed, **params):
    P = {k: v["default"] for k, v in PARAMS.items()}
    for k, v in params.items():
        if k not in P: raise KeyError(k)
        P[k] = v
    r = np.random.default_rng([seed, 91]); pick = lambda k, o, p=None: str(r.choice(o, p=p)) if P[k] == "any" else (r.random(), P[k])[1]
    S = dict(tall=(218, 300), wide=(300, 218), square=(260, 260))[pick("format", ["tall", "wide", "square"])]; order = pick("order", ["reading", "table"]); grain = pick("grain", ["none", "last", "all"], [.5, .2, .3])
    nx = int(P["across"]) or int(r.choice([3, 5, 7, 8, 10, 12])); c = (S[0] - 24) / nx; ny = int((S[1] - 24) // c); Q = 28.; k = c / Q  # every sign is solved on a 28-unit square
    nl = int(P["loads"]) or int(r.choice([1, 1, 2, 3])); nh = int(P["holds"]) or int(r.choice([2, 3, 3, 4])); vol = float(np.clip(P["weight"] * np.exp(r.normal(0, .25)), .07, .6)); cell = .8
    edge = lambda t: np.array([[2 + 24 * (t % 1), 26], [26, 26 - 24 * (t % 1)], [26 - 24 * (t % 1), 2], [2, 2 + 24 * (t % 1)]][int(t) % 4]); t0 = np.sort((r.uniform(0, 4) + np.arange(nh) * r.uniform(.6, 1.3) + r.normal(0, .15, nh)) % 4)
    W1, W2 = [walk(r, 0, 5, 23) for _ in range(nl)], walk(r, 0, 7, 21); base = r.uniform(0, 2 * pi, nl); spin = r.normal(0, 3, nl); hs = r.normal(0, .5, nh); hr = r.uniform(0, 5); movers = r.permutation(4); o = Board(); D = P["drift"] / 2
    lz = float(r.choice([0, 0, .3, .5, .75, 1.])); P['loose'] = lz if P['loose'] < 0 else P['loose']
    signs = []
    for i in range(nx * ny):
        a, b = (i % nx) / max(nx - 1, 1), (i // nx) / max(ny - 1, 1); u = i / max(nx * ny - 1, 1); w = [u] * 4 if order == "reading" else [a if m % 2 else b for m in movers]; w = [.5 + (z - .5) * D for z in w]
        lo = [(tuple(f(w[0])), (np.cos(q + s * w[1]), np.sin(q + s * w[1]))) for f, q, s in zip(W1, base, spin)]; fx = [tuple(edge(t + h * w[2])) for t, h in zip(t0, hs)]; hole = Point(*W2(w[3])).buffer(hr) if hr > 1.4 else None
        so = unary_union([Point(*p).buffer(1.5) for p, _ in lo] + [Point(*p).buffer(1.2) for p in fx]); g = growpart((Q, Q), hole, so, fx, lo, vol, cell=cell, it=18, rad=1.25)
        x, y = 12 + (i % nx) * c, (S[1] - ny * c) / 2 + (i // nx) * c; T_ = lambda h: translate(scale(h, k, k, origin=(0, 0)), x, y); parts = []
        for h in getattr(g, "geoms", [g]):
            if h.area < 1.2: continue
            m = ring(h.exterior)
            for z in h.interiors:
                if Polygon(z).area > .9: m = m.difference(ring(z))
            parts += [T_(z) for z in getattr(m, "geoms", [m]) if z.area > .8]
        signs.append((parts, [T_(Point(*p)).coords[0] for p, _ in lo], [T_(Point(*p)).coords[0] for p in fx], lo))
    cut = int(round((1 - P["loose"]) * len(signs))) if P["loose"] else len(signs); w = float(np.clip(.2 + k * .12, .22, .45)); fl = r.permutation(len(signs)) if P["loose"] else []
    def fill(h, sites, gap):
        from contraption_3 import stress2
        try: st = stress2(r, h, S, sites, sep=gap, nl=1)
        except Exception: return
        for l in st:
            for q in lines(LineString(l).intersection(h.buffer(-.5))): o.line(q, -1, .17)
    for i, (parts, pl, pf, lo) in enumerate(signs[:cut]):
        for h in parts:
            for z in [h.exterior, *h.interiors]: o.line(np.array(z.coords), 0, w)
            if (grain == "all" or grain == "last" and i >= cut - nx and cut == len(signs)) and h.area > 60: fill(h, [np.array(q) for q in sorted(pf, key=lambda q: h.distance(Point(*q)))[:2]] + [np.array(q) for q in pl], max(1.2, 1.1 * k))
        for q in pl: o.line(np.array(Point(*q).buffer(max(.45, .55 * k)).exterior.coords), 1, w * .8)
    if cut < len(signs):  # the rest have fallen
        W = World(.05); W.stiff(box(S[0] / 2, S[1] - 6, S[0] + 40, 6), fixed=True); [W.stiff(box(x, S[1] / 2, 6, S[1] + 400), fixed=True) for x in (5, S[0] - 5)]; src = []
        for parts, *_ in signs[cut:]:
            for h in parts: h = translate(h, r.normal(0, 1), 0); W.stiff(np.array(h.exterior.coords)[:-1], d=max(.9, 1.4 * k), m=1 + h.area / 40, th=.2); src.append(h)
        X0 = [x.copy() for x in W.x]; W.run(700, sub=4, fr=.5); new = []
        for h, a, z in zip(src, X0[3:], W.x[3:]):
            c0, c1 = a.mean(0), z.mean(0); p, q = a - c0, z - c1; th = np.arctan2((p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]).sum(), (p * q).sum()); h = translate(rotate(h, th, origin=tuple(c0), use_radians=True), *(c1 - c0)); new.append(h)
            for y in [h.exterior, *h.interiors]: o.line(np.array(y.coords), 0, w)
        if grain != "none":  # the heap carries itself: one grain through everything that touches
            U = unary_union([h.buffer(.6) for h in new] + [Polygon(box(S[0] / 2, S[1] - 5, S[0] - 8, 5))]); U = max(getattr(U, "geoms", [U]), key=lambda h: h.area); inn = unary_union([h.buffer(-.5) for h in new]); tops = sorted(new, key=lambda h: h.bounds[1])[:max(3, len(new) // 4)]
            from contraption_3 import stress2
            for l in stress2(r, U, S, [np.array([20, S[1] - 5.]), np.array([S[0] - 20, S[1] - 5.])] + [np.array(h.representative_point().coords[0]) for h in tops], sep=1.5, nl=1):
                for q in lines(LineString(l).intersection(inn)): o.line(q, -1, .17)
    return o.flat(Polygon([(0, 0), (S[0], 0), (S[0], S[1]), (0, S[1])])), S

if __name__ == "__main__": main(generate, PARAMS, T, "signs")
