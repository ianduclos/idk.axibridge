"""Turn 2: a line that is a door. A heavy line drawn by hand is present twice (another
size, turned, sometimes mirrored). Whatever touches one goes on from the other."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
from wild_core import *
from wild_b import rim, wob, hand, lay
from wild_c import clean, prog, ribbon, grid, cut, BLUE, RED, OCH, GRN

def place(q, at, scale, turn, mirror=False):
    """similarity that puts the middle of q's box at `at`"""
    c = (q.min(0) + q.max(0)) / 2; L = scale * np.array([[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]])
    if mirror: L = L @ np.diag([-1., 1.])
    return np.c_[L, np.array(at) - L @ c]

def rules(r, n, big=5):
    a = np.r_[0, np.cumsum(r.choice([1, 1, 1, 2, 2, big], n))]; return a / a[-1]

if __name__ == "__main__":
    S = (218, 300)
    A = hand([(64, 40), (92, 47), (103, 74), (88, 101), (97, 128, 1), (52, 141, 1), (60, 186), (84, 214), (70, 246), (41, 252)], 1.5)
    r = np.random.default_rng(31); P = Paper(); M = place(A, (158, 188), .42, 2.0, True); B = P.glue(A, M)
    o = grid(P, S, (22, 30, 196, 270), rules(r, 6), rules(r, 30), .02, .35, INKB := BLUE)
    save("wild", "d01-door-document", clean(o + [{"p": A, "w": 1.9}, {"p": B, "w": 1.9 * .42}]), S, 31)

    S = (300, 218)
    A = hand([(118, 16), (110, 48), (126, 70), (121, 96), (139, 101, 1), (134, 122, 1), (112, 126), (96, 150), (109, 178), (100, 205)], 1.5)
    r = np.random.default_rng(32); P = Paper(); M = place(A, (226, 92), .55, -1.15); B = P.glue(A, M); o = []
    y = 20
    while y < 204: o += run(P, (10, y), straight(330, .02, .7), S, w=.5); y += r.choice([2.2, 2.2, 4, 7, 15])
    o += run(P, (30, 210), turtle(prog(r, 900, moods=["sweep", "sway", "straight"]), .4, -.9), S, w=1.1, c=RED, maxjump=60)
    save("wild", "d02-door-comb", clean(o + [{"p": A, "w": 2.2}, {"p": B, "w": 1.2}]), S, 32)

    # the partner is not drawn; and two doors
    r = np.random.default_rng(33); P = Paper()
    A = hand([(40, 30), (120, 22), (150, 52), (128, 80), (88, 84), (74, 112), (100, 140, 1), (96, 196)], 1.5)
    C = hand([(196, 200), (200, 150), (190, 128, 1), (262, 118), (276, 84), (252, 60)], 1.5)
    B = P.glue(A, place(A, (208, 92), .6, 1.7)); D = P.glue(C, place(C, (72, 160), .5, 2.6, True))
    rim(P, [[8, 10], [291, 16], [285, 209], [13, 204]])
    k = prog(r, 1700, moods=["sweep", "sway", "straight"])
    o = ribbon(P, (20, 70), .15, k, [0, 1.8, 3.6, 9], .5, S, maxjump=40)
    save("wild", "d03-one-hidden-twin", clean(o + [{"p": A, "w": 2.6}, {"p": C, "w": 2.6}, {"p": D, "w": 1.3}]), S, 33)

    # square; a line of coils and steps against two doors, with hand marks inside a ruled margin
    S = (218, 218); r = np.random.default_rng(34); P = Paper()
    A = hand([(30, 150), (58, 100), (92, 92), (112, 112), (140, 108), (150, 60), (128, 34)], 1.5)
    B = P.glue(A, place(A, (150, 168), .38, .5, True))
    o = grid(P, S, (16, 14, 202, 204), rules(r, 16, 7), [0, .04, .5, .54, 1], -.015, .35, GRN)
    o += run(P, (20, 60), turtle(prog(r, 1500, moods=["coil", "sweep", "step", "straight"]), .4, .5), S, w=.6, maxjump=80)
    save("wild", "d04-door-square", clean(o + [{"p": A, "w": 3.2}, {"p": B, "w": 3.2 * .38}]), S, 34)
