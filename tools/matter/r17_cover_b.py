"""Round 17, cover, second stretch: sheets of paper on top of each other, made with transparent ink only.
    layers, top first: dict(g=where the sheet is, things=[(area, colour, angle, pitch, pen)], paper=(colour, angle, pitch, pen) or None, lip=white rim area)
"""
from r17_cover_lib import *
from r14_lib import crop, save
def rough(n, step, seed, scales=((30, 1.), (8, .5), (2, .3), (.8, .16))):
    r = np.random.default_rng(seed); return sum(a * (lambda g: g / g.std())(gaussian_filter1d(r.normal(size=n), max(.5, s / step))) for s, a in scales)
def tear(pts, amp=2., seed=0, step=.4):
    "A path that runs straight for a while, gives, and runs on: a torn edge."
    p = res(A(pts, float), step); p = silk(p, 2.5, step); n = np.gradient(p, axis=0); n = np.c_[-n[:, 1], n[:, 0]] / np.maximum(1e-9, np.hypot(*n.T))[:, None]; n = gaussian_filter1d(n, 8, axis=0); return p + n * (amp * rough(len(p), step, seed))[:, None]
def poly(*parts): return Polygon(np.vstack([A(q, float) for q in parts])).buffer(0)
def fill(g, c, angle, pitch, w, seed=0, loose=0., off=0., dry=0., keepon=None):
    "Rows in an area. loose: how unevenly they end (mm). dry: 0..1, how often a stroke is broken off. keepon(xy)->0..1: chance that a stroke is there at all, read along it."
    if g.is_empty: return []
    r = np.random.default_rng(seed); x0, y0, x1, y1 = g.bounds; S = []
    for s in inside(rows((x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4), pitch, w, c, angle, off), g):
        p = s["p"]; d = p[-1] - p[0]; T_ = np.hypot(*d)
        if T_ < .3: continue
        d /= T_; a, b = (np.abs(r.normal(0, loose, 2)) if loose else (0, 0)); b = T_ - b
        if b - a < .4: continue
        if not dry and keepon is None: S.append({**s, "p": A([p[0] + d * a, p[0] + d * b])}); continue
        x = a
        while x < b - .4:
            n = r.uniform(.4, 1.6) * (22 + 160 * (1 - dry)); e = min(b, x + n)
            if keepon is None or r.random() < keepon(p[0] + d * (x + e) / 2): S.append({**s, "p": A([p[0] + d * x, p[0] + d * e])})
            x = e + w + r.exponential(.8 + 9 * dry)
    return S
def near_edge(g, above, reach): return g.intersection(above.buffer(reach))
