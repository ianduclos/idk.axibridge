"Two fields, half a row apart. One ends at the hand, the other at its memory. Where they part: paper. Where they overlap: black."
from r17_swell_lib import *
def go(nm, p, m, tail, size, box, pitch=1.24, w=.5, ang=0., boxes=()):
    q = calm(p, m); a = side_(p, tail); b = side_(q, tail); f = shapely.box(box[0], box[1], box[0] + box[2], box[1] + box[3])
    S = inside(rows(box, pitch, w, INK, ang), a) + outside(rows(box, pitch, w, INK, ang, pitch / 2), b); return show(nm, S, T, size, boxes)
if __name__ == "__main__":
    p = hand("dance_fluidity", 2, 2.2, (-60, -10, 640, 560))[0]; p = silk(p[np.argmin(np.hypot(*(p - p[0]).T)):], 3)
    print(p[0], p[-1]); go("q3a", p, 60, [(700, 900), (-300, 900), (-300, -100)], L.A2, (12, 12, 570, 396))
    p = silk(fit(hand("dancer_zachary", 2, 2.2, (0, 0, 100, 100)), (-40, -30, 500, 660), .3)[0], 3); print(p[0], p[-1])
    go("q3b", p, 70, [(700, 900), (900, -300)], UP, (12, 12, 396, 570))
    p = silk(fit(hand("river_bend", 2, 2.2, (0, 0, 100, 100)), (-40, -60, 520, 720), 1.2)[0], 3); print(p[0], p[-1])
    go("q3c", p, 70, [(900, 900), (900, -300)], UP, (12, 12, 396, 570))
