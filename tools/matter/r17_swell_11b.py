from r17_swell_11 import *
from r17_swell_8 import weight
def pinkblack(nm, h, sd, ln, box, turn, seed, hi, xa, sp, xb, xe, cu, a1=.1, a2=-.62, pink="#CE5D97", size=L.A2, boxes=(), soft=40, low=.5):
    p = silk(fit(hand(h, sd, ln, (0, 0, 100, 100)), box, turn)[0], 4); r = weight(p, low, hi, seed, soft=soft); g = body(p, r); y = np.linspace(-20, size[1] + 20, 200); B = (11, 11, size[0] - 22, size[1] - 22)
    lf = lambda x, c=cu: shapely.Polygon(np.r_[np.c_[x + c(y), y], [(-90, size[1] + 20), (-90, -20)]])
    pk = lf(xe, lambda y: -.5 * cu(y)).difference(lf(xb)); S = swap(rows(B, .6, .5, INK, a1), g, lambda t: lf(xa + sp * (t - .5))) + inside(rows(B, .98, .7, pink, a2), pk); show(nm, S, T, size, boxes); return S
if __name__ == "__main__":
    c = lambda y: 34 * np.sin(y / 95) - .16 * (y - 210)
    S = pinkblack("q11b", "mime_roadrunner", 12, 1.2, (-50, 30, 640, 400), .1, 3, 34, 300, 120, 190, 500, c, boxes=[(250, 150, 90, 90), (150, 230, 90, 90)])
