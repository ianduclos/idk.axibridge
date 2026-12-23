"A seam: rows slip half a row along a hand."
from r17_swell_lib import *
p = silk(fit(hand("dancer_cristel", 2, 2.2, (0, 0, 100, 100)), (-40, -40, 500, 660), 1.3)[0], 3); print(p[0], p[-1])
s = np.linspace(0, 1, len(p)); r = .1 + 17 * np.exp(-((s - .62) / .045) ** 2); g = body(p, r); a = side_(p, [(p[-1][0], 900), (p[0][0], 900)]); B = (12, 12, 396, 570)
S = outside(inside(rows(B, 3, 1.5, INK, .3), a), g) + outside(outside(rows(B, 3, 1.5, INK, .3, 1.5), a), g)
show("q5a", S, T, UP, [(150, 250, 90, 90)])
