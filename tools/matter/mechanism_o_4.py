from mechanism_o_lib import *
from mechanism_o_1 import cutline
from mechanism_o_2 import part, KS
from mechanism_o_3 import pieces, cutters
def d02(seed=3):
    """The block is parted and moved. The rod that went through it has not been told."""
    r = np.random.default_rng(seed); s = Sheet(seed); o = []; part(r, (62, 44, 238, 174), box(62, 44, 238, 174), V(0, 0), 3, 16, o)
    a, b = V(14, 128), V(288, 84); R = bar(a, b, 7); u = unit(b - a)
    for g, t in o:
        g = g.difference(R.buffer(1.1, join_style=2))
        for q in polys(g):
            if q.area > 3: s.part(af.translate(q, *t), 0, solid=False)
    s.part(R, 5, .4, solid=False); s.save("o-d02-rod-not-told")
def frame_(r, s, x0, y0, x1, y1, w, e, solid=False):
    """Four bars, a joint at each corner."""
    c = [V(x0, y0), V(x1, y0), V(x1, y1), V(x0, y1)]
    for i in range(4):
        a, b = c[i], c[(i + 1) % 4]; L = np.hypot(*(b - a)); g = box(-w / 2, -w / 2, L + w / 2, w / 2)
        k = [0, 1, 0, 1][i]
        def tongue(x, d): return box(min(x, x + d * w), -w * .17, max(x, x + d * w), w * .17)
        if k == 0: g = box(w / 2, -w / 2, L - w / 2, w / 2).union(tongue(w / 2 + .01, -r.choice([.55, 1, 1.35]))).union(tongue(L - w / 2 - .01, r.choice([.55, 1, 1.35])))
        s.part(place(g, a + r.normal(0, e, 2), ang(b - a) + r.normal(0, e * .006)), i, solid=solid)
def d06(seed=2):
    """A frame of four bars that does not close, and holds nothing."""
    r = np.random.default_rng(seed); s = Sheet(seed); frame_(r, s, 62, 40, 240, 176, 20, 3.); s.save("o-d06-frame")
def d06b(seed=5):
    r = np.random.default_rng(seed); s = Sheet(seed); x0, y0, x1, y1 = 34, 24, 268, 194; w = 13
    for i in range(6): frame_(r, s, x0, y0, x1, y1, w, 1.3); d = w + r.uniform(.8, 7); x0 += d; y0 += d; x1 -= d + (r.random() < .4) * 20; y1 -= d; w = max(3, w * r.uniform(.6, 1.15));
    s.save("o-d06b-frames-in-frames")
def d08(seed=4):
    """Every joint was cut to fit. The bar was put together in the wrong order."""
    r = np.random.default_rng(seed); s = Sheet(seed)
    for row, y in enumerate((109,)):
        w = 28; n = 7; L = 210; xs = np.linspace(0, L, n + 1)[1:-1]; P = pieces(r, L, w, xs, r.permutation(KS)[:n - 1]); e = np.r_[0, xs, L]; p = r.permutation(n); x = 34
        for i in p: g = P[i]; g = af.rotate(g, r.choice([0, 180]), origin=((e[i] + e[i + 1]) / 2, 0)); s.part(af.translate(g, x - e[i], y), 0, solid=False); x += e[i + 1] - e[i] + 4
    s.save("o-d08-wrong-order")
def d10(seed=12):
    """Everything is measured: each corner sent out to the two margins. No figures."""
    r = np.random.default_rng(seed); s = Sheet(seed); o = []; part(r, (90, 70, 250, 178), box(90, 70, 250, 178), V(0, 0), 3, 13, o, ["dove", "tee", "hook", "lap", "scarf"]); X = []; Y = []
    for g, t in o:
        for q in polys(g):
            if q.area > 3:
                q = af.translate(q, *t); s.part(q, 0, .45, solid=False); c = np.array(q.exterior.coords); X += [tuple(p) for p in c]; Y += [tuple(p) for p in c]
    def thin(P, k, near):
        o = {}
        for p in P:
            z = round(p[k], 1)
            if z not in o or p[1 - k] < o[z][1 - k]: o[z] = p
        return [o[z] for z in sorted(o)]
    for p in thin(X, 0, 1): s.line([(p[0], p[1] - 1.5), (p[0], 26)], -5, .15)
    for p in thin(Y, 1, 0): s.line([(p[0] - 1.5, p[1]), (30, p[1])], -5, .15)
    s.line([(66, 30), (276, 30)], 0, .2); s.line([(34, 50), (34, 200)], 0, .2); s.save("o-d10-measured")
def d11(seed=6):
    """A disc, parted, and each piece turned with the wheel it came from."""
    r = np.random.default_rng(seed); s = Sheet(seed); o = []; part(r, (60, 19, 240, 199), disc((150, 109), 88).difference(disc((150, 109), 15)), V(0, 0), 3, 0, o)
    for g, _ in o:
        t = r.choice([-1, 1]) * r.uniform(.5, 7)
        for q in polys(g):
            if q.area > 3: s.part(af.rotate(q, t, origin=(150, 109)), 0, solid=False)
    s.save("o-d11-disc")
def d12(seed=8):
    """Too close: five joints of something that goes on past every edge."""
    r = np.random.default_rng(seed); s = Sheet(seed, .6, .1); o = []; part(r, (-60, -60, 360, 280), box(-60, -60, 360, 280), V(0, 0), 3, 14, o)
    for g, t in o:
        for q in polys(g): s.part(af.translate(af.rotate(q, r.normal(0, .8), origin=(150, 109)), *t), 0, solid=False)
    s.save("o-d12-too-close")
def d13(seed=3):
    """Three frames hinged at one corner each; pins too small for their holes."""
    r = np.random.default_rng(seed); s = Sheet(seed); p = V(40, 60); a = .2
    for i in range(5):
        L = r.uniform(60, 95); w = r.uniform(16, 24); g = slot((0, 0), (L, 0), w).difference(disc((0, 0), w * .30)).difference(disc((L, 0), w * .30)); s.part(place(g, p, a), i % 2, .4); q = p + rotv((L, 0), a)
        t = r.uniform(0, 6.3); s.part(disc(q + V(np.cos(t), np.sin(t)) * w * .1, w * .2), 5, .4); p = q + V(np.cos(t), np.sin(t)) * w * .2; a += r.choice([-1, 1]) * r.uniform(.7, 1.6)
        if not 40 < (p + rotv((78, 0), a))[1] < 180: a = -a
        if not 40 < (p + rotv((78, 0), a))[0] < 270: a = pi - a
    s.save("o-d13-slack-chain")
if __name__ == "__main__":
    for f in sys.argv[1:]: globals()[f]()
