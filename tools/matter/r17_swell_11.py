"One limb: paper in the red, then blue in the black, then black in the blue. The red rows change sides, each at its own place."
from r17_swell_lib import *
import sys
def swap(R, limb, edge, n=16):
    "rows R: outside the limb before their own turning place, inside it after. edge(j/n) -> area 'before'."
    k = np.argsort(np.argsort(bits(n))) / (n - 1); out = []
    for j in range(n):
        q = R[j::n]; b = edge(k[j]); out += outside(outside(q, limb), b.symmetric_difference(shapely.box(-50, -50, 700, 700))) + inside(outside(q, b), limb)
    return out
def go(nm, limb, size, c1, c2, a1, a2, xa, sp, xb, w=.7, p1=.98, p2=.98, boxes=(), curve_=None):
    B = (11, 11, size[0] - 22, size[1] - 22); cu = curve_ or (lambda y: 0 * y); y = np.linspace(-20, size[1] + 20, 200)
    lf = lambda x: shapely.Polygon(np.r_[np.c_[x + cu(y), y], [(-90, size[1] + 20), (-90, -20)]])
    S = swap(rows(B, p1, w, c1, a1), limb, lambda t: lf(xa + sp * (t - .5))) + outside(rows(B, p2, w, c2, a2), lf(xb)); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    p, a, b = curve([(-20, 120, 3), (60, 96, 14), (130, 130, 34), (170, 210, 38), (220, 300, 16), (290, 318, 3), (350, 240, .8), (400, 130, 4), (462, 90, 26), (512, 150, 40), (500, 240, 22), (468, 320, 3), (500, 380, .8), (560, 360, .6)])
    go("q11a", body(p, a), L.A2, "#D14D41", "#4385BE", .1, -.62, 372, 130, 236, boxes=[(330, 180, 90, 90), (180, 230, 90, 90)], curve_=lambda y: 34 * np.sin(y / 95) - .16 * (y - 210))
