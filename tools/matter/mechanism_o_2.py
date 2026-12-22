"""Second probes: what a fit can be."""
from mechanism_o_lib import *
from mechanism_o_1 import cutline
KS = ["scarf", "dove", "lap", "tee", "hook", "puzzle", "bevel"]
def part(r, rect, g, off, depth, gap, o, kinds=KS):
    x0, y0, x1, y1 = rect; W, H = x1 - x0, y1 - y0
    if depth == 0 or max(W, H) < 26 or g.is_empty: o.append((g, off)); return
    hz = W > H * r.uniform(.75, 1.3); L, w = (W, H) if hz else (H, W); k = r.choice(kinds); f = r.uniform(.33, .67)
    c = np.array(cutline(r, k, min(w, L * .55))); s = w / min(w, L * .55); c[0, 1] *= s * 3; c[-1, 1] *= s * 3
    if r.random() < .5: c[:, 0] *= -1; 
    P = Polygon(np.r_[[(-999, c[0, 1])], c, [(-999, c[-1, 1])]]).buffer(0); cx = x0 + W * f if hz else (x0 + x1) / 2; cy = (y0 + y1) / 2 if hz else y0 + H * f
    if not hz: P = Polygon(np.array(P.exterior.coords)[:, ::-1])
    P = af.translate(P, cx, cy); d = V(1, 0) if hz else V(0, 1); q = gap * r.choice([.12, .4, 1, 1.6])
    a = (x0, y0, cx, y1) if hz else (x0, y0, x1, cy); b = (cx, y0, x1, y1) if hz else (x0, cy, x1, y1)
    part(r, a, g.intersection(P), off - d * q / 2, depth - 1, gap * .8, o, kinds); part(r, b, g.difference(P), off + d * q / 2, depth - 1, gap * .8, o, kinds)
def b01(seed=1, name="o-b01-block-parted", depth=4, solid=False, W=190, H=120, gap=11):
    """A block cut by joints both ways, then every seam opened by its own amount."""
    r = np.random.default_rng(seed); s = Sheet(seed); o = []; x, y = 150 - W / 2, 109 - H / 2
    part(r, (x, y, x + W, y + H), box(x, y, x + W, y + H), V(0, 0), depth, gap, o)
    for i, (g, t) in enumerate(o):
        for q in polys(g):
            if q.area > 2: s.part(af.translate(q, *t), i, solid=solid)
    s.save(name, seed=seed)
def b02(seed=2):
    """One joint, too close to see what it joins."""
    r = np.random.default_rng(seed); s = Sheet(seed, .6); w = 150
    c = np.array(cutline(r, "hook", w)); c[0, 1], c[-1, 1] = -400, 400; P = Polygon(np.r_[[(-900, -400)], c, [(-900, 400)]]).buffer(0); Q = box(-900, -400, 900, 400).difference(P)
    s.part(af.translate(af.rotate(ease(P, 3), 16, origin=(0, 0)), 140, 112), 0, .4); s.part(af.translate(af.rotate(ease(Q, 3), 19, origin=(0, 0)), 149, 110), 0, .4); s.save("o-b02-one-joint")
def b05(seed=5):
    """A rod breaks. A sleeve. The sleeve splits. A clamp. Everything in the same place."""
    r = np.random.default_rng(seed); s = Sheet(seed); y = 109; w = 5.
    j = lambda x, w: [(x + r.normal(0, w * .16), y + h * w / 2) for h in np.linspace(1, -1, 6)]
    e = j(148, w); s.part(Polygon([(12, y - w / 2), (12, y + w / 2)] + e), 0, hid="thin"); s.part(Polygon([(288, y - w / 2), (288, y + w / 2)] + [(a + 3, b + .5) for a, b in e]), 0, hid="thin")
    L = 44.; x = 150.; z = 1
    for i in range(7):
        w += r.uniform(3, 7); x = 150 + r.normal(0, 7); a, b = x - L / 2, x + L / 2; m = r.uniform(a + L * .3, b - L * .3); q = j(m, w)
        dy = r.normal(0, .7)
        s.part(Polygon([(a, y - w / 2), (a, y + w / 2)] + q), z, hid="thin"); s.part(af.rotate(Polygon([(b, y - w / 2), (b, y + w / 2)] + [(u + 1.2, v + .6) for u, v in q]), r.normal(0, 1)), z, hid="thin")
        z += 1; L *= r.choice([.55, .8, 1.35, 1.7]); L = np.clip(L, 14, 150)
    s.save("o-b05-same-place")
def b06(seed=6):
    """Drawn apart along an axis that turns a corner; each boss is the bore of the next."""
    r = np.random.default_rng(seed); s = Sheet(seed); p = V(30, 60); d = 0.12; bore = 3.; path = [p.copy()]
    for i in range(11):
        boss = r.uniform(3, 11); R = max(boss, bore) + r.uniform(3, 22); l1, l2, l3 = r.uniform(2, 9), r.uniform(1.5, 14), r.uniform(4, 12)
        g, sh, L = turned([(l1, bore + r.uniform(1.5, 4)), (l2, R), (l3, boss)]); u = rotv((1, 0), d)
        if p[0] + L > 268 or p[0] < 10: break
        s.part(place(g, p, d), i)
        for x, q in sh: s.line(np.array([p + rotv((x, -q), d), p + rotv((x, q), d)]), i, .3)
        for sg in (1, -1): s.line(np.array([p + rotv((0, sg * bore), d), p + rotv((l1 + l2 * .9, sg * bore), d)]), i, .2); s.st[-1] = (s.st[-1][0], -99, .22, "dash", None)
        p = p + u * (L + r.uniform(3, 12)); path.append(p.copy()); bore = boss + .5
        if r.random() < .45:
            k = r.choice([-1, 1]) * r.uniform(.3, .9) if d < .5 else -r.uniform(.4, .9); s.centre(p - u * 6, p + u * 10); p = p + u * 10; d += k
    for a, b in zip(path[:-1], path[1:]): s.centre(a, b, z=-1)
    s.save("o-b06-turned-corner")
def b07(seed=7):
    """An interference fit: two parts that are both in the same place."""
    r = np.random.default_rng(seed); s = Sheet(seed)
    A, _, L = turned([(60, 14), (18, 40), (50, 26), (8, 34)]); B = box(0, -58, 96, 58).difference(box(-1, -22, 74, 22))
    A, B = place(A, (44, 109), 0), place(B, (118, 109), .05); s.part(A, 0, solid=False); s.part(B, 0, solid=False)
    s.part(A.intersection(B).buffer(-1.2, join_style=2), 1, .25, solid=False); s.part(A.intersection(B).buffer(-2.4, join_style=2), 1, .25, solid=False); s.save("o-b07-both-there")
def b08(seed=8):
    """Four jaws closed on something that has been taken out."""
    r = np.random.default_rng(seed); s = Sheet(seed); from scipy.interpolate import CubicSpline
    t = np.linspace(0, 2 * pi, 10); rad = r.uniform(18, 62, 10); rad[-1] = rad[0]; f = CubicSpline(t, rad, bc_type="periodic"); u = np.linspace(0, 2 * pi, 300); H = Polygon(np.c_[150 + 1.35 * f(u) * np.cos(u), 109 + f(u) * np.sin(u)]).buffer(0)
    B = box(48, 27, 252, 191).difference(H); c = V(152, 105)
    for i, (x, y) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        q = box(*sorted((c[0], c[0] + 300 * x)), 0, 0) if 0 else box(min(c[0], c[0] + 300 * x), min(c[1], c[1] + 300 * y), max(c[0], c[0] + 300 * x), max(c[1], c[1] + 300 * y))
        g = B.intersection(q); g = max(polys(g), key=lambda p: p.area); h = [c + V(x * 74, y * 58)]
        g = g.difference(disc(h[0], 7)); s.part(af.translate(g, x * 2.2, y * 2.2), i)
        s.part(disc(h[0] + V(x, y) * 2.2, 11), -1, .25)
    s.save("o-b08-jaws")
def b10(seed=10):
    """Sleeves pushed out of sleeves, thin and very long, none quite straight."""
    r = np.random.default_rng(seed); s = Sheet(seed); x = 10; w = 27.; y = 112.; a = -.02; z = 20
    while w > 1.5 and x < 285:
        L = r.uniform(24, 70); u = rotv((1, 0), a); p = V(x, y); lip = r.uniform(2, 6); 
        s.part(bar(p, p + u * L, w), z); s.part(bar(p + u * (L - lip), p + u * L, w + 2.4), z + .5)
        w2 = w - r.uniform(1.6, 5.5); b = p + u * (L - r.uniform(8, 30)); s.part(bar(b, p + u * L, w2), z - 9, .22, solid=False); s.st[-4:] = [(e, -50, .22, "dash", c) for e, _, _, _, c in s.st[-4:]]
        x, y = p + u * L; w = w2; z -= 1; a += r.normal(0, .018)
    s.save("o-b10-drawn-out")
if __name__ == "__main__":
    for f in sys.argv[1:]: globals()[f]()
