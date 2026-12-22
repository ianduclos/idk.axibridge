"""Corrections and larger compositions."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
from wild_core import *
from wild_b import rim, wob, hand, lay
from wild_c import clean, prog, grid, cut, BLUE, RED, OCH, GRN
from wild_d import place, rules
from wild_e import ribbon, door
from wild_f import BK
from wild_g import level

def rough(r, A, a, b, amp):
    """part of a door wears into a coast"""
    n = len(A); t = np.gradient(A, axis=0); t /= np.hypot(*t.T)[:, None]; e = np.zeros(n); i, j = int(n * a), int(n * b)
    w = np.cumsum(r.normal(size=j - i)); w -= np.linspace(w[0], w[-1], len(w)); e[i:j] = w * amp * np.sin(np.linspace(0, np.pi, len(w)))
    return A + np.c_[-t[:, 1], t[:, 0]] * e[:, None]

if __name__ == "__main__":
    S = (300, 200)
    for sd, sc, tw in ((71, .78, .012), (72, .66, -.03)):
        r = np.random.default_rng(sd); P = Paper()
        A = hand([(268, 8), (276, 40), (254, 72), (262, 100, 1), (278, 108, 1), (270, 146), (250, 192)], 1.2)
        B = P.glue(A, place(A, (44, 100), sc, tw))
        o = ribbon(P, (78, 42), .12, level(r, 9000, amp=.45, loops=22), [0, 3, 14, 70], [.9, .9, .9, 1.6], S, maxjump=9)
        save("wild", f"h{sd}-comes-back", clean(o + [{"p": A, "w": 2.6}, {"p": B, "w": 2.6 * sc}], .012), S, sd)

    # a tall sheet: a door as long as the sheet is wide whose twin is just as large, another whose twin is larger
    S = (300, 420); r = np.random.default_rng(73); P = Paper()
    A = rough(r, hand([(24, 150), (70, 122), (118, 146), (160, 128), (196, 92, 1), (214, 132, 1), (272, 118)], 1.2), .05, .5, 1.0)
    B = P.glue(A, place(A, (166, 322), .92, .24, True))
    C = hand([(92, 218), (120, 200), (150, 214), (146, 244, 1), (176, 250)], 1.2); D = P.glue(C, place(C, (208, 62), 1.9, 2.6))
    rim(P, [[10, 12], [291, 16], [286, 409], [15, 404]])
    o = ribbon(P, (60, 16), 1.35, prog(r, 2400, moods=["sweep", "sway", "straight"]), [0, 2.4, 4.8, 17, 19.4, 40], .7, S, maxjump=46, back=GRN)
    o += lay(Paper(), hand([(46, 408), (58, 300), (40, 210), (62, 120), (52, 10)]), 1.1, S)
    save("wild", "h73-tall-sheet", clean(o + [{"p": A, "w": 3.4}, {"p": B, "w": 3.1, "c": GRN}, {"p": C, "w": 1.6}, {"p": D, "w": 3}]), S, 73)

    # the form again, larger, with more to lose
    S = (300, 300); r = np.random.default_rng(74); P = Paper()
    cut(r, P, (112, 110), 150, 1.3, (222, 214), 92, 2.5, rough=.17); cut(r, P, (206, 96), 110, -.5, (76, 226), 140, .8, True, rough=.12); cut(r, P, (170, 190), 70, .1, (252, 40), 30, 1.9)
    rim(P, [[10, 12], [291, 8], [288, 290], [14, 287]])
    ys = rules(r, 34, 9); xs = np.array([0, .05, .19, .21, .23, .5, .72, .74, 1])
    o = grid(P, S, (30, 28, 272, 270), xs, ys, -.02, .45, "#100F0F", back=BK, maxjump=7)
    o += ribbon(P, (16, 196), -.5, prog(r, 1500, moods=["sweep", "straight", "sway"]), [0, 3.6], 1.7, S, back=BK, maxjump=18)
    save("wild", "h74-form", clean(o), S, 74)

    # closed door, its twin only felt
    S = (300, 218); r = np.random.default_rng(75); P = Paper()
    A = hand([(168, 40), (214, 30), (262, 58), (240, 92, 1), (268, 140), (214, 176), (176, 150, 1), (150, 96), (168, 40)], 1.2)
    B = P.glue(A, place(A, (74, 128), .62, 1.1)); rim(P, [[9, 10], [292, 14], [288, 207], [12, 203]])
    o = ribbon(P, (13, 60), .2, prog(r, 1500, moods=["sweep", "straight", "sway"]), [0, 2, 15], .7, S, maxjump=50)
    save("wild", "h75-felt-twin", clean(o + [{"p": A, "w": 3}]), S, 75)
