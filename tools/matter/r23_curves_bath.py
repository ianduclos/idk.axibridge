"""The curve divisions dyed (baths of r22). r23_curves_bath.py [save] c1 c2 ..."""
from r23_curves_div import *
import r22_skin_bath as B
def D(seed, st=None): z, C, s, _ = grow(seed); s = {**s, **(st or {})}; return z, C, s
def go(seed, ink, st=None, **k): z, C, s = D(seed, st); k = dict(dict(rs=(1.6,), t=(.82, .60, .56, .36), under=(.55, 1., 1.), nap=(.8, .1), dip=(.3, 1., .6, 60), long=1.6), **k); return B.dye(z, C, s, ink, **k), z
def c1(): return go(100155, ("#F2C6B4", "#C23B5A", "#2E4F8F", "#1B1630"), fill="form", nap=(.8, .95))
def c2(): return go(100386, ("#E3D66E", "#3E8E8A", "#8C2F4B", "#1E1A2A"), nap=(.6, -.35), thin=(300, 420, 60, 110, .3))
def c3(): return go(100427, ("#B9D3E8", "#D9722F", "#4A2F6B", "#201A28"), nap=(.3, 1.0), fill="form")
def c4(): return go(100164, ("#EFB9CB", "#D94A2B", "#255C4A", "#17211F"), nap=(-.4, .5), dip=(-.3, 1., .5, 60))
def c5(): return go(100102, ("#E9CF7C", "#B8568F", "#2B6A6A", "#1F1730"), nap=(.5, -.5), thin=(330, 120, 50, 80, .4))
def c6(): return go(100247, ("#C9E0C0", "#2F6FB0", "#B0404A", "#1A1B30"), fill="form", nap=(1.0, .8), long=1.5)
def c7(): return go(41, ("#F0BE8C", "#4F7F5A", "#7A2F55", "#1C1826"), nap=(.9, .0))
def c8(): return go(32, ("#D7CDE6", "#C98A1E", "#1F5D78", "#1A1C2C"), fill="dabs", w=(3., 2., 2., 2.), t=(.78, .58, .50, .52), under=(.30, .70, 1.), share=.10)
def c9(): return go(100128, ("#F1C9A0", "#3C6E9F", "#8E3A2A", "#1D1B26"), nap=(.45, -.4))
def tidy(S, seed, ink, bare=True):
    "Dabs: the two dark pens only where the cloth was never waxed; no lone dashes along light borders."
    z, C, s = D(seed); g = unary_union([c.buffer(.6) for i, c in enumerate(C) if s[i] == 3]); shapely.prepare(g); return [q for q in S if q["c"] not in ink or g.contains(shapely.Point(q["p"][len(q["p"]) // 2]))]
def run(n):
    S, z = globals()[n]()
    if n == "c8": S = tidy(S, 32, ("#1F5D78", "#1A1C2C"))
    S = B.thin(L8.check(S, z)[0], z, 8); L8.look(n, S, T23, z); return S, z
if __name__ == "__main__":
    for n in sys.argv[1:]: run(n)
