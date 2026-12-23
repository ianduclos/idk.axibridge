"""One blade. A stiff toothed edge, loaded once, set down a few times. A touch is a list of moves: ("go", mm) at right angles to itself, ("turn", degrees, about) with `about` along the blade (0 and 1 are its ends; outside is allowed).
Every tooth draws its way; the paint sits on the blade side by side and runs out."""
from r18_skin_wax import *
LB = 170.
def ride(x, y, a, moves, step=1.):
    "Poses (x of end 0, y, angle) about every mm of the fastest tooth."
    P = [(x, y, a)]
    for m in moves:
        x, y, a = P[-1]
        if m[0] == "go":
            n = max(2, int(abs(m[1]) / step)); d = A([-np.sin(a), np.cos(a)]) * m[1]; P += [(x + d[0] * k / n, y + d[1] * k / n, a) for k in range(1, n + 1)]
        else:
            t, s = np.radians(m[1]), m[2]; r = LB * max(abs(s), abs(1 - s)); n = max(3, int(abs(t) * r / step)); c = A([x, y]) + s * LB * A([np.cos(a), np.sin(a)])
            for k in range(1, n + 1): b = a + t * k / n; q = c - s * LB * A([np.cos(b), np.sin(b)]); P.append((q[0], q[1], b))
    return A(P)
def ends(P, lo, hi): u = np.c_[np.cos(P[:, 2]), np.sin(P[:, 2])]; return P[:, :2] + u * (lo * LB)[:, None], P[:, :2] + u * (hi * LB)[:, None]
def contact(n, a, b): "a, b: (from, to) of the touching part at the start and at the end."; t = np.linspace(0, 1, n); t = t * t * (3 - 2 * t); return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
def swept(P, lo, hi):
    a, b = ends(P, lo, hi); return unary_union([shapely.Polygon([a[k], b[k], b[j], a[j]]).buffer(.05) for k, j in ((k, min(k + 6, len(P) - 1)) for k in range(0, len(P) - 1, 6))]).buffer(.3)
def draw(r, size, big):
    x, y, a = r.uniform(-.1, 1.) * size[0], r.uniform(-.1, 1.) * size[1], r.uniform(0, 2 * np.pi); mv = []
    for _ in range(int(r.integers(1, 4 if big else 3))): mv.append(("go", r.uniform(40, 260 if big else 120)) if r.random() < .5 else ("turn", r.choice([-1, 1]) * r.uniform(18, 105 if big else 60), r.choice([-.25, 0., 0., .12, 1., 1., .85, 1.2])))
    w = lambda lo_: (lambda s, l: (s * (1 - l), s * (1 - l) + l))(r.random(), r.uniform(*lo_)); c = (w((.8, 1.)), w((.35, 1.))) if big else (w((.12, .7)), w((.04, .6))); P = ride(x, y, a, mv); lo, hi = contact(len(P), *c); return dict(x=x, y=y, a=a, moves=mv, c=c), swept(P, lo, hi)
def look(first, n, size):
    from PIL import Image, ImageDraw
    pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); T_ = size[0] * size[1]; out = []
    for s in range(first, first + n):
        r = np.random.default_rng(s); G = []; tot = shapely.Polygon()
        for k in range(60):
            t, g = draw(r, size, len(G) == 0); g = g.intersection(pa); f = g.area / T_
            if len(G) == 0 and not .15 < f < .30 or len(G) and not .003 < f < .09: continue
            if len(G) and (g.intersection(tot).area > .10 * g.area or g.distance(tot) > 40): continue
            G.append((t, g)); tot = tot.union(g)
            if len(G) == 6: break
        if len(G) < 5: continue
        a = np.sort([g.area for _, g in G])[::-1] / T_; b = tot.bounds; sp = (b[2] - b[0]) * (b[3] - b[1]) / T_; out.append((min(tot.area / T_, .42) + .5 * sp - .3 * (a[1] > .8 * a[0]), s, G))
    out.sort(key=lambda q: -q[0]); k_ = .7; w, h = int(size[0] * k_) + 8, int(size[1] * k_) + 8; c = 5 if size[1] > size[0] else 4; Z = Image.new("RGB", (c * w, 3 * h), "#888")
    for k, (_, s, G) in enumerate(out[:3 * c]):
        im = Image.new("RGB", (w - 8, h - 8), "#FFFCF0"); d = ImageDraw.Draw(im)
        for i, (_, g) in enumerate(G):
            for q in shapely.get_parts(g):
                if q.geom_type == "Polygon": d.polygon([(u * k_, v * k_) for u, v in q.exterior.coords], fill=("#343331", "#575653", "#6F6E69", "#100F0F", "#878580", "#403E3C")[i]); [d.polygon([(u * k_, v * k_) for u, v in e.coords], fill="#FFFCF0") for e in q.interiors]
        d.text((5, 5), str(s), fill="red"); Z.paste(im, (k % c * w, k // c * h))
    o = L8.OUT / T8 / "work" / f"blade-{first}.png"; Z.save(o); print(o, len(out))
def recipe(seed, size, n=6):
    "The same draw as look(), returning the touches."
    pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); T_ = size[0] * size[1]; r = np.random.default_rng(seed); G = []; tot = shapely.Polygon()
    for k in range(60):
        t, g = draw(r, size, len(G) == 0); g = g.intersection(pa); f = g.area / T_
        if len(G) == 0 and not .15 < f < .30 or len(G) and not .003 < f < .09: continue
        if len(G) and (g.intersection(tot).area > .10 * g.area or g.distance(tot) > 40): continue
        G.append((t, g)); tot = tot.union(g)
        if len(G) == n: break
    return G
if __name__ == "__main__" and sys.argv[1] == "look": look(int(sys.argv[2]), int(sys.argv[3]), L.A2 if sys.argv[4] == "land" else (420., 594.))
B4 = ("#D5DB9A", "#2E9C9C", "#C9506B", "#3A2140")
def paint(touches, size, C=B4, seed=5, order=None, zones=None, boxes=(), last=330., chat=(.55, .7), amp=.8):
    r = np.random.default_rng(seed); pa = shapely.box(9, 9, size[0] - 9, size[1] - 9); S = []; taken = shapely.Polygon(); f_ = lambda a, b, sd: (lambda z: z / z.std())(gaussian_filter(np.random.default_rng(sd).normal(size=(240, 1400)), (a, b), mode="wrap")); wide, mid, hair = f_(16, 60, seed), f_(5, 22, seed + 1), f_(.7, 9, seed + 2)
    at = lambda Z, s, d: Z[(np.clip(s, 0, 1) * 239).astype(int) % 240, d.astype(int) % 1400]; zones = zones or (((.30, .20), (.93, .05)), ((.70, .15), (.06, .04)), ((.50, .07), (.985, .025), (.015, .02), (.80, .05)))
    for n, t in enumerate(touches):
        P = ride(t["x"], t["y"], t["a"], t["moves"], .8); lo, hi = contact(len(P), *t["c"]); g = swept(P, lo, hi).buffer(-.2); g = g.difference(taken.buffer(1.6)); u = np.c_[np.cos(P[:, 2]), np.sin(P[:, 2])]; way = 1200 * (n / 7) * .16; T = np.linspace(0, 1, len(P)); jit = np.zeros(len(P))
        if n == 0: q = (T > chat[0]) & (T < chat[1]); ph = np.cumsum(np.exp(.5 * gaussian_filter1d(r.normal(size=q.sum()), 6) * 3)) * .8 * 2 * np.pi / 5.2; jit[q] = amp * np.sin(ph) * np.sin(np.linspace(0, np.pi, q.sum())) ** .7
        for k, (w, gap) in enumerate(((1.5, 1.9), (.7, 1.02), (.7, 1.02), (.4, .82))):
            for s0 in np.arange(.004, 1., gap / LB):
                s0 = s0 + r.normal() * .16 * gap / LB; q = P[:, :2] + u * (s0 * LB + jit)[:, None]; d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; D = d + 170 * n; load = np.exp(-(d + way) / last); s1 = s0 + .035 * at(wide, np.full(len(d), .5), D); body, m_, h_ = at(wide, np.full(len(d), s0), D), at(mid, np.full(len(d), s0), D), at(hair, np.full(len(d), s0), D)
                if k == 0: v = .62 + 1.1 * load + .22 * body + .20 * m_ + .16 * h_ - .55
                else: v = sum(np.exp(-((s1 - a) / b) ** 2) for a, b in zones[k - 1]) * (.40 + .95 * load) + .15 * body + .13 * m_ + .15 * h_ - .52 + (.5 * np.exp(-(d / 4) ** 2) if k == 3 else 0) + (.32 * (np.abs(jit) > .05) if k == 3 else 0)
                on = (v > 0) & (s0 > lo) & (s0 < hi); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
                for a, b in zip(e[::2], e[1::2]):
                    if d[b - 1] - d[a] > 4 * w + 1: S += clip([line(q[a:b], w, C[k], .02)], g.buffer(-w * .4))
        taken = taken.union(g)
    S = [s for s in L.crop(S, (9, 9, size[0] - 18, size[1] - 18)) if along(s["p"])[-1] > 2.5 * s["w"]]; S.sort(key=lambda s: -s["w"]); return ease_off(S, size, 5, .3), size, boxes
def b1(): z = (420., 594.); return paint([t for t, _ in recipe(505, z)], z, boxes=((230, 230), (130, 300), (100, 130)))
def b2(): return paint([t for t, _ in recipe(43, L.A2)], L.A2, boxes=((150, 80), (350, 100), (200, 260)))
C5 = ("#DDD2BA", "#4A6CB3", "#C2573F", "#1E3A34"); O5 = (((.36, .25),), ((.80, .075), (.045, .03)), ((.63, .035), (.975, .02), (.10, .012)))
def b3(): z = (420., 594.); return paint([t for t, _ in recipe(505, z)], z, C5, zones=O5, chat=(.57, .66), last=280., boxes=((230, 230), (290, 230), (100, 130)))
def b4(): z = (420., 594.); return paint([t for t, _ in recipe(524, z)], z, C5, zones=O5, chat=(.57, .66), last=280., boxes=((230, 330), (290, 230), (100, 130)))
def b5(): S, z, b = b3(); g = shapely.box(140, 558, 160, 575); return [q for q in S if not shapely.contains_xy(g, *q["p"].T).all()], z, b
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__" and sys.argv[1] != "look": [go(n) for n in sys.argv[1:]]
