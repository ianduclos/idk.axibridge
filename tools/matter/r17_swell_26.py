"Four skins on the same pins."
from r17_swell_mix import *
import time
def skin(pins, tight): return arc([(x, y, b + s * tight) for x, y, b, s in pins])
def fields(G, pins, pens, seed, soft, tot, curl, holes=.85, furry=()):
    base = G.sd(skin(pins, 0.)); g = np.gradient(gaussian_filter(base, 9)); pull = np.arctan2(g[0], g[1]) + np.pi / 2; P = A([p[:2] for p in pins]); near = np.min([np.hypot(G.X - x, G.Y - y) for x, y in P], 0)
    stiff = np.clip(curl * np.exp(.5 * G.noise(26, seed + 6)) + 5 * np.exp(-near / 28) + 4 * np.exp(-np.clip(base, 0, None) / 9), .8, 8); out = []
    X = G.X + 9 * G.noise(10, seed + 1) + 2.5 * G.noise(2.5, seed + 3); Y = G.Y + 9 * G.noise(10, seed + 2) + 2.5 * G.noise(2.5, seed + 4); xy = [np.clip(Y / H_ - .5, 0, G.ny - 1), np.clip(X / H_ - .5, 0, G.nx - 1)]; T_ = G.anchors(soft)
    for k, pn in enumerate(pens):
        d = G.sd(skin(pins, pn["tight"])); m = ease((d + .3 * T_ * G.noise(5, seed + 50) + .12 * T_ * G.noise(1.2, seed + 51)) / T_ + .3); n = map_coordinates(G.noise(44, seed + 20 + k), xy, order=1); s = .1 + .5 * ease(.5 + .6 * G.noise(30, seed + 7)); here = ease((holes + s - n) / s)
        a = pull + pn.get("off", 0) + .35 * G.noise(30, seed + 60 + k); v = tot * pn.get("amt", 1) * m * here * np.exp(.3 * G.noise(8, seed + 30 + k)) * (1 + .4 * lic(G.noise(.8, seed + 40 + k), a, 24)).clip(.15, 2.2) * (1 + .5 * np.exp(-near / 10)); out.append((np.clip(v, 0, 1.2), stiff, a))
    return out
def go(nm, size, pins, pens, seed, soft, tot=.55, curl=2., boxes=(), extra=(), save=None, why="", **k):
    t0 = time.time(); G = Grid2(size); S = list(extra)
    for i, (pn, (v, st, a)) in enumerate(zip(pens, fields(G, pins, pens, seed, soft, tot, curl, **k))): s, d = eat(v, st, pn["w"], pn["c"], seed=i + 1, ang=a, pull=.2, start=.4, stop=.05, lost=1.4); S += s
    print(len(S), round(time.time() - t0, 1)); show(nm, S, size, boxes=boxes); print(round(time.time() - t0, 1))
    if save: L.save(save, S, why, T, size)
    return S
PINS = [(48, 336, .20, .16), (506, 62, 0, 0), (541, 88, -.45, .1), (508, 124, 0, 0), (524, 150, .55, .1), (484, 168, -.10, .16), (438, 396, 0, 0), (408, 402, 0, 0), (322, 262, -.24, .2), (142, 376, .5, .1), (92, 352, -.3, .0)]
PENS = [dict(c="#D98873", w=1., tight=1., off=0.), dict(c="#DDB04E", w=1., tight=.35, off=.5), dict(c="#5E9AA0", w=1., tight=-.35, off=-.4), dict(c="#9A6E9E", w=.7, tight=-1., off=.2)]
if __name__ == "__main__": go("t6a", L.A2, PINS, PENS, 3, [(48, 336, 2), (280, 90, 3), (500, 100, 1.5), (450, 280, 12), (420, 398, 1.5), (365, 330, 1.5), (240, 310, 22), (120, 370, 2)], boxes=[(484, 60), (230, 100), (330, 230)])
