"""Plates that do not fit, and the corrector who has to make sense of them."""
from r13_oehlen_polke_3 import *
def plates(strokes, W, H, nx, ny, lap, slip, turn_, seed=0):
    "The drawing is taken in nx x ny exposures, each a little out of place and turned; plates overlap by `lap` mm, so near a seam things are there twice or not at all."
    r = np.random.default_rng(seed); o = []; w, h = W / nx, H / ny
    for j in range(ny):
        for i in range(nx):
            a = r.normal(0, turn_); d = r.normal(0, slip, 2); c = A([(i + .5) * w, (j + .5) * h]); M = A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
            for s in keep([{**s, "p": res(s["p"], .5)} for s in strokes], lambda p: (np.abs(p[:, 0] - c[0]) < w / 2 + lap / 2) & (np.abs(p[:, 1] - c[1]) < h / 2 + lap / 2), .5): o.append({**s, "p": (s["p"] - c) @ M + c + d})
    return o
def spare(strokes, size, most=4., cell=2.):
    "Leave out strokes that would fall where the paper already has `most` layers."
    a = np.zeros((int(size[1] / cell) + 2, int(size[0] / cell) + 2)); o = []
    for s in strokes:
        i = np.clip((res(s["p"], .5) / cell).astype(int), 0, [a.shape[1] - 1, a.shape[0] - 1])
        if len(i) and a[i[:, 1], i[:, 0]].mean() < most: np.add.at(a, (i[:, 1], i[:, 0]), .5 * s["w"] / cell ** 2); o.append(s)
    print("left out", len(strokes) - len(o)); return o
def n11_he_cannot_see_the_other_side():
    """The cloth of n04, taken in twelve plates with bare paper between them. The corrector carries every cut thread on across the gap, as it was going; he cannot see the other side."""
    s, (W, H), _ = n04_streets(); s = plates(s, W, H, 4, 3, -46, 7, .1, 5); s, _ = correct(s, W, H, [(BLUE, .7)], curl=.012); return clip(s, W, H, 3), (W, H), (120, 90, 210, 150)
def spelled(order, words, ds=1.):
    "A line with the turns of `words`, put in the order of `order`: the sharpest turn of one falls where the other turned most sharply, and so on down the list."
    a, b = res(order, ds), res(words, ds); n = min(len(a), len(b)); a, b = a[np.linspace(0, len(a) - 1, n).astype(int)], b[:n]; k = [nd.gaussian_filter1d(np.diff(np.unwrap(np.arctan2(*np.diff(z, axis=0).T[::-1]))), 2) for z in (a, b)]
    new = np.empty(n - 2); new[np.argsort(k[0])] = np.sort(k[1]); print("same turns, other order:", np.allclose(np.sort(new), np.sort(k[1]))); th = np.r_[0, np.cumsum(new)]; return np.c_[np.cumsum(np.cos(th)), np.cumsum(np.sin(th))] * ds
def h04_spelled():
    """A river's turns sorted by sharpness and spent in the order in which a dancer turned."""
    W, H = 600, 600; s = []
    for k, c in enumerate([INK, RED]):
        a, b = hand("dance_thrusting", 3 + k, 11., (0, 0, 900, 900))[0], hand("river_oxbow", 2 + k, 11., (0, 0, 900, 900))[0]; s += [dict(p=fit([spelled(a, b)], (40, 40, 520, 520))[0], w=1.4, c=c)]
    return s, (W, H)
def h01_plates():
    """A drawing taken in twenty plates that were put together badly. Every line that is cut off at a seam is carried on in red, as it was going, until it meets something."""
    W, H = 720, 560; s = [dict(p=p, w=1.3, c=INK) for k, b in enumerate([(30, 30, 420, 480), (280, 60, 410, 470)]) for p in hand(["matisse", "river_oxbow"][k], 4 + k, 7., b)]; s = plates(s, W, H, 5, 4, 14, 13, .07, 2); s, _ = correct(s, W, H, [(RED, .7), (RED, .7)], curl=.03); return clip(s, W, H, 3), (W, H)
def n12_none_of_them_may_stop():
    """The scattered marks of another drawing in this round, given to the corrector: none of them may stop."""
    d = json.loads((B.OUT / "r13-stats/all/b01-first-said.json").read_text()); W, H = d["size"]; s = [dict(p=A(q["p"]), w=q["w"], c=q["c"]) for q in d["strokes"] if len(q["p"]) > 2]; print(W, H, len(s), "source layers", layers(s, (W, H))); s = spare(s, (W, H)); s, _ = correct(s, W, H, [(BLUE, .5)], curl=.06); return s, (W, H)
def water(lines, y0, H, wave, side=.35, dy=.5, du=.5):
    """A reflection is a copier whose original runs backwards: row Y below the shore y0 looks at height 2*y0 - Y + wave(x, Y). Where the wave is steeper than the view, one height is seen in several rows:
    lines come back as doubles and islands. Same level-curve method as copier()."""
    Y = np.arange(y0, H + dy, dy); o = []
    for p in lines:
        p = res(p, du)
        for a in range(0, max(1, len(p) - 1), 500):
            q = p[a:a + 501]; X = np.repeat(q[:, :1], len(Y), 1); w = wave(X, Y[None]); g = 2 * y0 - q[:, 1:] + w - Y
            for c in measure.find_contours(g, 0.):
                u, v = c.T; yy = y0 + v * dy; o.append(np.c_[np.interp(u, np.arange(len(q)), q[:, 0]) + side * wave(np.interp(u, np.arange(len(q)), q[:, 0]) + 40, yy), yy])
    return link(o, .05)
def n13_form_by_the_water():
    """An empty office form stands at the edge of moving water. Below the shore nothing is new: every row only looks at the same form, at a height the waves decide."""
    from r13_oehlen_polke_1 import form
    W, H, y0 = 600, 760, 300; r = np.random.default_rng(6); q = [p * [W / 500, 1] - [0, 20] for p in form(500, y0 + 40, 9)]; q = [p for p in q if p[:, 1].max() < y0 - 2]
    k = [(r.uniform(-.045, .045), r.uniform(.05, .2), r.uniform(0, 7), r.uniform(.6, 1.)) for _ in range(6)] + [(r.uniform(-.05, .05), r.uniform(.2, .38), r.uniform(0, 7), .35) for _ in range(4)]
    def wave(x, y): d = np.clip((y - y0) / 260, 0, 2.); s_ = 320. / (320. + np.maximum(0, y - y0)); return sum(a * np.sin(kx * x + ky * (y - y0) * s_ + f) for kx, ky, f, a in k) * 21. * d ** .9
    z = [p for p in water(q, y0, 700, wave) if arc(p)[-1] > 1.5]
    return clip([dict(p=p, w=1.2, c=INK) for p in q] + [dict(p=p, w=.7, c=BLUE) for p in z], W, H, 10), (W, H), (200, 420, 200, 150)
if __name__ == "__main__": run(globals())
