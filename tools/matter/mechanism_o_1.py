"""Bare probes, a kind each."""
from mechanism_o_lib import *
def cutline(r, kind, w, k=1.):
    """A joint across a bar of width w: x offsets from bottom to top. Local: x along, y across."""
    h = w / 2; H = h * 1.02
    if kind == "scarf": s = w * r.uniform(1.5, 3.5); b = w * .16; return [(-s, -H), (-s, -h + b), (-w*.12, -w*.09), (w * .12, w * .09), (s, h - b), (s, H)]
    if kind == "dove": a, b, c = w * .2, w * .33, w * r.uniform(.4, .8); return [(0, -H), (0, -a), (c, -b), (c, b), (0, a), (0, H)]
    if kind == "lap": s = w * r.uniform(.5, 1.6); return [(-s, -H), (-s, 0), (s, 0), (s, H)]
    if kind == "tee": s, a, b, c = w * .7, w * .12, w * .32, w * .3; return [(0, -H), (0, -a), (s, -a), (s, -b), (s + c, -b), (s + c, b), (s, b), (s, a), (0, a), (0, H)]
    if kind == "hook": s = w * .8; q = w * .13; return [(-s, -H), (-s, -q), (0, -q), (0, q), (-q * 1.5, q), (-q*1.5, q*2.2), (s, q*2.2), (s, H)]
    if kind == "puzzle":
        t = np.linspace(-pi * .80, pi * .80, 40); R = w * .24; c = w * .3; return [(0, -H)] + [(c + R * np.cos(a), R * np.sin(a)) for a in t] + [(0, H)]
    if kind == "bevel": s = w * r.uniform(-1.5, 1.5); return [(-s, -H), (s, H)]
def a01(seed=1):
    """One bar, parted by joints, drawn apart by a little less each time."""
    r = np.random.default_rng(seed); s = Sheet(seed); w = 26; L = 200; ks = ["dove", "hook", "scarf", "puzzle", "tee"]; r.shuffle(ks)
    xs = np.linspace(0, L, len(ks) + 2)[1:-1]; x0 = -400; gaps = [14, 9, 5, 2.4, .9]; off = 0; B = box(0, -w / 2, L, w / 2)
    P = []; rest = B
    for x, k in zip(xs, ks):
        c = [(x + a, b) for a, b in cutline(r, k, w)]; left = Polygon([(-50, -w * .51)] + c + [(-50, w * .51)]).buffer(0)
        P.append(rest.intersection(left)); rest = rest.difference(left)
    P.append(rest); x = 32
    for p, g in zip(P, gaps + [0]): s.part(af.translate(p, x, 109), 0); x += g
    s.save("o-a01-bar-parted")
def a02(seed=2):
    """One pin in one hole that is too large: every place the arm can hang."""
    s = Sheet(seed); c = V(96, 96); R = 17; rp = 10; k = R - rp
    s.part(disc(c, R), 5, .4, solid=False); s.part(rnd(box(36, 36, 156, 156), 9), -5, .4, solid=False)
    for i, a in enumerate(np.linspace(0, 2 * pi, 7)[:-1]):
        q = c + k * V(np.cos(a), np.sin(a)); e = q + rotv((168, 34), .10 * np.sin(a) )
        s.part(disc(q, rp), 0, .25, solid=False); s.part(slot(q, e, 30).difference(disc(e, 6)), 0, .25, solid=False)
    s.save("o-a02-play")
def a03(seed=3):
    """Sleeves in sleeves, cut on the axis. No hatching: each wall is only its two lines."""
    r = np.random.default_rng(seed); s = Sheet(seed); y = 109; x0, x1 = 40, 200; ri = 3.
    for i in range(8):
        t = r.uniform(1.6, 6); g = .7 if i % 2 else r.uniform(.5, 3); ri += g; fl = r.uniform(0, 7) if r.random() < .5 else 0; ft = r.uniform(3, 8)
        a = Polygon([(x0, ri), (x1, ri), (x1, ri + t), (x0 + ft, ri + t), (x0 + ft, ri + t + fl), (x0, ri + t + fl)])
        for sg in (1, -1): s.part(af.translate(af.scale(a, 1, sg, origin=(0, 0)), 0, y), i)
        s.line([(x1, y - ri - t), (x1, y + ri + t)], -1, .25); ri += t; x0 += r.uniform(-14, 22); x1 += r.uniform(-34, 30)
    s.part(box(24, y - 2.6, 282, y + 2.6), 9); s.centre((14, y), (288, y)); s.save("o-a03-sleeves")
def a06(seed=6):
    """A rod in a clamp; the clamp has a screw; the screw needs a clamp."""
    s = Sheet(seed); z = 0; a, b, w = V(20, 150), V(280, 128), 15.; r = np.random.default_rng(seed)
    for i in range(7):
        u = unit(b - a); n = perp(u); f = r.uniform(.38, .62); m = a + (b - a) * f; L = np.hypot(*(b - a)); sg = 1 if i % 2 else -1
        s.part(bar(a, b, w), z); jaw = w * 1.5
        for q in (1, -1): s.part(bar(m - u * jaw * .6 + n * q * (w * .5 + w * .26), m + u * jaw * .6 + n * q * (w * .5 + w * .26), w * .5), z + 1)
        w2 = w * .42; na = m + n * sg * -(w * 1.5); nb = m + n * sg * L * .42
        z += 2; a, b, w = na + u * 0, nb, w2 * 1.35
    s.part(bar(a, b, w), z); s.save("o-a06-clamp-clamped")
def a09(seed=9):
    """Bars laid across each other; wherever two cross, a pin. So nothing can move."""
    r = np.random.default_rng(seed); s = Sheet(seed); B = []
    for i in range(7):
        c = V(150, 109) + r.normal(0, 26, 2); t = r.uniform(0, pi); l = r.uniform(60, 125); u = V(np.cos(t), np.sin(t)); B.append((c - u * l, c + u * l, r.choice([7, 10, 14])))
    pins = []
    for i in range(7):
        for j in range(i):
            g = LineString(B[i][:2]).intersection(LineString(B[j][:2]))
            if not g.is_empty: pins.append((V(g.x, g.y), i, j))
    for i, (a, b, w) in enumerate(B): s.part(slot(a, b, w), i, .4)
    for p, i, j in pins:
        q = min(B[i][2], B[j][2]) * .22; s.part(disc(p, q), 20, .4); s.part(disc(p, q * .3), 21, .25)
    s.save("o-a09-pinned")
def a07(seed=7):
    """The broken view, obeyed: a rod far too long for the page, nothing drawn but where it is left out."""
    r = np.random.default_rng(seed); s = Sheet(seed); y = 30
    for row in range(5):
        x = 24; w = 17
        while x < 262:
            l = r.uniform(10, 60); e = min(x + l, 276); t = np.linspace(-1, 1, 30)
            j = lambda x, sg: np.c_[x + sg * 2.6 * np.sin(t * pi), y + t * w / 2]
            s.line([(x, y - w / 2), (e, y - w / 2)], 0, .4); s.line([(x, y + w / 2), (e, y + w / 2)], 0, .4)
            s.st.append((j(e, 1), 0, .25, None, None)); s.st.append((j(x, 1), 0, .25, None, None)); x = e + 4
        y += 39.5
    s.save("o-a07-left-out")
def a10(seed=10):
    """A block hollowed to hold things that are not there."""
    r = np.random.default_rng(seed); s = Sheet(seed); B = box(30, 30, 270, 188); C = []
    for i in range(400):
        k = r.integers(4); c = r.uniform((45, 45), (255, 173)); a = r.choice([0, pi / 2, pi / 6, -pi / 6]); l = r.uniform(20, 80); w = r.uniform(3, 14)
        prof = [(l * f, w * q) for f, q in zip(r.dirichlet([2] * 4), r.choice([.4, .7, 1, 1.3], 4))]
        g, _, L = turned(prof); g = place(af.translate(g, -L / 2, 0), c, a)
        if g.is_valid and B.buffer(-5).contains(g) and all(g.distance(q) > 3 for q in C): C.append(g)
    s.part(B, 0, .4, solid=False)
    for g in C: s.part(g, 0, .4, solid=False)
    s.save("o-a10-hollowed")
def a05(seed=5):
    """Centre lines only. The parts were not drawn."""
    r = np.random.default_rng(seed); s = Sheet(seed); 
    s.centre((20, 120), (280, 96)); u = unit(V(260, -24)); n = perp(u)
    for t, l, q in zip(np.sort(r.uniform(20, 250, 9)), r.uniform(4, 60, 9), r.uniform(-20, 20, 9)):
        c = V(20, 120) + u * t; s.centre(c - n * l, c + n * l)
        if r.random() < .6:
            R = r.uniform(5, 26); d = c + n * (l * .6)
            for e in dash(np.array(disc(d, R).exterior.coords), pat=CENTRE): s.st.append((e, 9, .18, "raw", None))
            s.cross(d, R + 4, ang(u))
    s.save("o-a05-centres")
if __name__ == "__main__":
    for f in sys.argv[1:]: globals()[f]()
