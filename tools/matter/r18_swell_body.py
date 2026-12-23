"Bodies for the layouts, with the marks of r17_swell_mix. One target per pen for the whole sheet; what differs from shape to shape is amount, direction, size and kind."
from r18_swell_plain3 import *
from r17_swell_mix import Grid2, marks, eat, touches, per, lic, blend_angle, H_, gaussian_filter
import time
def flank(G, d, blur=6): g = np.gradient(gaussian_filter(d, blur)); return np.arctan2(g[0], g[1]) + np.pi / 2
def body(nm, pens, spec, seed=1, cap=1.95, boxes=(), save=None, why="", turn=None, only=None):
    """spec[shape] = dict(kind 'touch' | 'drag' | 'mat', amt = per pen a number or anchors, ang = map or f(G, d), mm = touch size (map/anchors), edge = softness anchors,
    push = (other shapes, pen indices, mm): these pens are pressed away from the contact and pile up behind it)"""
    t0 = time.time(); size, S_ = ALL[nm](); G = Grid2(size); V = [np.zeros(G.X.shape) for _ in pens]; ang = np.zeros(G.X.shape); mm = np.full(G.X.shape, 20.); Lf = np.ones(G.X.shape); drag = np.zeros(G.X.shape, bool); mats = []; an = lambda v: G.anchors(v) if isinstance(v, (list, tuple)) else np.full(G.X.shape, float(v))
    for i, (k, sh) in enumerate(S_.items()):
        s = spec[k]; g = crop(sh, size); d = G.sd(g); T_ = an(s.get("edge", 1.)); zone = d > -45; m = ease((d + .35 * T_ * G.noise(6, seed + 50 + i) + .1 * T_ * G.noise(1.5, seed + 70 + i)) / T_ + s.get('out', .75)) * zone; a = s["ang"](G, d) if callable(s["ang"]) else an(s["ang"]); near = np.exp(-np.clip(d, 0, None) / s.get("hug", 9)) * s.get("tight", .8); a = blend_angle([near + 1e-6, 1 - near + 1e-6], [flank(G, d), a]); inn = d > -3
        if s["kind"] == "mat": mats.append((k, s, m, a)); continue
        ang[inn] = a[inn]; mm[inn] = (s["mm"](G) if callable(s["mm"]) else an(s["mm"]))[inn]; drag |= inn & (s["kind"] == "drag"); Lf[inn] = s.get("long", 1.)
        P = [(G.sd(crop(S_[o], size)), w, r) for o, w, r in s.get("push", ())]
        for j in range(len(pens)):
            v = an(s["amt"][j]) * np.exp(s.get("medium", .3) * G.noise(20, seed + 90 + 7 * i + j))
            for do, w, r in P:
                if j in w: u = -do / r; v = v * (1 - .93 * np.exp(-(u / .55) ** 2)) * (1 + .9 * np.exp(-((u - 1.25) / .42) ** 2))
            if s["kind"] == "drag": v = v * (1 + s.get("streak", .8) * lic(G.noise(s.get("fine", .9), seed + 200 + 5 * i + j), a, s.get("grain", 70))).clip(0, 2.1)
            V[j] = np.where(inn, np.maximum(v, 0) * m, V[j])
    tot = sum(V); f = np.minimum(1, cap / np.maximum(tot, 1e-6)); laid = np.zeros(G.X.shape); S = []
    for j, pn in enumerate(pens):
        t = touches(G, np.clip(mm * pn.get("size", 1), 4.5, 60), ang + np.where(drag, .12, 1.) * pn["off"], seed + 10 * j + 3, 2.4, pn.get("turn", .4), .3); v = .25 * V[j] + .75 * np.minimum(per(G, t, V[j]), 2.2 * V[j] + .02 * (V[j] > .01)); aa = np.where(drag, ang + .05 * G.noise(12, seed + 300 + j) + .1 * pn["off"], t["ang"])
        w = v * t["amt"] * (1 - .38 * t["u"]) * (1 + .6 * np.exp(-(t["rim"] / 1.1) ** 2)) * np.exp(.28 * lic(G.noise(.6, seed + 60 + j), t["ang"], 12)); w = np.where(drag, V[j], w) * f
        if pn.get("crack"): hole = np.clip(1.15 - gaussian_filter(laid, .5 / H_) / np.maximum(gaussian_filter(laid, 5 / H_), .25), 0, 1); w = np.where(drag, w, w * hole ** 1.5 * 6)
        q, dd = marks(np.clip(w, 0, 1.45), aa, pn["w"], pn["c"], np.where(drag, 46 * Lf, np.clip(t["mm"] * pn["len"], 4.5, 60)), pn["bend"], 0., pn.get("start", .55), pn.get("stop", .1), seed + j, lmin=pn.get("lmin", 4), tries=1_500_000, left=True); S += q; laid += dd
    for k, s, m, a in mats:
        for j, pn in enumerate(pens):
            am = an(s["amt"][j]) * m
            if am.max() > .05: S += eat(am * np.exp(.3 * G.noise(6, seed + 400 + j)), an(s.get("stiff", 1.6)), pn["w"], pn["c"], seed=seed + 40 + j, ang=a + pn["off"], pull=.15, start=.35, stop=.06, lost=.8)[0]
    if turn == 180: S = [{**q, "p": A(size) - q["p"]} for q in S]
    if turn == 90: S = [{**q, "p": np.c_[q["p"][:, 1], size[0] - q["p"][:, 0]]} for q in S]; size = size[::-1]
    if turn == -90: S = [{**q, "p": np.c_[size[1] - q["p"][:, 1], q["p"][:, 0]]} for q in S]; size = size[::-1]
    print(nm, len(S), round(time.time() - t0, 1)); show(nm if only is None else only, S, size, boxes); print(round(time.time() - t0, 1))
    if save: L.save(save, S, why, T, size)
    return S
def show(name, S, size, boxes):
    from PIL import Image
    f = L.look(name, S, T, size); a = Image.open(f); a.thumbnail((1400, 1400)); C = []; lo = A([s["p"].min(0) for s in S]); hi = A([s["p"].max(0) for s in S])
    for x, y in boxes: k = np.flatnonzero((hi[:, 0] > x - 2) & (lo[:, 0] < x + 62) & (hi[:, 1] > y - 2) & (lo[:, 1] < y + 47)); C.append(L.paint([S[i] for i in k], size, 15, (x, y, 60, 45)))
    Z = Image.new("RGB", (a.width + 910, max(a.height, 685 * len(C))), "#888"); Z.paste(a, (0, 0))
    for i, g in enumerate(C): Z.paste(g, (a.width + 10, i * 685))
    Z.save(f.with_name(name + "-all.jpg"), quality=88)
def through(N, off): return lambda G, d: np.arctan2(G.Y - N[1], G.X - N[0]) + G.anchors(off) + .2 * G.noise(45, 9)
def shrink(N, anchors, k=.17, lo=4.5): return lambda G: np.clip(np.minimum(G.anchors(anchors), lo + k * np.hypot(G.X - N[0], G.Y - N[1])) * np.exp(.2 * G.noise(26, 5)), lo, 60)
