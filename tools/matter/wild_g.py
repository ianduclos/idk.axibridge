"""Compositions: my doors, my starts; the paper decides the rest."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
from wild_core import *
from wild_b import rim, wob, hand, lay
from wild_c import clean, prog, grid, BLUE, RED, OCH, GRN
from wild_d import place, rules
from wild_e import ribbon, door, strands
import wild_f
from wild_f import door_through, BK

def level(r, L, ds=.4, amp=.7, loops=5):
    """a line that keeps its heading over the long run but has incidents on the way"""
    n = int(L / ds); s = np.arange(n) * ds
    h = amp * np.sin(s / 17 + r.uniform(0, 6)) * np.sin(s / 61 + r.uniform(0, 6)) + .25 * np.sin(s / 6.3)
    for x in np.sort(r.uniform(60, L, loops)):
        w = r.uniform(5, 16); h += r.choice([-1, 1]) * 2 * np.pi / (1 + np.exp(-(s - x) / w * 2))
    for x in r.uniform(40, L, loops * 2):       # a step aside and back on course
        i = int(x / ds); w = int(r.uniform(4, 16) / ds); h[i:i + w] += np.pi / 2 * r.choice([-1, 1])
    return np.diff(h, prepend=0) / ds

if __name__ == "__main__":
    # 1 the phrase that returns smaller, now truly caught in the loop
    S = (300, 200)
    for sd, sc in ((61, .74), (62, .62)):
        r = np.random.default_rng(sd); P = Paper()
        A = hand([(268, 8), (276, 40), (254, 72), (262, 100, 1), (278, 108, 1), (270, 146), (250, 192)], 1.2)
        B = P.glue(A, place(A, (44, 104), sc, .02))
        o = ribbon(P, (20, 60), .0, level(r, 6000), [0, 3, 14, 60], [.9, .9, .9, 1.4], S, maxjump=14)
        save("wild", f"g{sd}-comes-back", clean(o + [{"p": A, "w": 2.6}, {"p": B, "w": 2.6 * sc}], .015), S, sd)

    # 2 closed doors: the inside of one is somewhere else
    S = (260, 260); r = np.random.default_rng(63); P = Paper()
    A = hand([(60, 70), (110, 44), (160, 62), (150, 112, 1), (176, 150), (128, 176), (84, 158), (92, 118, 1), (60, 70)], 1.2)
    B = P.glue(A, place(A, (196, 206), .5, 1.9, True))
    rim(P, [[9, 14], [250, 9], [252, 248], [14, 252]])
    o = ribbon(P, (14, 120), -.15, prog(r, 2100, moods=["sweep", "sway", "straight"]), [0, 1.8, 12, 13.8, lambda s: 7 + 4 * np.sin(s / 5)], .55, S, maxjump=60, back=BLUE)
    save("wild", "g63-inside-elsewhere", clean(o + [{"p": A, "w": 2.4}, {"p": B, "w": 1.2, "c": BLUE}]), S, 63)

    # 3 large sheet: a form, two doors, a ribbon, and one line that is on the real paper
    S = (420, 300); r = np.random.default_rng(64); P = Paper()
    A = hand([(58, 46), (120, 34), (166, 70), (150, 118), (178, 150, 1), (150, 176, 1), (172, 214), (150, 262), (92, 276)], 1.2)
    n = len(A); t = np.gradient(A, axis=0); t /= np.hypot(*t.T)[:, None]; e = np.zeros(n); i0, i1 = int(n * .62), int(n * .9)
    w = np.cumsum(r.normal(size=i1 - i0)); w -= np.linspace(w[0], w[-1], len(w)); e[i0:i1] = w * .8 * np.sin(np.linspace(0, np.pi, len(w))) ; A = A + np.c_[-t[:, 1], t[:, 0]] * e[:, None]
    B = P.glue(A, place(A, (322, 196), .46, 1.75))
    C = hand([(236, 18), (262, 58), (244, 92), (300, 104, 1), (352, 60), (396, 78)], 1.2); D = P.glue(C, place(C, (96, 168), .3, 2.4, True))
    rim(P, [[10, 14], [409, 9], [404, 289], [15, 285]])
    o = grid(P, S, (196, 122, 392, 262), rules(r, 5), rules(r, 15, 6), .025, .3, "#6F6E69", back=None)
    o += ribbon(P, (18, 92), -.05, prog(r, 2300, moods=["sweep", "sway", "straight"]), [0, 1.9, 3.8, 12, 13.9], .6, S, maxjump=44, back=BK)
    o += lay(Paper(), hand([(12, 236), (110, 226), (214, 244), (330, 232), (408, 240)]), 1.1, S)
    save("wild", "g64-large-sheet", clean(o + [{"p": A, "w": 3.6}, {"p": B, "w": 1.7}, {"p": C, "w": 3.6}, {"p": D, "w": 1.1, "c": BK}]), S, 64)

    # 4 a form on wrong paper, no entries; the doors are not drawn, only one line crosses knowing nothing
    S = (218, 300); r = np.random.default_rng(65); P = Paper()
    from wild_c import cut
    cut(r, P, (86, 92), 120, 1.25, (156, 226), 66, 2.4, rough=.17); cut(r, P, (150, 120), 84, -.4, (58, 214), 116, .9, True, rough=.1); cut(r, P, (120, 180), 60, .1, (176, 40), 24, 1.9)
    ys = rules(r, 30, 7); xs = np.array([0, .06, .28, .3, .61, .86, 1])
    o = grid(P, S, (24, 30, 194, 268), xs, ys, -.02, .4, "#100F0F", back=BK)
    o += ribbon(P, (10, 282), -1.0, prog(r, 700, moods=["sweep", "straight", "sway"]), [0, 3.4], 1.5, S, back=BK, maxjump=20)
    save("wild", "g65-form", clean(o), S, 65)
