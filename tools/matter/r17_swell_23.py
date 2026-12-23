"Touches. Two masses lean on each other; every pen has its own patchwork."
from r17_swell_mix import *
import time
def build(size, shapes, edges, tau, base, rec, pens, press_=.4, seed=1, drift=None, fine=.4):
    G = Grid2(size); d = [G.sd(s) for s in shapes]; f = G.noise(1., seed + 50); big = G.noise(7, seed + 51)
    m = [ease((q + .35 * t * (1 + .7 * big) + .15 * t * f) / t) for q, t in zip(d, [G.anchors(e) for e in edges])]; t = G.anchors(tau) * np.exp(.4 * big)
    z = np.where(np.stack(m) > .01, np.stack([q / t for q in d]), -60); e = np.exp(np.clip(z - z.max(0), -50, 0)); w = e / e.sum(0); press = 1 - (w ** 2).sum(0); W = [q * k for q, k in zip(m, w)]; b = base(G, d, W); S = []
    for k, pn in enumerate(pens):
        a, am = patches(G, pn["patch"], seed + 10 * k + 3, b + pn["off"], pn.get("turn", .6), pn.get("amount", .35)); v = sum(W[i] * rec[i][k] * (drift(G, d, i, k) if drift else 1) for i in range(len(W))); v = v * am * (1 + press_ * press) * np.exp(fine * G.noise(1.5, seed + 90 + k))
        S += marks(np.clip(v, 0, pn.get("top", 1.7)), a, pn["w"], pn["c"], pn["len"], pn["bend"], 0., pn.get("start", .5), pn.get("stop", .1), seed + k, lmin=pn.get("lmin", 2.5), tries=2_000_000)
    return S
if __name__ == "__main__":
    t0 = time.time(); size = L.A2
    A_ = arc([(74, 66, .24), (326, 44, 0), (350, 150, -.3), (300, 246, .5), (176, 376, 0), (56, 322, .16)]); B_ = arc([(372, 24, 0), (556, 62, .1), (574, 240, .42), (404, 398, 0), (318, 336, -.2), (312, 250, .28), (358, 152, 0)]); C_ = arc([(96, 392, 0), (330, 366, 0), (336, 374, 0), (104, 404, 0)])
    base = lambda G, d, W: blend_angle([q + 1e-6 for q in W], [np.full_like(G.X, 1.9) + .3 * G.noise(40, 5), np.full_like(G.X, .5) + .3 * G.noise(40, 6), np.full_like(G.X, -.12)])
    pens = [dict(c="#E3BC55", w=1., patch=34, len=22, bend=.01, off=.9), dict(c="#D4656B", w=.7, patch=22, len=13, bend=.03, off=0.), dict(c="#5F97B5", w=.7, patch=26, len=15, bend=.02, off=-.6), dict(c="#5B2A4C", w=.4, patch=17, len=9, bend=.05, off=.4)]
    rec = [(.5, 1.25, .1, .16), (.25, .16, 1.2, .14), (.1, .3, .5, 1.3)]
    def drift(G, d, i, k): return {(0, 0): .5 + 1.9 * ease((G.X - 120) / 200), (0, 1): 1.15 - .5 * ease((G.Y - 230) / 130), (0, 2): 1 + 5 * ease((130 - G.X) / 90), (1, 0): .4 + 4.2 * ease((G.Y - 190) / 170), (1, 1): 1 + 4.5 * ease((G.X - 470) / 90), (0, 3): 1 + 3 * np.exp(-((d[0] - 7) / 9) ** 2) * ease((G.Y - 220) / 60), (1, 3): .6 + 3 * np.exp(-((d[1] - 7) / 9) ** 2) * ease((350 - G.X) / 60)}.get((i, k), 1)
    S = build(size, [A_, B_, C_], [[(80, 80, 45), (330, 60, 1.5), (340, 180, 30), (180, 370, 1.5), (60, 250, 14)], [(380, 40, 1.5), (560, 70, 30), (570, 250, 2), (480, 370, 50), (400, 395, 1.5), (318, 330, 3)], [(200, 380, 1)]], [(325, 200, 26), (355, 120, 2), (305, 300, 5)], base, rec, pens, drift=drift)
    print(len(S), round(time.time() - t0, 1)); show("t3a", S, size, boxes=[(290, 180), (150, 320), (470, 60)]); print(round(time.time() - t0, 1))
