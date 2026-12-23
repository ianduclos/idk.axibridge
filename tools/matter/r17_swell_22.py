"Masses pressed together; every pen has its own grain, so the mixture changes within millimetres."
from r17_swell_mix import *
import time
def build(size, shapes, edges, tau, An, recipes, pens, press_=.5, seed=1, drift=None, dry=None):
    """pens: dicts(c, w, len, bend, off, grain mm, rough, amp). recipes[i][k]: pen k in mass i. edges[i]: softness anchors. dry: 0..1 map, how much paper is let through."""
    G = Grid2(size); d = [G.sd(s) for s in shapes]; fur = G.noise(1.2, seed + 50); big = G.noise(9, seed + 51)
    m = [ease((q + .3 * t * (1 + .5 * big) + .12 * t * fur) / t) for q, t in zip(d, [G.anchors(e) for e in edges])]; t = G.anchors(tau) * (1 + .3 * big)
    z = np.where(np.stack(m) > .01, np.stack([q / t for q in d]), -60); e = np.exp(np.clip(z - z.max(0), -50, 0)); w = e / e.sum(0); press = 1 - (w ** 2).sum(0); W = [q * k for q, k in zip(m, w)]; an = An(G, d); ang = blend_angle([q + 1e-6 for q in W], an); S = []; dr = 0 if dry is None else dry(G)
    com = lic(G.noise(.7, seed + 60), ang, 14)
    for k, pn in enumerate(pens):
        a = ang + pn["off"] + pn.get("wander", .3) * G.noise(18, seed + 70 + k); gr = lic(G.noise(pn.get("rough", .7), seed + 80 + k), a, pn["grain"]); v = sum(W[i] * recipes[i][k] * (1 + (drift(G, i, k) if drift else 0)) for i in range(len(W)))
        v = np.clip(v * (1 + press_ * press) * np.clip(1 + pn["amp"] * gr, 0, 2.2), 0, 1.5) * np.clip(1 - dr * (1.1 - com), 0, 1); S += marks(v, a, pn["w"], pn["c"], pn["len"], pn["bend"], 0., pn.get("start", .5), pn.get("stop", .1), seed + k, lmin=pn.get("lmin", 2.5), tries=2_000_000)
    return S
if __name__ == "__main__":
    t0 = time.time(); UP = (420, 594)
    A_ = arc([(-40, -40, 0), (246, -40, 0), (226, 92, 0), (306, 126, .5), (150, 352, -.28), (-40, 300, 0)])
    B_ = arc([(470, 40, 0), (326, 104, -.42), (176, 352, 0), (262, 486, .3), (470, 400, 0)])
    C_ = arc([(-40, 372, .2), (152, 384, 0), (244, 508, -.25), (196, 640, 0), (-40, 640, 0)])
    D_ = arc([(300, 34, 0), (372, 22, 0), (375, 40, 0), (303, 52, 0)])
    def An(G, d): return [np.arctan2(G.Y - 60, G.X - 40) + np.pi / 2 + .5 * G.noise(24, 5), np.arctan2(G.Y - 300, G.X - 420) + .5 * G.noise(16, 6), np.full_like(G.X, .9) + .6 * G.noise(20, 7), np.full_like(G.X, -.16)]
    pens = [dict(c="#A9B08C", w=1., len=26, bend=.01, off=.5, grain=20, amp=.25), dict(c="#D9982B", w=.7, len=13, bend=.04, off=-.5, grain=14, amp=.55), dict(c="#B5304A", w=.5, len=12, bend=.05, off=0., grain=18, amp=.6), dict(c="#24507E", w=.5, len=15, bend=.03, off=1.1, grain=22, amp=.6)]
    rec = [(.35, .5, 1.05, .12), (.45, .3, .15, 1.0), (.25, 1.15, .4, .1), (.2, .2, 1.2, 1.2)]
    dr = lambda G, i, k: {(0, 2): -.5 * ease((G.X - 60) / 220), (0, 1): 1.1 * ease((G.X - 60) / 220), (1, 1): 1.6 * ease((G.Y - 260) / 180), (1, 2): 2.5 * ease((G.X - 330) / 80), (2, 3): 5 * ease((G.Y - 470) / 100)}.get((i, k), 0)
    S = build(UP, [A_, B_, C_, D_], [[(236, 20, 1.5), (300, 200, 40), (160, 340, 3), (40, 310, 40)], [(330, 90, 2), (240, 250, 50), (180, 350, 2), (300, 480, 30), (400, 440, 70)], [(60, 370, 3), (160, 390, 2), (235, 500, 45), (200, 580, 4)], [(330, 30, 1)]], [(250, 250, 34), (320, 130, 3), (165, 355, 6), (120, 360, 14)], An, rec, pens, drift=dr, dry=lambda G: G.anchors([(80, 80, 0), (120, 230, .5), (380, 200, .45), (300, 430, .8), (60, 520, .1), (260, 160, 0)]))
    print(len(S), round(time.time() - t0, 1)); show("t2a", S, UP, boxes=[(230, 200), (120, 330), (60, 60)]); print(round(time.time() - t0, 1))
