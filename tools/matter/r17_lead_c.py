"""Round 17, the lead: smeared paint, drawn bristle by bristle. python r17_lead_c.py name"""
from r17_paint import *
import time
INK, RUST, BLUE, OCH = "#100F0F", "#AF3029", "#205EA6", "#D0A215"
P_ = lambda *q: A(q, float)
disc = lambda x, y, r: shapely.Point(x, y).buffer(r, quad_segs=90)
poly = lambda *q: shapely.Polygon(q)
def smear():
    "A wet ground, two taped shapes that lock, and drags that cross them."
    p = Paint((OCH, RUST, BLUE, INK), seed=3); W, H = 594, 420
    a = disc(210, 250, 190).difference(disc(300, 120, 118)).difference(poly((0, 330), (170, 262), (330, 470), (0, 470))); b = poly((330, -10), (610, -10), (610, 250), (455, 300), (352, 178)).difference(disc(560, 300, 120)); ta, tb = p.area(a), p.area(b); out = p.area(unary_union([a, b]).buffer(2.2)); no = 1 - out
    p.drag(P_([-60, 60], [300, 20], [660, 70]), 210, (.5, .0, .35, 0), dry=1500, mask=no, soft=12, split=(.9, .25, 0, 0)); p.drag(P_([660, 330], [330, 360], [-60, 300]), 260, (.55, .2, 0, 0), dry=1500, mask=no, soft=12, split=(.1, .1, .7, 0))
    p.drag(P_([20, 400], [70, 210], [220, 110], [420, 130]), 230, (.2, 1.5, 0, .1), dry=900, mask=ta, soft=14, split=(0, .2, .9, 1.3)); p.drag(P_([610, 20], [470, 90], [380, 240], [420, 330]), 230, (0, .1, 1.4, .3), dry=900, mask=tb, soft=14, split=(1.1, .5, .1, 0))
    p.drag(P_([540, 120], [400, 190], [250, 180], [90, 270]), [46, 84, 70, 20], (0, .1, .2, 1.4), dry=420, soft=14, dirt=.05); p.drag(P_([150, 420], [215, 300], [330, 210], [470, 60]), [16, 58, 66, 30], (.9, .1, 0, 0), dry=360, pick=.22, dirt=.08, soft=14)
    return p.strokes(w=(.7, .5, .5, .5))
if __name__ == "__main__":
    for n, f in (("t01-taped-and-dragged", smear),):
        if not sys.argv[1:] and not (L.OUT / "r17-lead/all" / (n + ".jpg")).exists(): L.save(n, f(), " ".join(f.__doc__.split()), "r17-lead")
    for n in sys.argv[1:]:
        t = time.time(); S = globals()[n](); print(len(S), round(time.time() - t, 1), "s"); print(show(n, S, "r17-lead", boxes=[(190, 110, 80, 58), (330, 180, 80, 58)]))
