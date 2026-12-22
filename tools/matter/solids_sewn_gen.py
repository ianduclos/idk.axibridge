"""solids / sewn: a flat piece of stiff cloth, cut as a band with legs or a comb, is sewn to itself in the wrong places, nailed up and left to hang.
    python solids_sewn_gen.py --seed 1 --count 12 --set nails=3 --set lining=1"""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
from solids_o_sewn2 import *
PARAMS = dict(
    hold=dict(default="any", choices=["any", "line", "slope", "one", "round", "loose", "floor"], help="How it is held: a line of nails, nails at uneven heights, one nail each for two or three of them, pulled from all sides, nothing, or put down on a floor and left."),
    nails=dict(default=0, min=0, max=9, help="How many nails hold it; 0 lets the seed decide."),
    legs=dict(default=0, min=0, max=16, help="How many legs are cut from the band; 0 lets the seed decide."),
    length=dict(default=1., min=.4, max=1.8, help="How long the legs are."),
    joins=dict(default=-1, min=-1, max=7, help="How many pairs of leg ends are sewn to each other; -1 lets the seed decide."),
    lining=dict(default=-1., min=-1., max=1., help="Chance that the inside of the cloth is striped; -1 is about half."),
    layers=dict(default=0, min=0, max=3, help="How many pieces hang behind one another; 0 lets the seed decide."),
    tied=dict(default=-1., min=-1., max=1., help="Share of the free legs whose ends are nailed too; -1 lets the seed decide."),
    odd=dict(default=.8, min=0., max=1., help="How unlike each other the legs are cut: 0 is a comb, 1 has paddles, wedges, feet and gaps."),
    close=dict(default=1., min=.7, max=2., help="How near you stand; above about 1.1 it leaves the sheet."),
)
def leg(r, x, w, L, up, odd):
    """one leg: straight, wedge, paddle, or bent; its end square or round"""
    k = r.random(); a, b = w * r.uniform(.5, 1.6), w * r.uniform(.5, 1.6)
    if k < odd * .4: b = w * r.uniform(1.8, 3.2)                       # wider at the end
    elif k < odd * .65: a, b = w * r.uniform(1.8, 3.), w * .45          # a wedge
    g = Polygon([[x - a, -.02], [x + a, -.02], [x + b, L], [x - b, L]])
    if k > 1 - odd * .35: d = r.choice([-1, 1]) * r.uniform(.2, .6); g = g.union(shapely.box(min(x, x + d), L - 2 * w, max(x, x + d), L))   # a foot
    if r.random() < odd * .5: g = g.buffer(-w * .35).buffer(w * .35)
    if up: g = shapely.affinity.scale(g, 1, -1, origin=(x, 0))
    return shapely.affinity.rotate(g, r.normal() * 5, origin=(x, 0))
def cutting(r, wide, legs, w, long, spine, both, odd):
    """the flat piece: legs unevenly spaced along a band that is itself not straight"""
    t = np.linspace(-wide, wide, 9); m = r.normal(size=9) * spine * .5 * odd; h = spine * np.exp(r.normal(size=9) * .45 * odd); g = Polygon(np.r_[np.c_[t, m - h], np.c_[t, m + h][::-1]]).buffer(0)
    x = np.linspace(-wide * .94, wide * .94, legs); x[1:-1] += r.normal(size=max(legs - 2, 0)) * .28 * odd * (2 * wide / legs)
    for v in x: g = g.union(leg(r, v, w, r.uniform(*long), r.random() < both, odd))
    g = g.buffer(.004); return np.array(max(getattr(g, "geoms", [g]), key=lambda q: q.area).exterior.simplify(.004).coords)[:-1]
HOLDS = ["line", "line", "slope", "slope", "round", "one", "loose", "floor"]
def band(r, q, hold):
    """one piece held along its upper edge. returns cloth, pins"""
    legs = int(q["legs"]) or int(r.integers(4, 14)); wide = r.uniform(1.2, 1.9); w = q["width"] or min(r.uniform(.05, .16), wide * .8 / legs); L = q["length"]
    A = cutting(r, wide, legs, w, (r.uniform(.3, .7) * L, r.uniform(1., 1.9) * L), r.uniform(.05, .22), r.choice([0, 0, .25, .5]), q["odd"]); c = Cloth([A], .027, r)
    j = int(q["joins"]) if q["joins"] >= 0 else int(r.integers(2, max(3, legs // 2) + 1)); tips(c, .3 * L, j, r, max(3, int(w / .027 * .9))); c.close().chords(.1); lay(c, r, r.uniform(.05, .25)); n = int(q["nails"]) or int(r.integers(2, 7)); n = max(n, 2)
    x = np.linspace(-1, 1, n) + np.r_[0, r.normal(size=n - 2) * .5 / n, 0]; P = near(c, np.c_[x * wide * .98, np.full(n, -.2)]); d = r.uniform(.8, .97); c.X[P, 0] *= d; c.X[P, 2] = r.normal(size=n) * .08
    if hold == "slope": c.X[P, 1] += r.normal(size=n) * .4 + r.normal() * .3 * x
    t = q["tied"] if q["tied"] >= 0 else r.choice([0, 0, .3, .7])
    if t > 0:
        e = np.unique(c.border); y0 = c.X[:, 1].mean(); cand = [i for i in e[np.argsort(-c.X[e, 1])] if c.X[i, 1] > .35 * L]; got = []
        for i in cand:
            if all(abs(c.X[i, 0] - c.X[k, 0]) > 2.5 * w for k in got): got.append(i)
        for i in got:
            if r.random() < t: c.X[i] += [np.clip(r.normal() * .3, -.4, .4), -r.uniform(0, .4), r.normal() * .1]; P.append(int(i))
    c.settle(4200, bend=.5, seam=0, g=(0, .004, 0), pin=P, damp=.985); return c, P, rotm(0, r.uniform(-.15, .3)) @ np.array([[np.cos(a := r.normal() * .25), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
def around(r, q, hold):
    legs = int(q["legs"]) or int(r.integers(4, 9)); w = q["width"] or r.uniform(.07, .16); j = int(q["joins"]) if q["joins"] >= 0 else int(r.integers(2, 6)); c = comb(r, legs, j, H=.022, wide=w, long=(.4 * q["length"], 1.05 * q["length"]))
    if hold == "one": p, gd = hang(c, r, 1, it=3000); return c, p, frame_down(gd, r, .1)
    if hold == "floor":   # it has weight and nothing holds it
        u = unit3(r); c.settle(4000, bend=.5, seam=0, g=-u * .004, floor=(u, (c.X @ u).min() - .3), damp=.985); return c, [], frame_down(-u, r, pitch=r.uniform(.4, .7))
    R = look(c, r)[0]
    if hold == "loose": return c, [], R
    n = int(q["nails"]) or int(r.integers(4, 9)); c.X = (c.X - c.X.mean(0)) @ R.T; e = np.unique(c.border); a = np.arctan2(c.X[e, 1], c.X[e, 0]); d = np.hypot(c.X[e, 0], c.X[e, 1]); p = []
    for t in np.arange(n) * 2 * np.pi / n + r.uniform(0, 1):
        m = np.abs(np.angle(np.exp(1j * (a - t)))) < np.pi / n
        if m.any(): p.append(int(e[m][np.argmax(d[m])]))
    p = list(dict.fromkeys(p)); c.X[p] *= [r.uniform(1.1, 1.4), r.uniform(.9, 1.1), .2]; c.settle(4000, bend=.5, seam=0, pin=p, damp=.95); return c, p, np.eye(3)
def draw_one(b, H, p, lined, a, gap, cross=True):
    # lying flat on a floor the cloth touches itself everywhere: no crossing lines there
    o = (full(b, H) if cross else show(b, S, hits=H)) + (cloth(b, H, a, gap, inside=inner_seen(b, H) < .5) if lined else [])   # the side that shows less is the lining
    ok = [k for k in p if H.front(b.v[k][None] + [0, 0, 0], 3.)[0] == 0]      # a nail that is covered is not drawn
    return o + nails(b, ok)
def generate(seed, **params):
    bad = set(params) - set(PARAMS)
    if bad: raise ValueError(f"unknown: {bad}")
    q = {k: params.get(k, v["default"]) for k, v in PARAMS.items()}
    if q["hold"] not in PARAMS["hold"]["choices"]: raise ValueError(f"hold must be one of {PARAMS['hold']['choices']}")
    q = {k: v if k == "hold" else min(max(v, PARAMS[k]["min"]), PARAMS[k]["max"]) for k, v in q.items()}; q["width"] = 0      # the seed decides how wide a leg is
    r = np.random.default_rng(seed); hold = HOLDS[int(r.integers(len(HOLDS)))]; hold = hold if q["hold"] == "any" else q["hold"]
    size = S; n = int(q["layers"]) or (int(r.choice([1, 1, 1, 2])) if hold in ("line", "slope") else int(r.choice([2, 3, 3])) if hold == "one" else 1); slot = np.linspace(0, 300, n + 2)[1:-1] + r.normal(size=n) * 14; lined = r.random() < (.5 if q["lining"] < 0 else q["lining"]); ang, gap = r.uniform(0, 3.14), r.uniform(.026, .045); o = []; taken = None; near_ = q["close"] * (r.choice([.88, .93, 1.15, 1.35, 1.6]) if hold in ("line", "slope") else .84)
    for i in range(n):
        c, p, R = (band if hold in ("line", "slope") else around)(r, q, hold); f = near_ * (1 if i == 0 else r.uniform(.8, 1.25)) * (r.uniform(.95, 1.5) if hold == "one" else 1); b = fitview(c, R, f, size)
        if hold == "one": b.v[:, :2] += np.array([slot[i], r.uniform(10, 46)]) - b.v[p[0], :2]      # each on its own nail, none at the same height
        elif i: b.v[:, 0] += r.normal() * 25; b.v[:, 1] += r.normal() * 22
        H = Hits(b, size, .3); d = draw_one(b, H, p, lined and (i == 0 or r.random() < .5), ang, gap, hold != "floor")
        o += d if taken is None else [{**s, "p": z} for s in d for z in clip(s["p"], ~taken, .3)]; taken = H.mask if taken is None else taken | H.mask
    return crop(o, size), size
if __name__ == "__main__":
    import argparse, time
    a = argparse.ArgumentParser(); a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[]); a.add_argument("--name", default="o-sewn"); a = a.parse_args(); kw = {}
    for s in a.set: k, v = s.split("="); kw[k] = v if k == "hold" else float(v)
    for sd in range(a.seed, a.seed + a.count): t = time.time(); o, sz = generate(sd, **kw); save("solids", f"{a.name}-{sd}", o, sz, sd, kw); print(sd, len(o), round(time.time() - t, 1), flush=True)
