"A plain cover torn open. The rip keeps the white of the paper on one side; what lies below goes on under the cover as a second pass."
from r17_cover_lib import *
from r14_lib import crop
from r17_cover_6 import combed
def rough(n, step, seed, scales=((26, 1.), (7, .5), (2, .28), (.8, .14))):
    r = np.random.default_rng(seed); return sum(a * (lambda g: g / g.std())(gaussian_filter1d(r.normal(size=n), max(.5, s / step))) for s, a in scales)
def push(q, d): n = np.gradient(gaussian_filter1d(q, 10, axis=0), axis=0); n = np.c_[-n[:, 1], n[:, 0]] / np.hypot(*n.T)[:, None]; return q + n * d[:, None]
def black(q, r, g, c):
    "The old drawing: strokes along it, sure of its outer side; on the inner one the brush ran dry, stroke by stroke."
    g = g.buffer(-.5); S = []; R = np.random.default_rng(2); s = along(q)
    for k, p in combed(q, r, r, .94, (0, 0), 4):
        t = np.clip((k * .94 / r.max() + .75) / 1.1, 0, 1)                       # 0 at one flank .. 1 at the other
        for m in shapely.get_parts(LineString(p).intersection(g)):
            if m.length < 3: continue
            z = res(shapely.get_coordinates(m), .5); L = along(z)[-1]; x = 0.
            if t > .92: S.append(line(z, 1., c)); continue
            while x < L:                                                        # long strokes, lifts that grow towards the dry side
                d = R.uniform(.5, 1.5) * (14 + 260 * t ** 2); e = min(L, x + d); i, j = int(x / .5), int(e / .5)
                if j - i > 3: S.append(line(z[i:j], 1., c))
                x = e + 1.2 + R.exponential(26 * (1 - t) ** 2.6 + .05)
    return S
def a(cols=("#D64A32", "#F4C4B4", "#1B1512"), seed=8):
    r = np.random.default_rng(seed); F = rect(16, 16, 404, 578); C, P, B = cols
    l = curve([(352, -10), (322, 70), (262, 140), (236, 236), (166, 310), (128, 410), (62, 500), (34, 610)]); rr = curve([(358, -10), (340, 70), (330, 150), (346, 236), (296, 330), (312, 420), (262, 510), (276, 610)])
    ul = along(l) / along(l)[-1]; ur = along(rr) / along(rr)[-1]; l = push(l, 1.6 * rough(len(l), .4, 1) * np.minimum(1, ul * 20)); rr = push(rr, 1.1 * rough(len(rr), .4, 2) * np.minimum(1, ur * 20))
    hole = Polygon(np.vstack([l, rr[::-1]])).buffer(0)
    lip = np.interp(ul, [0, .08, .22, .4, .52, .7, .84, 1], [.4, 3, 17, 5, 24, 9, 30, 12]) + 2.4 * rough(len(l), .4, 3) * np.minimum(1, ul * 8); lip = np.maximum(lip, .8)
    l2 = push(l, lip); rr2 = push(rr, -np.maximum(.9, 1.3 + .8 * rough(len(rr), .4, 4)))
    bare = unary_union([hole.buffer(.6), Polygon(np.vstack([l2, l[::-1]])).buffer(0), Polygon(np.vstack([rr, rr2[::-1]])).buffer(0)]); bare = max(shapely.get_parts(bare), key=lambda g: g.area); cover = F.difference(bare); S = []
    q = curve([(-60, 330), (60, 262), (170, 300), (236, 410), (330, 450), (392, 330), (360, 200), (420, 80), (500, 60)]); K = [(0, 20), (.16, 10), (.33, 40), (.47, 62), (.6, 22), (.72, 5), (.86, 26), (1, 10)]; limb = body(q, prof(q, K))
    for s in inside(rows((10, 10, 400, 574), .95, .7, C, np.pi / 2), cover):                 # fibres: the ends at the rip are uneven by a hair
        p = s["p"]; d = p[1] - p[0]; L = np.hypot(*d); e = [abs(r.normal(0, 1.1)) if 18 < z[1] < 576 else 0 for z in (p[0], p[-1])]
        if L > sum(e) + 1: S.append({**s, "p": A([p[0] + d / L * e[0], p[-1] - d / L * e[1]])})
    for s in inside(rows((10, 10, 400, 574), .95, .7, C, np.pi / 2, off=.47), cover.intersection(limb)):
        p = s["p"]; d = p[1] - p[0]; L = np.hypot(*d); e = r.exponential(9, 2)
        if L > e.sum() + 3: S.append({**s, "p": A([p[0] + d / L * e[0], p[-1] - d / L * e[1]])})
    under = hole.intersection(F).buffer(-.3); S += black(q, prof(q, K), under, B) + inside(rows((10, 10, 400, 574), 1.5, .5, P, .6), under.difference(limb.buffer(-1)))
    return crop(S, (14, 14, 392, 566))
if __name__ == "__main__":
    if "a" in sys.argv: go("8a", a(), (420, 594), [(110, 230, 110, 90), (40, 420, 110, 90)])
    if "keep" in sys.argv: L_save = __import__("r14_lib").save; L_save("a04-torn-and-it-goes-on-below", a(), "A plain red cover is torn open. One side of the rip keeps the white of the paper; the old black drawing below runs dry in the opening and goes on under the cover as a second pass of the same red.", T, (420, 594))
