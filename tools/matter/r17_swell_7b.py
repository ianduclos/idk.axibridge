"Two pens, olive and violet, make the black. The line is fat where the hand runs and a hair where it turns; only there the pens disagree."
from r17_swell_lib import *
import sys
def make(p, mem, cols, size, ang, pitch, w, lo, hi, how="run", soft=40, ends=60, box=None):
    box = box or (11, 11, size[0] - 22, size[1] - 22); S = []; R = rows(box, pitch, w, INK, ang); r0 = swell(calm(p, 8), lo, hi, how, soft, ends)
    for m, c in zip(mem, cols): S += [{**s, "c": c} for s in outside(R, body(calm(p, m), r0))]
    return S
if __name__ == "__main__":
    p = silk(fit(hand("dance_particles", 11, 1.2, (0, 0, 100, 100)), (0, -40, 400, 610))[0], 3)
    p = silk(fit(hand("dance_particles", 11, 1.2, (0, 0, 100, 100)), (-20, 40, 560, 470), .25)[0], 3)
    S = make(p, (2, 22), ("#879A39", "#5E409D"), UP, .12, .62, .5, .45, 24); show("q7b", S, T, UP, [(20, 380, 90, 90), (200, 200, 90, 90)])
