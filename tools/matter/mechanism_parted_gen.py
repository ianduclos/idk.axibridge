"""mechanism, parted: one piece of stock is cut into parts by joints. The parts leave one after another, and each takes
with it whatever was in its way. Then they are put back, a little wrong. Only outlines, drawn through each other."""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from mechanism_o_lib import *
from mechanism_o_1 import cutline
from mechanism_o_2 import part, KS
from mechanism_o_3 import cutters
from mechanism_o_7 import leave
PARAMS = {
    "stock": dict(default="any", choices=["any", "bar", "block", "ring", "disc", "frame"], help="What was cut into parts."),
    "parts": dict(default=0, min=0, max=14, help="Roughly how many parts; 0 lets the seed choose."),
    "joints": dict(default="any", choices=["any", "square", "slant", "round", "mixed"], help="The family of joints it was cut with."),
    "leaving": dict(default=-1., min=-1., max=1., help="Share of drawings where the parts swung out and wore away what was in their path; -1 is the usual mix, 0 never, 1 always."),
    "stops": dict(default=-1, min=-1, max=9, help="Resting places on the way out: 0 swings smoothly, more leave a notch each; -1 lets the seed choose."),
    "error": dict(default="any", choices=["any", "home", "pulled", "turned", "swapped"], help="How they were put back: truly home, drawn apart, turned in place, or in the wrong order."),
    "amount": dict(default=0., min=0., max=3., help="How wrong; 0 lets the seed choose."),
    "rod": dict(default=.3, min=0., max=1., help="Chance that a straight rod runs through a block and stays where it was."),
    "sleeves": dict(default=.2, min=0., max=1., help="Chance that the seams of a thin bar are covered by sleeves, which have split as well."),
    "near": dict(default=0., min=0., max=4., help="How close the eye is; above 1.6 it runs off the sheet; 0 lets the seed choose."),
}
FAM = {"square": ["lap", "tee", "hook"], "slant": ["scarf", "bevel", "dove"], "round": ["puzzle", "bevel"], "mixed": KS}
def big(g): h = polys(g); return max(h, key=lambda q: q.area) if h else Polygon()
def tidy(g, m=.6):
    """No crumbs, no slivers thinner than a pen can say."""
    g = big(g); return Polygon() if g.is_empty or g.buffer(-m).is_empty else big(g.buffer(-m, join_style=2).buffer(m, join_style=2).intersection(g))
def halve(rest, c, k, off):
    c = c.copy(); c[0, 1] *= k; c[-1, 1] *= k; l = Polygon(np.r_[[(-999, c[0, 1])], c + [off, 0], [(-999, c[-1, 1])]]).buffer(0); return rest.intersection(l), rest.difference(l)
def stock(r, st, n, ks):
    """-> parts at home round (0,0), the way each is drawn out, width."""
    if st == "bar":
        w = r.choice([9, 14, 24, 38]); L = r.uniform(180, 262); xs = np.linspace(0, L, n + 1)[1:-1] + r.uniform(-.32, .32, n - 1) * L / n; jw = min(w, L / n * .45); rest = box(-L / 2, -w / 2, L / 2, w / 2); G = []
        for c in cutters(r, xs, r.choice(ks, n - 1), jw): a, rest = halve(rest, c, w / jw * 2, -L / 2); G.append(a)
        g = np.cumsum(r.choice([.3, 1, 3, 8, 13], n)); return G + [rest], [V(x - g.mean(), r.normal(0, .25)) for x in g], w
    if st == "ring":
        R0 = r.uniform(50, 78); w = r.choice([9, 18, 27, 42]); R0 = max(R0, w * .5 + 24); L = 2 * pi * R0; xs = (np.arange(n) + r.uniform(-.24, .24, n)) / n; jw = min(w, L / n * .4); cs = cutters(r, xs * L, r.choice(ks, n), jw); G = []; D = []
        for c in cs: c[0, 1] *= w / jw / 1.02; c[-1, 1] *= w / jw / 1.02
        for i in range(n):
            a, b = cs[i], cs[(i + 1) % n] + ([L, 0] if i == n - 1 else [0, 0]); p = np.r_[a, b[::-1]]; p = np.concatenate([np.linspace(u, v, max(2, int(np.hypot(*(v - u)))), endpoint=False) for u, v in zip(p, np.roll(p, -1, 0))])
            m = (a[:, 0].mean() + b[:, 0].mean()) / 2 / R0; G.append(Polygon(np.c_[(R0 + p[:, 1]) * np.cos(p[:, 0] / R0), (R0 + p[:, 1]) * np.sin(p[:, 0] / R0)]).buffer(0)); D.append(V(np.cos(m), np.sin(m)) * r.choice([.6, 1.6, 4, 9]))
        return G, D, w
    if st == "frame":
        W, H, w = r.uniform(110, 225), r.uniform(70, 145), r.choice([6, 11, 18, 28]); G = []; tw = w * r.uniform(.12, .24); up = []
        for sx in (-1, 1): up.append(box(sx * W / 2 - w / 2, -H / 2 - w / 2, sx * W / 2 + w / 2, H / 2 + w / 2))
        rails = [-1, 1] if n < 6 else [-1, r.uniform(-.4, .4), 1]
        for sy in rails:
            t1, t2 = r.choice([.45, .85, 1.35], 2) * w; y = sy * H / 2; G.append(unary_union([box(-W / 2 + w / 2, y - w / 2, W / 2 - w / 2, y + w / 2), box(-W / 2 + w / 2 - t1, y - tw, 0, y + tw), box(0, y - tw, W / 2 - w / 2 + t2, y + tw)]))
        return G + up, [r.normal(0, 2.4, 2) for _ in range(len(G) + 2)], w
    if st == "block": W, H = r.uniform(110, 230), r.uniform(60, 150); B = box(-W / 2, -H / 2, W / 2, H / 2)
    else: R = r.uniform(66, 92); W = H = 2 * R; B = disc((0, 0), R).difference(disc((0, 0), R * r.uniform(.1, .5)))
    o = []; part(r, (-W / 2, -H / 2, W / 2, H / 2), B, V(0, 0), int(np.ceil(np.log2(max(n, 2)))), 9 if st == "block" else 5, o, ks); o = [(tidy(g), t) for g, t in o]; o = [q for q in o if q[0].area > 30]
    return [g for g, _ in o], [t for _, t in o], 20
def generate(seed, **kw):
    q = {k: v["default"] for k, v in PARAMS.items()} | kw; r = np.random.default_rng([seed, 5]); s = Sheet(seed); pick = lambda k, c, p=None: (lambda v: v if q[k] == "any" else q[k])(str(r.choice(c, p=p)))
    st = pick("stock", ["bar", "block", "ring", "disc", "frame"], [.28, .3, .19, .1, .13]); fam = pick("joints", ["square", "slant", "round", "mixed"], [.27, .23, .15, .35]); er = pick("error", ["home", "pulled", "turned", "swapped"], [.3, .35, .22, .13])
    n = int(r.choice([2, 2, 3, 4, 6, 9])); n = int(q["parts"]) or n; n = max(n, 3 if st == "ring" else 4 if st == "frame" else 2); A = float(r.choice([.5, 1, 1.7])); A = q["amount"] or A
    lv = r.random() < (.6 if q["leaving"] < 0 else q["leaving"]); lv = lv or (er == "home" and q["leaving"] != 0); stops = int(r.choice([0, 0, 0, 3, 5])); stops = stops if q["stops"] < 0 else int(q["stops"]); near = float(r.choice([.8, 1, 1, 1.15, 1.15, 2.1, 2.8])); near = q["near"] or near; coin = r.random(3)
    P, D, w = stock(r, st, n, FAM[fam]); n = len(P); C = [np.array(p.centroid.coords[0]) for p in P]; rod = None
    if st in ("block", "disc") and coin[0] < q["rod"]:
        x0, y0, x1, y1 = unary_union(P).bounds; rod = bar((x0 - 22, r.normal(0, (y1 - y0) * .2)), (x1 + 22, r.normal(0, (y1 - y0) * .25)), r.choice([4, 7, 12])); P = [p.difference(rod.buffer(.8, join_style=2)) for p in P]; P2 = [(tidy(h), D[i], C[i]) for i, p in enumerate(P) for h in polys(p)]; P2 = [a for a in P2 if a[0].area > 12]; P, D, C = map(list, zip(*P2)); n = len(P)
    if lv:
        # the rails of a frame go first: their tongues have to swing out of the uprights
        order = r.permutation(n) if st != "frame" else list(range(n)); P, _, _ = leave(r, P, order, (.12, .35) if st == "frame" else (.45, 1.25), .22, stops, greedy=st != "frame")
        P = [tidy(p) for p in P]
    if er == "swapped" and n > 2:
        if st == "bar":
            o = r.permutation(n); b = [p.bounds if not p.is_empty else (0, 0, 0, 0) for p in P]; tot = sum(v[2] - v[0] for v in b); x = -tot / 2 * .86; T = [None] * n
            for i in o: T[i] = V(x - b[i][0], 0); x += (b[i][2] - b[i][0]) * .86 + 1
        else: o = np.roll(np.arange(n), 1); T = [V(0, 0) if i % 3 else (C[o[i]] - C[i]) * .5 for i in range(n)]
    else: T = [d * A * (1 if er == "pulled" else .2 if er == "turned" else 0) for d in D]
    O = []
    for p, t in zip(P, T):
        if p.is_empty or p.area < 5: continue
        a = r.normal(0, 3.) * A if er == "turned" else r.normal(0, .3) * A if er == "pulled" else 0; O.append(af.translate(af.rotate(p, a, origin=(0, 0) if st == "disc" else "centroid"), *t))
    if len(O) > 2 and r.random() < .25: O.pop(int(r.integers(len(O))))
    x0, y0, x1, y1 = unary_union(O + ([rod] if rod else [])).bounds; W, H = x1 - x0, y1 - y0; fit = min(272 / W, 196 / H); c = V(x0 + x1, y0 + y1) / 2; tilt = float(r.choice([0, 0, 0, r.normal(0, .06), r.uniform(-.7, .7)]))
    if near > 1.6: k = near; j = O[r.integers(len(O))]; e = np.array(j.exterior.coords)[:-1]; oth = unary_union([g.exterior for g in O if g is not j]); dd = np.array([oth.distance(Point(*v)) for v in e]); e = e[dd <= np.sort(dd)[min(len(dd) - 1, 5)]]; c = c * .15 + e[r.integers(len(e))] * .85   # look at a seam
    else:
        co, si = abs(np.cos(tilt)), abs(np.sin(tilt)); k = min(near, 272 / (W * co + H * si), 196 / (W * si + H * co))
    drift = V(0, 0) if near > 1.6 else V(r.normal(0, .22) * max(0, 280 - W * k), r.normal(0, .16) * max(0, 200 - H * k)) * (tilt == 0)
    M = lambda g: place(af.scale(af.translate(g, *-c), k, k, origin=(0, 0)), V(150, 109) + drift, tilt)
    if st == "bar" and w <= 14 and near <= 1.6 and coin[1] < q["sleeves"]:
        z = 1; seams = sorted(g.bounds[2] for g in O)[:-1]
        for sx in list(r.permutation(seams))[:2]:
            ww = w; l = r.uniform(22, 48)
            for i in range(r.integers(1, 5)):
                ww += r.uniform(2, 5); m = sx + r.normal(0, 4); a, b = m - l * r.uniform(.35, .65), m + l * r.uniform(.35, .65); j = [(m + r.normal(0, min(l, ww) * .13), h * ww / 2) for h in np.linspace(1, -1, 5)]; z += 1; l *= r.choice([.6, .8, 1.35])
                for g in (Polygon([(a, -ww / 2), (a, ww / 2)] + j), Polygon([(b, -ww / 2), (b, ww / 2)] + [(u + 1.1, v) for u, v in j])): s.part(M(g.buffer(0)), z, hid="thin")
    for g in O: s.part(M(g), 0, solid=False, hid="thin")
    if rod is not None: s.part(M(rod), 0, solid=False)
    return s.out((0, 0, 300, 218)), (300, 218)
if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[]); a.add_argument("--name", default="parted"); z = a.parse_args(); kw = {}
    for x in z.set: k, v = x.split("="); kw[k] = v if "choices" in PARAMS[k] else type(PARAMS[k]["default"])(float(v))
    for i in range(z.seed, z.seed + z.count): st, size = generate(i, **kw); ink.save(T, f"{z.name}-{i:03d}", st, size, i, kw)
