"swell, round 18: layouts only. Shapes that press, wedge and force each other. Later shapes are cut by earlier ones, with a gap."
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, shapely
import r18_lib as L
from r17_swell_mix import arc, ease
T = "r18-swell"; A = np.array; LY, UP = (594., 420.), (420., 594.)
def yields(s, others, gap=1.6): return biggest(s.difference(shapely.unary_union([o.buffer(gap) for o in others])))
def biggest(g, least=60): return shapely.unary_union([p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and p.area > least])
def dent(s, by, gap=1.2, reach=38., lip=.5):
    "`by` is pushed into soft s: s makes room and swells up beside it (r mm around the place)."
    s = s.segmentize(1.5); q = shapely.get_coordinates(s.exterior)[:-1]; b = by.buffer(gap); pts = shapely.points(q); ins = shapely.contains(b, pts); depth = shapely.distance(b.exterior, pts) * ins; m = depth.max(); d = shapely.distance(b, pts); n = np.roll(q, -1, 0) - np.roll(q, 1, 0); n = np.c_[n[:, 1], -n[:, 0]] / np.maximum(1e-9, np.hypot(*n.T))[:, None]; n = n * (1 if s.contains(shapely.Point(q[0] - n[0] * .3)) else -1)
    q = q + n * (lip * m * np.exp(-((d - reach * .35) / (reach * .42)) ** 2) * (d > 0) * ease(d / (reach * .2)))[:, None]; return biggest(shapely.Polygon(q).buffer(0).difference(b))
def crop(g, size, m=8.6): return g.intersection(shapely.box(m, m, size[0] - m, size[1] - m))
def bar(a, b, w0, w1): a, b = A(a, float), A(b, float); u = (b - a) / np.hypot(*(b - a)); n = A([-u[1], u[0]]); return shapely.Polygon([a + n * w0 / 2, b + n * w1 / 2, b - n * w1 / 2, a - n * w0 / 2]).buffer(0)
O = {}
def layout(f): O[f.__name__] = f; return f
@layout
def a():     # two unequal masses leave a slit; a third is forced through it from above and comes out flat and cornered
    big = arc([(-60, -60, 0), (208, -60, 0), (196, 60, .34), (214, 330, -.2), (120, 420, .3), (60, 470, 0), (-60, 480, 0)]); hard = arc([(480, 96, 0), (258, 214, -.12), (236, 262, .5), (262, 300, 0), (480, 356, 0)])
    through = arc([(222, -60, 0), (480, -60, 0), (480, 60, .1), (300, 176, -.1), (226, 240, 0), (222, 262, 0), (240, 318, -.18), (398, 470, 0), (352, 560, .06), (150, 520, -.3), (210, 330, 0), (190, 200, 0)]); return UP, [big, hard, yields(through, [big, hard], 2)]
@layout
def b():     # a heavy one is held up by a pebble on a dead straight plank; what lies under the plank is pressed out at one side
    plank = bar((-40, 300), (640, 236), 15, 15); peb = arc([(318, 262, 0), (334, 240, .4), (352, 252, 0), (349, 262, 0)]); peb = yields(peb, [plank], 0); top = arc([(120, -60, 0), (640, -60, 0), (640, 60, .12), (520, 176, .42), (250, 212, -.15), (150, 120, 0), (164, 40, 0)]); top = dent(top, peb.buffer(6), 1, 60, .35)
    under = arc([(60, 290, 0), (470, 252, .7), (486, 330, -.2), (250, 352, 0), (232, 480, 0), (150, 480, -.2), (52, 330, 0)]); return LY, [plank, top, peb, yields(under, [plank], 1.5)]
@layout
def c():     # a long wedge splits a mass that is cut off by the paper; the smaller half swings away and nearly touches a third
    w = arc([(640, 150, 0), (200, 232, 0), (196, 226, 0), (640, 40, 0)]); m = arc([(-60, 30, .1), (250, 40, .4), (420, 250, .2), (300, 480, 0), (-60, 480, 0)]); m = yields(m, [w], 2.5); t = arc([(470, 420, 0), (440, 300, -.3), (520, 170, 0), (560, 176, .3), (548, 300, 0), (640, 330, 0), (640, 480, 0)]); return LY, [w, m, yields(t, [m, w], 2)]
@layout
def d():     # a small hard thing has been driven deep into a very large soft one, and something thin is squeezed out opposite
    s = arc([(-60, 150, .2), (180, 60, .3), (400, 200, .36), (330, 480, 0), (-60, 480, 0)]); h = arc([(352, 60, 0), (372, 74, 0), (262, 236, .6), (244, 224, 0)]); s2 = dent(s, h, 2.2, 90, .3); o = arc([(400, 196, 0), (560, 60, -.3), (586, 84, 0), (520, 180, -.14), (420, 262, 0)]); fl = arc([(478, 330, 0), (640, 290, 0), (640, 330, 0), (490, 420, -.2)]); return LY, [s2, h, yields(o, [s2, h], 1.5), yields(fl, [s2], 2)]
@layout
def e():     # three in a corner: each keeps the next one from falling
    a_ = arc([(-60, 200, 0), (150, 330, -.16), (238, 520, 0), (214, 660, 0), (-60, 660, 0)]); b_ = arc([(480, -60, 0), (480, 420, .1), (330, 452, .45), (232, 330, -.24), (330, 90, 0), (318, -60, 0)]); c_ = arc([(-60, 60, .1), (120, 20, .3), (306, 200, 0), (228, 340, 0), (246, 470, 0), (208, 420, 0), (150, 310, 0), (-60, 160, 0)]); sm = arc([(262, 520, 0), (290, 470, .3), (318, 474, 0), (300, 530, 0)]); return UP, [a_, b_, yields(c_, [a_, b_], 2.5), sm]
@layout
def f():     # a mass passes under a straight edge that hangs too low; it comes out as a sheet, and hits a splinter
    lid = arc([(150, -60, 0), (640, -60, 0), (640, 60, 0), (300, 292, 0), (270, 288, 0), (196, 120, -.1)]); floor = arc([(-60, 372, 0), (330, 312, -.18), (470, 380, 0), (450, 480, 0), (-60, 480, 0)]); m = arc([(-60, 40, .2), (150, 60, .2), (262, 270, 0), (296, 300, 0), (470, 190, -.12), (640, 180, 0), (640, 300, 0), (530, 280, -.3), (330, 330, 0), (100, 372, 0), (-60, 380, 0)]); sp = arc([(500, 268, 0), (512, 262, 0), (560, 372, 0), (548, 378, 0)]); return LY, [lid, floor, sp, yields(m, [lid, floor, sp], 2)]
@layout
def g():     # a clamp: two hard jaws of different kind, a soft one between them bulges out on both sides, unequally
    j1 = arc([(250, -60, 0), (268, 250, 0), (196, 262, 0), (120, 60, -.1), (130, -60, 0)]); j2 = arc([(180, 660, 0), (212, 330, .3), (300, 326, 0), (344, 420, -.2), (330, 660, 0)]); s = arc([(-60, 210, .15), (90, 180, .1), (190, 268, 0), (268, 256, -.15), (330, 150, .3), (480, 200, 0), (480, 440, .15), (340, 420, -.1), (290, 320, 0), (210, 326, -.2), (110, 470, .35), (-60, 440, 0)]); return UP, [j1, j2, yields(s, [j1, j2], 2)]
@layout
def h():     # a narrow blade goes through a hole in a plate; the hole is torn wider on one side
    pl = arc([(60, 470, 0), (150, 150, 0), (420, 96, 0), (452, 140, 0), (398, 470, 0)]); hole = arc([(268, 262, 0), (330, 214, .3), (352, 236, 0), (330, 268, 0), (300, 300, -.4)]); pl = pl.difference(hole); bl = arc([(640, 20, 0), (640, 120, -.1), (330, 262, 0), (150, 380, .1), (40, 372, .3), (30, 330, 0), (292, 252, 0), (420, 90, .1)]); vis = shapely.unary_union([bl.difference(pl.buffer(2)), ]); return LY, [pl, vis]
if __name__ == "__main__":
    from PIL import Image
    ks = sys.argv[1:] or list(O); n = 4; W = 480; rows = []; Z = Image.new("RGB", (n * W, -(-len(ks) // n) * 490), "#aaa")
    for i, k in enumerate(ks): size, S = O[k](); im = Image.open(L.plain(k, [crop(s, size) for s in S], T, size)); im.thumbnail((W - 10, 480)); Z.paste(im, (i % n * W, i // n * 490))
    Z.save(L.OUT / T / "work/plain.png")
