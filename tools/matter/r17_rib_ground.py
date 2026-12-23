"""Outlines made by grinding. A block, a few passes of tools that know nothing of each other, one knot too hard to wear, one burr."""
from r17_rib_kit import *
from shapely import affinity
def ground(seed, parts=False):
    r = np.random.default_rng(seed); W, H = 594, 420; U = lambda a: A([np.cos(a), np.sin(a)]); info = {}
    c0 = A([297, 210.]) + r.normal(0, 14, 2); a = r.uniform(0, 2 * np.pi); th = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    # the stock: a heavy lump, one flank fuller than the other, never quite round
    lump = r.uniform(165, 205) * (1 + .20 * np.cos(th - a) + .13 * np.cos(2 * (th - a) + r.normal(0, .5)) + .035 * np.cos(3 * th + r.uniform(0, 6))); q = np.c_[np.cos(th) * lump * 1.25, np.sin(th) * lump * .86] + c0; g = shapely.Polygon(q)
    # the flat stone: one dead straight side
    f = a + r.choice([-1, 1]) * r.uniform(1.7, 2.4); d = r.uniform(48, 95); q = c0 + U(f) * d; t = A([-U(f)[1], U(f)[0]]); flat = shapely.Polygon([q + t * 900, q - t * 900, q - t * 900 + U(f) * 900, q + t * 900 + U(f) * 900]); g = g.difference(flat); side = np.sign(np.sin(f - a))
    # the drum: very large, bites deep from the other side
    b = a - side * r.uniform(1.25, 1.9); R = r.uniform(150, 420); m = c0 + U(b) * (R + r.uniform(8, 48)); drum = shapely.Point(*m).buffer(R, quad_segs=200); g = g.difference(drum)
    # a second, smaller drum near one end only: makes a waist or a point
    e = a + np.pi + r.normal(0, .3); R2 = r.uniform(60, 170); m2 = c0 + U(e) * (R2 + r.uniform(62, 125)); g = g.difference(shapely.Point(*m2).buffer(R2, quad_segs=120))
    g = max(shapely.get_parts(g), key=lambda k: k.area)
    # where the drum's arc is, on the outline
    arc = g.exterior.intersection(drum.boundary.buffer(.5)); arc = max(shapely.get_parts(shapely.line_merge(arc)) if arc.geom_type != "LineString" else [arc], key=lambda k: k.length); p = res(shapely.get_coordinates(arc), .5); 
    if r.random() < .5: p = p[::-1]
    s = along(p); n = p - m; n /= np.hypot(*n.T)[:, None]                                       # n points into the block
    # the knot: too hard, the tool rides over it
    k = int(np.interp(r.uniform(.62, .84), [0, 1], [0, len(p) - 1])); kr = r.uniform(4, 11); knot = p[k] - n[k] * r.uniform(1, 7); lean = p[max(0, k - int(r.uniform(26, 60) / .5))]; tail = p[min(len(p) - 1, k + int(r.uniform(6, 14) / .5))]
    g = g.union(shapely.convex_hull(shapely.MultiPoint([*shapely.get_coordinates(shapely.Point(*knot).buffer(kr)), *(p[k] + n[k] * 5 + A([[0, 0], [1, 1]]))]))).union(shapely.Polygon([lean, knot - n[k] * kr * .5, tail, tail + n[k] * 6, lean + n[k] * 6]).buffer(0))
    # chatter before the knot: the tool hops, shorter and shorter, and digs in
    x = s[k] - r.uniform(60, 120); hop = r.uniform(17, 30); bites = []
    while x < s[k] - kr - 1.5: i = np.searchsorted(s, x); rr = hop * r.uniform(.42, .7); dp = rr * r.uniform(.35, .8); c = p[i] - n[i] * (rr - dp); bites.append(shapely.Point(*c).buffer(rr, quad_segs=24)); x += hop * r.uniform(.7, 1.15); hop = max(2.2, hop * .86)
    g = g.difference(unary_union(bites))
    # the burr: what was taken off is pushed out at the end of the pass
    v = p[-1] - p[-6]; v /= np.hypot(*v); w0 = r.uniform(7, 16); L_ = r.uniform(60, 170); bend = r.choice([-1, 1]) * r.uniform(.6, 2.6); u = np.linspace(0, 1, 160); th = np.arctan2(v[1], v[0]) + bend * u ** 2.2; z = p[-1] + n[-1] * w0 * .8 - v * 9 + np.cumsum(np.c_[np.cos(th), np.sin(th)] * L_ / 160, axis=0); g = g.union(body(z, w0 * (1 - u) ** .8 * (1 - .5 * np.sin(np.pi * u) ** 2) + .25, .3))
    g = max(shapely.get_parts(g.buffer(-.25).buffer(.25)), key=lambda k: k.area)
    return (g, dict(drum=(m, R), knot=(knot, kr), burr=z, chatter=p[max(0, k - 200):k], straight=(q, U(f)), second=(m2, R2))) if parts else g
if __name__ == "__main__":
    from PIL import Image, ImageDraw
    n0 = int(sys.argv[1]); Z = Image.new("RGB", (6 * 330, 5 * 240), "#FFFCF0"); D = ImageDraw.Draw(Z)
    for i in range(30):
        try: g = ground(n0 + i)
        except Exception as e: print(n0 + i, repr(e)[:80]); continue
        o = A([i % 6 * 330 + 15, i // 6 * 240 + 14]); D.polygon([tuple(q) for q in shapely.get_coordinates(g.exterior) * .5 + o], fill="#181414"); D.text(tuple(o - [8, 10]), str(n0 + i), fill="#C03E35")
    Z.save(L.OUT / T / "work" / f"ground-{n0}.png")
