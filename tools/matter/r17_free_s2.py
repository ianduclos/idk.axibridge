from r17_free_s1 import *
def skin2(p, size, rng, open_=(), first=0, tilt=.6, every=.45, tv=6.):
    "As skin(), without seeds on the parts of the contour that lie inside the discs in open_ (x, y, r)."
    q = res(p, .5); s = along(q) / along(q)[-1]; m = np.zeros(len(q), bool)
    for x, y, r in open_: m |= np.hypot(*(q - [x, y]).T) < r
    e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return skin(p, size, rng, first, tilt, every, tv, skip=[(s[a], s[b - 1]) for a, b in zip(e[::2], e[1::2])])
def lost(g, open_, reach): "Area g with its open stretches spilling over."; return unary_union([g] + [g.buffer(reach) & shapely.Point(x, y).buffer(r) for x, y, r in open_]).buffer(.01)
def fade(g, inside, k):
    shapely.prepare(g); return lambda q: np.where(shapely.contains_xy(g, q[..., 0], q[..., 1]), inside, k * np.exp(-shapely.distance(g, shapely.points(q)) / 9) + .8)
def turned(S, deg, box, flip=False):
    a = np.radians(deg); M = A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) @ np.diag([-1. if flip else 1., 1.]); q = [s["p"] @ M for s in S]; P = np.vstack(q); lo, hi = P.min(0), P.max(0); return [{**s, "p": p - (lo + hi) / 2 + A(box)} for s, p in zip(S, q)], (hi - lo).round()
def make(seed=7, k=1.):
    rng = np.random.default_rng(seed); a = one(529, 0, 452, (285, 210)); b = one(1079, -60, 300, (372, 226)); GA, GB = area(a), area(b); AB = GA & GB; G = Ground(m=6.); o = dict(wav=.006, spread=.10, steer=.28, least=1.8); OA = [(118, 262, 62)]; OB = [(300, 330, 48)]
    fo = lambda q: shapely.distance(AB, shapely.points(q)); only(G, (GA | GB)); G.walls[:] |= False; e = np.vstack([edge(shapely.get_coordinates(x.exterior), .8, sd, rng=rng, fan=.25, tv=10) for x in shapely.get_parts(AB) if x.area > 30 for sd in (1, -1)])
    y = G.grow(e, sep=lambda q: .6 + fo(q) * .010, wav=.012, br=.28, spread=.12, life=lambda q: 2.6 + 60 * np.exp(-(fo(q) / 55) ** 2), steer=.5, seed=1, least=1.8, ink=.7)
    only(G, lost(GA, OA, 34)); s, n = skin2(a, 9, rng, OA); fa = far(a); p = G.grow(s, sep=lambda q: .40 + np.minimum(fa(q), 60) * .002, gs=rng.uniform(.75, 1.55, n), ga=rng.normal(0, .003, n), br=.45, through=.998, seed=2, life=fade(GA, 900, 9.), **o)
    only(G, lost(GB, OB, 30)); s, n = skin2(b, 8, rng, OB); fb = far(b); r = G.grow(s, sep=lambda q: .40 + np.minimum(fb(q), 60) * .002, gs=rng.uniform(.75, 1.6, n), ga=rng.normal(0, .004, n), br=.42, through=.997, seed=3, life=fade(GB, 900, 9.), **o)
    print(metres(y), metres(p), metres(r), len(y) + len(p) + len(r)); return ink(y, .4, "#D2862B") + split(p, .3, .5, "#12424F", 38) + split(r, .3, .5, "#7C1A2E", 38)
if __name__ == "__main__":
    from PIL import Image
    S = make(); ims = []
    for j, (d, f) in enumerate([(0, 0), (-32, 0), (180, 0), (35, 1)]):
        Q, wh = turned(S, d, (297, 210), f); print(j, wh)
        if (wh > [576, 402]).any(): c = min(576 / wh[0], 402 / wh[1]) * .995; Q = [{**s, "p": (s["p"] - [297, 210]) * c + [297, 210]} for s in Q]
        im = Image.open(look(f"s2{j}", Q, T)); im.thumbnail((1100, 1100)); ims.append(im)
    Z = Image.new("RGB", (2210, 1570), "#888"); [Z.paste(im, (i % 2 * 1110, i // 2 * 790)) for i, im in enumerate(ims)]; Z.save(SC + "c.jpg")
