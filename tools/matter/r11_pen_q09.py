"""Places close and others appear halfway: the old ways stay on the paper and still pull."""
from r11_pen_errands import *
W, H = 900, 640
early = [(90, 150), (250, 90), (180, 380), (330, 260), (110, 540), (470, 130)]; stay = [(430, 440)]; late = [(620, 540), (700, 250), (820, 420), (810, 90), (560, 330)]
pl = A(early + stay + late, float); shut = lambda i: .5 + .02 * i
def alive(i, t): return t < shut(i) if i < len(early) else True if i == len(early) else t > .38 + .05 * (i - 7)
legs, wear = errands(pl, W, H, 330, int(sys.argv[2]), alive=alive, takes=5., refuse=.45); print(len(legs), round(legs[-1][0], 2), wear.max())
C = [(ORANGE, .22), (RED, .45), (INK, .6), (BLUE, .8), (CYAN, 1.1)]
s = [dict(p=res(q, 1.), w=.5, c=next(c for c, e in C if t < e)) for t, q in legs]; draw(s, (W, H), 1500).save(WORK / "try-q09.jpg")
if sys.argv[1] == "save": put("q09-moved-away", s, (W, H), "one line runs errands for 330 metres; halfway the places on the left close and others open on the right; the paper remembers the old ways")
