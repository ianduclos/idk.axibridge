"""Divisions drawn as lines that stop at each other. l(a, b, bulge): from a towards b; everything that hangs over is cut away by polygonize.
A division is (size, areas, stage per area); areas are named by a point inside them."""
from r21_skin_bath import *
T22 = "r22-skin"
def l(a, b, h=0., n=160): a, b = A(a, float), A(b, float); t = np.linspace(0, 1, n)[:, None]; u = b - a; c = (a + b) / 2 + A([u[1], -u[0]]) * 2 * h; return shapely.LineString((1 - t) ** 2 * a + 2 * t * (1 - t) * c + t ** 2 * b)
def pl(*p): return shapely.LineString(p)
def areas(size, lines, pts, base=3, pad=30):
    "pts: {(x, y): stage}; everything without a point gets base."
    f = shapely.box(-pad, -pad, size[0] + pad, size[1] + pad); C = [g for g in shapely.get_parts(shapely.polygonize([unary_union([f.exterior] + lines)])) if g.area > 30]; st = {}
    for k, g in enumerate(C): st[k] = next((s for (x, y), s in pts.items() if g.contains(shapely.Point(x, y))), base)
    return C, st
PAL = dict(e1=("#F0B9C4", "#2F6B4F", "#C08A2E", "#2A1830"), e2=("#7FCFC4", "#A62B3F", "#2B4FA0", "#15182B"), e3=("#F1DF62", "#2F55B8", "#B83A7A", "#221A33"), e4=("#F3B469", "#50668C", "#7A3E2A", "#1D1C26"), e5=("#E3E7D6", "#C6D9D8", "#C3C6DE", "#868FA8"), e6=("#A9CBE9", "#3B78C2", "#27448F", "#131E42"))
def e1(): z = ST; return z, *areas(z, [l((118, -40), (232, 640)), l((144, -40), (241, 640)), l((-40, 408), (205, 452), -.13), l((222, 470), (460, 560), .05)], {(50, 100): 0, (150, 100): 3, (60, 560): 1, (300, 80): 2, (300, 590): 3})
def e1x(): z = LY; return z, *areas(z, [l((-40, 292), (640, 74)), l((-40, 301), (640, 92)), l((140, -40), (352, 182), .20), l((470, 110), (400, 470), .06), l((640, 250), (415, 340), -.16)], {(60, 60): 1, (480, 40): 0, (300, 187): 2, (150, 380): 3, (520, 180): 2, (520, 400): 1})
def side(L): return [shapely.LineString([(y, 420 - x) for x, y in q.coords]) for q in L]
def e2(): z = LY; return z, *areas(z, side([l((-40, 400), (460, 236)), pl((92, 372), (74, 262), (136, 242), (152, 356)), pl((282, 270), (300, 398), (362, 378), (346, 250)), l((214, 345), (180, -40), .14), l((-40, 520), (240, 640), .12)]), {(100, 380): 1, (300, 310): 3, (100, 90): 0, (330, 98): 1, (480, 220): 3, (580, 360): 2})
def e2x(): z = LY; return z, *areas(z, side([l((-40, 300), (460, 250)), pl((60, 310), (52, 190), (104, 184), (112, 300)), pl((300, 240), (310, 372), (366, 368), (358, 240)), l((190, 300), (120, -40), .10), l((230, 262), (300, 640), -.12)]), {(60, 370): 1, (240, 340): 3, (60, 60): 0, (320, 85): 1, (450, 60): 2, (450, 380): 3})
def e3():
    "A bare room in the dark; one line across the whole sheet is its ceiling, and it stays open by a slit a few mm high that runs to the edge."
    z = ST; Y = lambda x: 210 - .1957 * (x + 20); return z, *areas(z, [l((-40, Y(-40)), (460, Y(460))), l((92, Y(92) - 6), (58, 446)), l((52, 440), (270, 404), -.12), l((264, 412), (244, Y(244) + 8), .07), l((240, Y(240) + 9), (460, Y(460) + 5)), l((318, Y(318) + 3), (268, -40), .12), l((262, 640), (460, 478))], {(150, 300): 0, (100, 60): 2, (380, 60): 1, (30, 400): 3, (430, 580): 2, (380, Y(380) + 3): 0})
def e3x(): z = ST; return z, *areas(z, [pl((-40, 250), (246, 214)), l((246, 214), (150, 20), -.12), l((150, 20), (230, -40)), pl((250, 224), (252, 240), (90, 640)), l((250, 224), (460, 170), .10), l((330, 192), (300, -40), .1), l((180, 420), (-40, 380), .08)], {(60, 100): 0, (320, 100): 1, (400, 100): 3, (300, 450): 2, (60, 320): 0, (60, 520): 3})
def e4(): z = ST; return z, *areas(z, [l((-40, 180), (460, 90)), l((330, 130), (352, -40)), l((-40, 566), (150, 640), .1)], {(80, 60): 1, (385, 40): 0, (200, 300): 3, (20, 600): 1})
def g4(): z = ST; return z, *areas(z, [l((-40, 420), (460, 300), -.06), l((170, 60), (110, 640), .10), l((150, 240), (460, 60), .22), l((240, 350), (330, 640), -.10), l((-40, 250), (180, 300))], {(60, 150): 1, (300, 130): 0, (300, 270): 2, (60, 340): 0, (60, 500): 2, (190, 500): 1, (380, 480): 0}, 1)
def e5(): z = LY; return z, *areas(z, [l((390, -40), (330, 460)), l((-40, 250), (378, 230), -.14), l((362, 120), (640, 60), .10), l((330, 330), (460, 460), .2)], {(150, 80): 2, (150, 350): 1, (500, 30): 3, (500, 250): 0, (370, 410): 3})
def e6(): z = ST; return z, *slide(*areas(z, [l((96, -140), (52, 740), .10), l((75, 200), (560, 120), .12), l((60, 415), (560, 480), -.10), l((262, 140), (300, 480), .16), l((280, 330), (560, 300), -.05)], {(-20, 300): 0, (250, 80): 3, (180, 300): 1, (400, 230): 2, (400, 400): 0, (250, 560): 3}, pad=130), z, (330, -20), (150, 620), 56)
def e6x(): z = LY; return z, *slide(*areas(z, [l((-150, 130), (740, 60), -.10), l((190, 90), (240, 560), .18), l((410, 80), (520, 560), -.14), l((205, 300), (480, 240), .05)], {(100, 40): 1, (80, 280): 3, (320, 180): 2, (340, 370): 0, (540, 250): 1}, pad=130), z, (-20, 330), (640, 160), 70)
def mul(ink, s):
    "How the baths add up, flat."
    c = np.ones(3) * [1, .99, .94]
    for k in range(s): c = c * (1 - (.8, .8, .75)[k] * (1 - A([int(ink[k][i:i + 2], 16) for i in (1, 3, 5)]) / 255.))
    if s == 3: c = c * (1 - .5 * (1 - A([int(ink[3][i:i + 2], 16) for i in (1, 3, 5)]) / 255.))
    return "#%02x%02x%02x" % tuple(int(v * 255) for v in c)
def slide(C, st, z, a, b, d):
    "Cut the finished cloth along a-b and push the part on the left of it along the cut by d mm."
    a, b = A(a, float), A(b, float); u = (b - a) / np.hypot(*(b - a)); v = A([-u[1], u[0]]); R = 1500; H1 = shapely.Polygon([a - u * R, a + u * R, a + u * R + v * R, a - u * R + v * R]); o = []; s2 = {}
    for k, g in enumerate(C):
        for q, m in ((g.intersection(H1), 0.), (g.difference(H1), d)):
            for p in shapely.get_parts(q):
                if p.geom_type == "Polygon" and p.area > 30: s2[len(o)] = st[k]; o.append(F.translate(p, *(u * m)))
    return o, s2
if __name__ == "__main__":
    it = []
    for n in ("e1", "e1x", "e2", "e2x", "e3", "e3x", "e4", "g4", "e5", "e6", "e6x"):
        z, C, st = globals()[n](); it.append((n, C, z, st, PAL.get(n[:2], PAL['e4'])))
    from PIL import Image, ImageDraw
    k = .75; Z = Image.new("RGB", (int(6 * 594 * k), int(2 * 594 * k)), "#888")
    for q, (nm, C, z, st, ink) in enumerate(it):
        im = Image.new("RGB", (int(z[0] * k), int(z[1] * k)), "#FFFCF0"); d = ImageDraw.Draw(im); pa = shapely.box(9, 9, z[0] - 9, z[1] - 9)
        for i, g in enumerate(C):
            for p in shapely.get_parts(g.intersection(pa)):
                if p.geom_type == "Polygon" and not p.is_empty: d.polygon([(a * k, b * k) for a, b in p.exterior.coords], fill=mul(ink, st[i]) if st[i] else "#FFFCF0", outline="#222")
        d.text((6, 6), nm, fill="magenta"); Z.paste(im, (int(q % 6 * 594 * k), int(q // 6 * 594 * k)))
    Z.thumbnail((2200, 2200)); f = L8.OUT / T22 / "work" / "div.png"; Z.save(f); print(f)
