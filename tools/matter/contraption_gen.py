"""contraption: apparatus that grows its own frame, then is used.

1 levers are thrown on the sheet, each with the room it needs to swing; 2 a frame grows, as stiff as it can be
for its weight, to hold every pivot and stop without entering a room; 3 cords and sacs are hung; 4 something is let
go from the top and the levers tip, spill and settle; 5 what you see is where it came to rest.

    .local/gesture/.venv/bin/python tools/matter/contraption_gen.py --seed 1 --count 12 --set feed=bags --set levers=7
"""
import argparse, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from contraption_lib import *
from contraption_lib import ink
from shapely.affinity import rotate, translate, scale
from shapely.geometry import Point

PARAMS = {
    "levers": dict(default=0, min=0, max=11, help="How many arms there are (0: the seed decides); it also decides how small and crowded they get."),
    "feed": dict(default="any", choices=["any", "line", "bags", "bits", "tarp", "nothing"], help="What is let go from the top: one endless line, soft bags, stiff bits, or a cloth hung over everything."),
    "amount": dict(default=1.0, min=.1, max=2.5, help="How much of it."),
    "frame": dict(default=.15, min=.05, max=.38, help="About how much weight the frame may have: from sinew to slab."),
    "stand": dict(default="any", choices=["any", "floor", "hung", "wall", "foot", "all"], help="Where the frame may hold on to the world."),
    "soft": dict(default=.5, min=0, max=1, help="How much is soft: cords between arms, sacs as counterweights, bladders blown up in the holes of the frame."),
    "flesh": dict(default="any", choices=["any", "none", "load", "cross"], help="What the frame is filled with: nothing, the lines its load runs along, or both families of them."),
    "past": dict(default=1.0, min=0, max=4, help="How much has happened to it: splinted places, and faint earlier frames grown for jobs since changed."),
    "shown": dict(default="any", choices=["any", "whole", "cased", "no-arms", "no-frame"], help="The machine whole, inside a housing cut to the room it needs when it rocks, or with a part left out that still does its work."),
    "format": dict(default="any", choices=["any", "tall", "wide", "square"], help="The sheet."),
}


def _ring(p, s=1.6):
    from scipy.ndimage import gaussian_filter1d as g1
    q = rs(np.asarray(p)[:-1], .8, True); return Polygon(np.c_[g1(q[:, 0], s, mode="wrap"), g1(q[:, 1], s, mode="wrap")]).buffer(0)
def tidy(g):
    o = []
    for h in getattr(g, "geoms", [g]):
        if h.geom_type != "Polygon" or h.area < 15: continue
        a = _ring(h.exterior.coords)
        for k in h.interiors:
            if Polygon(k).area > 5: a = a.difference(_ring(k.coords))
        o += [b for b in getattr(a, "geoms", [a]) if b.area > 15]
    return o
def biggest(g): g = max(getattr(g, "geoms", [g]), key=lambda h: h.area); return Polygon(g.exterior)
def limb(pts, w):
    """A tapering member along a curve."""
    q = smooth(np.asarray(pts, float), 8); return Polygon(ribbon(q, np.interp(np.linspace(0, 1, len(q)), np.linspace(0, 1, len(w)), w))).buffer(.3)

def organ(r, s, kind):
    """What an arm carries at its end, pointing along +x from 0,0."""
    if kind == "cup":
        a = np.linspace(-.1, 1.05, 16) * pi; q = np.c_[np.cos(a) * s * .5 + s * .5, np.sin(a) * s * r.uniform(.3, .5)]; return LineString(q).buffer(s * .055)
    if kind == "spade": return Polygon([(0, -s * .1), (s * .35, -s * .28), (s, -s * .2), (s * 1.05, -s * .1), (s * .9, s * .06), (0, s * .1)])
    if kind == "jaw":
        g = LineString(smooth([(0, 0), (s * .3, -s * .3), (s * .75, -s * .32), (s, -s * .12)], 6)).buffer(s * .06); return g.union(LineString(smooth([(0, 0), (s * .35, s * .25), (s * .7, s * .2)], 6)).buffer(s * .08))
    if kind == "hoof": return Polygon(smooth([(0, -s * .1), (s * .4, -s * .16), (s * .7, -s * .36), (s * .95, -s * .3), (s, s * .3), (s * .5, s * .26), (0, s * .1)], 5, True)).difference(Polygon(box(s, 0, s * .5, s * .05)))
    if kind == "slab":
        g = Polygon(box(s * .45, 0, s * .8, s * r.uniform(.45, .8)))
        for _ in range(r.integers(1, 4)): g = g.difference(Polygon(box(s * r.uniform(.2, .9), s * r.choice([-.35, .35]), s * r.uniform(.08, .25), s * r.uniform(.2, .45), r.choice([0, .4]))))
        return g
    if kind == "rake":
        g = LineString([(0, 0), (s, -s * .1)]).buffer(s * .05)
        for i in range(r.integers(3, 7)): g = g.union(LineString([(s * (.25 + .14 * i), -s * .05), (s * (.27 + .14 * i), s * r.uniform(.15, .4))]).buffer(s * .025))
        return g
    if kind == "knuckle": return Point(s * .22, -s * .1).buffer(s * .2).union(Point(s * .3, s * .15).buffer(s * .17)).buffer(-s * .02)
    return Point(s * .1, 0).buffer(s * .1)
def box(x, y, w, h, a=0): return rot(np.array([[-w, -h], [w, -h], [w, h], [-w, h]]) / 2., a) + [x, y]

def lever(r, s, sac):
    """Arm with the pivot at 0,0. Returns its shape, the tip and the tail."""
    L, M = s * r.uniform(.6, 1.0), s * r.uniform(.28, .6); w = s * r.uniform(.045, .085); by = r.normal(0, .12, 3) * s
    g = limb([(-M, by[0]), (0, 0), (L * .5, by[1]), (L, by[2])], [w * .7, w * 1.7, w, w * .7])
    d = np.arctan2(by[2] - by[1], L * .5); e = translate(rotate(organ(r, s * r.uniform(.28, .48), r.choice(["cup", "cup", "spade", "jaw", "hoof", "rake", "slab"])), d, origin=(0, 0), use_radians=True), L * .97, by[2]); g = g.union(e)
    if sac: g = g.union(Point(-M, by[0]).buffer(w * .7))
    else: g = g.union(translate(scale(organ(r, s * r.uniform(.24, .42), r.choice(["slab", "hoof", "knuckle", "slab"])), -1, 1, origin=(0, 0)), -M * .97, by[0]))
    g = g.union(Point(0, 0).buffer(w * 1.15 + .8)).buffer(.7).buffer(-.7); return biggest(g), np.array([L, by[2]]), np.array([-M, by[0]])

def lashing(r, p, d, w, n=7):
    nn = np.array([-d[1], d[0]]); o = []
    for i in range(n):
        t = np.linspace(-1, 1, 7)[:, None]; o.append(p + d * ((i - n / 2) * .85 + r.normal(0, .15)) + nn * t * w + d * (t * (.7 + r.normal(0, .25)) + .5 * (1 - t**2)))
    return o


def generate(seed, **params):
    P = {k: v["default"] for k, v in PARAMS.items()}
    for k, v in params.items():
        if k not in P: raise KeyError(k)
        P[k] = v
    r = np.random.default_rng([seed, 77]); pick = lambda k, o, p=None: str(r.choice(o, p=p)) if P[k] == "any" else (r.random(), P[k])[1]
    fmt = pick("format", ["tall", "wide", "square"], [.45, .35, .2]); S = dict(tall=(218, 300), wide=(300, 218), square=(260, 260))[fmt]
    feed = pick("feed", ["line", "bags", "bits", "tarp", "nothing"], [.42, .2, .12, .16, .1]); stand = pick("stand", ["floor", "hung", "wall", "foot", "all"]); flesh = pick("flesh", ["none", "load", "cross"], [.35, .45, .2])
    nl = int(P["levers"]) or int(r.choice([1, 2, 3, 3, 4, 4, 5, 6, 8])); shown = pick("shown", ["whole", "cased", "no-arms", "no-frame"], [.7, .16, .06, .08]); case = "rocking" if shown == "cased" else "none"; absent = {"no-arms": "arms", "no-frame": "frame"}.get(shown); past = np.random.default_rng([seed, 80]); former = min(3, past.poisson(.4 * P["past"])); P["frame"] = float(np.clip(P["frame"] * np.exp(r.normal(0, .3)), .04, .4)); W = World(.05); Wd, Hg = S
    # 1. arms and their rooms
    A = []; big = np.sqrt(Wd * Hg / max(nl, 2)) * .62
    for t in range(700):
        if len(A) == nl: break
        s = big * r.uniform(.5, 1.15) * (1 - t / 1400); sac = r.random() < P["soft"] * .9; g, tip, tail = lever(r, s, sac); m = r.random() < .5
        if m: g, tip, tail = scale(g, -1, 1, origin=(0, 0)), tip * [-1, 1], tail * [-1, 1]
        p = np.array([r.uniform(.12, .88) * Wd, r.uniform(.2, .86) * Hg]); a0 = r.uniform(.25, .65)
        rm = unary_union([translate(rotate(g, u, origin=(0, 0), use_radians=True), *p) for u in np.linspace(-a0, a0, 13)]).buffer(1.6); rm = Polygon(rm.exterior); b = rm.bounds
        if b[0] < 9 or b[1] < 40 or b[2] > Wd - 9 or b[3] > Hg - 16 or any(rm.intersects(q["room"].buffer(3)) for q in A): continue
        th = r.uniform(-a0, a0) * .8; T_ = lambda q, a: rot(q, a) + p; st = []
        for sg in (1, -1):  # a stop under whichever end comes down
            e = tip if (tip[0] > 0) == (sg > 0) else tail; q = T_(e * .8, sg * a0); st.append(q + rot(np.array([0, 1.]), sg * a0) * (s * .06 + 6))
        A.append(dict(g=translate(rotate(g, th, origin=(0, 0), use_radians=True), *p), p=p, room=rm, sac=sac, tip=T_(tip, th), tail=T_(tail, th), s=s, stops=st, a0=a0))
    rooms = unary_union([a["room"] for a in A]) if A else Polygon()
    # 2. the mouth the feed comes from
    top = min(A, key=lambda a: a["p"][1]) if A else None; x = float(np.clip((top["tip"][0] if top else Wd / 2) + r.normal(0, 8), 34, Wd - 34)); gw = {"line": 7, "bags": 17, "bits": 14}.get(feed, 0)
    mouth = [Polygon(np.array([[x - sg * (gw - 2), 26], [x - sg * gw, 10], [x - sg * (gw + 9), 6], [x - sg * (gw + 12), 24]])) for sg in (1, -1)] if gw else []
    ways = [Polygon(box(x, Hg * .28, 2 * gw + 2, Hg * .56 - 6))] if gw else []
    fx = []
    if stand in ("floor", "all"): fx += [(r.uniform(12, Wd - 12), Hg - 5) for _ in range(r.integers(2, 5))]
    if stand in ("hung", "all"): fx += [(q, 5) for q in r.uniform(12, Wd - 12, 3) if abs(q - x) > gw + 16] or [(12, 5)]
    if stand in ("wall", "all"): sd = r.choice([5, Wd - 5]); fx += [(sd, q) for q in r.uniform(.12, .95, 3) * Hg]
    if stand == "foot": q = r.uniform(.25, .75) * Wd; fx = [(q - 9, Hg - 5), (q + 9, Hg - 5)]
    if stand == "hung" or stand == "wall": fx += [(r.uniform(.2, .8) * Wd, Hg - 5)] if r.random() < .3 else []
    ld = []
    for a in A: ld += [(a["p"], (r.normal(0, .4), 1.))] + [(q, (0, .35)) for q in a["stops"]]
    ld += [((x - gw - 8, 13), (-.2, .4)), ((x + gw + 8, 13), (.2, .4))] if gw else []
    if not ld: ld = [((r.uniform(.2, .8) * Wd, r.uniform(.2, .7) * Hg), (r.normal(0, .6), 1)) for _ in range(4)]
    ld = [((float(np.clip(q[0], 6, Wd - 6)), float(np.clip(q[1], 6, Hg - 6))), v) for q, v in ld]
    so = unary_union(mouth + [Point(*q).buffer(3.6) for q, _ in ld if not gw or q[1] > 14] + [Point(*q).buffer(4) for q in fx]).intersection(Polygon([(2, 2), (Wd - 2, 2), (Wd - 2, Hg - 2), (2, Hg - 2)]))
    # 3. the frame
    G = growpart(S, unary_union([rooms] + ways), so, fx, ld, P["frame"], cell=2.2); fr = tidy(G); fr = [h for h in fr if h.area > 160 or any(h.distance(Point(*q)) < 2 for q, _ in ld)]; struts = []; fr.sort(key=lambda h: -h.area); fr = [h for i, h in enumerate(fr) if i == 0 or h.area > 45]
    from shapely.ops import nearest_points
    done = fr[:1]; rest = fr[1:]
    while rest:  # what did not grow together is tied on with sticks
        h = min(rest, key=lambda h: unary_union(done).distance(h)); rest.remove(h); u, v = nearest_points(unary_union(done), h); u, v = np.array(u.coords[0]), np.array(v.coords[0]); done.append(h)
        if np.hypot(*(v - u)) < 1.5: u, v = u - [2, 3], v + [2, 3]
        d = (v - u) / np.hypot(*(v - u)); c = np.array(h.representative_point().coords[0]); e = v + d * min(9, max(2.5, np.hypot(*(c - v)))); struts.append((u - d * r.uniform(8, 16), e, u - d * 4, v + d * 2.5))
    F = unary_union(fr)
    old = []
    for j in range(former):
        q_ = np.random.default_rng([seed, 81, j]); sel = [z for z in ld if q_.random() < .6] or ld[:1]; sel = [(z, (v[0] + q_.normal(0, .8), v[1] * q_.uniform(.2, 1.5))) for z, v in sel]; f2 = [(float(np.clip(z[0] + q_.normal(0, 40), 6, Wd - 6)), z[1]) for z in fx]
        s2 = unary_union([Point(*z).buffer(3.6) for z, _ in sel] + [Point(*z).buffer(4) for z in f2]).intersection(Polygon([(2, 2), (Wd - 2, 2), (Wd - 2, Hg - 2), (2, Hg - 2)])); old += [h for h in tidy(growpart(S, unary_union([rooms] + ways), s2, f2, sel, P["frame"] * .8, cell=2.6, it=20)) if h.area > 200]
    # 4. put it to use. Stops are solid, the frame's skin is not (it is behind).
    ar = []
    for a in A: q = W.stiff(np.array(a["g"].exterior.coords)[:-1], d=2.2, m=8, th=.35); W.pivot(q, a["p"]); a["q"] = q; ar.append(len(W.x) - 1)
    for a in A:
        for q in a["stops"]: W.stiff(np.array(Point(*q).buffer(3).exterior.coords)[:-1], d=2, fixed=True)
    for m in mouth: W.stiff(np.array(m.exterior.coords)[:-1], fixed=True)
    W.stiff(box(Wd / 2, Hg + 1, Wd + 40, 4), fixed=True); nst = len(W.x); sacs, strings = [], []
    for a in A:
        if a["sac"]:
            z = a["s"] * r.uniform(.11, .2); c = a["tail"] + [0, z * 1.5 + 5]; t = np.linspace(0, 2 * pi, 40, endpoint=False) - pi / 2; k = 1 + .18 * np.sin(2 * t + r.uniform(0, 6)) * r.random(); q = W.soft(np.c_[z * .8 * k * np.cos(t), z * 1.15 * k * np.sin(t)] + c, d=1.5, stretch=.35, fill=1.12, bend=.02, m=3); sacs.append(len(W.x) - 1)
            i, j = W.near(a["q"], a["tail"]), W.near(q, c - [0, 99]); W.tie(i, j, 5., 1, 1); strings.append((i, j, .3)); a["neck"] = j
    ropes = []
    for i, a in enumerate(A):
        if len(A) > 1 and r.random() < P["soft"]:
            b = min((A[j] for j in range(len(A)) if j != i), key=lambda b: np.hypot(*(b["p"] - a["p"])) * r.uniform(.7, 1.4)); u, v = a["tip"] if r.random() < .6 else a["tail"], b["tip"] if r.random() < .5 else b["tail"]
            L = np.hypot(*(u - v)); q = W.rope(np.array([u, v]), d=3, th=-1, m=.4, slack=r.choice([1.0, 1.02, 1.25, 1.6])); W.tie(W.near(a["q"], u), q.start, .1, 1); W.tie(W.near(b["q"], v), q.stop - 1, .1, 1); ropes.append(len(W.x) - 1)
    r = np.random.default_rng([seed, 78]); fed = []; steps = 1100; am = P["amount"]
    if feed == "line":
        N = int(900 * am); n = np.arange(N); W.rope(np.c_[x + .6 * np.sin(n * .31 + r.uniform(0, 6)), 30 - n * 1.5][::-1], d=1.5, bend=r.uniform(.15, .6), th=.35); fed = [len(W.x) - 1]; W.selfs[fed[0]] = r.uniform(1.5, 2.6); W.sg = 5; steps = int(2100 * max(am, .6))
    elif feed in ("bags", "bits"):
        for i in range(int(9 * am) + 1):
            c = [x + r.normal(0, 2), 12 - i * 27]; z = r.uniform(7, 13); t = np.linspace(0, 2 * pi, 36, endpoint=False)
            if feed == "bags": W.soft(np.c_[z * np.cos(t), z * 1.1 * np.sin(t)] + c, d=1.5, stretch=.25, fill=r.uniform(.85, 1.15), bend=.02, m=1.2)
            else: W.stiff(np.array(biggest(rotate(organ(r, z * 1.9, r.choice(["cup", "slab", "hoof", "jaw", "rake", "spade"])), r.uniform(0, 360))).exterior.coords)[:-1] + c - [z * .6, 0], d=1.6, m=1.6)
            fed.append(len(W.x) - 1)
        steps = 1500
    elif feed == "tarp":
        w = Wd * r.uniform(.55, .95); c = Wd / 2 + r.normal(0, 14); y0 = min([a["room"].bounds[1] for a in A], default=60) - 8; L = w * (1 + .35 * am); n = int(L / 1.8); W.rope(np.c_[np.linspace(c - w / 2, c + w / 2, n), y0 + 1.5 * np.sin(np.arange(n) * .7)], d=1.8, bend=.2, th=.4, m=.5, slack=1.05 + .5 * am * r.random()); fed = [len(W.x) - 1]; [W.pin(sum(len(q) for q in W.x) - 1 - j) for j in ((0, n) if r.random() < .5 else (int(n * .2), int(n * .85)))[:1 + (r.random() < .75)] if j < len(W.x[-1])]; W.selfs[fed[0]] = 1.4; W.sg = 5
    W.run(steps, sub=4, fr=.35, damp=.98)
    # 5. draw what is left standing
    r = np.random.default_rng([seed, 79])
    B = Board(); vis = absent != 'frame'
    for h in fr if vis else []:
        for k in [h.exterior, *h.interiors]: B.line(np.array(k.coords), 0, .4)
    if old: B.st += [(q, -3, .17, None) for h in old for k in [h.exterior, *h.interiors] for q in lines(LineString(k.coords).difference(F.buffer(.6)))]
    if flesh != "none" and fr and vis:
        from contraption_3 import stress2
        for h in fr:
            if h.area < 700: continue
            sites = [np.array(q, float) for q in sorted(fx, key=lambda q: h.distance(Point(*q)))[:2]] + [np.array(q) for q, _ in ld if h.distance(Point(*q)) < 6]
            if len(sites) < 3: continue
            inn = h.buffer(-.9)
            try:
                for l in stress2(r, h, S, sites, sep=1.9 if flesh == "load" else 2.6, nl=1 if flesh == "load" else 2):
                    for q in lines(LineString(l).intersection(inn)):
                        if len(q) > 4: B.line(q, -1, .18)
            except Exception: pass
    rp = 0; tries = 0; skin = [np.array(h.exterior.coords) for h in fr if h.area > 700]
    nr = past.poisson(3 * P['past']) if vis else 0
    while rp < nr and skin and tries < 400:
        tries += 1; q = skin[r.integers(len(skin))]; i = r.integers(5, len(q) - 6); d = q[i + 5] - q[i - 5]; d = d / (np.hypot(*d) + 1e-9); nn = np.array([-d[1], d[0]]); c = q[i]
        ray = [z for z in lines(F.intersection(LineString([c - nn * .2, c + nn * 24]))) + lines(F.intersection(LineString([c + nn * .2, c - nn * 24]))) if np.hypot(*(z - c).T).min() < .6]
        if not ray: continue
        z = max(ray, key=lambda z: np.hypot(*(z[-1] - z[0]))); wd = np.hypot(*(z[-1] - z[0])); mid = (z[0] + z[-1]) / 2
        if not 2.5 < wd < 13 or rooms.distance(Point(*mid)) < 1: continue
        L = r.uniform(16, 38); a = r.normal(0, .1); e = rot(d, a); st = ribbon(np.array([mid - e * L / 2, mid + e * L * r.uniform(.35, .6)]) + nn * r.normal(0, wd * .25), r.uniform(1.8, 3.4)); B.body(st, 1, .3)
        for f in (-.33, .33):
            ls = lashing(r, mid + e * L * f, d, wd / 2 + 1.3, r.integers(4, 10)); B.body(Polygon(np.r_[ls[0], ls[-1][::-1]]).convex_hull.exterior.coords, 1.4, ink_=False)
            for l in ls: B.line(l, 1.5, .22)
        rp += 1
    for a, b, u, v in struts if vis else []:
        d = (b - a) / np.hypot(*(b - a)); B.body(ribbon(np.array([a, (a + b) / 2 + r.normal(0, .8, 2), b]), 2.6), 1.6, .32)
        for q in (u, v):
            ls = lashing(r, q, d, 2.6, r.integers(5, 9)); B.body(Polygon(np.r_[ls[0], ls[-1][::-1]]).convex_hull.exterior.coords, 1.7, ink_=False); [B.line(l, 1.8, .22) for l in ls]
    # bladders: blown up last, against everything that is already there
    holes = sorted([Polygon(k) for h in fr for k in h.interiors if Polygon(k).area > 260], key=lambda k: -k.area * r.uniform(.4, 1)); blad = []
    from shapely.ops import polylabel
    for k in holes[:r.poisson(6 * P["soft"]**2)]:
        V = World(0); V.rope(np.array(k.exterior.coords), d=2, m=0, th=.5); V.w[0][:] = 0; ob = []
        for i in ar + fed + sacs:
            g = LineString(W.x[i]) if i in fed and feed in ("line", "tarp") else poly(W.x[i])
            if g.intersects(k): V._add(W.x[i], 0, not (i in fed and feed in ("line", "tarp")), .3, 0); ob.append(g.buffer(1))
        fre = k.difference(unary_union(ob)) if ob else k
        if fre.is_empty: continue
        fre = max(getattr(fre, "geoms", [fre]), key=lambda h: h.area); c = polylabel(fre, .5); rad = c.distance(fre.exterior) * .6
        if rad < 3: continue
        t = np.linspace(0, 2 * pi, 60, endpoint=False); q = V.soft(np.c_[c.x + rad * np.cos(t), c.y + rad * np.sin(t)], d=.9, stretch=.12, bend=.02, th=.5, k=.5); A0 = V.a[-1][2]; goal = fre.area * r.uniform(.62, .97)
        for z in np.linspace(1, goal / A0, 16): V.a[-1] = (*V.a[-1][:2], A0 * z, .5); V.grow(q, 1.0 if z == 1 else np.sqrt(z / z0)); V.run(22, sub=5, damp=.9); z0 = z
        blad.append(smooth(V.x[-1], 2, True)); B.body(blad[-1], .8, .35)
        if r.random() < .6:
            for f in (1.6, 3.2)[:r.integers(1, 3)]: [B.line(np.array(b.exterior.coords), .85, .18) for b in getattr(poly(blad[-1]).buffer(-f), "geoms", [poly(blad[-1]).buffer(-f)]) if not b.is_empty and b.geom_type == "Polygon"]
    for i, b in enumerate(blad):
        a = b[r.integers(len(b))]; e = blad[i + 1][r.integers(len(blad[i + 1]))] if i + 1 < len(blad) else np.array(fx[r.integers(len(fx))]); L = np.hypot(*(e - a)); m1, m2 = a + r.normal(0, .3, 2) * L + [0, L * .25], e + r.normal(0, .3, 2) * L + [0, L * .2]; t = np.linspace(0, 1, 60)[:, None]
        q = (1 - t)**3 * a + 3 * (1 - t)**2 * t * m1 + 3 * (1 - t) * t * t * m2 + t**3 * e; q = np.clip(q, 3, [Wd - 3, Hg - 3]); z = 3.4 + .05 * r.random(); B.body(ribbon(q, 2.4), 2 + z / 10, .28)
        for u, w in ((q[1], q[4]), (q[-2], q[-5])): B.body(ribbon(np.array([u, w]), 4.2), 2.5, .3)
    for a, i in zip(A, ar):
        c0, c1 = a["p"], W.rx[a["q"]] - a["p"]; y = W.x[i] - a["p"]; th = np.arctan2((c1[:, 0] * y[:, 1] - c1[:, 1] * y[:, 0]).sum(), (c1 * y).sum()); B.body(rot(np.array(a["g"].exterior.coords)[:-1] - c0, th) + c0, 3, .42, ink_=absent != 'arms'); B.line(np.array(Point(*a["p"]).buffer(max(1.2, a["s"] * .03)).exterior.coords), 4, .35)
        for q in a["stops"]: B.line(np.array(Point(*q).buffer(1.5).exterior.coords), .5, .3)
    for i in sacs: B.body(smooth(W.x[i], 2, True), 5, .32)
    for a in A:
        if a["sac"]: n = W.X[a["neck"]]; [B.line(np.array([n + [-1.6, k * .8], n + [1.6, k * .8 + .3]]), 6, .22) for k in range(-1, 3)]
    for i, j, w in strings: B.line(W.X[[i, j]], 5, w)
    for i in ropes: B.line(smooth(W.x[i], 3), 4.5, .22)
    page = Polygon([(0, -4), (Wd, -4), (Wd, Hg + 2), (0, Hg + 2)])
    for i in fed:
        q = W.x[i]
        if feed in ("bags", "bits"): B.body(smooth(q, 2, True) if feed == "bags" else q, 6, .32)
        else: B.line(smooth(q, 2), 6, .3)
    if case == "rocking" and fr:
        me = unary_union([F] + [poly(W.x[i]).buffer(1) for i in ar + sacs]).buffer(1.5); f = max(fx, key=lambda q: q[1]); am_ = r.uniform(.07, .22); off = r.normal(0, 9)
        cv = unary_union([translate(rotate(me, u * am_, origin=f, use_radians=True), off * u * u) for u in np.linspace(-1, 1, 15)]).buffer(3).buffer(-1); cv = unary_union([Polygon(h.exterior) for h in getattr(cv, "geoms", [cv])]); out = cv.buffer(r.uniform(4, 9), join_style=2, mitre_limit=2)
        st = B.flat(page); C = Board()
        for g, w in ((cv, .3), (out, .45)): [C.line(np.array(_ring(h.exterior.coords, 1.).exterior.coords), 0, w) for h in getattr(g, "geoms", [g])]
        for l in hatch(out.difference(cv), r.uniform(0, 3), 1.8): C.line(l, 0, .2)
        st += C.flat(); x0, y0, x1, y1 = out.union(page).bounds; k = min((Wd - 12) / (x1 - x0), (Hg - 12) / (y1 - y0)); o = np.array([Wd / 2 - k * (x0 + x1) / 2, Hg / 2 - k * (y0 + y1) / 2]); return [d | {"p": d["p"] * k + o} for d in st], S
    return B.flat(page), S


def main(gen=None, params=None, thread=T, tag="gen"):
    gen, params = gen or generate, params or PARAMS; ap = argparse.ArgumentParser(description="; ".join(f"{k} ({v['default']}): {v['help']}" for k, v in params.items())); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--count", type=int, default=1); ap.add_argument("--set", action="append", default=[]); ap.add_argument("--tag", default=tag); a = ap.parse_args(); kw = {}
    for s in a.set:
        k, v = s.split("=", 1); d = params[k]
        if "choices" in d:
            if v not in d["choices"]: ap.error(f"{k} must be one of {d['choices']}")
            kw[k] = v
        else: kw[k] = type(d["default"])(float(v)); kw[k] = min(d["max"], max(d["min"], kw[k]))
    for s in range(a.seed, a.seed + a.count):
        t = time.time(); st, size = gen(s, **kw); f = ink.save(thread, f"{a.tag}-{s:03d}" + "".join(f"-{k}={v}" for k, v in kw.items()), st, size, seed=s, params=kw); print(f.name, len(st), round(time.time() - t, 1), flush=True)
if __name__ == "__main__": main()
