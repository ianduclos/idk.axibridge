"""context2: a finish covers the sheet. Things come down on it one after another; what they hit is not lost but pushed to their
shore and heaped (Opus: plough). Then the whole drawing turns out to be printed on stiff cloth larger than the paper: the cloth
falls onto its own ink, which is high where thread was heaped, and is taken by a piece of one edge and pulled (Fable: cloth).
The things are never drawn. Seen from straight above, nothing hidden: where the cloth folds, the print lies on itself.

    .local/gesture/.venv/bin/python tools/matter/context2_gen.py --seed 3 --count 4 --set falls=5 --set pull=0.4
"""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import argparse, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import map_coordinates
import context2_o_plough as OP
import context2_f_drape as FD
import ink
W, H = 300, 218
PARAMS = {
    "finish": dict(default="seed", choices=["seed", "stitches", "patches"], help="What covers the sheet before anything happens: stitched rows, or the same small patch laid everywhere."),
    "stitch": dict(default=0., min=0., max=11., help="How large one stitch of the finish is, 3.6 to 11 mm (0: the seed decides)."),
    "falls": dict(default=-1, min=-1, max=9, help="How many things come down on the finish, one after another (-1: the seed decides; 0: none, only cloth)."),
    "big": dict(default=0., min=0., max=130., help="How large the things are, mm (0: the seed decides)."),
    "gather": dict(default=-1., min=-1., max=1., help="Whether they come down anywhere (0) or always against one another (1) (-1: the seed decides)."),
    "late": dict(default=-1, min=-1, max=4, help="How many more come down after the cloth has been pulled, and cut into its pleats (-1: the seed decides)."),
    "high": dict(default=-1., min=-1., max=.8, help="How high dense ink stands under the cloth: 0 leaves the sheet flat paper, .8 is a hill (-1: the seed decides)."),
    "pull": dict(default=-1., min=-1., max=.9, help="How far the cloth is pulled after it has fallen, in sheet heights (-1: the seed decides)."),
    "hold": dict(default=0., min=0., max=1., help="How much of one edge is taken to pull it: a corner's worth, or the whole edge (0: the seed decides)."),
}
FINISHES = ["stitches", "patches"]


def choose(seed, given):
    bad = set(given) - set(PARAMS)
    if bad: raise ValueError(f"unknown parameter {sorted(bad)}; known: {list(PARAMS)}")
    r = np.random.default_rng([seed, 5]); v = dict(stitch=float(r.choice([r.uniform(3.6, 4.6), r.uniform(4.6, 7.)])), falls=int(r.choice([0, 1, 2, 3, 5, 8], p=[.1, .2, .2, .2, .2, .1])), big=float(r.choice([r.uniform(35, 70), r.uniform(70, 125)])), heap=float(r.uniform(4, 8)),
                                                   high=float(r.choice([r.uniform(.2, .4), r.uniform(.4, .7)])), pull=float(r.choice([0., r.uniform(.15, .35), r.uniform(.4, .65)], p=[.1, .3, .6])), hold=float(r.choice([r.uniform(.1, .3), r.uniform(.3, 1.)])), stiff=float(r.uniform(.15, .55)), gather=float(r.choice([0., r.uniform(.5, 1.)])), late=int(r.choice([0, 1, 2, 3], p=[.45, .3, .15, .1])),
             finish=str(r.choice(FINISHES, p=[.62, .38])))
    for k, x in given.items():
        d = PARAMS[k]
        if "choices" in d:
            if x not in d["choices"]: raise ValueError(f"{k}={x}: {d['choices']}")
            if x != "seed": v[k] = x
            continue
        x = type(d["default"])(float(x))
        if not d["min"] <= x <= d["max"]: raise ValueError(f"{k}={x}: {(d['min'], d['max'])}")
        if x != d["default"]: v[k] = x
    v["stitch"] = max(v["stitch"], 3.6)
    return v
def finish(kind, r, stitch):
    """The sheet before anything happens. Patches are taken from their own generator, the best covered of three."""
    if kind == "stitches": return OP.silt(int(r.integers(1, 400)), size=stitch)
    best = None
    for _ in range(3):
        S = OP.mat("fill", int(r.integers(1, 400)), margin=6); g = np.zeros((22, 30), bool)
        for p in S: g[np.clip(p[:, 1] // 10, 0, 21).astype(int), np.clip(p[:, 0] // 10, 0, 29).astype(int)] = True
        if best is None or g.mean() > best[0]: best = (g.mean(), S)
        if g.mean() > .8: break
    return best[1]


def generate(seed, **params):
    v = choose(seed, params); r = np.random.default_rng([seed, 9]); S = finish(v["finish"], r, v["stitch"])
    if v["falls"]: S = OP.falls(S, seed, (W, H), n=v["falls"], c=v["heap"], big=v["big"] / H, gather=v["gather"], spare=20.)
    S = [(np.asarray(p, float) - [W / 2, H / 2]) * 1.3 + [W / 2, H / 2] for p in S if len(p) > 2]   # the print runs off the paper on every side: no edge of the cloth is ever seen
    if v["high"] > 0:
        h = FD.heaped(S, high=v["high"]); c, uv = FD.sheet(r, h, grow=1.62, th=.072, bend=v["stiff"], it=1800)
        if v["pull"] > 0: a = r.uniform(0, 6.283); FD.haul(c, uv, r, v["pull"] * 2.18 * np.array([np.cos(a), np.sin(a)]), steps=8, it=260, hard=FD.hardfield(h), part=v["hold"], bend=v["stiff"])
        # the print is carried by a grid of the sheet, not point by point
        M = 50; gx, gy = np.meshgrid(np.arange(-M, W + M + 1., 2), np.arange(-M, H + M + 1., 2)); f = LinearNDInterpolator(uv, c.X[:, :2] - (c.X[:, :2] - uv).mean(0)); G = f(np.c_[(gx.ravel() - W / 2) / FD.U, (gy.ravel() - H / 2) / FD.U]).reshape(gx.shape + (2,)) * FD.U + [W / 2, H / 2]
        S = [np.c_[map_coordinates(G[..., 0], [(p[:, 1] + M) / 2, (p[:, 0] + M) / 2], order=1, mode="nearest"), map_coordinates(G[..., 1], [(p[:, 1] + M) / 2, (p[:, 0] + M) / 2], order=1, mode="nearest")] for p in S]
    if v["late"]: S = OP.falls(S, seed + 100000, (W, H), n=v["late"], c=v["heap"], big=v["big"] / H * .8, gather=v["gather"], spare=20.)
    out = []
    for p in S:
        ok = (p[:, 0] > 4) & (p[:, 0] < W - 4) & (p[:, 1] > 4) & (p[:, 1] < H - 4); cut = np.flatnonzero(np.diff(ok.astype(int)) != 0) + 1
        out += [dict(p=q, w=.3) for q, o in zip(np.split(p, cut), np.split(ok, cut)) if o[0] and len(q) > 2]
    return out, (W, H)
def main():
    T = time.time(); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(f"  {k:8} {d['help']}" for k, d in PARAMS.items()))
    a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value"); a.add_argument("--name", default="gen"); o = a.parse_args(); given = dict(q.split("=") for q in o.set)
    for i in range(o.seed, o.seed + o.count):
        t = time.time(); S, size = generate(i, **given); v = choose(i, given); n = "-".join([o.name, f"s{i}"] + [f"{k}_{x}" for k, x in given.items()])
        try: ink.save("context2", n, S, size=size, seed=i, params=v, pen=.3); print(n, len(S), round(time.time() - t, 1), "s", {k: round(x, 2) if isinstance(x, float) else x for k, x in v.items()}, flush=True)
        except FileExistsError: print("exists", n)
if __name__ == "__main__": main()
