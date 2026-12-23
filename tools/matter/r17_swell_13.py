"Three pens, one hair, three swellings that don't come at the same time."
from r17_swell_lib import *
import sys
def lobes(p, bl, hair, soft, n=16):
    "bl: [(place 0..1, mm before, mm after, left mm, right mm)]. Per row class j the soft flank stops earlier."
    s = along(p); S_ = s[-1]; a, b = np.full(len(p), hair), np.full(len(p), hair)
    for at, up, dn, l, r in bl: k = np.where(s < at * S_, np.exp(-((s - at * S_) / up) ** 2), np.exp(-((s - at * S_) / dn) ** 2)); a += l * k; b += r * k
    f = np.argsort(np.argsort(bits(n))) / (n - 1); return [unary_union([two(p, a, hair + (b - hair) * (1 - soft * t), 3), body(p, np.full(len(p), hair), 1.5)]) for t in f]
def go(nm, p, pens, size, pitch, w, ang, hair=.45, soft=.7, boxes=(), n=16):
    B = (11, 11, size[0] - 22, size[1] - 22); R = rows(B, pitch, w, INK, ang); S = []
    for c, bl in pens:
        G = lobes(p, bl, hair, soft, n)
        for j in range(n): S += [{**x, "c": c} for x in outside(R[j::n], G[j])]
    show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    p = silk(fit([hand("dancer_marija", 12, 1.3, (0, 0, 100, 100))[0]], (-20, -10, 460, 610), 1.5)[0], 4); print(p[0], p[-1])
    S = go("q13a", p, [("#D0A215", [(.22, 40, 120, 50, 6), (.8, 60, 30, 4, 40)]), ("#AF3029", [(.42, 90, 60, 8, 62)]), ("#205EA6", [(.62, 50, 110, 58, 12), (.08, 40, 50, 10, 24)])], UP, .74, .5, .2, boxes=[(100, 200, 90, 90), (200, 380, 90, 90)])
