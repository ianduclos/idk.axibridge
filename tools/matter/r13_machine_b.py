"Matter r13, machine, B: pictures that exist only in the order of the lines. Opaque paint markers."
from r13_machine_order import *
def straight(W, H, ang, gap, w, col, m=0., jit=0., seed=0):
    "One family of whole lines at an angle, edge to edge."
    r = np.random.default_rng(seed); d = A([np.cos(ang), np.sin(ang)]); n = A([-d[1], d[0]]); c = A([W / 2, H / 2]); R = np.hypot(W, H) / 2; o = []
    for t in np.arange(-R, R, gap):
        a = c + n * t - d * R; q = res([a, a + 2 * R * d], 1.) + n * (r.normal(0, jit) if jit else 0); on = (q[:, 0] > m) & (q[:, 0] < W - m) & (q[:, 1] > m) & (q[:, 1] < H - m)
        if on.sum() > 12: o.append(dict(p=q[on], w=w, col=col))
    return o
def onehot(lab, val=None, K=None):
    K = K or int(lab.max()) + 1; return lambda v: np.eye(K)[v]
def paint(strokes, colours, size=None):
    if size: strokes = bare(strokes, *size)
    return [dict(p=s["p"], pen=s["col"]) for s in strokes], {i: dict(c=c, w=strokes[0]["w"], cover=1., wet=0.) for i, c in enumerate(colours)}
def b01_only_the_order():
    """Four families of whole marker lines, each family one colour. Nothing is decided but which line comes before which. What was asked for: the rooms of a river's line, in four colours."""
    W, H = 600, 440; q = hand("river_oxbow", 5, 6, (30, 20, W - 60, H - 40)); G, n = B.faces(q, W, H, gap=5, step=1., least=150); r = np.random.default_rng(3); m = np.r_[0, r.integers(1, 4, n)]
    L = sum([straight(W, H, a, 4., 4., i, 10) for i, a in enumerate((0, np.pi / 2, np.pi / 4, -np.pi / 4))], []); sc = lambda p: np.eye(4)[m[G.at(p, 0).astype(int)]]
    S, v, top = order(L, sc, W, H, .5); C = [INK, ORANGE, BLUE, "#E8DFC4"]; s, P = paint(S, C, (W, H)); show("b01-only-the-order", s, P, (W, H), b01_only_the_order.__doc__)
def b02_loops():
    """The same, with long loops by one hand, cut into runs, against rows. The colour of each run is free."""
    W, H = 600, 440; q = res(hand("matisse", 8, 11, (14, 14, W - 28, H - 28))[0], 1.); print(len(q)); k = 160; L = [dict(p=q[i:i + k + 1], w=5., col=j % 4) for j, i in enumerate(range(0, len(q) - 20, k))] + straight(W, H, 0, 5, 5., 0, 10)
    Y = lambda p: np.eye(4)[((np.hypot(p[:, 0] - 210, p[:, 1] - 250) < 130).astype(int) + 2 * (np.abs(p[:, 0] - 380 + .3 * p[:, 1]) < 70))]
    S, v, top = order(L, Y, W, H, .5, free=True); s, P = paint(S, [INK, ORANGE, BLUE, "#E8DFC4"], (W, H)); show("b02-loops", s, P, (W, H), b02_loops.__doc__)
def rooms(q, W, H, K, seed, gap=5, step=1.):
    "A label 0..K-1 for each room a drawing closes; the open ground counts as a room too, and neighbours differ where they can."
    G, n = B.faces(q, W, H, gap=gap, step=step, least=60); a = G.a.astype(int); big = nd.maximum_filter(a, 9); nb_ = [set() for _ in range(n + 1)]
    for sh in ((0, 5), (5, 0)):
        x, y = a[:a.shape[0] - sh[0], :a.shape[1] - sh[1]].ravel(), a[sh[0]:, sh[1]:].ravel()
        for i, j in set(zip(x[x != y], y[x != y])): nb_[i].add(j); nb_[j].add(i)
    r = np.random.default_rng(seed); m = np.full(n + 1, -1); size = np.bincount(a.ravel(), minlength=n + 1); use = np.zeros(K)
    for i in np.argsort(-size): ok = [k for k in range(K) if k not in {m[j] for j in nb_[i]}] or list(range(K)); k = min(ok, key=lambda k: use[k] + r.random()); m[i] = k; use[k] += size[i]
    return lambda p: m[G.at(p, 0).astype(int)]
def seen(S, top):
    "Drop the lines nobody will ever see: buried paint is only wasted paint."
    k = set(np.unique(top)); return S, k
def b03_rooms_by_whole_lines():
    """Three families of whole lines, thinner than their spacing, so that the ones below show. Each line keeps one colour from edge to edge and may choose it. Asked for: rooms closed by a tangle. Only order and choice of colour are left to make them with."""
    W, H = 720, 520; q = hand("dance_thrusting", 4, 9, (-20, -20, W + 40, H + 40)); lab = rooms(q, W, H, 4, 1)
    L = straight(W, H, 0, 5, 4., 0, 12) + straight(W, H, np.pi / 2, 5, 4., 1, 12) + straight(W, H, 1.02, 5, 4., 2, 12); S, v, top = order(L, lambda p: np.eye(4)[lab(p)] - .25, W, H, .5, free=True)
    s, P = paint(S, [INK, "#D14D41", "#E8B7C8", "#2F5FA8"], (W, H)); show("b03-rooms-by-whole-lines", s, P, (W, H), b03_rooms_by_whole_lines.__doc__)
def b04_nine_pen_changes():
    """The same request, but a person stands by to change the pens and will do it nine times. Each whole line goes down in the turn that suits it."""
    W, H = 720, 520; q = hand("dance_thrusting", 4, 9, (-20, -20, W + 40, H + 40)); lab = rooms(q, W, H, 4, 1)
    L = straight(W, H, 0, 5, 4., 0, 12) + straight(W, H, np.pi / 2, 5, 4., 1, 12) + straight(W, H, 1.02, 5, 4., 2, 12); S, v, top = turns(L, lambda p: np.eye(4)[lab(p)] - .25, W, H, [2, 0, 1, 3, 2, 0, 1, 3, 2, 0], .5)
    s, P = paint(S, [INK, "#D14D41", "#E8B7C8", "#2F5FA8"], (W, H)); show("b04-nine-pen-changes", s, P, (W, H), b04_nine_pen_changes.__doc__)
def b05_old_drawing_new_queue():
    """An old drawing's own lines, none moved, none cut, drawn with fat opaque markers. Asked for: broad slanted bars. Eight turns of the pen."""
    d = json.loads((B.OUT / "r12/all/b01-same-roads.json").read_text()); W, H = d["size"]; L = [dict(p=A(s["p"], float), w=4., col=0) for s in d["strokes"]]
    f = lambda p: (np.floor((p[:, 0] + .45 * p[:, 1]) / 170).astype(int)) % 4
    S, v, top = turns(L, lambda p: np.eye(4)[f(p)] - .25, W, H, [3, 0, 1, 2, 3, 0, 1, 2], .5); s, P = paint(S, [INK, "#E5A33B", "#B9CDE0", "#C4412F"], (W, H)); show("b05-old-drawing-new-queue", s, P, (W, H), b05_old_drawing_new_queue.__doc__)
def b06_rooms_that_fit():
    """The ruled lines first lie down on a tangle, then are drawn whole, fat and opaque, in nine turns of the pen, asked to colour the rooms of that same tangle."""
    from r13_machine_register import snap
    from r13_machine_c import slipped
    W, H = 860, 620; T_ = [res(p, 1.) for n, s, b in (("marden", 3, (-20, -20, 900, 660)), ("matisse", 9, (30, -20, 800, 660))) for p in hand(n, s, 6, b)]; L = []
    for i, (ang, k) in enumerate(((0., 1.2), (1.15, .5), (2.2, .5))):
        R = [s["p"] for s in straight(W, H, ang, 7., 1., 0, -60.)]; u, _ = snap(T_, R, W, H, lambda q: 0 * q, K=k, reach=9., rounds=12, h=5.); L += [dict(p=p, w=4., col=0) for q in slipped(R, u) for p in cut_(q, W, H, 14)]
    lab = rooms([p for p in T_], W, H, 4, 2, gap=3); C = [INK, "#E9C46A", "#C8553D", "#8FB8C9"]; S, v, top = turns(L, lambda p: np.eye(4)[lab(p)] - .25, W, H, [1, 0, 2, 3, 1, 0, 2, 3, 1, 2], .5)
    s, P = paint(S, C, (W, H)); show("b06-rooms-that-fit", s, P, (W, H), b06_rooms_that_fit.__doc__)
def b07_borrowed_crews():
    """Lines borrowed from the photo helper: two crews that may never stop nor cross their own kind, pulled together by a burnt picture. Here they are fat, opaque and whole, and only their queue is decided, in ten turns, to make lying bars and a disc none of them runs along."""
    W0 = json.loads((B.OUT / "r13-photo/all/n11-told-by-two.json").read_text()); W, H = W0["size"]; q = [A(s["p"], float) for s in W0["strokes"]]; join = {}
    q = [p for p in q if np.ptp(p, axis=0).max() > 60]; L = [dict(p=p, w=2.5, col=0) for p in q]; print(len(L), "of", len(W0["strokes"]))
    f = lambda p: np.where(np.hypot(p[:, 0] - .6 * W, p[:, 1] - .42 * H) < .27 * H, 0, np.where((p[:, 0] * .5 + p[:, 1]) % (H * .5) < H * .2, 1, np.where(p[:, 0] < .3 * W, 2, 3)))
    S, v, top = turns(L, lambda p: np.eye(4)[f(p)] - .2, W, H, [3, 0, 1, 2, 3, 0, 1, 2, 3, 0], .5); s, P = paint(S, [INK, "#E4572E", "#4F7CAC", "#E9DCC0"], (W, H)); show("b07-borrowed-crews", s, P, (W, H), b07_borrowed_crews.__doc__)
def b08_front_and_back():
    """One set of whole lines on clear film, one queue. Left: the front, which belongs to whoever came last. Right: the same film turned over, which belongs to whoever came first. Each side was asked for a different tangle's rooms."""
    W, H = 420, 560; f, g = [rooms(hand(n, s, 8, (-30, -30, W + 60, H + 60)), W, H, 3, s) for n, s in (("dance_thrusting", 6), ("river_oxbow", 3))]
    L = straight(W, H, .35, 5, 3.6, 0, 12) + straight(W, H, 1.9, 5, 3.6, 0, 12) + straight(W, H, 2.75, 5, 3.6, 0, 12) + straight(W, H, 1.2, 5, 3.6, 0, 12)
    S, v = two_sides(L, lambda p: np.eye(3)[f(p)], lambda p: np.eye(3)[g(p)], W, H, [0, 1, 2, 0, 1, 2, 0, 1, 2, 0], .5); C = [INK, "#F2C14E", "#5B8E7D"]; P = {i: dict(c=c, w=3.6, cover=1., wet=0.) for i, c in enumerate(C)}
    st = [dict(p=s["p"], pen=s["col"]) for s in S] + [dict(p=A([2 * W + 20, 0]) + s["p"] * [-1, 1], pen=s["col"]) for s in S[::-1]]; show("b08-front-and-back", st, P, (2 * W + 20, H), b08_front_and_back.__doc__)
def b09_what_whole_lines_can_afford():
    """A photograph of lightning asked of whole lines in eight directions, edge to edge, in three opaque pens, dark blue, brown and paper white. Nothing may stop, so every bright place is paid for all the way across."""
    from r13_photo_lib import photo, lay
    a = photo("lightning-02"); W, H = 660, 440; m = lay(a, W, H, 2.); m = nd.gaussian_filter(m, .7); r_ = np.argsort(np.argsort(m.ravel())).reshape(m.shape) / m.size; G = Grid(r_, W, H); tone = A([1., .5, .06])
    L = sum([straight(W, H, x, 6., 2.2, 0, 10) for x in np.arange(8) * np.pi / 8 + .11], []); f = lambda p: 1 - 2.2 * np.abs(G.at(p)[:, None] - tone[None])
    S, v, top = turns(L, f, W, H, [0, 1, 2, 0, 1, 2, 0, 1, 2, 0, 1, 2], .5, tries=2); s, P = paint(S, ["#F6F1DF", "#C98B5E", "#16202B"], (W, H)); show("b09-what-whole-lines-can-afford", s, P, (W, H), b09_what_whole_lines_can_afford.__doc__)
def b10_shallow_water():
    """Whole lines that lie almost level and cross each other at a few degrees only, as ripples do. Asked for: the darks and lights of a film frame of moving water. Where two directions cross so flatly, the queue can only make tongues. Four pens, twelve turns."""
    from r13_photo_lib import lay
    a = np.asarray(Image.open(B.ROOT / ".local/matter/film/h2o-0374s.png").convert("L"), float) / 255; h, w = a.shape; a = a[int(.04 * h):int(.96 * h), int(.06 * w):int(.94 * w)]; W, H = 860, 600; m = nd.gaussian_filter(lay(a, W, H, 2.), 1.); m = np.argsort(np.argsort(m.ravel())).reshape(m.shape) / m.size; G = Grid(m, W, H); tone = A([.04, .32, .62, .95]); r = np.random.default_rng(3); L = []
    for i, d in enumerate((-9., -4., -1.5, 1.5, 4., 9.)):
        k = r.uniform(.012, .03, 3); z = r.uniform(0, 7, 3)
        for q in ruled_(W, H, np.radians(d), 6.6): y = q[:, 1] + sum(2.2 * np.sin(q[:, 0] * k_ + z_ + q[:, 1] * .013) for k_, z_ in zip(k, z)); L += [dict(p=p, w=3., col=0) for p in cut_(np.c_[q[:, 0], y], W, H, 12) if np.ptp(p[:, 0]) > 40]
    S, v, top = turns(L, lambda p: 1 - 2. * np.abs(G.at(p)[:, None] - tone[None]), W, H, [1, 2, 0, 3, 1, 2, 0, 3, 1, 2, 0, 3], .5, tries=3); s, P = paint(S, ["#14213D", "#D9622B", "#E9A6B3", "#F4EFDD"], (W, H)); show("b10-shallow-water", s, P, (W, H), b10_shallow_water.__doc__)
def ruled_(W, H, ang, gap): return [s["p"] for s in straight(W, H, ang, gap, 1., 0, -60.)]
def cut_(p, W, H, m):
    on = (p[:, 0] > m) & (p[:, 0] < W - m) & (p[:, 1] > m) & (p[:, 1] < H - m); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); return [p[a:b] for a, b in zip(e[::2], e[1::2]) if b - a > 5]
if __name__ == "__main__": run(globals())
