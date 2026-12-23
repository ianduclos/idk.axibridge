"""Round 17, the lead: black that comes apart into its colours, like ink in wet paper. python r17_lead_b.py name"""
from r17_lib import *
K, R, B, Y, M, G, C = "#100F0F", "#D14D41", "#205EA6", "#D0A215", "#CE5D97", "#879A39", "#3AA99F"
def threads(n, seed, rough=.5):
    "How well each row carries ink: neighbours alike, a few much better."
    r = np.random.default_rng(seed); g = lambda s: (lambda x: x / x.std())(gaussian_filter1d(r.normal(size=n), s, mode="reflect")); return np.exp(rough * (.75 * g(9) + .45 * g(2) + .35 * g(.6)))
def run(x, y, L, sgn, w, c, r, tail=.55, beat=5.2, head=0.):
    "One stroke of ink running from x for L mm: whole at first, then in shorter and shorter pieces."
    if L < w: return []
    # head: share of the way before this dye shows; it comes in as it goes out, in short pieces that grow
    h = L * head; out = [(h, L * (1 - tail))]; s = out[0][1]
    if h > 3:
        t = h; b = 1.
        while t > h * .45: n = beat * (.25 + .75 * (t / h - .45) / .55) * r.uniform(.7, 1.2); t -= beat * r.uniform(.8, 1.2); out.insert(0, (t, t + n * .7)) if t > 0 else None
    while s < L:
        u = (s - L * (1 - tail)) / (L * tail); b = beat * (1 + .5 * u) * r.uniform(.75, 1.25); on = b * (1 - u) ** 1.15 * .8; s0 = s + b - on; out += [(s0, min(L, s0 + max(on, .12)))] if s0 < L else []; s += b
    # a lift shorter than the nib would close: join it
    z = [list(out[0])]
    for a, e in out[1:]:
        if a - z[-1][1] < w * .9: z[-1][1] = e
        else: z.append([a, e])
    return [dict(p=A([[x + sgn * a, y], [x + sgn * e, y]]), w=w, c=c) for a, e in z]
def bleed(g, pitch, w, dyes, sgn, seed, size, stop=None, feed=.9, power=.75, rough=.5, turn=0.):
    """g: the black shape. Every row that leaves it on the `sgn` side carries the dyes on: reach = mobility * (black behind it) ** power * thread.
    stop: an area the ink can't enter. Rows may lie at an angle (turn)."""
    r = np.random.default_rng(seed); c0, s0 = np.cos(turn), np.sin(turn); Rm = A([[c0, s0], [-s0, c0]]); m = A(size) / 2; rot = lambda q: (q - m) @ Rm.T + m; back = lambda q: (q - m) @ Rm + m
    h = shapely.transform(g, rot); st = shapely.transform(stop, rot) if stop is not None else None; x0, y0, x1, y1 = h.bounds; ys = np.arange(y0 + w / 2, y1, pitch); T = threads(len(ys), seed, rough); out = []
    for y, t in zip(ys, T):
        cut = [q for q in shapely.get_parts(h.intersection(shapely.LineString([(x0 - 1, y), (x1 + 1, y)]))) if q.length > w]; cut.sort(key=lambda q: q.bounds[0])
        for i, q in enumerate(cut):
            a, e = q.bounds[0], q.bounds[2]; x = e if sgn > 0 else a; fuel = (feed * q.length) ** power
            free = 9e9
            nxt = [p.bounds[0] - e for p in cut[i + 1:i + 2]] if sgn > 0 else [a - p.bounds[2] for p in cut[i - 1:i] if i]
            if nxt: free = nxt[0]
            if st is not None:
                l = shapely.LineString([(x + sgn * .3, y), (x + sgn * 900, y)]).intersection(st)
                if not l.is_empty: free = min(free, abs((l.bounds[0] if sgn > 0 else l.bounds[2]) - x))
            for c, mob, dy, hd in dyes: L_ = mob * fuel * t; z = run(x - sgn * w, y + dy, L_, sgn, w, c, r, head=hd); lim = x + sgn * (free - w); out += [dict(q, p=np.c_[np.minimum(q['p'][:, 0], lim) if sgn > 0 else np.maximum(q['p'][:, 0], lim), q['p'][:, 1]]) for q in z if (lim - q['p'][0, 0]) * sgn > w]
    out = [dict(s, p=back(s["p"])) for s in out]; return inside(out, sheet(size, 11))
def chroma():
    "One black form, cut hard on its left. On the right its ink comes apart along the rows: black first, then blue, then rose, then yellow."
    p = silk(A([[470, -40], [330, 40], [215, 70], [150, 150], [205, 235], [300, 262], [292, 330], [205, 372], [150, 470]], float), 42); v = np.interp(np.linspace(0, 1, len(p)), [0, .18, .36, .5, .62, .78, .9, 1], [.25, .12, .95, .5, .06, .7, .25, .5])
    g = body(p, swell(p, 3, 74, v, soft=40, ends=0)).intersection(sheet(m=11)); return solid(g, .7, K, 0., lap=1.0, edge=False) + bleed(g, .7, .5, ((Y, 7.2, .0, 0), (M, 4.6, .0, 0), (B, 2.5, .0, 0), (K, .9, .0, 0)), 1, 5, L.A2)
def chroma2():
    "The same black, whose ink comes apart in bands: blue close by, then rose, then a thin yellow. A hand of bare paper lies in its way; the ink stops there and the hand's far side stays empty."
    p = silk(A([[400, -90], [300, -30], [170, 40], [96, 130], [150, 225], [262, 262], [262, 330], [170, 380], [110, 470], [90, 540]], float), 40); v = np.interp(np.linspace(0, 1, len(p)), [0, .2, .38, .52, .62, .78, .9, 1], [.1, .2, .95, .4, .03, .6, .3, .2])
    g = body(p, swell(p, 2.5, 66, v, soft=45, ends=0)).intersection(sheet(m=11)); q = silk(hand("matisse", 8, 3., (250, -30, 330, 470))[0], 9); h = body(q, swell(q, .5, 13, "bend", soft=22, ends=60)).difference(g.buffer(3))
    return solid(g, .7, K, 0., lap=1.0, edge=False) + bleed(g, .95, .5, ((Y, 5.6, .0, .62), (M, 4.0, .0, .42), (B, 2.5, .0, .1), (K, .55, .0, 0)), 1, 8, L.A2, stop=h, power=.8, rough=.38)
def quiet():
    "Two very large blacks that nearly touch. The left one lets a little blue out, the right one a little rose, a few millimetres only; where the gap is narrow the two reach each other."
    p = silk(hand("dance_thrusting", 8, 3., (60, -84, 470, 560))[0], 26); q = p; gap = body(q, swell(q, 1.1, 30, "bend", soft=60, ends=0)); pg = sheet(m=11); g = pg.difference(gap); f = [x for x in shapely.get_parts(g) if x.area > 300]; print(len(f), [round(x.area) for x in f]); S = []
    for i, x in enumerate(sorted(f, key=lambda x: x.representative_point().x)):
        rest = unary_union([y for y in f if y is not x]); d = ((B, .52, .0, 0), (C, .8, .0, .45)) if i % 2 == 0 else ((M, .5, .0, 0), (Y, .85, .0, .5))
        S += solid(x, .7, K, 0., lap=1.0, edge=False) + [dict(s, p=s["p"]) for sgn in (1,) for s in bleed(x, .95, .5, d, sgn, 20 + i, L.A2, stop=rest.buffer(-.4) if not rest.is_empty else None, feed=.9, power=.62, rough=.3)]
    return S
if __name__ == "__main__":
    for n, f in (("a03-a-hand-in-the-way-of-the-ink", chroma2), ("a04-two-blacks-breathe-into-the-gap", quiet)):
        if not sys.argv[1:] and not (L.OUT / "r17-lead/all" / (n + ".jpg")).exists(): L.save(n, f(), " ".join(f.__doc__.split()), "r17-lead")
    for n in sys.argv[1:]: print(show(n, globals()[n](), "r17-lead", boxes=[(240, 90, 130, 88), (330, 250, 130, 88)]))
