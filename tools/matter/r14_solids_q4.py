"""q4: the things are cut out of one block of material. Two buried bodies, never drawn, sent rings through all of it: one ring system per pen.
A fill that goes through the thing and doesn't know its faces; it only breaks where a face turns. No contour."""
from r14_solids_things import *
def on(s, t, g, vals, step=.3):
    "visible level curves of a field g(p) on thing t"
    q, h = s.t[t], s.h[t]; v = g(q.v); T = s.top == t; o = []
    for val in vals:
        for c in q.level(v, val):
            c = resample(c, step)
            if len(c) < 8: continue
            c[:, :2] = gaussian_filter1d(c[:, :2], .8, axis=0, mode="nearest"); m = med(((h.front(c, 1.) == 0) & h.at(T[..., None], c, False)[:, 0]).astype(int), 3); o += [thin(r) for l, r in runs(c, m) if l and len(r) > 6]
    return o
def buried(node, c, k, R): return lambda p: node.d(((p - A(c)) @ R / k).astype(np.float32)).astype(float) * k
def q4():
    s = Scene([put(stair(), 92, (150, 262), rotm(.4, .85, .5)), put(bite(), 78, (300, 118), rotm(-.5, .9, .8)), put(slab_hole(), 88, (452, 288), rotm(.8, .75, -.4)), put(plank(), 38, (118, 72), rotm(-.3, 1., .3))]); S = []
    a = buried(annulus(1, .7, .12), (255, 215, 20), 105, rotm(.4, 1.1, 0)); b = buried(comb(), (400, 170, -60), 85, rotm(1.2, .6, .4)); r = rg(2)
    in_ = lambda t, ps: s.body(t).grow(-1.1).cut(ps)
    for t in range(4):
        S += pen(in_(t, on(s, t, a, np.arange(-60, 400, 9.))), 3., "#F2B84B"); S += pen(in_(t, on(s, t, a, np.arange(-55.5, 400, 9.))), .3, "#7A2E1D")
        S += pen(in_(t, on(s, t, b, np.arange(-40, 400, 5.2))), .5, "#24507A")
    return S
if __name__ == "__main__": S = q4(); look("q4", S); look("q4-c", S, box=(100, 200, 120, 85))
