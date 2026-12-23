"The sheet is folded over on itself. The cover is its own back: bare paper, and the dots that came through."
from r17_cover_lib import *
from r17_cover_6 import c as crossing
from r14_lib import crop
def mirror(p, a, u): d = p - a; return a + 2 * np.outer(d @ u, u) - d
def a(cols=("#3E231C", "#F09A4E"), seed=3):
    r = np.random.default_rng(seed); top, bot = 18, 402; f0, f1 = A([418., top]), A([446., bot]); u = (f1 - f0) / np.hypot(*(f1 - f0))
    e = curve([(470, 18), (560, 60), (690, 150), (640, 240), (560, 300), (610, 372), (640, 402)])                          # the loose edge, before folding
    whole = Polygon(np.vstack([[(22, bot), (22, top)], e])).buffer(0); line_ = Polygon([f0, f1, (900, bot), (900, top)]); lies = whole.difference(line_); turned = whole.intersection(line_)
    flap = Polygon(mirror(shapely.get_coordinates(turned.exterior), f0, u)).buffer(0); flap = flap.intersection(rect(12, 12, 582, 408))
    q = curve([(150, -30), (112, 40), (126, 120), (92, 214), (150, 316), (262, 330), (350, 268), (436, 236), (520, 250), (600, 190), (690, 60)]); g = body(q, prof(q, [(0, 8), (.1, 2), (.2, 9), (.3, 34), (.42, 25), (.55, 5), (.66, 40), (.76, 52), (.88, 12), (1, 1)])); q2 = q + [-13, 9]
    core = body(q2, prof(q2, [(0, .3), (.16, .4), (.3, 28), (.42, 20), (.55, 2), (.66, 24), (.76, 44), (.88, 6), (1, .4)])).buffer(0); S = []
    vis = lies.difference(flap.buffer(.5)); R = rows((12, top, 620, bot - top), .95, .7, cols[0]); R2 = rows((12, top, 620, bot - top), .95, .7, cols[1])
    S += inside(R, vis.difference(g)) + inside(R2, lies.difference(flap.buffer(.5)).intersection(core))
    # shadow under the loose edge: a second pass, given up at unequal lengths
    k = 0
    for s in inside(rows((12, top, 620, bot - top), .95, .7, cols[0], off=.47), vis.difference(g)):
        p = s["p"]; p = p[np.argsort(p[:, 0])]; x1 = p[-1, 0]
        if Point(p[-1] + [1.5, 0]).distance(flap) < 1.2 and x1 - p[0, 0] > 3: d = min(x1 - p[0, 0], 3 + 16 * r.random() ** 2.2); S.append(dict(p=A([[x1 - d, p[0, 1]], p[-1]]), w=.7, c=cols[0]))
    # the back: dots along the mirrored rows
    for col, area, dens, ln in ((cols[0], turned.difference(g), .05, .5), (cols[1], turned.intersection(core), .34, 1.4)):
        for s in inside(rows((12, top, 720, bot - top), .95, .3 if col == cols[0] else .5, col), area):
            a0, b0 = s["p"][0], s["p"][-1]; L = np.hypot(*(b0 - a0)); x = r.exponential(ln / dens)
            while x < L - ln:
                p = a0 + (b0 - a0) * x / L; dist = abs((p - f0) @ A([-u[1], u[0]]))
                if r.random() < np.exp(-dist / 70): S.append(dict(p=mirror(A([p, p + (b0 - a0) / L * ln * r.uniform(.6, 1.6)]), f0, u), w=.3 if col == cols[0] else .5, c=col))
                x += ln + r.exponential(ln / dens)
    return crop(S, (12, 12, 570, 396))
if __name__ == "__main__":
    if "keep" in sys.argv: L.save("a02-the-dark-one-goes-behind-row-by-row", crossing(), "Two limbs cross. On the left the dark one is in front, on the right it is behind, and no line says where: every row changes over at its own place.", T)
    if "a" in sys.argv: go("7a", a(), L.A2, [(180, 120, 130, 100), (330, 200, 130, 100)])
    if "keep3" in sys.argv: L_save = __import__("r14_lib").save; L_save("a03-folded-over-its-own-back", a(), "A printed sheet is folded over on itself. What covers it is its own back: bare paper, a few dots that came through, and a shadow.", T)
