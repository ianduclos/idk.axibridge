"""Round 18, cover: layouts. put(seed, longest side mm, degrees, centre, flip) places a piece of the bank; taut((x, y, b), ...) a stretched skin with hollow sides, in sheet mm.
python r18_cover_lay.py name ...   (or a letter: all layouts starting with it)"""
import sys, pickle
from r17_cover_lib import *
from r17_skin_pile import cad
import r18_lib as L18
from shapely import affinity as AF
T8 = "r18-cover"; BANK = {sd: (shapely.from_wkb(w), st) for s, sd, w, st in pickle.loads((L18.OUT / T8 / "work/bank.pkl").read_bytes())}; LY, ST = (594, 420), (420, 594)
def put(sd, size, deg, at, flip=False, half=None):
    g, st = BANK[sd]; x0, y0, x1, y1 = g.bounds; k = size / max(x1 - x0, y1 - y0) * 1.; m = ((x0 + x1) / 2, (y0 + y1) / 2); f = -1 if flip else 1; c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg)); M = A([[k * c * f, -k * s], [k * s * f, k * c]]); t = A(at, float) - M @ A(m)
    q = AF.affine_transform(g, [*M.ravel(), *t]).buffer(0); return dict(g=q, M=M, t=t, st=(st @ M.T + t) if len(st) else st)
def taut(*q): return dict(g=cad(*q), M=np.eye(2), t=np.zeros(2), st=np.zeros((0, 2)))
def halves(p, line_, slide, turn=0.):
    "One piece broken along a line: the second part moves away by slide mm."
    cut = LineString(line_).buffer(.01); a, *b = sorted(shapely.get_parts(p["g"].difference(cut)), key=lambda g: -g.area); b = unary_union(b); out = [dict(p, g=a)]; c, s = np.cos(turn), np.sin(turn); m = A(b.centroid.coords[0]); R = A([[c, -s], [s, c]]); t = m + A(slide) - R @ m
    return out + [dict(g=AF.affine_transform(b, [*R.ravel(), *t]), M=R @ p["M"], t=R @ p["t"] + t, st=p["st"] @ R.T + t if len(p["st"]) else p["st"])]
def a1():   # a small one under two very large ones
    return LY, [put(1050, 560, 12, (90, 220)), put(2032, 560, 100, (440, 150)), put(815, 190, -20, (268, 270)), put(1454, 34, 40, (332, 392))]
def a2(): return LY, [put(757, 640, 4, (150, 330)), put(1478, 520, -100, (420, 120)), taut((210, 96, -.12), (330, 232, -.2), (232, 356, -.1), (246, 230, -.2)), put(1548, 40, 70, (498, 356))]
def a3(): return ST, [put(2083, 640, 78, (70, 250)), put(1817, 470, 8, (270, 380)), put(2096, 230, -40, (196, 250)), put(1905, 30, 0, (372, 150))]
def b1():   # a small whole one on a large broken one
    w = put(1050, 760, 94, (330, 180)); return LY, halves(w, [(300, -200), (338, 160), (420, 700)], (26, 14), .06) + [put(2096, 170, 60, (330, 190)), put(985, 260, 72, (120, 352))]
def b2(): w = put(998, 620, 14, (250, 270)); return LY, halves(w, [(-100, 330), (240, 250), (700, 60)], (18, -34), -.05) + [taut((300, 172, -.16), (452, 246, -.1), (304, 292, -.22), (322, 236, -.1)), put(1953, 30, 0, (556, 350))]
def b3(): w = put(2083, 780, -64, (130, 300)); return ST, halves(w, [(-100, 230), (150, 300), (600, 250)], (34, 26), .09) + [put(1415, 210, 24, (232, 292)), put(2091, 200, 90, (376, 140))]
def c1():   # three that cross, one of them a straight bar
    return ST, [put(1272, 620, 4, (300, 250)), put(1548, 430, -24, (190, 210)), put(2092, 460, 176, (180, 440)), put(1861, 40, 30, (64, 60))]
def c2(): return LY, [put(1332, 640, 76, (300, 110)), put(2032, 400, 10, (210, 230)), put(1415, 330, -60, (400, 270)), put(1775, 36, 0, (92, 386))]
def c3(): return LY, [put(2092, 700, 0, (330, 330)), put(2096, 380, 14, (250, 170)), put(1103, 420, 58, (450, 140)), put(815, 60, 0, (70, 120))]
def d1():   # hanging on by a point
    return ST, [put(705, 620, 182, (170, 70)), taut((120, 100, -.14), (330, 150, -.18), (238, 470, -.1), (206, 300, -.04)), put(1478, 330, 30, (300, 430)), put(1363, 44, 0, (92, 520))]
def d2(): return ST, [put(1743, 560, 7, (62, 330)), put(2032, 430, -30, (250, 230)), taut((300, 250, -.12), (398, 330, -.2), (212, 560, -.06), (252, 380, -.1)), put(757, 50, 20, (352, 520))]
def d3(): return LY, [put(1817, 640, 92, (380, 120)), put(1050, 470, -8, (190, 300)), taut((60, 60, -.1), (300, 150, -.16), (420, 380, -.12), (210, 220, -.14)), put(1905, 46, 90, (520, 372))]
# second round: the small one has work to do
def e1():   # held by two large ones that nearly touch above it; a crumb takes the weight at the bottom
    return LY, [put(1050, 600, 14, (84, 232)), put(2032, 640, 96, (452, 150)), put(815, 262, -8, (262, 296)), put(1861, 26, -70, (196, 402))]
def e2():   # gone under both: only its two ends and the slit in between show it bare
    return LY, [put(1050, 640, 10, (110, 210)), put(998, 560, 60, (448, 240)), put(815, 330, 24, (296, 226)), put(1905, 30, 20, (268, 24))]
def f1():   # a point holds up a straight edge; something stretched hangs in the angle
    return LY, [put(757, 700, 3, (120, 330)), put(1478, 560, -101, (404, 104)), taut((262, 124, -.1), (438, 150, -.2), (352, 330, -.16), (318, 226, -.1)), put(1548, 30, 64, (392, 392))]
def f2(): return LY, [put(757, 760, -4, (90, 344)), put(2083, 620, 12, (360, 66)), taut((226, 92, -.12), (520, 120, -.2), (306, 356, -.13)), put(1548, 26, 20, (321, 380))]
def g1():   # long crack; one small whole piece across it; a chip keeps the crack open
    w = put(998, 700, 16, (250, 262)); return LY, halves(w, [(-100, 336), (232, 252), (700, 54)], (20, -26), -.045) + [put(1415, 178, 116, (322, 206)), put(1363, 17, 0, (92, 283))]
def g2(): w = put(705, 860, 98, (190, 300)); return ST, halves(w, [(-100, 250), (190, 330), (520, 292)], (18, 34), .07) + [taut((116, 214, -.13), (330, 300, -.16), (150, 452, -.12), (176, 318, -.08)), put(1905, 22, 50, (300, 322))]
def h1():   # hangs from an arch by two points, its own point just above the slope
    return ST, [put(705, 700, 183, (176, 60)), taut((84, 66, -.12), (372, 92, -.17), (236, 404, -.1), (196, 250, -.05)), put(1478, 470, 32, (322, 470)), put(1548, 24, 0, (243, 414))]
def h2(): return ST, [put(1817, 640, 92, (240, 96)), taut((70, 60, -.1), (356, 128, -.2), (214, 470, -.1), (190, 250, -.06)), put(2092, 620, 186, (210, 516)), put(2096, 70, 200, (330, 330))]
def k1():   # leaning on a slope, one through the other
    return LY, [put(2092, 820, 2, (330, 344)), put(2096, 420, 10, (236, 190)), put(1103, 520, 60, (440, 120)), put(815, 40, 150, (178, 372))]
def k2(): return ST, [put(1272, 720, -5, (300, 290)), put(1548, 520, -30, (170, 200)), put(1415, 300, 150, (210, 400)), put(1861, 30, 60, (332, 40))]
def m1():   # one bar goes under two and over one
    return LY, [put(985, 660, -12, (300, 236)), put(2032, 420, 22, (170, 200)), put(1478, 380, -30, (440, 210)), put(1905, 34, 0, (318, 330))]
def m2(): return ST, [put(1743, 640, -9, (120, 340)), put(2032, 520, 200, (250, 190)), put(2091, 420, 34, (270, 420)), put(815, 46, 0, (340, 560))]
# third round
def p1(): return LY, [put(1050, 600, 14, (84, 232)), put(2032, 640, 96, (452, 150)), put(1947, 300, 38, (252, 296)), put(1861, 24, -70, (330, 372))]
def p2(): return LY, [put(1050, 600, 14, (84, 232)), put(2032, 640, 96, (452, 150)), taut((120, 330, -.1), (232, 214, -.12), (392, 232, -.14), (236, 398, -.12)), put(1905, 22, -70, (240, 404))]
def p3(): return LY, [put(1050, 600, 14, (84, 232)), put(2032, 640, 96, (452, 150)), put(1905, 270, 118, (250, 300)), put(1363, 22, -70, (196, 402))]
def q1(): return LY, [put(757, 760, -4, (90, 344)), put(2083, 620, 12, (360, 66)), taut((214, 84, -.1), (536, 134, -.13), (330, 322, -.07)), put(1548, 17, 100, (113, 110))]
def q2(): return LY, [put(757, 780, -6, (76, 352)), put(2083, 700, 13, (350, 40)), taut((190, 50, -.1), (500, 150, -.14), (368, 372, -.06)), put(1905, 23, 6, (93, 128))]
def r1(): w = put(998, 700, 16, (250, 262)); return LY, halves(w, [(-100, 336), (232, 252), (700, 54)], (20, -26), -.045) + [put(1905, 200, 60, (332, 206)), put(1363, 17, 0, (92, 283))]
def r2(): w = put(998, 700, 16, (250, 262)); return LY, halves(w, [(-100, 336), (232, 252), (700, 54)], (20, -26), -.045) + [taut((226, 146, -.1), (420, 172, -.15), (372, 306, -.12), (300, 232, -.1)), put(1363, 17, 0, (92, 283))]
def t1(): return ST, [put(705, 700, 183, (176, 60)), taut((84, 66, -.1), (372, 92, -.12), (252, 436, -.05)), put(1478, 470, 32, (322, 470)), put(1548, 20, 0, (249, 449))]
def t2(): return ST, [put(705, 760, 186, (150, 50)), taut((60, 40, -.1), (388, 116, -.13), (176, 470, -.05)), put(2092, 700, 172, (210, 540)), put(1548, 18, 0, (175, 482))]
def u1(): return LY, [put(2092, 820, 2, (330, 344)), put(2096, 420, 10, (236, 190)), put(1103, 520, 60, (440, 120)), put(1363, 26, 150, (176, 366))]
def u2(): return LY, [put(2092, 820, 2, (330, 344)), put(2096, 440, 14, (236, 180)), put(1905, 520, 100, (430, 130)), put(1363, 22, 150, (170, 370))]
def u3(): return ST, [put(1332, 760, 4, (330, 300)), put(2096, 480, 26, (170, 240)), put(757, 470, 200, (150, 470)), put(1363, 24, 0, (300, 30))]
def show_(names, out):
    from PIL import Image
    ims = []
    for n in names: size, P = globals()[n](); ims.append(Image.open(L18.plain(n, [p["g"].intersection(rect(9, 9, size[0] - 9, size[1] - 9)) for p in P], T8, size)))
    k = 560; cols = 4; Z = Image.new("RGB", (cols * (k + 12), -(-len(ims) // cols) * (k + 12)), "#999")
    for i, m in enumerate(ims): m.thumbnail((k, k)); Z.paste(m, (i % cols * (k + 12), i // cols * (k + 12)))
    f = L18.OUT / T8 / "work" / out; Z.save(f); print(f, names)
if __name__ == "__main__":
    N = sys.argv[1:] or [n for n in list(globals()) if len(n) == 2 and n[0] in "abcdefghkmpqrtu" and n[1].isdigit()]; show_(N, "lay.png")
