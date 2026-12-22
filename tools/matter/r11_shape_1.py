from r11_shape_lib import *
W, H = 600, 820
q, _ = black(9, (45, 45, 510, 730)); p = chain([smooth(x, 3) for x in q])
L, n, c = one_line(p, 3, 4); print("crossings", n, "loops before", c, "after", len(L), [int(area(l)) for l in L])
s = P(L, INK, .8); look("one", s, (W, H)); put("q01-one-line-no-crossing", s, (W, H), "The black drawing of an earlier sheet. No line taken away: every crossing is turned, so that the whole tangle becomes one closed line that never crosses itself.")
