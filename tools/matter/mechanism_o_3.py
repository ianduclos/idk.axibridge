"""Third probes: the fit and its error, in other stock."""
from mechanism_o_lib import *
from mechanism_o_1 import cutline
from mechanism_o_2 import part, KS
def cutters(r, xs, ks, w):
    o = []
    for x, k in zip(xs, ks):
        c = np.array(cutline(r, k, w)); c[:, 0] *= r.choice([-1, 1]); o.append(c + [x, 0])
    return o
def pieces(r, L, w, xs, ks):
    rest = box(0, -w / 2, L, w / 2); P = []
    for c in cutters(r, xs, ks, w):
        l = Polygon(np.r_[[(-99, c[0, 1])], c, [(-99, c[-1, 1])]]).buffer(0); P.append(rest.intersection(l)); rest = rest.difference(l)
    return P + [rest]
def c01(seed=1):
    """A ring parted by joints and let go."""
    r = np.random.default_rng(seed); s = Sheet(seed); n = 7; R0, w = 62, 27; xs = np.sort((np.arange(n) + r.uniform(-.22, .22, n)) / n); L = 2 * pi * R0
    ks = r.choice(KS, n)
    def bend(p):  # local (x along, y across) -> ring
        p = np.asarray(p); a = p[:, 0] / R0; q = R0 + p[:, 1]; return np.c_[q * np.cos(a), q * np.sin(a)]
    cs = cutters(r, xs * L, ks, w); 
    for i in range(n):
        a, b = cs[i], cs[(i + 1) % n] + ([L, 0] if i == n - 1 else [0, 0]); t = np.linspace(0, 1, 60)[:, None]
        q = np.r_[a, a[-1] + (b[-1] - a[-1]) * t[1:-1], b[::-1], b[0] + (a[0] - b[0]) * t[1:-1]]; q = np.concatenate([np.linspace(u, v, 12, endpoint=False) for u, v in zip(q, np.roll(q, -1, 0))])
        m = (a[:, 0].mean() + b[:, 0].mean()) / 2 / R0; e = r.choice([1.2, 3, 8, 13]); g = Polygon(bend(q)).buffer(0)
        s.part(af.translate(af.rotate(g, r.normal(0, 1.6)), 150 + e * np.cos(m), 109 + e * np.sin(m)), 0, solid=False)
    s.save("o-c01-ring-let-go")
def c02(seed=2, name="o-c02-curl", n=9, w=15, L=430, bend=.55, start=(38, 178), a0=-.35):
    """A bar parted eight times; each joint gives a little, the same way, until it nearly meets itself."""
    r = np.random.default_rng(seed); s = Sheet(seed); xs = np.linspace(0, L, n + 1)[1:-1] + r.uniform(-9, 9, n - 1); P = pieces(r, L, w, xs, r.choice(KS, n - 1)); a = a0; o = V(*start); px = 0
    for i, g in enumerate(P):
        s.part(place(af.translate(g, -px, 0), o, a), i, solid=False)
        if i < n - 1: o = o + rotv((xs[i] - px + r.uniform(.3, 4), 0), a); px = xs[i]; a -= bend * r.uniform(.5, 1.5)
    s.save(name, seed=seed)
def c03(seed=4):
    """The same block, never pulled apart: each piece only turned a little where it sits."""
    r = np.random.default_rng(seed); s = Sheet(seed); o = []; part(r, (45, 40, 255, 178), box(45, 40, 255, 178), V(0, 0), 4, 0, o)
    for g, _ in o:
        for q in polys(g):
            if q.area > 3: s.part(af.rotate(q, r.normal(0, 3.2), origin=q.centroid), 0, solid=False)
    s.save("o-c03-turned-in-place")
def c04(seed=5):
    """A rod that is all repair."""
    r = np.random.default_rng(seed); s = Sheet(seed); y = 109.; z = 0; brk = list(np.sort(r.uniform(30, 270, 5))); w = 7.
    j = lambda x, w, y: [(x + r.normal(0, w * .18), y + h * w / 2) for h in np.linspace(1, -1, 5)]
    def broken(a, b, w, x, y, z):
        q = j(x, w, y); d = r.normal(0, .5); s.part(Polygon([(a, y - w / 2), (a, y + w / 2)] + q), z, hid="thin"); s.part(Polygon([(b, y - w / 2 + d), (b, y + w / 2 + d)] + [(u + 1, v + d) for u, v in q]), z, hid="thin")
    xs = [8] + brk + [292]; m = [(a + b) / 2 for a, b in zip(xs[:-1], xs[1:])]; ends = [-20] + m[1:-1] + [320]
    for i, x in enumerate(brk):  # one rod broken five times
        a = xs[0] if i == 0 else None
    q = [j(x, w, y) for x in brk]
    for i in range(6):
        l = q[i - 1] if i else [(8, y + w / 2), (8, y - w / 2)]; e = q[i] if i < 5 else [(292, y + w / 2), (292, y - w / 2)]; g = Polygon(l[::-1] + e).buffer(0); s.part(af.translate(g, i * .9 - 2, r.normal(0, .6)), 0, hid="thin")
    for x in brk:
        ww = w; xx = x; l = r.uniform(16, 34); zz = 1
        for k in range(r.integers(1, 6)):
            ww += r.uniform(3, 6); broken(xx - l * r.uniform(.4, .6), xx + l * r.uniform(.4, .6), ww, xx + r.normal(0, 2), y, zz); xx += r.normal(0, 5); l *= r.choice([.6, .8, 1.3, 1.6]); zz += 1
    s.save("o-c04-all-repair")
def c09(seed=9):
    """A splice as long as the sheet, with its wedge not driven home."""
    r = np.random.default_rng(seed); s = Sheet(seed, .5, .1); w = 30; x0, x1 = 52, 248; b = 5; y0, y1 = 94., 124.
    A = Polygon([(-20, y0), (x0, y0), (x0, y0 + b), (141, 107.5), (141, 113), (x1 - 3, y1 - b), (x1, y1), (-20, y1)]); B = Polygon([(320, y1), (x1, y1), (x1, y1 - b), (159, 110.5), (159, 105), (x0 + 3, y0 + b), (x0, y0), (320, y0)])
    s.part(af.translate(A, -2, .8), 0, solid=False); s.part(af.translate(B, 2.2, -.6), 0, solid=False); s.part(Polygon([(145, 78), (155, 78), (153, 121), (147, 121)]), 1, solid=False); s.save("o-c09-long-splice")
def c11(seed=11):
    """Five plates and one hole through them, nearly."""
    r = np.random.default_rng(seed); s = Sheet(seed); c = V(132, 112); R = 23
    for i in range(6):
        W, H = r.uniform(60, 130), r.uniform(50, 110); a = r.normal(0, .3); d = r.normal(0, 3.4, 2); g = box(-W * r.uniform(.3, .8), -H * r.uniform(.4, .7), W * r.uniform(.3, .9), H * r.uniform(.4, .6)).difference(disc((0, 0), R)); s.part(place(g, c + d, a), i, hid=None)
    s.save("o-c11-nearly-in-line")
def linkage(ch, th):
    """A chain of four-bars, each driven by the last. ch: list of (ground pivot, rocker length, coupler length, side)."""
    pass
def c06(seed=6):
    """A row of four-bars, each rocker driving the next; hubs, bars over and under; at one instant."""
    r = np.random.default_rng(seed); s = Sheet(seed); G = [V(34, 150)]; p = G[0] + rotv((26, 0), -1.1); bars = [(G[0], p, 9)]; hub = [(G[0], 12, 4.5, 1), (p, 8, 2.6, 0)]
    cur = p; tries = 0
    while len(G) < 7 and tries < 5000:
        tries += 1; g = V(G[-1][0] + r.uniform(25, 60), r.uniform(50, 180)); lr = r.uniform(18, 62); lc = r.uniform(35, 100); d = g - cur; D = np.hypot(*d)
        if not abs(lr - lc) + 4 < D < lr + lc - 4 or g[0] > 275: continue
        x = (lc**2 - lr**2 + D**2) / 2 / D; h = np.sqrt(lc**2 - x * x); u = unit(d); q = cur + u * x + perp(u) * h * r.choice([-1, 1])
        if not (14 < q[0] < 286 and 14 < q[1] < 204): continue
        bars += [(cur, q, r.choice([5, 7])), (g, q, r.choice([8, 11]))]; hub += [(g, 12, 4.5, 1), (q, 7, 2.4, 0)]; G.append(g)
        l2 = lr * r.uniform(.5, 1.5); a2 = ang(q - g) + r.choice([0, pi, r.uniform(-1.4, 1.4)]); cur = g + rotv((l2, 0), a2)
        if not (14 < cur[0] < 286 and 14 < cur[1] < 204): cur = q
        else: bars.append((g, cur, bars[-1][2])); hub.append((cur, 7, 2.4, 0))
    Z = {}
    for i, (a, b, w) in enumerate(bars):
        ha = max([h[1] for h in hub if np.hypot(*(h[0] - a)) < 1e-6]); hb = max([h[1] for h in hub if np.hypot(*(h[0] - b)) < 1e-6])
        n = perp(unit(b - a)); g = unary_union([Polygon([a + n * w / 2, b + n * w / 2 * .7, b - n * w / 2 * .7, a - n * w / 2]), disc(a, ha), disc(b, hb)]); s.part(fillet(g, 5), i % 3 + i * .01)
    for p, R, q, gr in hub: s.part(disc(p, q), 50, .4); (gr and s.part(disc(p, q * .45), 51, .4))
    s.save("o-c06-driven")
if __name__ == "__main__":
    for f in sys.argv[1:]: globals()[f]()
