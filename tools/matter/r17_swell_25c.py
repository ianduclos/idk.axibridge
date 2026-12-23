"All four pens everywhere; each stays away from one place."
from r17_swell_mix import *
import time
def go(nm, size, pens, seed, tot=.62, scale=62, thr=.45, boxes=(), save=None, why=""):
    t0 = time.time(); G = Grid2(size); S = []; W, H = size; ed = np.minimum(np.minimum(G.X, W - G.X), np.minimum(G.Y, H - G.Y)); rag = ease((ed - 15 - 5 * G.noise(12, seed + 9) - 2 * G.noise(2, seed + 8)) / 3)
    X = G.X + 14 * G.noise(12, seed + 1) + 3 * G.noise(2.5, seed + 3); Y = G.Y + 14 * G.noise(12, seed + 2) + 3 * G.noise(2.5, seed + 4); xy = [np.clip(Y / H_ - .5, 0, G.ny - 1), np.clip(X / H_ - .5, 0, G.nx - 1)]; ang = G.noise(55, seed + 5) * .8 + seed
    stiff = np.clip(2.1 * np.exp(.75 * G.noise(34, seed + 6)), .8, 7); soft = .06 + .55 * ease(.5 + .6 * G.noise(40, seed + 7))
    for k, pn in enumerate(pens):
        n = map_coordinates(G.noise(scale, seed + 20 + k), xy, order=1); here = ease((thr + soft - n) / soft); a = ang + pn.get("off", 0); v = tot * pn.get("amt", 1) * here * rag * np.exp(.3 * G.noise(8, seed + 30 + k)) * (1 + .4 * lic(G.noise(.8, seed + 40 + k), a, 24)).clip(.15, 2.2)
        s, d = eat(np.clip(v, 0, 1.2), stiff, pn["w"], pn["c"], seed=k + 1, ang=a, pull=.14, start=.4, stop=.03, lost=4.); S += s
    print(len(S), round(time.time() - t0, 1)); show(nm, S, size, boxes=boxes); print(round(time.time() - t0, 1))
    if save: L.save(save, S, why, T, size)
    return S
PEN = [dict(c="#DB9C9A", w=1., off=0.), dict(c="#8DB59B", w=1., off=1.1), dict(c="#E2BE5C", w=1., off=-.6), dict(c="#8A80B8", w=.7, off=.6)]
if __name__ == "__main__": go("t5d", (420, 594), PEN, 4, tot=.52, save="t02-the-one-that-stays-away", why="Four light pens in long scribbles, matted over everything. Each pen stays away from one or two places, and there the dirt clears into the colour of the other three.")
