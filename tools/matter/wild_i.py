"""Turn 4: followers. Lines that keep an exact distance from a leader who is not drawn,
on paper that is wrong. Too far out they cannot make the turn, and tear."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
from wild_core import *
from wild_b import rim, wob, hand, lay
from wild_c import clean, prog, grid, cut, BLUE, RED, OCH, GRN
from wild_d import place, rules
from wild_e import ribbon, door
from wild_f import BK
from wild_h import rough

def lead(P, pts, offs, w, S, **k):
    """followers of a leader I placed by hand"""
    q = hand(pts, .4); d = np.diff(q, axis=0); h = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); kk = np.r_[0, np.diff(h)] / .4
    return ribbon(P, q[0], h[0], kk, offs, w, S, **k)

if __name__ == "__main__":
    # 1 far followers only, no doors, no leader: what is it they agree about?
    S = (300, 218); P = Paper()
    L = [(20, 120), (70, 84), (108, 112), (140, 96, 1), (168, 140), (206, 120), (226, 84), (262, 98), (286, 70)]
    o = lead(P, L, [-34, -31, -20, 16, 18, 44, 72], [.6, .6, 1.5, .6, .6, 2.6, .6], S)
    save("wild", "i81-followers", clean(o), S, None)

    # 2 the same followers on wrong paper, one door drawn
    P = Paper(); A = rough(np.random.default_rng(82), hand([(150, 12), (132, 60), (168, 92), (150, 128, 1), (182, 142), (170, 206)], 1.2), .45, .98, .8)
    B = P.glue(A, place(A, (246, 146), .5, 1.3, True)); rim(P, [[8, 9], [292, 13], [289, 209], [11, 205]])
    o = lead(P, L + [(330, 60), (420, 100), (470, 40), (560, 90), (640, 60), (700, 130), (800, 90)], [-34, -31, -20, 16, 18, 44], [.6, .6, 1.5, .6, .6, 2.2], S, back=BLUE, maxjump=16)
    save("wild", "i82-followers-door", clean(o + [{"p": A, "w": 3.2}, {"p": B, "w": 1.6, "c": BLUE}]), S, 82)

    # 3 a form with no doors drawn, and followers crossing it; upright, large
    S = (300, 420); r = np.random.default_rng(83); P = Paper()
    cut(r, P, (128, 130), 190, 1.25, (214, 318), 104, 2.45, rough=.15); cut(r, P, (212, 150), 120, -.5, (74, 322), 170, .8, True, rough=.12); cut(r, P, (176, 262), 80, .1, (246, 52), 32, 1.9)
    rim(P, [[10, 12], [291, 8], [288, 411], [14, 407]])
    ys = rules(r, 44, 11); xs = np.array([0, .05, .2, .22, .47, .5, .53, .84, 1])
    o = grid(P, S, (28, 30, 268, 384), xs, ys, .018, .45, "#100F0F", back=BK, maxjump=6)
    o += ribbon(P, (16, 300), -.6, prog(r, 1500, moods=["sweep", "straight", "sway"]), [0, 3.4, 38], [1.7, 1.7, .8], S, back=BK, maxjump=16)
    save("wild", "i83-form-tall", clean(o), S, 83)

    # 4 wide and low: a loop of doors, few lines, much paper
    S = (420, 200); r = np.random.default_rng(84); P = Paper()
    A = rough(r, hand([(330, 10), (318, 52), (352, 84), (336, 112, 1), (366, 124, 1), (350, 190)], 1.2), .1, .5, .9)
    B = P.glue(A, place(A, (62, 112), .7, -.12)); C = hand([(150, 180), (196, 150), (232, 168), (262, 128, 1), (286, 150)], 1.2); D = P.glue(C, place(C, (216, 44), .5, 3.5, True))
    rim(P, [[7, 9], [412, 13], [410, 190], [11, 186]])
    from wild_g import level
    o = ribbon(P, (100, 74), .05, level(r, 4200, amp=.4, loops=5), [0, 2.4, 9, 34], [.8, .8, .8, 1.5], S, maxjump=14, back=BK)
    save("wild", "i84-low-loop", clean(o + [{"p": A, "w": 3.4}, {"p": B, "w": 2.4}, {"p": C, "w": 1.5}, {"p": D, "w": .75, "c": BK}], .015), S, 84)
