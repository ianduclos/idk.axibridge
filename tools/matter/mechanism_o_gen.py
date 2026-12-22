"""mechanism (o), rough: stock cut into parts by joints, put back with an error."""
import argparse
from mechanism_o_lib import *
from mechanism_o_1 import cutline
from mechanism_o_2 import part, KS
from mechanism_o_3 import cutters
PARAMS = {
    "stock": dict(default="any", choices=["any", "bar", "block", "ring", "disc", "frame"], help="What was cut into parts."),
    "error": dict(default="any", choices=["any", "pulled", "turned", "swapped"], help="How the parts went back wrong: drawn apart, turned in place, or in the wrong order."),
    "amount": dict(default=0., min=0., max=3., help="How wrong; 0 lets the seed choose."),
    "parts": dict(default=0, min=0, max=16, help="Roughly how many parts; 0 lets the seed choose."),
    "rod": dict(default=.25, min=0., max=1., help="Chance that one straight rod passes through and stays where it was."),
    "sleeves": dict(default=.35, min=0., max=1., help="Chance that a bar's seams are covered by sleeves, which have split as well."),
    "near": dict(default=0., min=0., max=4., help="How close the eye is; above 1.6 the thing runs off the sheet; 0 lets the seed choose."),
}
def generate(seed, **kw):
    q = {k: v["default"] for k, v in PARAMS.items()} | kw; r = np.random.default_rng(seed); s = Sheet(seed)
    st = r.choice(["bar", "bar", "block", "block", "ring", "disc", "frame"]); st = st if q["stock"] == "any" else q["stock"]
    er = r.choice(["pulled", "pulled", "turned", "swapped"]); er = er if q["error"] == "any" else q["error"]
    A = r.choice([.35, .8, 1.3, 2.]); A = q["amount"] or A; n = int(r.choice([2, 3, 5, 7, 9])); n = int(q["parts"]) or n; near = r.choice([.8, 1, 1, 1.3, 2.4]); near = q["near"] or near
    want = r.random(2); P = []; rod = None; tilt = r.normal(0, .05) + r.choice([0, 0, 0, -.35, .5, pi / 2 * 0])
    if st == "bar":
        w = r.choice([9, 16, 26, 40]); L = r.uniform(170, 235); xs = np.linspace(0, L, n + 1)[1:-1] + r.uniform(-.3, .3, n - 1) * L / n; cs = cutters(r, xs, r.choice(KS, n - 1), min(w, L / n * .5)) if n > 1 else []
        rest = box(-L / 2, -w / 2, L / 2, w / 2); off = -L / 2; gaps = r.choice([.3, 1, 3, 8, 13], n) * A; e = np.r_[0, xs, L]; G = []
        for c in cs:
            k = w / min(w, L / n * .5); c = c.copy(); c[0, 1] *= k * 2; c[-1, 1] *= k * 2; l = Polygon(np.r_[[(-999, c[0, 1])], c + [off, 0], [(-999, c[-1, 1])]]).buffer(0); G.append(rest.intersection(l)); rest = rest.difference(l)
        G.append(rest); order = r.permutation(n) if er == "swapped" else np.arange(n); x = -gaps.sum() / 2; seams = []
        for i in order:
            d = x - (e[i] + off) + -L / 2; g = af.translate(G[i], d, r.normal(0, .25 * A)); g = af.rotate(g, r.normal(0, (2.5 if er == "turned" else .25) * A)); P.append(g); x += e[i + 1] - e[i]; seams.append(x - L / 2); x += gaps[i] * (.15 if er == "turned" else 1)
        if want[0] < q["sleeves"]:
            for sx in seams[:-1]:
                ww = w; l = r.uniform(.5, 1.6) * max(w, 14)
                for z in range(r.integers(1, 5)):
                    ww += r.uniform(3, 8); a, b = sx - l * r.uniform(.35, .65), sx + l * r.uniform(.35, .65); j = [(sx + r.normal(0, min(l, ww) * .14), h * ww / 2) for h in np.linspace(1, -1, 5)]
                    s.part(place(Polygon([(a, -ww / 2), (a, ww / 2)] + j), (150, 109), tilt), z + 1, hid="thin"); s.part(place(Polygon([(b, -ww / 2), (b, ww / 2)] + [(u + 1.1, v) for u, v in j]), (150, 109), tilt), z + 1, hid="thin"); l *= r.choice([.6, .8, 1.3])
        rw = w * .2
    elif st == "ring":
        n = max(n, 3); R0 = r.uniform(48, 74); w = r.uniform(10, 34); xs = (np.arange(n) + r.uniform(-.22, .22, n)) / n; L = 2 * pi * R0; cs = cutters(r, xs * L, r.choice(KS, n), min(w, L / n * .45)); k = w / min(w, L / n * .45)
        bend = lambda p: np.c_[(R0 + p[:, 1]) * np.cos(p[:, 0] / R0), (R0 + p[:, 1]) * np.sin(p[:, 0] / R0)]
        for c in cs: c[0, 1] *= k / 1.02; c[-1, 1] *= k / 1.02
        for i in range(n):
            a, b = cs[i], cs[(i + 1) % n] + ([L, 0] if i == n - 1 else [0, 0]); p = np.r_[a, b[::-1]]; p = np.concatenate([np.linspace(u, v, max(2, int(np.hypot(*(v - u)))), endpoint=False) for u, v in zip(p, np.roll(p, -1, 0))])
            m = (a[:, 0].mean() + b[:, 0].mean()) / 2 / R0; g = Polygon(bend(p)).buffer(0); ee = r.choice([.8, 2, 5, 9]) * A * (er != "turned"); g = af.rotate(g, r.normal(0, 3.5 if er == "turned" else 1.) * A, origin="centroid" if er != "turned" else (0, 0)); t = m if er != "swapped" else m + pi
            P.append(af.translate(g, ee * np.cos(t), ee * np.sin(t)))
        rw = 5
    elif st == "frame":
        W, H, w = r.uniform(90, 210), r.uniform(60, 140), r.uniform(7, 26); c = [V(-W, -H) / 2, V(W, -H) / 2, V(W, H) / 2, V(-W, H) / 2]; tw = w * r.uniform(.12, .22)
        for i in range(4):
            a, b = c[i], c[(i + 1) % 4]; l = np.hypot(*(b - a)); g = box(-w / 2, -w / 2, l + w / 2, w / 2)
            if i % 2 == 0: t1, t2 = r.choice([.45, .9, 1.4], 2) * w; g = unary_union([box(w / 2, -w / 2, l - w / 2, w / 2), box(w / 2 - t1, -tw, w / 2 + 1, tw), box(l - w / 2 - 1, -tw, l - w / 2 + t2, tw)])
            P.append(place(g, a + r.normal(0, 2.2 * A, 2), ang(b - a) + r.normal(0, .015 * A)))
        rw = w * .3
    else:
        if st == "block": W, H = r.uniform(90, 215), r.uniform(60, 140); B = box(-W / 2, -H / 2, W / 2, H / 2)
        else: R = r.uniform(60, 88); W = H = 2 * R; B = disc((0, 0), R).difference(disc((0, 0), R * r.uniform(.08, .5)))
        o = []; part(r, (-W / 2, -H / 2, W / 2, H / 2), B, V(0, 0), int(np.ceil(np.log2(max(n, 2)))), 0 if er == "turned" or st == "disc" else 9 * A, o); rw = r.choice([5, 9])
        if want[1] < q["rod"]: rod = bar(rotv((-138, 0), .0) + [0, r.normal(0, H * .2)], V(138, r.normal(0, H * .25)), rw)
        cen = [g.centroid for g, _ in o]
        for i, (g, t) in enumerate(o):
            if rod is not None: g = g.difference(rod.buffer(.9, join_style=2))
            if er == "swapped" and len(o) > 2 and i < len(o) - 1 and r.random() < .3: j = i + 1; t = t + V(cen[j].x - cen[i].x, cen[j].y - cen[i].y) * .5
            for g in polys(g):
                if g.buffer(-.7).is_empty: continue
                if st == "disc": g = af.rotate(g, r.normal(0, 4) * A, origin=(0, 0))
                elif er == "turned": g = af.rotate(g, r.normal(0, 2.4) * A, origin="centroid")
                P.append(af.translate(g, *t))
    U = unary_union([p.buffer(0) for p in P]); x0, y0, x1, y1 = U.bounds; k = near if near > 1.6 else min(near, 280 / (x1 - x0), 200 / (y1 - y0)); c0 = V((x0 + x1) / 2, (y0 + y1) / 2) + (r.normal(0, 25, 2) if near > 1.6 else 0)
    if s.st: k = min(k, 1.); c0 *= 0
    T_ = lambda g: place(af.scale(af.translate(g, *-c0), k, k, origin=(0, 0)), (150, 109), tilt)
    for p in P: s.part(T_(p), 0, solid=False, hid="thin" if s.bo else None)
    if rod is not None: s.part(T_(rod), 0, solid=False)
    if s.bo: s.st = [(p, z, w, h, c) for p, z, w, h, c in s.st]
    return s.out((0, 0, 300, 218)), (300, 218)
if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[]); a.add_argument("--name", default="o-run"); z = a.parse_args(); kw = {}
    for x in z.set: k, v = x.split("="); kw[k] = v if "choices" in PARAMS[k] else type(PARAMS[k]["default"])(float(v))
    for i in range(z.seed, z.seed + z.count): st, size = generate(i, **kw); ink.save(T, f"{z.name}-{i:03d}", st, size, i, kw)
