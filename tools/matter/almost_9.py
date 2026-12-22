"""Finishing: the quiet recipe (no rings, no machine words) at sheet scale."""
import sys; import almost_6; from almost_8 import *
def big(p, *a, **k): almost_6.BIG = p; return sheet(*a, **k)
v = (.4, .22, .63, .74)
J = {
 "1": lambda: big(.6, 91, "i91-sheet", (420, 300), 3, 1.5, [.45, .45, 1.8], [ink.INK], [260, 260, 420], 14, [None, v, None], kinds=K1),
 "2": lambda: big(.7, 92, "i92-sheet", B, 2, 1.8, [.4], [ink.INK, RD], [200, 260], 13, [(.1, .35, .55, .62), None], kinds=K1),
 "3": lambda: big(.5, 93, "i93-sheet", C, 4, 1.0, [.3, .3, .3, 1.2], [ink.INK], [200, 350], 12, [None, (.3, .3, .72, .66)], kinds=K2),
 "4": lambda: big(.6, 94, "i94-sheet", A, 2, 1.6, [.45], [GR, ink.INK], [300, 180], 14, [None, (.3, .3, .55, .95)], kinds=K1),
 "5": lambda: big(.45, 95, "i95-long", (420, 170), 3, 1.3, [.45, .45, 2.0], [BL, ink.INK, ink.INK], [220], 16, [None, (.36, .1, .6, .8), None], kinds=K1),
 "6": lambda: big(.8, 96, "i96-sheet", B, 1, 1, [.6], [ink.INK], [260], 12, kinds=K1)}
if __name__ == "__main__":
    for a in sys.argv[1:]: J[a]()
