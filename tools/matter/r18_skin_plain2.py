from r18_skin_group import *
from r18_skin_cells import cells
import shapely.affinity as F
LY, ST = (594., 420.), (420., 594.)
def q1():
    "slab with a straight edge; a hide nailed along it and pulled out over the paper's edge; a second one hangs its needle on the splinter"
    g = Group(ST); g.stiff(cells(40, ST)[0]); g.hide([(132, 110), (225, 360), (330, 330), (450, 260), (440, 30)], [("n", 128, 100), (214, 330), None, "a", (460, 6)], .72, .72)
    g.hide([(440, 300), (450, 610), (330, 560), (276, 462)], ["a", (470, 630), None, (272, 462)], .66, .6); return g
def q2():
    "the low stiff piece holds a hide by its corner; the hide holds back a much larger one that wants to leave top right"
    g = Group(LY); g.stiff(cells(47, LY)[6]); g.hide([(300, 120), (640, -40), (640, 260), (420, 230)], ["a", (650, -70), (650, 300), ("g", 432, 262)], .72, .74); g.hide([(284, 190), (300, 120), (190, 60), (150, 170)], [(281, 188), "a", None, None], .7, .62, 6.); g.hide([(300, 120), (250, -30), (330, -30)], ["a", (232, -40), None], .78, .7, 5.); return g
def q3():
    "under a straight slanting edge: one hide nailed to it and drawn down into a needle, a small one from the right drags the needle sideways"
    g = Group(LY); g.stiff(cells(47, LY)[0]); g.hide([(130, 254), (330, 166), (400, 260), (330, 380)], [("n", 128, 256), (346, 160), None, "a"], .74, .7); g.hide([(330, 380), (620, 330), (600, 450), (470, 440)], ["a", (640, 300), (620, 470), None], .7, .62); g.hide([(330, 380), (270, 350), (200, 440)], ["a", None, (186, 440)], .74, .6, 5.); return g
def q4():
    "standing: top hide, toggle, second hide with a pucker, tied to the straight edge of a block"
    g = Group(ST); c = cells(46, ST)[1]; g.stiff(F.translate(F.rotate(cells(47, LY)[6], 0), -70, 190)); g.hide([(20, -40), (450, -40), (450, 150), (300, 230), (160, 120)], [(10, -60), (460, -60), (470, 170), "a", None], .76, .76); g.hide([(300, 230), (390, 400), (290, 430), (200, 330)], ["a", ("g", 398, 384), (211, 378), None], .66, .6); g.toggle("a", c, 60, .16); return g
def q5():
    "two large hides cross on the same ground, each pinned behind the other; a stiff wedge comes down between them"
    g = Group(LY); w = cells(46, ST)[1]; g.stiff(F.translate(w, 60, -90)); g.hide([(-40, 40), (330, 150), (420, 330), (120, 440), (-40, 380)], [(-60, 10), (376, 120), "a", None, (-60, 400)], .74, .72); g.hide([(270, 250), (640, 60), (640, 430), (430, 400)], [(214, 268), (650, 30), (650, 450), "a"], .72, .68); return g
def q6():
    "a round heavy one keeps two hides from meeting; they meet anyway in one stitch"
    g = Group(ST); g.stiff(cells(44, ST)[3]); g.hide([(-40, 40), (240, -40), (290, 160), (180, 260), (-40, 300)], [(-60, 20), (250, -70), "a", None, ("g", 40, 318)], .74, .72); g.hide([(290, 160), (450, 60), (440, 200)], ["a", (470, 30), None], .74, .62, 5.); g.hide([(-30, 610), (200, 480), (250, 520), (300, 640)], [(-50, 640), (228, 412), None, (330, 640)], .72, .62); return g
ALL = [q1, q2, q3, q4, q5, q6]
if __name__ == "__main__": print(plains(ALL, "set2"))
