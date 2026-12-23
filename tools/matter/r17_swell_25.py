"Hungry lines."
from r17_swell_mix import *
import time
if __name__ == "__main__":
    t0 = time.time(); size = L.A2; G = Grid2(size); S = []
    P = [(80, 90), (230, 70), (420, 90), (550, 60), (90, 300), (270, 230), (430, 260), (550, 340), (250, 390), (380, 395)]
    am = [(.9, .7, .35, .5, .5, .9, .2, .6, .25, .1), (.15, .7, .8, .35, .1, .35, .75, .9, .5, .2), (.05, .1, .5, .1, .75, .8, .6, .1, .9, .6), (.0, .05, .12, .0, .55, .1, .75, .1, .7, 1.0)]
    st = [(5, 3, 1.6, 6, 1.4, 3, 1.1, 5, 1.6, 1.)]; stiff = np.clip(G.anchors([(x, y, v) for (x, y), v in zip(P, st[0])]) * np.exp(.35 * G.noise(16, 4)), .9, 7)
    pens = [("#CF9AA0", 1.5), ("#7F9E83", 1.), ("#A0573A", .7), ("#2C3A5E", .5)]; ang = G.noise(50, 9) * .8 + .4
    X = G.X + 26 * G.noise(20, 1) + 7 * G.noise(4, 11); Y = G.Y + 26 * G.noise(20, 2) + 7 * G.noise(4, 12); xy = [np.clip(Y / H_ - .5, 0, G.ny - 1), np.clip(X / H_ - .5, 0, G.nx - 1)]
    for k, (c, w) in enumerate(pens):
        v = map_coordinates(G.anchors([(x, y, a) for (x, y), a in zip(P, am[k])]), xy, order=1) * np.exp(.35 * G.noise(12, 30 + k)); v = np.clip(1.25 * v - .06, 0, 1.4) * (1 + .3 * lic(G.noise(.8, 40 + k), ang + k * .8, 16)).clip(.2, 2)
        s, d = eat(v, stiff * (1.5 - .2 * k), w, c, seed=k + 1, ang=ang + k * .8, pull=.12); S += s; print(c, len(s), round(time.time() - t0, 1), end=" ")
    show("t5a", S, size, boxes=[(230, 200), (400, 300), (60, 60)]); print(round(time.time() - t0, 1))
