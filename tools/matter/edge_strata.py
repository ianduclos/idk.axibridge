"""probe G: many contours, each hiding what comes after it. Some have their solid below, some above, and some change their mind."""
from edge_relay import *
BLUE, RED = "#205EA6", "#AF3029"

def ranges(rng, sh, size, a, n, side, lo, hi, w, c=None, flip=.25, wob=.1, span=(-.55, .55), jit=.25, big=.3, kinds=("soft", "hard", "sag")):
    """near to far: each contour solid toward the near side, except the ones that turn."""
    S = max(size); d = np.array([np.cos(a), np.sin(a)]); m = np.array([-d[1], d[0]]); ext = abs(m[0]) * size[0] + abs(m[1]) * size[1]
    u = np.linspace(0, 1, n) ** rng.uniform(.6, 1.6); shared = rng.normal(size=5)     # a common swell they all half remember
    for i in range(n):
        o = (span[0] + (span[1] - span[0]) * u[i] + rng.normal() * jit / n) * ext * side
        L = .5 / max(abs(d[0]) / size[0], abs(d[1]) / size[1]); C = np.array(size) / 2 + m * o; shared = .8 * shared + .6 * rng.normal(size=5)
        t0, t1 = -1.08, 1.08
        if rng.random() < .3: t0 = rng.uniform(-.8, .3)
        if rng.random() < .3: t1 = rng.uniform(max(t0 + .4, -.2), .9)
        G = curve(rng, [C + d * L * (t0 + (t1 - t0) * k / 4) + m * shared[k] * wob * min(size) for k in range(5)])
        fl = [rng.uniform(.2, .8)] if rng.random() < flip else []
        s = -side if d[0] * m[1] - d[1] * m[0] > 0 else side      # solid on the near side
        mt = kinds[rng.integers(len(kinds))]
        sh.draw(contour(rng, G, stepper(s, fl), bumpy(rng, lo, hi * np.exp(rng.normal() * .5), rng.integers(2, 6)), lambda u: mt, rng.uniform(.7, 1.5), .55, big, .06), w, c)

def pair(rng, sh, size, A, mean, w=.8, c=None, lo=7, hi=None, f=None, ka=None, kb=None, ghost=False, span=None):
    S = max(size); hi = hi or S * .4; s0 = rng.choice([-1, 1]); f = f or rng.uniform(.3, .7); k = lambda q: (lambda u: q)
    sh.draw(contour(rng, A, stepper(s0, [f]), bumpy(rng, lo, hi, 4), k(ka or "soft"), 1.1, .5, .3), w, c, ghost=ghost)
    sh.draw(contour(rng, beside(rng, A, s0, mean, .6, span or (rng.uniform(0, .2), rng.uniform(.8, 1))), stepper(-s0, [np.clip(f + rng.choice([-1, 1]) * rng.uniform(.08, .3), .08, .92)]), bumpy(rng, lo, hi, 4), k(kb or "hard"), 1.1, .5, .3), w, c, ghost=ghost)

def strata(rng, size):
    sh = Sheet(); ranges(rng, sh, size, rng.normal() * .3 + rng.choice([0, 1.57]), rng.integers(12, 26), rng.choice([-1, 1]), 4, 90, .5); return sh
def world(rng, size):
    """two or three bold contours; behind them, in another ink, a small busy country visible wherever they are empty."""
    S = max(size); sh = Sheet(); pair(rng, sh, size, inside(rng, size, 4, .15), S * .17, 1.1, None, 9, S * .5)
    ranges(rng, sh, size, rng.normal() * .3, rng.integers(16, 30), rng.choice([-1, 1]), 3, 45, .35, BLUE, .3, .12); return sh
def ghostworld(rng, size):
    """the same country with the bold thing left out."""
    S = max(size); sh = Sheet(); pair(rng, sh, size, inside(rng, size, 4, .18, 0), S * .15, .6, None, 9, S * .5, ghost=True)
    ranges(rng, sh, size, rng.normal() * .4 + rng.choice([0, 1.57]), rng.integers(14, 26), rng.choice([-1, 1]), 4, 80, .5, None, .3, .12); return sh
KINDS = dict(strata=strata, world=world, ghostworld=ghostworld)
if __name__ == "__main__":
    kind = sys.argv[1]
    for seed in map(int, sys.argv[2:]):
        rng = np.random.default_rng(seed); size = SZ[rng.integers(5)]; out(f"g-{kind}-{seed}", KINDS[kind](rng, size), size, seed, {"kind": kind})
