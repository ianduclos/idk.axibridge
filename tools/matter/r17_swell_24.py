"Touches and cracks. No shape."
from r17_swell_mix import *
import time
def surface(size, pens, amounts, scale, base, seed=1, crack=None, mixin=.45, medium=.35):
    G = Grid2(size); mm = G.anchors(scale) * np.exp(.25 * G.noise(30, seed + 5)); b = G.anchors(base) + .35 * G.noise(45, seed + 6); S = []; laid = np.zeros(G.X.shape)
    for k, pn in enumerate(pens):
        t = touches(G, mm * pn.get("size", 1), b + pn["off"], seed + 10 * k + 3, pn.get("stretch", 2.4), pn.get("turn", .45), pn.get("amount", .35)); v = np.maximum(G.anchors(amounts[k]) * np.exp(medium * G.noise(22, seed + 40 + k)), 0); v = mixin * v + (1 - mixin) * per(G, t, v)
        v = v * t["amt"] * (1 - .38 * t["u"]) * (1 + .7 * np.exp(-(t["rim"] / 1.1) ** 2)) * np.exp(.28 * lic(G.noise(.6, seed + 60 + k), t["ang"], 12))
        if pn.get("crack"): hole = np.clip(1.15 - gaussian_filter(laid, .5 / H_) / np.maximum(gaussian_filter(laid, 5 / H_), .25), 0, 1); v = v * hole ** 1.5 * 6
        L_ = np.clip(t["mm"] * pn["len"], 5, 60); s, d = marks(np.clip(v, 0, pn.get("top", 1.6)), t["ang"], pn["w"], pn["c"], L_, pn["bend"], 0., pn.get("start", .5), pn.get("stop", .1), seed + k, lmin=pn.get("lmin", 2.5), tries=2_000_000, left=True); S += s; laid += d; print(pn["c"], len(s), end=" ")
    return S
if __name__ == "__main__":
    t0 = time.time(); size = L.A2
    pens = [dict(c="#E3BC55", w=1., off=.7, len=1.6, bend=.008, size=1.3), dict(c="#D4656B", w=1., off=0., len=1.1, bend=.012), dict(c="#5F97B5", w=.7, off=-.5, len=1.2, bend=.012), dict(c="#4A2340", w=.3, off=.3, len=.9, bend=.03, size=.8, crack=1, stop=.05, start=.35)]
    am = [[(90, 330, .15), (150, 120, .5), (330, 200, 1.0), (520, 60, 1.0), (540, 350, .9), (300, 380, .35)], [(90, 330, .35), (150, 120, 1.3), (330, 200, .95), (520, 60, .12), (540, 350, .45), (300, 380, .8), (232, 300, 1.5)], [(90, 330, 1.35), (150, 120, .12), (330, 200, .45), (520, 60, .1), (540, 350, 1.1), (300, 380, 1.1), (232, 300, .1), (30, 40, .8)], [(90, 330, .9), (150, 120, .15), (330, 200, .3), (520, 60, .02), (540, 350, .5), (300, 380, .8)]]
    S = surface(size, pens, am, [(90, 330, 7), (150, 120, 40), (330, 200, 20), (520, 60, 62), (540, 350, 13), (300, 380, 9)], [(90, 330, .2), (150, 120, -.6), (330, 200, .7), (520, 60, 1.2), (540, 350, 2.), (300, 380, 1.4)], crack=1)
    print(len(S), round(time.time() - t0, 1)); show("t4a", S, size, boxes=[(200, 270), (380, 130), (60, 310)]); print(round(time.time() - t0, 1))
