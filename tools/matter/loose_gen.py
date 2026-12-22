"""loose: a movement drawn with only the steps of some other line.

    .local/gesture/.venv/bin/python tools/matter/loose_gen.py --seed 1 --count 12 --set picture=parts
    generate(seed, **params) -> (strokes, size in mm)

1 A movement (a recorded dancer, or an invented jointed limb): one part of a body as seen from another.
2 A supply of tiny steps, invented by the seed (nested cases, a page of marks, facets, soft curves).
3 The movement is redrawn using only those steps: in each stretch, same steps, the movement's order.
4 The line is left crossed, or uncrossed, or sheds a loop at each crossing; loops are pulled apart, and each
  recedes while its steps are sorted by direction, which turns any shape into an egg.
Every choice has its own random stream, so changing one parameter leaves the others' choices alone.
"""
import argparse, sys, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from ink import save, ROOT as OUT
from loose_ops import borrow, chain, crossings, fit, lay, nsteps, rs, slip, steps, thin, uncross, _bubble

DANCE = Path(__file__).resolve().parents[2] / ".local/gesture/corpus/dance/e2mb-unusual"
PARAMS = {
    "picture": dict(default="any", choices=["any", "parts", "cutaway", "crossed", "states"], help="What is shown: loose parts, one uncrossed line, the plain line, or a sheet of states from supply to movement."),
    "movement": dict(default="any", choices=["any", "dance", "limb"], help="Who moves: a recorded dancer (needs the local dance files) or an invented jointed limb (needs nothing)."),
    "supply": dict(default="any", choices=["any", "cases", "page", "facets", "soft", "change"], help="What the steps were taken from; 'change' goes from one supply to another along the line."),
    "stretch": dict(default=.11, min=.005, max=1., help="Length of line redrawn at a time, as a share of the whole: short keeps the supply's shape, long lets the movement win (the seed varies it a little)."),
    "seconds": dict(default=20., min=4., max=60., help="How much movement is used: more makes a more crowded thing."),
    "late": dict(default=0., min=0., max=.1, help="How far the up-and-down runs behind the left-to-right, as a share of the line."),
    "apart": dict(default=1., min=0., max=3., help="How far the parts are pulled from each other."),
    "depth": dict(default=1., min=0., max=2.5, help="How far each part recedes; 0 leaves flat outlines."),
    "undone": dict(default=.7, min=0., max=1., help="How completely a part has been sorted into an egg by the time it reaches its back."),
    "ink": dict(default=50., min=5., max=150., help="Most metres of line spent on depth; keeps crowded sheets from clogging."),
}
N = 14000

def _dance(r, seconds):
    from loose_body import bvh, rel
    fs = sorted(DANCE.glob("*.bvh"))
    if not fs: raise FileNotFoundError(f"no dance files in {DANCE}; use movement=limb")
    f = fs[r.integers(len(fs))]; frames = sum(1 for _ in open(f)) - 400; b = int(seconds * 50); a = int(r.integers(1000, frames - b - 200))
    J = ["Head", "RightHand", "LeftHand", "RightFoot", "LeftFoot", "Hips", "RightForeArm", "LeftForeArm", "LeftLeg", "RightLeg"]; B = bvh(f, 1, a, a + b)
    for _ in range(40):                                  # neighbours on one bone barely move: take another pair
        p, q = r.choice(J, 2, replace=False); x = rel(B, p, q)
        if np.ptp(x, axis=0).max() > 25: break
    return x
def _limb(r, seconds):
    n = int(seconds * 50); t = np.arange(n) / 50; X = np.zeros((n, 3)); R = np.tile(np.eye(3), (n, 1, 1))
    for L in r.uniform(.25, 1, r.integers(2, 5)):        # each joint turns, rests, and turns again
        for k in r.permutation(3)[:2]:
            m = int(seconds / r.uniform(.5, 1.8)) + 3; goal = np.cumsum(r.normal(0, .9, m) * (r.random(m) < .7)); goal -= np.linspace(0, goal[-1] * .7, m)
            u = t / seconds * (m - 1); i = np.minimum(u.astype(int), m - 2); f = u - i; f = f ** 3 * (10 - 15 * f + 6 * f * f); q = goal[i] * (1 - f) + goal[i + 1] * f
            M = np.zeros((n, 3, 3)); a, b = (k + 1) % 3, (k + 2) % 3; M[:, k, k] = 1; M[:, a, a] = M[:, b, b] = np.cos(q); M[:, a, b] = -np.sin(q); M[:, b, a] = np.sin(q); R = R @ M
        X = X + R[:, :, 0] * L
    return X
def _movement(kind, r, seconds):
    from scipy.ndimage import gaussian_filter1d
    x = gaussian_filter1d((_dance if kind == "dance" else _limb)(r, seconds), 3, axis=0); return x[:, r.permutation(3)[:2]] * [1, -1]

def _supply(kind, r):
    P = []; p = lambda *q: P.append(np.array(q, float))
    if kind == "cases":                                  # laps round nested cases, with wavy or slanting runs between
        w, h = r.uniform(120, 200), r.uniform(60, 140); a = r.normal(0, .02)
        for lap in range(r.integers(4, 9)):
            i = r.uniform(0, .3, 4) * r.choice([0, 1], 4, p=[.4, .6]); x0, y0, x1, y1 = w * i[0], h * i[1], w * (1 - i[2]), h * (1 - i[3]); c = min(x1 - x0, y1 - y0) * r.choice([0, .06, .15, .35])
            for cx, cy, s in ((x1 - c, y0 + c, -np.pi / 2), (x1 - c, y1 - c, 0), (x0 + c, y1 - c, np.pi / 2), (x0 + c, y0 + c, np.pi)):
                t = np.linspace(s, s + np.pi / 2, 12); P.append(np.c_[cx + c * np.cos(t), cy + c * np.sin(t)])
            if r.random() < .35: t = np.linspace(0, 1, 300); k = r.integers(3, 14); P.append(np.c_[x0 + (x1 - x0) * t, y0 + r.uniform(3, 16) * np.sin(2 * np.pi * k * t)])
            if r.random() < .3: p((x0, y0), (x1, y0 + (y1 - y0) * r.uniform(.1, .9)))
        q = np.vstack(P); q = q @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    elif kind == "page":                                 # rows of one leaning mark that slowly changes
        rows, cols = r.integers(8, 18), r.integers(8, 22); m = np.cumsum(r.normal(0, 1, (r.integers(4, 7), 2)), 0); m -= np.linspace(0, 1, len(m))[:, None] * m[-1]; m += np.linspace(0, 1, len(m))[:, None] * [1.5, 0]; d = r.normal(0, .06, m.shape)
        for i in range(rows):
            for j in range(cols): P.append((m + d * i) * 3 + [j * 6, i * 13])
        q = np.vstack(P)
    elif kind == "facets":                               # corners of a few flat-sided things
        for _ in range(r.integers(5, 12)):
            k = r.integers(3, 8); t = np.sort(r.uniform(0, 2 * np.pi, k)); e = r.uniform(20, 75, 2); a = r.uniform(0, np.pi); z = np.c_[np.cos(t) * e[0], np.sin(t) * e[1]] @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); P.append(np.vstack([z, z[:1]]) + r.uniform(0, 140, 2))
        q = np.vstack(P)
    else:                                                # soft: a wandering hand
        t = np.linspace(0, 1, 5000); q = np.c_[tuple(sum(r.normal() / (k ** .8) * np.sin(2 * np.pi * (k * t + r.random())) for k in range(1, 26)) for _ in range(2))]
    return nsteps(rs(fit([q], (0, 0, 200, 200))[0], .1), N)

def _depth(p, K, dep, reach):
    s = rs(p, .5); d = steps(s); m = len(d); a = (np.arctan2(d[:, 1], d[:, 0]) + np.pi) % (2 * np.pi); ix = np.arange(m); o = [s]; k0 = 0
    for i, k in enumerate(np.geomspace(1, max(2, m * reach), K).astype(int)): _bubble(a, ix, int(k - k0) if reach else 0); k0 = k; o.append(lay(d[ix], s[0]) + dep * (i + 1))
    return o
def _uncrossed(s, gap=1.3):
    for g in (gap, .5, .2):                              # where cut corners collide, cut again, finer
        if not len(crossings(s)): break
        s = uncross(s, g)[0]
    return s

def generate(seed, **kw):
    bad = set(kw) - set(PARAMS)
    if bad: raise ValueError(f"unknown parameter: {', '.join(sorted(bad))}")
    v = {}
    for k, d in PARAMS.items():
        x = kw.get(k, d["default"])
        if "choices" in d:
            if x not in d["choices"]: raise ValueError(f"{k}: one of {d['choices']}")
        else:
            x = float(x)
            if not d["min"] <= x <= d["max"]: raise ValueError(f"{k}: between {d['min']} and {d['max']}")
        v[k] = x
    R = lambda name: np.random.default_rng([seed, zlib.crc32(name.encode())])
    pic = str(R("picture").choice(["parts", "cutaway", "crossed", "states"], p=[.6, .2, .1, .1])) if v["picture"] == "any" else v["picture"]
    mov = str(R("movement").choice(["dance", "limb"])) if v["movement"] == "any" else v["movement"]
    sup = str(R("supply").choice(["cases", "page", "facets", "soft", "change"], p=[.35, .2, .15, .1, .2] if pic != "states" else [.6, .15, .25, 0, 0])) if v["supply"] == "any" else v["supply"]
    x = nsteps(fit([_movement(mov, R("moves"), v["seconds"])], (0, 0, 200, 200))[0], N); r = R("supplies")
    if sup == "change":
        a, b = r.choice(["cases", "page", "facets", "soft"], 2, replace=False); A, B = _supply(a, r), _supply(b, r); D = lay(np.where((r.random(N) < np.clip(np.linspace(-.3, 1.3, N), 0, 1))[:, None], steps(B), steps(A)), A[0])
    else: D = _supply(sup, r)
    w = int(np.clip(v["stretch"] * R("stretch").uniform(.65, 1.5), .004, 1) * N); lag = v["late"] * N
    draw = lambda w: slip(borrow(x, D, w), lag)
    if pic == "states":
        c, l = 5, 4; o = [q for i, k in enumerate(np.geomspace(60, N, c * l).astype(int)) for q in fit([thin(draw(k))], (8 + i % c * 83, 8 + i // c * 72, 82 + i % c * 83, 72 + i // c * 72))]
        return [{"p": q, "w": .28} for q in o], (420, 292)
    s = rs(fit([rs(thin(draw(w)), .35)], (0, 0, 210, 210))[0], .3); W = .4
    if pic == "crossed": o, W = [s], [.35]
    elif pic == "cutaway": o, W = [_uncrossed(s)], [.4]
    else:
        r = R("space"); sp = r.uniform(.2, 1.8, 2); sp[r.integers(2)] *= r.choice([0, 1]); dep = r.uniform(.5, 1.5, 2) * r.choice([-1, 0, 1], 2); dep = (dep if np.abs(dep).max() else np.array([0, 1.])) * v["depth"]
        P = [p for p in map(thin, uncross(s, 1.3, rng=R("order"), split=1.)) if len(p) > 4]; L = np.array([np.hypot(*steps(p).T).sum() for p in P]); K = np.clip(L / 10, 3, 30); K = np.maximum(1, K * min(1, v["ink"] * 1000 / (K * L).sum())).astype(int) if v["depth"] else K * 0; o, W = [], []
        for p, k in zip(P, K.astype(int)): z = p + (p.mean(0) - s.mean(0)) * sp * v["apart"]; z = _depth(z, k, dep, v["undone"]) if k else [z]; o += z; W += [.45] + [.18] * (len(z) - 1)
    a = np.ptp(np.vstack(o), axis=0); size = (240, 240) if .75 < a[0] / max(a[1], 1e-9) < 1.33 else (300, 218) if a[0] > a[1] else (218, 300)
    o = [thin(p) for p in fit(o, (14, 14, size[0] - 14, size[1] - 14))]; return [{"p": p, "w": t} for p, t in zip(o, W)], size

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(f"  {k:9} {d['help']} [{d['default']}; {d.get('choices') or (d['min'], d['max'])}]" for k, d in PARAMS.items()))
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--count", type=int, default=1); ap.add_argument("--set", action="append", default=[], metavar="name=value"); ap.add_argument("--tag", default="gen", help="start of the file names")
    a = ap.parse_args(); kw = dict(s.split("=", 1) for s in a.set)
    for k in range(a.seed, a.seed + a.count):
        st, size = generate(k, **kw); print(save("loose", f"{a.tag}-{k:04d}" + "".join(f"-{n}_{x}" for n, x in kw.items()), st, size=size, seed=k, params=kw))
