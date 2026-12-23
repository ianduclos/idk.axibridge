"Hungry lines, four light inks of nearly the same weight. The dirt is only where they meet."
from r17_swell_mix import *
import time
if __name__ == "__main__":
    t0 = time.time(); size = L.A2; G = Grid2(size); S = []
    P = [(60, 60), (220, 60), (420, 60), (560, 50), (50, 220), (200, 210), (350, 200), (480, 210), (570, 240), (90, 380), (260, 380), (410, 350), (540, 380)]
    am = [[-.2, .55, .15, -.1, .5, 1.0, .75, .15, -.1, .3, .9, .5, -.1], [-.3, .1, .75, .5, -.1, .15, .75, 1.0, .5, -.2, .1, .75, .35], [-.2, .8, .7, -.1, .15, .15, .55, .1, -.2, -.1, .1, .6, .1], [-.3, -.1, .1, .15, .3, .15, .8, .7, .05, .1, .75, .95, .1]]
    stiff = np.clip(G.anchors([(x, y, v) for (x, y), v in zip(P, [7, 5, 2.5, 7, 6, 4, .9, 1.4, 7, 7, 3, 1., 6])]) * np.exp(.3 * G.noise(14, 4)), .8, 8); cl = np.clip((3.2 - stiff) / 2, 0, 1)
    pens = [("#DB9C9A", 1.5), ("#8DB59B", 1.), ("#E2BE5C", 1.), ("#8A80B8", .7)]; ang = G.noise(60, 9) * .6 + 2.6
    X = G.X + 18 * G.noise(24, 1) + 9 * cl * G.noise(4, 11); Y = G.Y + 18 * G.noise(24, 2) + 9 * cl * G.noise(4, 12); xy = [np.clip(Y / H_ - .5, 0, G.ny - 1), np.clip(X / H_ - .5, 0, G.nx - 1)]
    for k, (c, w) in enumerate(pens):
        a = ang + [0, 1.1, -.5, .6][k]; v = map_coordinates(G.anchors([(x, y, q) for (x, y), q in zip(P, am[k])], 3), xy, order=1); v = np.clip(v - .05, 0, 1.2) * np.exp(.4 * G.noise(9, 30 + k)) * (1 + .45 * lic(G.noise(.8, 40 + k), a, 26)).clip(.15, 2.2) * (.62 + .25 * cl)
        s, d = eat(np.clip(v, 0, 1.3), stiff * (1.4 - .15 * k), w, c, seed=k + 1, ang=a, pull=.16, start=.4, stop=.03, lost=5.); S += s; print(c, len(s), end=" ")
    show("t5b", S, size, boxes=[(320, 180), (170, 180), (380, 330)]); print(round(time.time() - t0, 1))
