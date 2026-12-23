"Forced through a neck."
from r17_swell_26d import *
def neck(nm, size, pins, N, pens, amounts, scale, soft, off, seed=1, mixin=.25, medium=.3, boxes=(), save=None, why="", flow=1.):
    t0 = time.time(); G = Grid2(size); d = G.sd(skin(pins, 0.)); T_ = G.anchors(soft); r = np.hypot(G.X - N[0], G.Y - N[1]); g = np.gradient(gaussian_filter(d, 5)); tan = np.arctan2(g[0], g[1]) + np.pi / 2; near = np.exp(-np.clip(d, 0, None) / 13) * .9
    mm = np.clip(np.minimum(G.anchors(scale), 4.5 + .19 * r) * np.exp(.22 * G.noise(26, seed + 5)), 4.5, 62); b0 = np.arctan2(G.Y - N[1], G.X - N[0]) + G.anchors(off) + .22 * G.noise(45, seed + 6); b = blend_angle([near + 1e-6, 1 - near + 1e-6], [tan, b0]); S = []; laid = np.zeros(G.X.shape); tight = np.exp(-r / 34); m = ease((d + .35 * T_ * G.noise(7, seed + 50) + .1 * T_ * G.noise(1.5, seed + 51)) / T_ + .3)
    for k, pn in enumerate(pens):
        t = touches(G, mm * pn.get("size", 1), b + pn["off"] * (1 - .6 * near) * (1 - .6 * tight), seed + 10 * k + 3, 2.4, pn.get("turn", .4), pn.get("amount", .35)); v = np.maximum(G.anchors(amounts[k]) * np.exp(medium * G.noise(22, seed + 40 + k)), 0); v = mixin * v + (1 - mixin) * per(G, t, v); mk = np.where(T_ > 8, .2 * m + .8 * per(G, t, m), m)
        v = v * mk * (1 + pn.get("press", .5) * tight) * t["amt"] * (1 - .38 * t["u"]) * (1 + .7 * np.exp(-(t["rim"] / 1.1) ** 2)) * np.exp(.28 * lic(G.noise(.6, seed + 60 + k), t["ang"], 12))
        if pn.get("crack"): hole = np.clip(1.15 - gaussian_filter(laid, .5 / H_) / np.maximum(gaussian_filter(laid, 5 / H_), .25), 0, 1); v = v * hole ** 1.5 * 6 * (d > 0)
        lm = pn.get("lmin", 4); s, dd = marks(np.clip(v, 0, 1.5), t["ang"], pn["w"], pn["c"], np.clip(t["mm"] * pn["len"], 4.5, 60), pn["bend"], 0., pn.get("start", .6), pn.get("stop", .1), seed + k, lmin=lm, tries=1_500_000, left=True); S += s; laid += dd
    print(len(S), round(time.time() - t0, 1)); show(nm, S, size, boxes=boxes); print(round(time.time() - t0, 1))
    if save:          # kept standing: a quarter turn against the clock
        L.save(save, [{**q, "p": np.c_[q["p"][:, 1], size[0] - q["p"][:, 0]]} for q in S], why, T, (size[1], size[0]))
SHAPE = [(-40, -40, 0, 0), (246, -40, .26, 0), (336, 158, -.22, 0), (374, 213, 0, 0), (548, 112, -.4, 0), (572, 138, .55, 0), (553, 156, -.13, 0), (474, 306, .3, 0), (455, 314, -.15, 0), (372, 226, -.16, 0), (322, 290, .46, 0), (132, 398, 0, 0), (96, 372, -.12, 0), (-40, 402, 0, 0)]
PEN4 = [dict(c="#DDB46A", w=1.5, off=.6, len=2.2, bend=.006, size=1.25), dict(c="#C9624F", w=1., off=0., len=1.8, bend=.012), dict(c="#4F8C94", w=1., off=-.5, len=1.8, bend=.012), dict(c="#4A2340", w=.4, off=.3, len=1.2, bend=.03, size=.8, crack=1, stop=.05, start=.4, lmin=3, press=1.2)]
#          far left top     belly          low left       towards neck     neck             behind it       tip            low end
AT = [(40, 50), (170, 170), (110, 340), (290, 200), (373, 220), (440, 210), (550, 130), (465, 300)]
VAL = [(.95, .55, .75, .45, .5, .35, .8, .25), (.12, .85, .5, 1.0, .75, .35, .06, .5), (.05, .1, .6, .35, .75, .95, .3, .9), (.02, .18, .35, .4, .9, .45, .05, .4)]
if __name__ == "__main__":
    am = [[(x, y, v) for (x, y), v in zip(AT, q)] for q in VAL]
    neck("t8a", L.A2, SHAPE, (373, 220), PEN4, am, [(60, 60, 60), (170, 170, 40), (110, 340, 22), (470, 200, 20), (550, 130, 14), (465, 300, 11)], [(200, 40, 14), (320, 130, 1.5), (373, 220, 1), (450, 165, 1.2), (560, 135, 1.2), (500, 250, 2), (460, 312, 1.2), (230, 360, 2.5), (60, 385, 30)], [(60, 60, .5), (200, 300, -.4), (373, 220, 0), (500, 200, .2)], seed=3, boxes=[(345, 196), (130, 130), (520, 100)],
         save=sys.argv[1] if len(sys.argv) > 1 else None, why="A large mass of touches forced through a neck a centimetre wide. The touches run towards it, become crumbs, and come out as another mixture of the same four pens.")
