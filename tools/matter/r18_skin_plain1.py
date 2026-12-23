from r18_skin_group import *
LY, ST = (594., 420.), (420., 594.)
def p1():
    "a big one from the top left corner holds a middle one off the floor by one knot; a stiff wedge has the other end"
    g = Group(LY); g.stiff(cad((470, 430, 0), (438, 250, 0), (486, 172, .0), (640, 150, 0), (640, 430, 0)))
    g.hide([(-40, -30), (330, -40), (352, 170), (190, 260), (-40, 330)], [(-60, -50), (330, -60), "a", None, (-60, 350)], .70, .72); g.hide([(352, 170), (438, 250), (400, 400), (270, 330)], ["a", (438, 250), None, ("g", 236, 372)], .66, .5)
    g.hide([(352, 170), (400, 130), (412, 176)], ["a", (486, 172), None], .8, .5, 4.); return g
def p2():
    "standing: three in a chain from the top edge to a stiff block on the floor, each smaller and tighter"
    g = Group(ST); g.stiff(cad((-20, 470, 0), (150, 452, .0), (232, 520, -.12), (196, 620, 0), (-20, 620, 0)))
    g.hide([(120, -40), (440, -40), (440, 210), (250, 250)], [(90, -60), (470, -60), (460, 240), "a"], .7, .7); g.hide([(250, 250), (350, 330), (232, 420), (150, 300)], ["a", ("g", 372, 356), "b", None], .62, .55); g.hide([(232, 420), (262, 470), (150, 452)], ["b", None, (150, 452)], .7, .5, 4.); return g
def p3():
    "two large ones pull at each other across the sheet; a bar between them is what they both hang on"
    g = Group(LY); bar = cad((292, -20, 0), (318, -20, 0), (352, 300, 0), (330, 306, 0)); g.stiff(bar)
    g.hide([(-30, 60), (300, 40), (336, 306), (60, 440)], [(-50, 40), (296, 40), (332, 304), None], .66, .66); g.hide([(326, 60), (560, 110), (520, 250), (345, 230)], [(325, 62), (560, 96), None, (345, 240)], .6, .5); g.hide([(560, 96), (590, 200), (556, 210)], [(560, 96), (606, 240), None], .7, .45, 4.); return g
def p4():
    "a tiny one holds two big ones apart"
    g = Group(ST); g.stiff(cad((-10, 600, 0), (-10, 398, 0), (214, 356, .16), (330, 470, 0), (300, 610, 0)))
    g.hide([(-30, -30), (240, -40), (262, 210), (110, 300), (-40, 240)], [(-60, -50), (260, -50), "a", ("g", 92, 322), (-60, 270)], .7, .72); g.hide([(262, 210), (300, 250), (270, 330), (236, 280)], ["a", None, (262, 372), None], .55, .42, 4.); g.hide([(262, 210), (440, 120), (440, 330)], ["a", (452, 96), (440, 380)], .62, .5); return g
def p5():
    "one large slack hide hung from a stiff edge by two points and dragged sideways by a small hard-pulled one"
    g = Group(LY); g.stiff(cad((60, -20, 0), (470, -20, 0), (452, 62, 0), (78, 40, 0)))
    g.hide([(110, 42), (300, 54), (380, 230), (250, 390), (70, 300)], [(96, 42), (330, 56), "a", None, None], .85, .8); g.hide([(380, 230), (560, 300), (500, 180)], ["a", (610, 330), (452, 62)], .55, .45, 6.); g.hide([(380, 230), (430, 330), (400, 440)], ["a", None, (372, 450)], .6, .5, 5.); return g
def p6():
    "a long thin one is stretched because a heavy one will not come closer"
    g = Group(LY); g.stiff(cad((-10, 180, 0), (170, 214, -.10), (226, 430, 0), (-10, 430, 0)))
    g.hide([(170, 214), (420, 120), (440, 180), (280, 240)], [(170, 214), "a", None, None], .6, .55); g.hide([(420, 120), (610, -20), (620, 300), (480, 330)], ["a", (640, -40), (640, 330), ("g", 470, 372)], .7, .66); g.hide([(420, 120), (390, 20), (440, 30)], ["a", (356, -20), None], .62, .4, 4.); return g
ALL = [p1, p2, p3, p4, p5, p6]
if __name__ == "__main__": print(plains(ALL, "set1"))
