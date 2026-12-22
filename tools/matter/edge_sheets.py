"""round H: sheets. Same engine; composition by scale, and each line has its own habit of tucking in (some never do, some run deep)."""
from edge_strata import *
from edge_company import out
FORMATS = [(300, 218), (218, 300), (270, 270), (300, 160), (170, 300), (360, 250)]

def bite(rng, h):
    """tail habit of one line"""
    return dict(tail=[.02, .15, .5, .9][h if h is not None else rng.integers(4)], deep=[0, .05, .1, .3][h if h is not None else rng.integers(4)])

def line(rng, sh, G, sides, lo, hi, mat, w, c=None, turn=1.1, n=4, h=None, spread=.6, ghost=False):
    b = bite(rng, h); sh.draw(contour(rng, G, sides, bumpy(rng, lo, hi, n), mat if callable(mat) else (lambda u: mat), turn, spread, b["tail"], b["deep"]), w, c, ghost=ghost)

def couple(rng, sh, G, mean, w, lo, hi, c=None, ghost=False, var=.7, mats_=("soft", "sag"), h=None):
    s0 = rng.choice([-1, 1]); f = rng.uniform(.3, .7); g = np.clip(f + rng.choice([-1, 1]) * rng.uniform(.1, .35), .06, .94)
    line(rng, sh, G, stepper(s0, [f]), lo, hi, mats_[0], w, c, rng.uniform(.8, 1.5), rng.integers(2, 6), h, ghost=ghost)
    line(rng, sh, beside(rng, G, s0, mean, var, (rng.uniform(0, .25), rng.uniform(.8, 1))), stepper(-s0, [g]), lo, hi, mats_[1], w, c, rng.uniform(.6, 1.4), rng.integers(2, 6), h, ghost=ghost)

def alone(rng, size):
    S = max(size); sh = Sheet(); G = inside(rng, size, rng.integers(6, 10), .1, rng.integers(0, 2))
    line(rng, sh, G, stepper(rng.choice([-1, 1]), rng.uniform(.08, .95, rng.integers(3, 6))), 4, S * .55, mats(rng, ["soft", "sag", "soft", "hard"], 4), .7, turn=1.2, n=7); return sh

def country(rng, size, ink=BLUE):
    S = max(size); sh = Sheet(); couple(rng, sh, inside(rng, size, rng.integers(4, 6), .1), S * rng.uniform(.1, .24), 1.2, 10, S * .7, mats_=("soft", rng.choice(["soft", "sag", "hard"])))
    a = rng.normal() * .35
    for _ in range(rng.integers(2, 4)):            # the country is crowded in bands and empty between
        c = rng.uniform(-.45, .45); ranges(rng, sh, size, a + rng.normal() * .15, rng.integers(7, 15), rng.choice([-1, 1]), 1.8, 30, .32, ink, .25, .09, (c - .1, c + .12), kinds=("soft", "sag", "soft", "hard"))
    far(rng, sh, size, a + rng.normal() * .3, rng.integers(2, 5), .32, .5, ink); return sh

def absent(rng, size):
    """a ribbon nobody drew; long lines of every kind passing it, each going in as one thing and coming out as another."""
    S = max(size); sh = Sheet(); couple(rng, sh, inside(rng, size, rng.integers(4, 6), .1), S * rng.uniform(.09, .16), .5, 12, S * .5, ghost=True, var=.35, h=0)
    a = rng.uniform(0, 6.28)
    for i in range(rng.integers(12, 20)):
        G = sweep(rng, size, a + rng.normal() * .22, 4, .1, 1.05, rng.uniform(-.55, .55) * min(size)); ps = [persona(rng, S, k) for k in rng.choice(["flesh", "slab", "crumb", "wire", "long"], 4, p=[.25, .08, .2, .2, .27])]
        for p in ps: p.update(tail=rng.choice([.02, .15, .5]))
        sh.relay(rng, G, ps)
    return sh

def scales(rng, size):
    """one thing too big for the sheet, one of ordinary size, one tiny, each hiding the later ones."""
    S = max(size); sh = Sheet(); order = rng.permutation(3)
    for q in order:
        if q == 0: couple(rng, sh, sweep(rng, size, None, 4, .35, 1.1, rng.normal() * S * .1), S * .33, .9, 14, S * 1.1, h=1)
        if q == 1: couple(rng, sh, inside(rng, size, 5, .12), S * .09, .7, 6, S * .3, mats_=("soft", "hard"))
        if q == 2:
            o = np.array(size) * rng.uniform(.25, .75, 2)
            for _ in range(rng.integers(2, 5)): couple(rng, sh, o + (inside(rng, (S * .34, S * .3), 5, 0, 0) - S * .16), S * .022, .5, 2, S * .07, mats_=("soft", "sag"))
    sh.relay(rng, sweep(rng, size, None, 3, .08), [persona(rng, S, k) for k in ("long", "wire", "crumb", "long")]); return sh

def relay2(rng, size):
    S = max(size); sh = Sheet(); couple(rng, sh, inside(rng, size, rng.integers(4, 6), .1), S * rng.choice([.07, .14, .22]), .8, 6, S * .5, mats_=("soft", rng.choice(["hard", "sag", "soft"])))
    for _ in range(rng.integers(3, 8)):
        ps = [persona(rng, S, k) for k in rng.choice(["flesh", "slab", "crumb", "wire", "long"], 5, p=[.27, .13, .2, .15, .25])]
        for p in ps: p.update(tail=rng.choice([.02, .15, .5, .8]))
        sh.relay(rng, inside(rng, size, rng.integers(3, 6), .08) if rng.random() < .5 else sweep(rng, size, None, 4, .2, 1.05, rng.normal() * S * .18), ps)
    return sh
KINDS = dict(alone=alone, country=country, absent=absent, scales=scales, relay2=relay2)
def make(kind, seed):
    rng = np.random.default_rng(seed); size = FORMATS[rng.integers(len(FORMATS))]; return KINDS[kind](rng, size), size
if __name__ == "__main__":
    kind = sys.argv[1]
    for seed in map(int, sys.argv[2:]):
        sh, size = make(kind, seed); out(f"h-{kind}-{seed}", sh, size, seed, {"kind": kind})
