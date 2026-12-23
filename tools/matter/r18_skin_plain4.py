from r18_skin_plain3 import *
def u6():
    "r6, tuned: the heavy piece lower and closer to the right edge, the small hide whole"
    g = Group(ST, 6.); h = F.translate(small(47, 6, LY, 250, -62), 286, 452); g.stiff(h); y, x = min((q[1], q[0]) for q in h.exterior.coords); g.hide([(-30, -30), (250, -40), (x, y), (-30, 180)], [(-60, -60), (296, -80), (x, y), (-70, 214)], .74, .78); lx, ly = min(h.exterior.coords, key=lambda q: q[0] - .35 * q[1]); g.hide([(lx, ly), (-10, 380), (-10, 560)], [(lx, ly), (-70, 402), (-60, 640)], .72, .72); return g
def u4():
    "standing: hide from the top, chip on the knot, second hide with a pucker, tied to a round heavy piece on the floor"
    g = Group(ST, 6.); b = F.translate(cells(45, LY)[4], -10, 150); b = F.scale(b, 1.5, 1.5, origin=(0, 600)); g.stiff(b); q = max(b.intersection(shapely.box(0, 0, 420, 594)).exterior.coords, key=lambda q: .55 * q[0] - q[1]); g.hide([(20, -40), (450, -40), (450, 150), (300, 230)], [(-10, -70), (460, -60), (470, 190), "a"], .76, .8); g.hide([(300, 230), (400, 400), q], ["a", ("g", 398, 412), q], .68, .66); g.toggle("a", small(49, 6, LY, 34, 20)); return g
def u7():
    "two hides on the same ground: one falls from the top edge into a needle on the floor, the other is nailed to a straight bar at the right and pinned left behind the first"
    g = Group(ST, 7.); g.stiff(cad((392, 60, 0), (430, 60, 0), (430, 470, 0), (366, 470, 0))); g.hide([(20, -40), (330, -40), (300, 300), (190, 540)], [(-20, -80), (340, -60), None, (168, 566)], .78, .82); g.hide([(388, 120), (370, 400), (40, 330)], [("n", 384, 120), (362, 420), (22, 346)], .74, .78); return g
def u8():
    "landscape: a large hide over the left paper edge is held open by a small stiff prop; a second lies half over it and pulls down to the right"
    g = Group(LY, 7.); pr = cad((352, 60, 0), (370, 66, 0), (300, 330, 0), (290, 326, 0)); g.stiff(pr); g.hide([(-40, -20), (360, 60), (296, 330), (-40, 380)], [(-70, -70), (361, 62), (295, 329), (-70, 430)], .78, .82); g.hide([(250, 180), (560, 60), (640, 430)], [(196, 196), (548, 40), (680, 500)], .74, .8); return g
def u9():
    "landscape: r3 with the drag from below: slab, nailed hide, needle, and a heavy small block that hangs on it"
    g = Group(LY, 6.); g.stiff(cells(47, LY)[0]); b = F.translate(small(51, 8, LY, 104, 40), 452, 338); g.stiff(b); y, x = min((q[1], q[0]) for q in b.exterior.coords); g.hide([(130, 254), (340, 166), (x, y)], [("n", 126, 256), (346, 160), (x, y)], .74, .74); rx, ry = max(b.exterior.coords, key=lambda q: q[0]); g.hide([(rx, ry), (640, 200), (640, 400)], [(rx, ry), (690, 150), (690, 420)], .74, .8); return g
ALL = [u6, u4, u7, u8, u9]
if __name__ == "__main__": print(plains(ALL, "set4"))
