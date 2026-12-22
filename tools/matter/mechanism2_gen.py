"""mechanism2, shared (first draft by f1): AT WORK, OPENED.
A chain of arms works inside a sheet folded flat: a pin goes round, each arm hands the motion on to the next (o4's carried piece and chain).
Every leaf of the folded sheet takes the arms as they stand at its own moment (f1's carried folding). Then the sheet is opened.
Neither the sheet nor its folds are drawn. Each arm ends in a tongue held in a mouth cut for it in the next arm; the ends are handed on like the motion.
An arm is there in one way only: as itself, as the wire wound round it, or as a wall that kept clear of it.

  .local/gesture/.venv/bin/python tools/matter/mechanism2_gen.py --seed 1 --count 12 --set there=wall
"""
import argparse, sys
sys.path.insert(0, "tools/matter")
from mechanism2_o_lib import *
from mechanism2_o_2 import chain, wind
from mechanism2_f_carry import folds
import ink
import mechanism_gen as G
from mechanism_gen import tongue
from shapely import affinity as af
from shapely.geometry import Point, LineString, Polygon, box
from mechanism_o_lib import place, ang, polys, slot, disc
PARAMS = {
    "arms": dict(default=0, min=0, max=6, help="How many arms hand the motion on; 0 lets the seed choose 2 to 4."),
    "folds": dict(default=0, min=0, max=7, help="How many times the sheet is folded; 0 lets the seed choose."),
    "fan": dict(default=-1., min=-1., max=3.14, help="How far the folds stray from one direction: 0 all parallel, 3.14 any way; -1 lets the seed choose."),
    "moment": dict(default="any", choices=["any", "same", "time"], help="Every leaf sees the same moment, or each leaf the next moment of the motion."),
    "step": dict(default=0, min=0, max=60, help="How far the motion has gone on from one leaf to the next (240 is once round); 0 lets the seed choose."),
    "there": dict(default="any", choices=["any", "mix", "wire", "itself", "wall"], help="How an arm is there: itself, the wire wound round it, a wall that kept clear of it, or a different way for each arm. Arms wider than 7.5 mm are never wound, they show as themselves."),
    "width": dict(default=0., min=0., max=16., help="Width of the arms in mm; 0 lets the seed choose."),
    "end": dict(default="any", choices=["any", "none"] + [x for x in G.TONGUES if x != "key"], help="The held end of the first arm; every later end is copied from the mouth cut for the one before it, and drifts."),
    "least": dict(default=14., min=0., max=60., help="An arm shows in a leaf only if at least this many mm of it lie there, so no crumbs."),
}


def ends(r, n, ws, kind, clr=.8):
    """Held ends, handed on like the motion (o4's carried piece): the first tongue is from the old kit; every next one is copied from what the mouth
    cut for the one before lets through, so the copy drifts."""
    first = tongue(np.random.default_rng([int(r.integers(1 << 30)), 1]), kind, ws[0] * 1.27)[0]
    def copy(prev, i):
        g = prev.buffer(clr, join_style=2).buffer(-clr * (2. + .5 * i), join_style=2).simplify(.5 + .35 * i); g = max(polys(g), key=lambda p: p.area) if polys(g) else prev
        x0, y0, x1, y1 = g.bounds; k = ws[i] * 2.5 / max(x1 - x0, y1 - y0, 1e-6); return af.scale(g, k * r.uniform(.85, 1.1), k, origin=(0, 0))
    return carry(first, copy, n)


def arm_shapes(C, tt, ws, T_, clr=.8, wall=2.6):
    """The arms as they stand at moment tt: each has a bar, a tongue at its far end, and a head at its near end with a mouth cut for the tongue before it."""
    n = len(ws); out = []; prev = None
    for q in range(n):
        a, b = C[q][tt], C[q + 1][tt]; bw = ws[q] * .55; bar_ = slot(a, b, bw); tg = place(T_[q], b, ang(a - b)); g = unary_union([bar_, tg])
        if prev is not None:
            mouth = prev[0].buffer(clr, join_style=2); way = prev[1].buffer(clr, join_style=2); g = unary_union([g, mouth.buffer(wall, join_style=1)]).difference(unary_union([mouth, way]))
            g = max(polys(g), key=lambda p: p.area) if polys(g) else bar_
        out.append((g, a, b)); prev = (tg, bar_)
    return out


def generate(seed, **kw):
    q = {k: v["default"] for k, v in PARAMS.items()} | kw; r = rg(seed, 41); pick = lambda k, c, p=None: q[k] if q[k] != "any" else str(r.choice(c, p=p))
    n = int(q["arms"]) or int(r.choice([2, 2, 3, 3, 4])); nf = int(q["folds"]) or int(r.choice([1, 2, 2, 3, 3, 4])); fan = float(q["fan"]) if q["fan"] >= 0 else float(r.choice([0, .4, 1.2, pi])); deal = pick("moment", ["same", "time"], [.15, .85])
    there = pick("there", ["mix", "wire", "itself", "wall"], [.6, .07, .13, .2]); w = float(q["width"]) or float(r.choice([5.5, 7, 9, 12])); d = int(q["step"]) or int(r.integers(7, 34)); W, H = (286, 204) if r.random() < .6 else (336, 250); pl = int(r.integers(0, nf + 1))
    St = folds(r, W, H, pleats=pl, wide=(16, 44), halves=nf - pl, spread=fan); V = np.vstack([l[0] for l in St]); lo, ex = V.min(0), np.ptp(V, 0)
    C, S = chain(r, n, (300, 218)); al = np.vstack(C); k = (ex * r.uniform(.7, .95)) / np.ptp(al, 0); k = np.clip(k, k.min(), k.min() * 1.6); f = lambda p: (p - al.min(0)) * k + lo + (ex - np.ptp(al, 0) * k) / 2; C = [f(c) for c in C]
    j = int(r.integers(240)); off = A([(300 - W) / 2, (218 - H) / 2]); ws = [w * r.uniform(.6, 1.6) for _ in range(n)]; res = []; raw = []; J = []; page = box(0, 0, 300, 218)
    ways = [there if there != "mix" else str(r.choice(["wire", "itself", "wall"], p=[.3, .3, .4])) for _ in range(n)]
    if there == "mix" and n > 1 and len(set(ways)) == 1: ways[int(r.integers(n))] = "wall" if ways[0] != "wall" else "itself"
    kind = pick("end", [x for x in G.TONGUES if x != "key"]); T_ = ends(r, n, ws, kind) if kind != "none" else [disc((0, 0), ws[i] * .3) for i in range(n)]
    for i, (P, M, t, up) in enumerate(St):
        s = Sh(seed * 31 + i); tt = (j + (d * i if deal == "time" else 0)) % 240; leaf = Polygon(P); any_ = False
        for a_, (g, a, b) in enumerate(arm_shapes(C, tt, ws, T_)):
            if LineString([a, b]).intersection(leaf).length < q["least"]: continue
            any_ = True; m = ways[a_]
            if a_ and leaf.contains(Point(*a)): J.append(a @ M.T + t + off)
            if m == "wire" and ws[a_] > 7.5: m = "itself"
            if m == "wire": wind(s, g, a, b, rg(seed, 3, i, a_), 1.25, z=a_ * 3, tail=0); s.bo.append((g, a_ * 3 - .5))
            elif m == "wall": gap = 1.4; s.part(g.buffer(gap + 2.2, 16).difference(g.buffer(gap, 16)), a_ * 3, solid=False)
            else: s.part(g, a_ * 3)
        if not any_: continue
        for e in s.out((900, 900), -450)[0]:
            for l in lines(LineString(e["p"]).intersection(leaf)):
                raw.append((l @ M.T + t + off, e["w"]))
    # at least one whole joint has to lie on the page: if none does, the drawing is moved until the nearest one does
    sh = np.zeros(2)
    if J:
        J = A(J); inn = A([[34, 34], [266, 184]]); c = np.clip(J, inn[0], inn[1]); dd = np.hypot(*(c - J).T)
        if dd.min() > 0: sh = (c - J)[int(dd.argmin())]
    for l, w_ in raw:
        for l2 in lines(LineString(l + sh).intersection(page)):
            if np.hypot(*np.diff(l2, axis=0).T).sum() > .4: res.append(dict(p=l2, w=w_))
    generate.info = dict(arms=n, folds=nf, fan=round(fan, 2), moment=deal, there=there, ways=ways, step=d, width=w, end=kind); return res, (300, 218)


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[]); a.add_argument("--name", default="mechanism2_gen"); z = a.parse_args(); kw = {}
    for x in z.set: k, v = x.split("="); d = PARAMS[k]["default"]; kw[k] = v if isinstance(d, str) else type(d)(float(v))
    for i in range(z.seed, z.seed + z.count):
        try: st, size = generate(i, **kw); ink.save("mechanism2", f"{z.name}-{i:03d}", st, size=size, seed=i, params={**kw, "chosen": generate.info}); print("ok", i, len(st), generate.info["ways"], generate.info["moment"], flush=True)
        except FileExistsError: print("exists", i)
        except Exception as e: print("FAIL", i, repr(e)[:200])
