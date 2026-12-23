"Three masses pressed into each other, one stiff thing caught between them."
from r17_swell_mix import *
import time
t0 = time.time(); G = Grid2(); X, Y = G.X, G.Y
OCH, MAD, TEA, VIO = "#D99A2B", "#B8374A", "#1F6F78", "#6B5876"
a = G.sd(arc([(-40, -40, 0), (292, -40, -.12), (350, 92, .62), (206, 292, 0), (128, 236, -.42), (-40, 322, 0)]))
b = G.sd(arc([(176, 470, 0), (196, 300, -.38), (372, 168, 0), (470, 128, .16), (560, 300, .3), (500, 470, 0)]))
c = G.sd(arc([(318, 34, 0), (344, 18, 0), (620, 176, 0), (620, 250, 0), (420, 160, -.1)]))
D = [a, b, c]
Ts = [G.anchors([(320, 40, 2), (340, 180, 26), (215, 285, 1), (120, 240, 3), (40, 300, 60)]), G.anchors([(190, 380, 45), (220, 270, 2), (330, 200, 30), (470, 130, 1), (545, 260, 4), (520, 400, 50)]), G.anchors([(320, 30, 1), (450, 90, 1), (590, 170, 14), (520, 210, 30), (400, 140, 3)])]
fur = G.noise(1.6, 3); m = [ease((d + .25 * t * (1 + .35 * fur)) / t) for d, t in zip(D, Ts)]; tau = G.anchors([(330, 200, 20), (240, 270, 5), (430, 150, 2), (360, 110, 10)])
z = np.stack([d / tau for d in D]); z = np.where(np.stack(m) > .01, z, -60); e = np.exp(np.clip(z - z.max(0), -50, 0)); w = e / e.sum(0); press = 1 - (w ** 2).sum(0); W = [q * k for q, k in zip(m, w)]
g = [np.gradient(gaussian_filter(d, 14)) for d in D]
An = [np.arctan2(g[0][1], -g[0][0]) + .5 * G.noise(16, 5), np.arctan2(Y - 150, X - 380) + .35 * G.noise(11, 6), np.full_like(X, .52) + .1 * G.noise(20, 7)]
ang = blend_angle([q + 1e-6 for q in W], An)
gr = [lic(G.noise(.6, 11), An[0], 16), lic(G.noise(.8, 12), An[1], 34), lic(G.noise(.5, 13), An[2], 60)]
dep = [np.clip(.62 + .34 * k + .3 * G.noise(24, 20 + i), .05, 1.5) for i, k in enumerate(gr)]
#        ochre mad teal vio
rec = [(.55, 1.15, .0, .25), (.75, .0, 1.05, .15), (.1, .25, .35, 1.1)]
sh = [ease((X + Y - 120) / 380), ease((560 - X) / 330), ease((X - 340) / 200)]          # the recipe drifts inside a mass
C = []
for k in range(4):
    v = 0
    for i in range(3): r = rec[i][k]; r = r * (1 + (.6 if k in (0, 3) else -.45) * (sh[i] - .5) * 2) ; v = v + W[i] * dep[i] * r
    C.append(np.clip(v * (1 + 1.3 * press), 0, 1.7))
S = marks(C[0], ang, .7, OCH, 11, .03, .35, seed=1) + marks(C[1], ang, .5, MAD, 7 + 10 * W[0], .05, -.2, seed=2) + marks(C[2], ang, .5, TEA, 24, .012, 0, seed=3) + marks(C[3], ang, .3, VIO, 9, .06, .9, seed=4)
print(len(S), round(time.time() - t0, 1)); show("t1a", S, boxes=[(270, 190), (400, 110), (90, 120)]); print(round(time.time() - t0, 1))
