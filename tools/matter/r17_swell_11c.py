from r17_swell_11 import *
from r17_swell_8 import weight
def limb_(h, sd, ln, box, turn, seed, hi, flip=(1, 1), soft=40, low=.5): p = silk(fit([hand(h, sd, ln, (0, 0, 100, 100))[0] * A(flip)], box, turn)[0], 4); return body(p, weight(p, low, hi, seed, soft=soft))
def go2(nm, g, xa, sp, xb, xe, lean, lean2, a1, a2, col, size=L.A2, boxes=()):
    y = np.linspace(-20, size[1] + 20, 200); B = (11, 11, size[0] - 22, size[1] - 22); lf = lambda x, m: shapely.Polygon(np.r_[np.c_[x + m * (y - 210), y], [(-190, size[1] + 20), (-190, -20)]])
    S = swap(rows(B, .6, .5, INK, a1), g, lambda t: lf(xa + sp * (t - .5), lean)) + inside(rows(B, .98, .7, col, a2), lf(xe, lean2).difference(lf(xb, lean2))); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    g = limb_("mime_roadrunner", 12, 1.2, (-50, -20, 640, 440), .12, 3, 28, (1, -1))
    S = go2("q11c", g, 316, 130, 170, 520, .34, .14, -.1, .7, "#DA702C", boxes=[(250, 150, 90, 90), (400, 200, 90, 90)])
    if len(sys.argv) > 1: L.save(sys.argv[1], S, "One line in four states: paper in the black, orange in the black, black in the orange, black on paper. The black rows change sides one by one, each at its own place.", T)
