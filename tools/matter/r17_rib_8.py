"""A limb lay on wet ribs, lifted them out, rolled away and printed them twice, each time turned further and with less ink."""
from r17_rib_kit import *
from shapely import affinity
rng = np.random.default_rng(4); C = "#6E93C4"; W = 5.; pitch = 5.45
_, _, G = limb([(66, 60, 10), (104, 66, 34), (168, 104, 58), (236, 164, 50), (290, 214, 26), (334, 236, 13), (384, 236, 19), (424, 214, 36), (440, 180, 30)])
S = []; Y = np.arange(13, 316, pitch); G0 = G
S = outside([seg(1, y, 13, 478, W, C) for y in Y], G0.buffer(.6)); S = [s for s in S if np.ptp(s["p"][:, 0]) > 5]
c0 = A([250, 160.])
def land(at, turn, w, lost):
    "The same ribs inside the limb, turned about its middle and moved; each stroke loses part of its end."
    k, q = np.cos(turn), np.sin(turn); M = A([[k, q], [-q, k]]); out = []; hold = 0
    for y in Y:
        for a, z in spans(G0, 1, y):
            if z - a < w + 1: continue
            hold = rng.uniform(0, 1) ** 1.5 if rng.random() < .5 else hold; z1 = z - lost * hold * (z - a)
            if z1 - a > w + 1: out.append(dict(p=(A([(a + w / 2, y), (z1 - w / 2, y)]) - c0) @ M + at, w=w, c=C))
    return out
S += land(A([322, 226]), .62, 5., .5)
S = L.crop(S, (11, 11, 572, 398))
if sys.argv[1] == 'save': L.save('a07-it-rolled-away', S, 'A limb lay on wet blue ribs, took them along and printed them twice, turned, with less ink each time.', T)
else: show(sys.argv[1], S, T, boxes=[(170, 90, 130, 95), (420, 230, 130, 95)])
