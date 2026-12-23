"""Frottage. Nothing is drawn but the rubbing: strokes go back and forth, and mark only where a hidden relief holds the paper up."""
from r17_rib_kit import *
rng = np.random.default_rng(5); W = .5; C = INK; RP = 9.5
_, _, O = limb([(20, 470, 60), (84, 380, 58), (150, 276, 50), (214, 190, 30), (276, 140, 15), (334, 128, 20), (376, 160, 40), (420, 196, 44), (462, 170, 22), (490, 118, 9), (512, 78, 13), (524, 52, 17), (530, 30, 6)])
shapely.prepare(O)
def relief(p):
    q = shapely.points(p); d = shapely.distance(O.boundary, q) * np.where(shapely.contains(O, q), 1, -1); f = ((p[:, 0] - 40) / RP + .5) % 1 - .5
    rib = 1 - (2.05 * f) ** 2; tent = .75 * np.exp(-np.maximum(-d, 0) / 4.5)
    return np.where(d > 0, .62 + .5 * ease(d / 2.2) - .3 * ease((d - 6) / 26), rib - tent)
S = []
def rub(c, w, h, angle, force, bow=8., step=(.54, .7), seed=0, lean=1.):
    "One bout of rubbing round c: strokes w long, going down over h, at an angle. Presses most a little before its middle."
    rng = np.random.default_rng(seed); u = A([np.cos(angle), np.sin(angle)]); n = A([-u[1], u[0]]); y = -h / 2; l = r = 0.
    wander = gaussian_filter1d(rng.normal(size=4000), 60) * 60 * np.sqrt(3); k = 0
    while y < h / 2:
        v = y / h * 2; l += .25 * (rng.normal(0, 9) - l); r += .25 * (rng.normal(0, 9) - r); half = w / 2 * (1 - abs(v) ** 3.2) ** .5; a, z = -half + wander[k] * .5 + l, half + wander[k + 1500] * .5 + r; k += 1; y += rng.uniform(*step)
        if z - a < 12: continue
        x = np.arange(a, z, .25); p = c + x[:, None] * u + (y + bow * (x / w * 2) ** 2 + np.cumsum(rng.normal(0, .01, len(x))))[:, None] * n; t = (x - a) / (z - a)
        P = force * np.sin(np.pi * t ** lean) ** .55 * (1 - .75 * abs(v) ** 2.5) + rng.normal(0, .03); on = relief(p) + gaussian_filter1d(rng.normal(size=len(x)), 1.5) * .06 > 1 - P; e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
        for i, j in zip(e[::2], e[1::2]):
            if j - i > 3: S.append(line(p[i:j], W, C))
rub(A([170, 132]), 270, 170, -.30, .78, seed=1)
rub(A([232, 262]), 330, 190, -.16, .9, seed=2, lean=.85)
rub(A([506, 76]), 96, 74, -.42, .62, seed=3, bow=3)
S = L.crop(S, (10, 10, 574, 400))
if sys.argv[1] == 'save': L.save('a03-rubbed-twice', S, 'Nothing is drawn but a rubbing: black strokes that mark only where hidden ribs, and one hidden form across them, hold the paper up. A second small patch finds the other end.', T)
else: show(sys.argv[1], S, T, boxes=[(200, 130, 120, 90), (450, 40, 110, 80)])
