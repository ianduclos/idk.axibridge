"""probe F: what goes under comes out as something else; and occluders nobody drew."""
from edge_company import *

def inside(rng, size, k, m=.12, open_ends=1):
    """a guide that stays on the sheet, entering from an edge or not."""
    W, H = size; pts = [np.array([rng.uniform(m, 1 - m) * W, rng.uniform(m, 1 - m) * H])]
    while len(pts) < k:
        c = [np.array([rng.uniform(m, 1 - m) * W, rng.uniform(m, 1 - m) * H]) for _ in range(6)]
        if len(pts) == 1: q = max(c, key=lambda v: np.hypot(*(v - pts[-1])))
        else:   # go far, without doubling straight back
            d = pts[-1] - pts[-2]; q = max(c, key=lambda v: np.hypot(*(v - pts[-1])) * (1.3 + np.dot(v - pts[-1], d) / (np.hypot(*(v - pts[-1])) * np.hypot(*d) + 1e-9)))
        pts.append(q)
    if open_ends: 
        e = pts[0]; w = np.argmin([e[0], W - e[0], e[1], H - e[1]]); pts[0] = np.array([[-6, e[1]], [W + 6, e[1]], [e[0], -6], [e[0], H + 6]][w], float)
    return curve(rng, pts)

def persona(rng, S, kind=None):
    k = kind or rng.choice(["flesh", "slab", "crumb", "wire", "long"]); s = rng.choice([-1, 1]); fl = stepper(s, rng.uniform(.1, .9, rng.integers(1, 3)))
    return dict(sides=fl, kind=k, **{
        "flesh": dict(scale=bumpy(rng, 7, S * .3, 4), mats=lambda u: "soft", turn=1.4, w=.8, tail=.35),
        "slab": dict(scale=bumpy(rng, 9, S * .4, 3), mats=lambda u: "hard", turn=.9, w=.8),
        "crumb": dict(scale=bumpy(rng, 3.6, 24, 5), mats=lambda u: "sag", turn=1.2, w=.5, tail=.3, deep=.03),
        "wire": dict(scale=lambda u: S * .5, mats=lambda u: "soft", turn=.45, w=.4, deep=0),
        "long": dict(scale=lambda u: S * .9, mats=lambda u: "sag", turn=.8, w=.8, deep=0)}[k])

def relay(rng, size):
    S = max(size); sh = Sheet(); A = inside(rng, size, 4); s0 = rng.choice([-1, 1]); f = rng.uniform(.35, .7); P = persona(rng, S, rng.choice(["flesh", "slab"])); P["sides"] = stepper(s0, [f])
    sh.draw(contour(rng, A, P["sides"], P["scale"], P["mats"], P["turn"], .5, .3), .8)
    Q = persona(rng, S, "flesh" if P["kind"] == "slab" else "slab"); B = beside(rng, A, s0, S * rng.choice([.07, .14, .2]), .6, (rng.uniform(0, .25), rng.uniform(.75, 1)))
    sh.draw(contour(rng, B, stepper(-s0, [np.clip(f + rng.normal() * .2, .1, .9)]), Q["scale"], Q["mats"], Q["turn"], .5, .3), .8)
    for _ in range(rng.integers(3, 7)):
        ps = [persona(rng, S, k) for k in rng.permutation(["flesh", "slab", "crumb", "wire", "long"])]; ps.insert(0, ps.pop(next(i for i, q in enumerate(ps) if q["kind"] in ("wire", "long"))))
        sh.relay(rng, inside(rng, size, rng.integers(3, 6)) if rng.random() < .5 else sweep(rng, size, None, 4, .2, 1.05, rng.normal() * S * .15), ps)
    return sh

def ghost(rng, size):
    """the nearest thing on the sheet is never drawn; everything else obeys it."""
    S = max(size); sh = Sheet(); A = inside(rng, size, 4, .2, 0); s0 = rng.choice([-1, 1]); f = rng.uniform(.45, .8)
    for G, s in ((A, s0), (beside(rng, A, s0, S * .17, .4), -s0)):
        sh.draw(contour(rng, G, stepper(s, [f + rng.normal() * .1]), bumpy(rng, 8, S * .35, 3), lambda u: "soft", 1.0, .4, .0, 0), .5, ghost=True)
    a = rng.uniform(0, 6.28)
    for i in range(rng.integers(8, 15)):
        G = sweep(rng, size, a + rng.normal() * .35, 4, .13, 1.05, rng.uniform(-.45, .45) * min(size))
        sh.relay(rng, G, [persona(rng, S, k) for k in rng.choice(["flesh", "slab", "crumb", "wire", "long"], 4, p=[.2, .2, .15, .2, .25])])
    return sh
KINDS = dict(relay=relay, ghost=ghost)
if __name__ == "__main__":
    kind = sys.argv[1]
    for seed in map(int, sys.argv[2:]):
        rng = np.random.default_rng(seed); size = SZ[rng.integers(5)]; out(f"f-{kind}-{seed}", KINDS[kind](rng, size), size, seed, {"kind": kind})
