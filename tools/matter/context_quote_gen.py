"""context, quotation: a thing that is never drawn, said in pieces of another drawing.

The hidden body is cut into lengths. Each length is replaced by the actual piece of the donor whose drift is
most like it. Pieces are moved, never turned, so the donor keeps its own slant everywhere, like rain on something.
The body is said over several times; where it is dense the quotations pile up and the sheet gets heavy.
(o4's rule from round 2, with the mass of f4's comb and the gaps of f4's stencil.)

    .local/gesture/.venv/bin/python tools/matter/context_quote_gen.py --seed 3 --count 4 --set passes=6 --set donor=drift
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
import context_f_lib as L
import ink

DONORS = dict(drift=("liquid_drift", {}), poured=("fill_poured", {}), stitch=("fill_silt", dict(settle=0, dropped=0, second="no")),
              bodies=("nottext", {}), creature=("outsider", {}), loose=("loose", {}), rope=("liquid", {}), telling=("vectors", {}))
BODIES = dict(machine="contraption", bag="xray", thrown="volume", signs="contraption_signs", path="vectors", creature="outsider", room="volume_laid")
SIZES = dict(wide=(300, 218), tall=(218, 300), square=(240, 240))
PARAMS = {
    "donor": dict(default="any", choices=["any"] + list(DONORS), help="The drawing whose pieces are used; every mark on the sheet is a piece of it."),
    "body": dict(default="any", choices=["any"] + list(BODIES), help="The thing that is said in those pieces and never drawn itself."),
    "piece": dict(default=0., min=0, max=70, help="Length of one quotation in mm (0: the seed decides): short ones spell the body out, long ones only mumble it."),
    "passes": dict(default=0, min=0, max=10, help="How many times the body is said over (0: the seed decides): once is a sketch, many is fur and weight."),
    "over": dict(default=0., min=0, max=4, help="How far a piece runs on past its place, as a multiple of its length (0: the seed decides): at 1 it fits, above 2 the donor trails off like hair."),
    "scale": dict(default=0., min=0, max=3, help="Size of the donor against the body (0: the seed decides): small is texture, large is a few big gestures."),
    "shown": dict(default=0., min=0, max=1, help="Share of the body that gets said at all (0: the seed decides); the rest of the sheet stays empty."),
    "words": dict(default=0, min=0, max=400, help="How many different pieces the donor may contribute (0: the seed decides), its liveliest first: 1 says the whole body with one gesture, 300 spells it out exactly."),
    "format": dict(default="any", choices=["any"] + list(SIZES), help="The sheet."),
}


def choose(seed, given):
    bad = set(given) - set(PARAMS)
    if bad:
        raise ValueError(f"unknown parameter {sorted(bad)}; known: {list(PARAMS)}")
    q = {k: np.random.default_rng([seed, 73, i]) for i, k in enumerate(PARAMS)}
    v = dict(donor=str(q["donor"].choice(list(DONORS))), body=str(q["body"].choice(list(BODIES))),
             piece=float(np.exp(q["piece"].uniform(np.log(12), np.log(48)))), passes=int(q["passes"].choice([2, 3, 4, 6, 8])),
             over=float(q["over"].choice([1.0, q["over"].uniform(1.0, 1.6), q["over"].uniform(1.8, 3.2)], p=[.3, .4, .3])),
             scale=float(np.exp(q["scale"].uniform(np.log(.5), np.log(2.2)))), 
             shown=float(q["shown"].choice([1., q["shown"].uniform(.3, .8)], p=[.6, .4])), words=int(round(np.exp(q["words"].uniform(np.log(1.), np.log(28))))),
             format=str(q["format"].choice(list(SIZES), p=[.5, .3, .2])))
    if v["donor"] == "creature" and v["body"] == "creature" or v["donor"] == "telling" and v["body"] == "path":
        v["body"] = "machine"
    for k, x in given.items():
        d = PARAMS[k]
        x = type(d["default"])(x)
        if "choices" in d and x not in d["choices"] or "min" in d and not d["min"] <= x <= d["max"]:
            raise ValueError(f"{k}={x}: {d.get('choices') or (d['min'], d['max'])}")
        if x != d["default"]:
            v[k] = x
    return v


def describe(q):
    c = q[np.linspace(0, len(q) - 1, 8).astype(int)]
    return (c - c.mean(0)).ravel()


def library(A, piece, step, flat, words):
    """Every window of the donor, forwards and backwards: what its smoothed drift looks like, and where it is."""
    desc, src = [], []
    m = max(4, int(round(piece / step)))
    for s, (p, base) in enumerate(A):
        if len(p) <= m:
            continue
        for i in range(0, len(p) - m, max(1, m // 6)):
            desc.append(describe(base[i:i + m + 1]))
            src.append((s, i, m, L.length(p[i:i + m + 1]) / (np.hypot(*(base[i + m] - base[i])) + .15 * piece)))
    if not desc:
        return None, []
    # (o4) a vocabulary, not a best fit: with every window to choose from, the pieces simply redraw the body with a hairy pen.
    # Only the livelier windows count, and of those a few that point different ways. The body has to be said in what there is.
    desc, live = np.array(desc), np.array([q[3] for q in src])
    ok = np.flatnonzero(live >= np.quantile(live, .6))
    pick = [int(ok[np.argmax(live[ok])])]
    far = lambda i: np.minimum(np.linalg.norm(desc[ok] - desc[i], axis=1), np.linalg.norm(desc[ok] - desc[i].reshape(8, 2)[::-1].ravel(), axis=1))
    gap = far(pick[0])
    while len(pick) < min(words, len(ok)):
        pick.append(int(ok[np.argmax(gap * live[ok] ** .5)]))
        gap = np.minimum(gap, far(pick[-1]))
    both = np.vstack([desc[pick], desc[pick].reshape(-1, 8, 2)[:, ::-1].reshape(-1, 16)])
    return cKDTree(both), [src[i][:3] for i in pick] * 2


def generate(seed, **params):
    v = choose(seed, params)
    r = [np.random.default_rng([seed, 11, i]) for i in range(6)]
    size = SIZES[v["format"]]
    W, H = size
    step = .4
    # the donor, at its own scale, each stroke with its smoothed drift
    g, kw = DONORS[v["donor"]]
    D = L.mat(g, int(r[0].integers(1, 40 if g == "liquid" else 2000)), size=size, cover=True, **kw)[0]   # liquid is slow to make: a small pool, so the disk cache helps
    c = np.array(size) / 2
    piece = v["piece"]
    flat = max(1.5, piece / 5)
    A = []
    for p in D:
        p = L.resample((p - c) * v["scale"] + c, step)
        if len(p) > 6:
            A.append((p, L.smooth(p, flat / step)))
    libs = [(pc, *library(A, pc, step, flat, v["words"])) for pc in (piece, piece / 3)]
    libs = [l for l in libs if l[1] is not None]
    if not libs:
        libs = [(pc, *library(A, pc, step, flat, v["words"])) for pc in (4., 2.)]
    # the body, never drawn
    B = L.mat(BODIES[v["body"]], int(r[1].integers(1, 2000)), size=size, margin=22)[0]
    B = [L.resample(b, step) for b in B if L.length(b) > 2.5]
    # which parts of it get said
    n = ndi.gaussian_filter(r[2].normal(size=(H // 2 + 2, W // 2 + 2)), 14)
    allb = np.vstack(B)
    cut = np.quantile(L.sample(n, allb, .5), 1 - v["shown"]) if v["shown"] < 1 else -np.inf
    out = []
    for j in range(v["passes"]):
        for b in B:
            li = 0 if len(b) * step >= libs[0][0] * .6 or len(libs) == 1 else 1
            pc, T, src = libs[li]
            m = max(4, int(round(pc / step)))
            start = int(m * j / v["passes"])
            for i in range(start if len(b) > m + start else 0, max(1, len(b) - m // 2), m):
                q = b[i:i + m + 1]
                if len(q) < 4 or len(q) < m * .35:
                    continue
                if L.sample(n, q.mean(0)[None], .5)[0] < cut:
                    continue
                if len(q) < 8:
                    q8 = L.resample(q, L.length(q) / 12)
                else:
                    q8 = q
                z = int(T.query(describe(q8))[1])
                s, a, mm = src[z]
                e = int(mm * (v["over"] - 1) / 2)
                P = A[s][0][max(0, a - e):a + mm + 1 + e]
                out.append(P - A[s][1][a:a + mm + 1].mean(0) + q.mean(0))
    out = L.onsheet(out, size, 3)
    return [dict(p=p, w=.3) for p in out if len(p) > 2], size


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(f"  {k:8} {d['help']}" for k, d in PARAMS.items()))
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--count", type=int, default=1)
    a.add_argument("--set", action="append", default=[], metavar="name=value")
    a.add_argument("--name", default="quote")
    o = a.parse_args()
    given = dict(q.split("=", 1) for q in o.set)
    for i in range(o.seed, o.seed + o.count):
        t = time.time()
        S, size = generate(i, **given)
        v = choose(i, given)
        n = "-".join([o.name, f"s{i}"] + [f"{k}_{x}" for k, x in given.items()])
        try:
            ink.save("context", n, S, size=size, seed=i, params=v, pen=.3)
            print(n, round(time.time() - t, 1), "s", len(S), {k: round(x, 2) if isinstance(x, float) else x for k, x in v.items()}, flush=True)
        except FileExistsError:
            print("exists", n)


if __name__ == "__main__":
    main()
