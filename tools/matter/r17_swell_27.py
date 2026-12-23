"Something pulled open in a surface of touches."
from r17_swell_26d import *
def surf(nm, size, pins, pens, amounts, scale, base, soft, squeeze, seed=1, mixin=.25, medium=.3, threads=(), boxes=(), save=None, why=""):
    t0 = time.time(); G = Grid2(size); d = -G.sd(skin(pins, 0.)); T_ = G.anchors(soft); g = np.gradient(gaussian_filter(d, 6)); tan = np.arctan2(g[0], g[1]) + np.pi / 2; q = G.anchors(squeeze); near = np.exp(-np.clip(d, 0, None) / 26)
    mm = np.clip(G.anchors(scale) * np.exp(.25 * G.noise(30, seed + 5)) * (1 - .72 * near * q), 5, 60); b0 = G.anchors(base) + .35 * G.noise(45, seed + 6); b = blend_angle([1.6 * near + 1e-6, 1 - near + 1e-6], [tan, b0]); S = []; laid = np.zeros(G.X.shape); m = ease((d + .35 * T_ * G.noise(7, seed + 50) + .1 * T_ * G.noise(1.5, seed + 51)) / T_ + .3)
    for k, pn in enumerate(pens):
        t = touches(G, mm * pn.get("size", 1), b + pn["off"] * (1 - .7 * near), seed + 10 * k + 3, 2.4, pn.get("turn", .5), pn.get("amount", .35)); v = np.maximum(G.anchors(amounts[k]) * np.exp(medium * G.noise(22, seed + 40 + k)), 0); v = mixin * v + (1 - mixin) * per(G, t, v); mk = np.where(T_ > 8, .2 * m + .8 * per(G, t, m), m)
        v = v * mk * (1 + pn.get("press", .3) * near * q) * t["amt"] * (1 - .38 * t["u"]) * (1 + .7 * np.exp(-(t["rim"] / 1.1) ** 2)) * np.exp(.28 * lic(G.noise(.6, seed + 60 + k), t["ang"], 12))
        if pn.get("crack"): hole = np.clip(1.15 - gaussian_filter(laid, .5 / H_) / np.maximum(gaussian_filter(laid, 5 / H_), .25), 0, 1); v = v * hole ** 1.5 * 6 * (d > 0)
        s, dd = marks(np.clip(v, 0, 1.5), t["ang"], pn["w"], pn["c"], np.clip(t["mm"] * pn["len"], 5, 60), pn["bend"], 0., pn.get("start", .6), pn.get("stop", .1), seed + k, lmin=pn.get("lmin", 5), tries=1_500_000, left=True); S += s; laid += dd
    P = A([p[:2] for p in pins], float)
    for i, j, n, k in threads: S += cut(bundle2(tuple(P[i]), tuple(P[j]), [dict(pens[k], tight=0.)], seed + 31 * i + j, n, .03), size)
    print(len(S), round(time.time() - t0, 1)); show(nm, S, size, boxes=boxes); print(round(time.time() - t0, 1))
    if save: L.save(save, S, why, T, size)
HOLE = [(88, 196, -.09, 0), (462, 96, 0, 0), (640, 44, 0, 0), (640, 262, 0, 0), (476, 236, .5, 0), (462, 252, 0, 0), (470, 276, .21, 0), (152, 330, -.6, 0), (134, 322, 0, 0), (122, 344, .3, 0), (106, 316, -.5, 0), (96, 326, .24, 0)]
PEN3 = [dict(c="#D9A79C", w=1.5, off=.7, len=2.2, bend=.006, size=1.3), dict(c="#93A04A", w=1., off=0., len=1.8, bend=.012, turn=.6), dict(c="#5C86A0", w=1., off=-.5, len=1.8, bend=.012, turn=.6), dict(c="#54203A", w=.4, off=.3, len=1.2, bend=.03, size=.8, crack=1, stop=.05, start=.4, lmin=3.5, press=1.6)]
AM = [[(60, 60, .85), (260, 60, .35), (460, 40, .9), (560, 330, .3), (300, 390, .8), (60, 380, .2)], [(60, 60, .1), (260, 60, .75), (460, 40, .3), (560, 330, .7), (300, 390, .25), (60, 380, .6)], [(60, 60, .2), (260, 60, .7), (460, 40, .05), (560, 330, .85), (300, 390, .45), (60, 380, .8)], [(60, 60, .08), (260, 60, .5), (460, 40, .05), (560, 330, .35), (300, 390, .5), (60, 380, .6)]]
if __name__ == "__main__":
    surf("t7a", L.A2, HOLE, PEN3, AM, [(60, 60, 46), (260, 60, 16), (460, 40, 40), (560, 330, 24), (300, 390, 13), (60, 380, 9)], [(60, 60, .9), (300, 60, -.3), (520, 330, 1.4), (120, 380, .3)], [(280, 140, 1.2), (110, 330, 1.2), (470, 255, 1.2), (330, 360, 32), (200, 345, 3), (540, 70, 14)], [(280, 140, 1), (110, 330, 1), (400, 330, .15), (540, 240, .5)], seed=2, threads=((0, 4, 1, 3), (8, 1, 1, 3), (10, 5, 1, 2)), boxes=[(84, 290), (250, 95), (300, 325)],
         save=sys.argv[1] if len(sys.argv) > 1 else None, why="An opening in a surface of touches: three light pens mixed in small patches, a dark one in their cracks. Squeezed along the upper edge, slack along the lower, spilling over in one place.")
