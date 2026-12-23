from r18_skin_group import *
from r18_skin_cells import cells
import shapely.affinity as F
LY, ST = (594., 420.), (420., 594.)
def small(seed, k, z, size, turn=0.):
    "A film piece made small, centred at 0,0 with its longest side = size."
    c = cells(seed, z)[k].intersection(shapely.box(-60, -60, z[0] + 60, z[1] + 60)); c = F.rotate(c, turn); x0, y0, x1, y1 = c.bounds; f = size / max(x1 - x0, y1 - y0); return F.translate(F.scale(c, f, f, origin=(0, 0)), -(x0 + x1) / 2 * f, -(y0 + y1) / 2 * f)
def r1():
    "slab with one dead straight edge, a hide nailed to it and pulled out over the paper's edge, a second hanging its needle on a chip that sits in the slab's splinter"
    g = Group(ST, 6.); g.stiff(cells(40, ST)[0]); g.hide([(132, 110), (215, 330), (440, 270), (440, 30)], [("n", 126, 96), (208, 318), "a", (470, -6)], .74, .74)
    g.hide([(440, 300), (450, 610), (300, 480)], ["a", (480, 640), "c"], .66, .62); g.hide([(300, 480), (276, 440), (290, 462)], ["c", (269, 455), None], .9, .9, 3.); g.S.append(F.translate(small(46, 1, ST, 26, 25), 292, 470)); return g
def r2():
    "low stiff piece, a small hide, a large one that wants to leave to the right, a splinter hung in between"
    g = Group(LY, 6.); g.stiff(cells(47, LY)[6]); g.hide([(300, 130), (640, -60), (640, 300), (430, 250)], ["a", (660, -110), (650, 330), ("g", 436, 268)], .74, .78); g.hide([(284, 190), (300, 130), (190, 40)], [(281, 188), "a", (150, -30)], .7, .66, 6.); return g
def r3():
    "nailed under a slanting edge, drawn into a needle, which another one drags to the right; a chip is caught where they meet"
    g = Group(LY, 6.); g.stiff(cells(47, LY)[0]); g.hide([(130, 254), (340, 166), (360, 380)], [("n", 126, 256), (346, 160), "a"], .74, .74); g.hide([(360, 380), (640, 250), (610, 440)], ["a", (660, 214), (640, 480)], .70, .70); g.toggle("a", small(51, 8, LY, 40, 80), 0.); return g
def r4():
    "standing: a hide from the top edge, a toggle, a second hide with a pucker, a block with a straight edge"
    g = Group(ST, 6.); g.stiff(F.translate(cells(47, LY)[6], -70, 190)); g.hide([(20, -40), (450, -40), (450, 150), (300, 230)], [(-10, -70), (460, -60), (470, 190), "a"], .76, .8); g.hide([(300, 230), (390, 400), (200, 330)], ["a", ("g", 398, 392), (211, 378)], .68, .66); g.toggle("a", small(46, 1, ST, 62, 60), 0.); return g
def r5():
    "two large hides lie on the same ground, each pinned behind the other; a thin stiff wedge from above holds them down"
    g = Group(LY, 7.); g.stiff(cad((330, -20, 0), (392, -20, 0), (318, 262, 0), (306, 262, 0))); g.hide([(-40, 90), (400, 60), (380, 330), (-40, 300)], [(-70, 60), (430, 40), (398, 352), (-70, 420)], .76, .8); g.hide([(230, 210), (640, 120), (640, 440)], [(150, 216), (670, 60), (670, 520)], .74, .8); return g
def r6():
    "standing: a heavy stiff piece hangs from the needle of a hide; a small hide holds it back from swinging"
    g = Group(ST, 6.); h = F.translate(small(47, 6, LY, 236, -62), 268, 470); g.stiff(h); y, x = min((q[1], q[0]) for q in h.exterior.coords); g.hide([(-30, -30), (250, -40), (x, y), (-30, 180)], [(-60, -60), (300, -70), (x, y), (-60, 190)], .74, .78); lx, ly = min(h.exterior.coords, key=lambda q: q[0] - .1 * q[1]); g.hide([(lx, ly), (-20, 440), (-20, 540)], [(lx, ly), (-50, 400), (-40, 600)], .72, .7); return g
ALL = [r1, r2, r3, r4, r5, r6]
if __name__ == "__main__": print(plains(ALL, "set3"))
