"""mechanism2 (o), rough: a pin goes round, and each arm hands the motion on to the next through a swivel, a little more wrongly each time.
Then every arm is there in one way only: itself, the wire that bound it, the slot its end wore, or the room it needed.

    .local/gesture/.venv/bin/python tools/matter/mechanism2_o_gen.py --seed 1 --count 12
"""
import argparse, time
from mechanism2_o_lib import *
from mechanism2_o_2 import chain, wind
WAYS = ["itself", "wire", "slot", "room"]
PARAMS = {
    "arms": dict(default=0, min=0, max=8, help="How many arms hand the motion on (0: the seed decides); the first motion is a plain round, the last is anybody's guess."),
    "present": dict(default="any", choices=["any", "mixed"] + WAYS, help="In which way the arms are there: as themselves, as the wire that bound them, as the slot their end wore, as the room they needed, or each differently."),
    "stops": dict(default=-1, min=-1, max=12, help="Resting places in one round: 0 moves smoothly, more leave a notch each (-1: the seed decides)."),
    "splints": dict(default=-1, min=-1, max=5, help="How many bits were lashed to each bound arm (-1: the seed decides)."),
    "held": dict(default=-1, min=-1, max=40, help="Rods pushed in from the edges until they touch the room of the arms (-1: the seed decides)."),
    "width": dict(default=0., min=0, max=24, help="Thickness of the arms in mm (0: the seed decides)."),
    "swivels": dict(default=.7, min=0, max=1, help="Chance that the swivels are drawn."),
}
def choose(seed, given):
    if set(given) - set(PARAMS): raise ValueError(f"unknown parameter; known: {list(PARAMS)}")
    q = {k: rg(seed, 31, i) for i, k in enumerate(PARAMS)}
    v = dict(arms=int(q["arms"].choice([1, 2, 3, 4, 5, 6], p=[.1, .2, .25, .2, .15, .1])), present=str(q["present"].choice(["mixed"] + WAYS, p=[.5, .06, .22, .06, .16])), stops=int(q["stops"].choice([0, 0, 3, 5, 7])), splints=int(q["splints"].choice([0, 0, 1, 2, 3])),
             held=int(q["held"].choice([0, 0, 0, 8, 24])), width=float(q["width"].choice([3.5, 6, 9, 15])), swivels=bool(q["swivels"].random() < float(given.get("swivels", .7))))
    for k, x in given.items():
        d = PARAMS[k]; x = type(d["default"])(x)
        if "choices" in d and x not in d["choices"] or "min" in d and not d["min"] <= x <= d["max"]: raise ValueError(f"{k}={x}")
        if x != d["default"] and k != "swivels": v[k] = x
    return v
def generate(seed, **params):
    v = choose(seed, params); r = [rg(seed, 9, i) for i in range(6)]; s = Sh(seed); size = (300, 218); n = v["arms"]; w = v["width"]
    C, S = chain(r[0], n, size, pad=16 + w / 2, R=(10, 34), reach=(8, 60) if n > 2 else (30, 150)); j = int(r[1].integers(240)); G = []
    ways = [v["present"]] * n if v["present"] != "mixed" else list(np.r_[r[1].permutation(WAYS), r[1].choice(WAYS, n)][:n]); ks = np.arange(0, 240, 2) if not v["stops"] else np.linspace(0, 240, v["stops"] + 1).astype(int)[:-1]; W = [w * r[1].uniform(.7, 1.5) for _ in range(n)]
    room = [unary_union([slot(C[i][k], C[i + 1][k], W[i]) for k in ks]) for i in range(n)]; room = [g if v["stops"] else g.buffer(1.5, 16).buffer(-1.2, 16).simplify(.03) for g in room]; run = []
    for i, m in enumerate(ways):
        a, b = C[i][j], C[i + 1][j]; ww = W[i]; g = slot(a, b, ww); z = 4 * i
        if m == "itself": s.part(g, z + 1); s.part(disc(a, ww * .2), z + 1.5, solid=False); s.part(disc(b, ww * .2), z + 1.5, solid=False)
        elif m == "wire":
            for _ in range(v["splints"]): f, l = r[2].uniform(.05, .6), r[2].uniform(.2, .45); d = perp(unit(b - a)) * ww * r[2].choice([-1, 1]) * r[2].uniform(.5, 1.1); g = g.union(bar(a + (b - a) * f + d, a + (b - a) * (f + l) + d * r[2].uniform(.2, 1.4), ww * r[2].uniform(.5, 1.1)))
            wind(s, g, a, b, r[2], .9, z=z + 1, tail=.35); s.bo.append((g, z + .5))
        elif m == "slot": s.part(LineString(C[i + 1]).buffer(ww * .5, 16), z - 60, solid=False)
        else: run.append(room[i])
        if v["swivels"] and m != "room": s.part(disc(S[i], ww * .75), z + 2)
    if run: s.part(unary_union(run), -80, solid=False)
    if v["held"]:
        T_ = unary_union(room); made = [T_]; c0 = A(T_.envelope.centroid.coords[0]); E = np.ptp(np.vstack(C), 0)
        for i in range(v["held"]):
            th = r[3].choice(4) * pi / 2 + r[3].normal(0, .05); u = A([np.cos(th), np.sin(th)]); q = c0 + perp(u) * r[3].uniform(-.6, .6) * np.abs(perp(u)) @ E; b = r[3].uniform(3, 8); stop = unary_union(made); d = 260.
            while d > -120 and not bar(q + u * d, q + u * (d + 3), b).intersects(stop): d -= 1.
            g = bar(q + u * (d + 1.2), q + u * 460, b)
            if d <= -120 or g.intersects(stop): continue
            made.append(g); s.part(g, -90)
    return s.out(size)
if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(f"  {k:9} {d['help']}" for k, d in PARAMS.items()))
    a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[]); a.add_argument("--name", default="o-gen"); o = a.parse_args(); given = dict(q.split("=", 1) for q in o.set)
    for i in range(o.seed, o.seed + o.count):
        t = time.time(); st, size = generate(i, **given); n = "-".join([o.name, f"s{i}"] + [f"{k}_{x}" for k, x in given.items()]); ink.save(T, n, st, size, seed=i, params=choose(i, given)); print(n, round(time.time() - t, 1), choose(i, given), flush=True)
