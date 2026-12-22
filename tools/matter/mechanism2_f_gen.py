"""mechanism2, Fable's rough generator: OPENED. A plate is folded flat. A part moves through the stack and the room it needs is
taken out of every leaf at once. The plate is opened and drawn flat: one motion, found again in every leaf, mirrored.

  .local/gesture/.venv/bin/python tools/matter/mechanism2_f_gen.py --seed 1 --count 12 --set plate=wall
"""
import argparse, sys
import numpy as np
sys.path.insert(0, "tools/matter")
from mechanism2_f_lib import *
import mechanism_gen as G
PARAMS = {
    "plate": dict(default="any", choices=["any", "swept", "strip", "wall", "disc"], help="What the plate is: itself the room of a large part swept through the stack, a narrow strip, only a wall round the rooms, or a disc."),
    "folds": dict(default=0, min=0, max=7, help="How many times the plate is folded before it is cut; 0 lets the seed choose."),
    "fan": dict(default=-1., min=-1., max=3.14, help="How far the folds stray from one direction: 0 all parallel, 3.14 any way; -1 lets the seed choose."),
    "again": dict(default=-1., min=-1., max=1., help="Chance the plate is opened, folded another way and cut by a second part; -1 is the usual 0.4."),
    "tongue": dict(default="any", choices=["any"] + G.TONGUES, help="The shape of the part's held end."),
    "motion": dict(default="any", choices=["any"] + G.MOTIONS, help="How the part moves through the stack."),
    "stops": dict(default=-1, min=-1, max=11, help="Resting places along the motion, one notch each; 0 is smooth, -1 lets the seed choose."),
    "part": dict(default="one", choices=["none", "one", "every"], help="The part is left out, drawn in the one leaf it lay on, or drawn again in every leaf it passed through."),
    "crease": dict(default="any", choices=["any", "none", "chain"], help="Whether the fold lines are drawn, as centre lines."),
}


def generate(seed, **kw):
    q = {k: v["default"] for k, v in PARAMS.items()} | kw; r = np.random.default_rng([seed, 9]); pick = lambda k, c, p=None: q[k] if q[k] != "any" else str(r.choice(c, p=p))
    plate = pick("plate", ["swept", "strip", "wall", "disc"], [.4, .2, .25, .15]); n = int(q["folds"]) or int(r.choice([2, 3, 3, 4, 5])); fan = float(q["fan"]) if q["fan"] >= 0 else float(r.choice([0, .5, 1.4, np.pi])); stops = int(q["stops"]) if q["stops"] >= 0 else int(r.choice([0, 0, 3, 5, 9]))
    W, H = (265, int(r.uniform(34, 60))) if plate == "strip" else (180, 180) if plate == "disc" else (210, 140); j = Job(seed, W, H); pl = int(r.integers(0, n + 1)) if plate != "disc" else 0
    j.folded(pl, n - pl, wide=(7, 22) if plate == "strip" else (12, 36), lean=0 if plate == "strip" else r.uniform(0, np.pi), spread=min(fan, .9) if plate == "strip" else fan); least = min(4, max(2, n))
    kd = None if q["tongue"] == "any" else q["tongue"]; mo = None if q["motion"] == "any" else q["motion"]; at = deep_place(j.r, j.St, least)
    if plate == "swept":
        p = a_part(j.r, kind=str(r.choice(["cam", "tee", "ball", "hook", "fork"])), motion=str(r.choice(["turn", "latch"])), s=r.uniform(20, 32), L=r.uniform(60, 110)); rm, _ = room(p, T(*at) @ R(r.uniform(0, 360))); j.trim(rm)
    if plate == "disc": j.blank = j.blank.intersection(Point(90, 90).buffer(88, 64))
    j.cut(at=at, kind=kd, motion=mo, stops=stops, s=r.uniform(5, 8) if plate == "strip" else r.uniform(6, 10), L=r.uniform(14, 26) if plate == "strip" else None)
    if r.random() < (.4 if q["again"] < 0 else q["again"]) and plate != "strip":
        j.folded(int(r.integers(0, 2)), int(r.integers(1, 3)), lean=r.uniform(0, np.pi), spread=fan); j.cut(kind=kd, motion=mo, stops=0, s=r.uniform(5, 9))
    if plate == "wall":
        w = r.uniform(3.5, 6); j.blank = unary_union([punch(S_, rm.buffer(w, join_style=2)) for S_, rm in zip(j.old + [j.St], j.rooms)]).intersection(box(0, 0, W, H)).difference(box(0, 0, W, H).difference(j.blank))
    if q["part"] == "every": g = j.parts[-1][0]; j.parts = [(g, l) for l in j.St if Polygon(l[0]).intersects(g)]
    cr = pick("crease", ["none", "chain"], [.6, .4]); cr = "none" if plate == "wall" else cr
    if j.blank.is_empty or j.blank.area < 150: j.blank = box(0, 0, W, H).difference(punch(j.St, j.rooms[-1]))
    V = view(j.blank, 1., r.normal(0, 6) + (r.choice([-12, 9, 20]) if plate in ("strip", "wall") else 0)); st = outline(j.r, j.blank, V)
    if cr == "chain":
        cs = [h for c in creases(j.St, W, H) for g in [c.intersection(j.blank)] for h in ([g] if g.geom_type == "LineString" else getattr(g, "geoms", [])) if h.geom_type == "LineString" and h.length > 2]; st += lines(cs, V, .18, CENTRE, over=3.)
    for g, leaf in (j.parts[-1:] if q["part"] == "one" else j.parts if q["part"] == "every" else []): st += outline(j.r, back(g, leaf), V)
    generate.info = dict(plate=plate, folds=n, fan=round(fan, 2), stops=stops, crease=cr); return st, SIZE


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[]); a.add_argument("--name", default="gen"); z = a.parse_args(); kw = {}
    for x in z.set: k, v = x.split("="); d = PARAMS[k]["default"]; kw[k] = v if isinstance(d, str) else type(d)(float(v))
    for i in range(z.seed, z.seed + z.count):
        try: save(f"{z.name}-{i:03d}", generate(i, **kw), i, **kw, chosen=generate.info)
        except Exception as e: print("FAIL", i, repr(e)[:160])
