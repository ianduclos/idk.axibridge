"Three pens on the same rows make the black. Each has its own memory of the line."
from r17_swell_lib import *
def go(nm, p, mem, cols, size, ang, pitch, w, lo, hi, box=None, boxes=()):
    box = box or (11, 11, size[0] - 22, size[1] - 22); S = []; R = rows(box, pitch, w, INK, ang); r0 = swell(calm(p, 6), lo, hi, "bend", 26, 0)
    for m, c in zip(mem, cols): S += [{**s, "c": c} for s in outside(R, body(calm(p, m), r0))]
    show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    p = silk(fit(hand("dancer_marija", 11, 1.2, (0, 0, 100, 100)), (40, -60, 620, 560))[0], 3)
    go("q7a", p, (2, 26, 60), ("#D0A215", "#D14D41", "#205EA6"), L.A2, .3, .8, .5, .5, 12, boxes=[(90, 180, 90, 90), (400, 250, 90, 90)])
