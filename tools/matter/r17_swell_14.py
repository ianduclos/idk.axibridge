"Rows run out while the line swells."
from r17_swell_lib import *
import sys
def fall(size, w, ang, first, grow, x0, x1, seed=2):
    "strokes from top to bottom, each step grow times the last; their outer ends are not a frame"
    r = np.random.default_rng(seed); y, st, S = -40., first, []; u = A([np.cos(ang), np.sin(ang)])
    while y < size[1] + 60:
        a, b = x0(y), x1(y); S.append(dict(p=A([[a, y + a * np.tan(ang)], [b, y + b * np.tan(ang)]]), w=w, c=INK)); y += st; st *= grow
    return S
if __name__ == "__main__":
    for nm, h, sd, box, turn, w in [("q14a", "dance_fluidity", 4, (-10, -40, 420, 640), 0, 3.), ("q14b", "mime_dragon", 7, (0, -60, 420, 660), 0, 3.)]:
        p = silk(fit([hand(h, sd, 1.3, (0, 0, 100, 100))[0]], box, turn)[0], 4); p = p if p[0, 1] < p[-1, 1] else p[::-1]; yy = np.clip(p[:, 1] / 594, 0, 1)
        r = .5 + 44 * yy ** 1.5 * (.35 + .65 * swell(p, 0, 1, "breath", 40, 0, 5))
        S = L.crop(outside(fall(UP, w, -.09, 2.85, 1.036, lambda y: 14, lambda y: 406), body(p, r)), (11, 11, 398, 572)); show(nm, S, T, UP, [(100, 60, 90, 90), (200, 380, 90, 90)])
