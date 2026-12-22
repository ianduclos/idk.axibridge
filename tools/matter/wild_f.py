"""Turn 3: two sides, doors cut by doors, a phrase that returns smaller, a document."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
from wild_core import *
from wild_b import rim, wob, hand, lay
from wild_c import clean, prog, grid, BLUE, RED, OCH, GRN
from wild_d import place, rules
from wild_e import ribbon, door, strands
BK = "#BC5215"

def door_through(P, q, M, w, w2):
    """a drawn door that must itself obey the doors already there; returns its strokes"""
    pcs = lay(P, q, w, SZ[0], maxjump=12); o = list(pcs); al = []
    for s in pcs:
        t = clean([s], .15)
        if t: al.append(t[0]["p"])
    for a in al: b = P.glue(a, M); o.append({"p": b, "w": w2})
    return o
SZ = [None]

if __name__ == "__main__":
    # 1 two sides of one sheet
    S = SZ[0] = (300, 218); r = np.random.default_rng(51); P = Paper()
    A = hand([(36, 92), (70, 60), (112, 66), (132, 104), (118, 142), (150, 170, 1), (214, 160), (246, 178)], 1.2)
    C = hand([(178, 20), (190, 52), (176, 78), (206, 96, 1), (232, 74), (268, 88)], 1.2)
    B = P.glue(A, place(A, (228, 128), .33, 2.2)); D = P.glue(C, place(C, (66, 150), .7, -.9, True))
    rim(P, [[7, 12], [292, 8], [288, 210], [12, 206]])
    o = ribbon(P, (14, 34), .25, prog(r, 1700, moods=["sweep", "sway", "straight"]), [0, 1.7, 3.4, 10, lambda s: 6.7 + 3.3 * np.sin(s / 6)], .5, S, maxjump=40, back=BK)
    save("wild", "f01-two-sides", clean(o + [{"p": A, "w": 2.8}, {"p": B, "w": .95}, {"p": C, "w": 2.8}, {"p": D, "w": 1.9, "c": BK}]), S, 51)

    # 2 the phrase that comes back smaller
    S = SZ[0] = (300, 218); r = np.random.default_rng(52); P = Paper()
    A = hand([(246, 14), (262, 50), (238, 84), (254, 118, 1), (270, 126, 1), (262, 160), (240, 204)], 1.2)
    B = P.glue(A, place(A, (48, 118), .8, .16)); o = []
    k = np.r_[prog(r, 160, moods=["sway"]), prog(r, 110, moods=["sweep"]), prog(r, 2600, moods=["sway", "straight"]) * .6]
    o = ribbon(P, (90, 40), .1, k * .55, [0, 2, 4, 6, 22, 24, 60, 90], .8, S, maxjump=26)
    save("wild", "f02-returns-smaller", clean(o + [{"p": A, "w": 2.4}, {"p": B, "w": 1.9}]), S, 52)

    # 3 doors through doors
    S = SZ[0] = (218, 300); r = np.random.default_rng(53); P = Paper(); o = []
    A = hand([(30, 210), (62, 168), (58, 120), (92, 96), (140, 104), (150, 62), (186, 40)], 1.2)
    B = P.glue(A, place(A, (140, 226), .45, 2.7, True)); o += [{"p": A, "w": 3}, {"p": B, "w": 1.35}]
    C = hand([(20, 60), (74, 72), (112, 130), (96, 190), (124, 206, 1), (196, 196)], 1.2)
    o += door_through(P, C, place(C, (160, 110), .5, 1.2), 1.7, .85)
    rim(P, [[8, 10], [209, 14], [206, 290], [13, 286]])
    o += ribbon(P, (104, 288), -1.7, prog(r, 1400, moods=["sweep", "straight", "corner"]), [0, 2, 9, 11], .45, S, maxjump=60, back=BLUE)
    save("wild", "f03-doors-through-doors", clean(o), S, 53)

    # 4 a document: rules, columns, entries; it has to go on being a document
    S = SZ[0] = (218, 300); r = np.random.default_rng(54); P = Paper()
    A = hand([(150, 22), (118, 44), (124, 78), (84, 92), (70, 128, 1), (110, 134), (128, 168), (96, 196), (60, 190), (34, 214)], 1.2)
    B = P.glue(A, place(A, (156, 224), .5, 1.25)); 
    C = hand([(24, 120), (60, 150), (52, 176)], 1.2); P.glue(C, place(C, (182, 70), .8, 2.9, True))
    ys = rules(r, 26, 6); xs = np.array([0, .07, .3, .34, .62, .8, 1]); o = grid(P, S, (24, 26, 194, 268), xs[[0, 1, 3, 5, 6]], ys, -.012, .3, "#575653")
    for j, y in enumerate(ys[:-1]):          # entries: one unlike line per row, never a word
        for x0, x1 in ((.09, .29), (.36, .6), (.64, .78), (.82, .98)):
            if r.random() < .34: continue
            L = (x1 - x0) * 170 * r.uniform(.3, 1.9); n = max(8, int(L / .25)); s = np.arange(n) * .25
            am = r.choice([0, .5, 1.1, 2.1]); q = np.c_[24 + x0 * 170 + s, 26 + (y + (ys[j + 1] - y) * .62) * 242 + am * np.sin(s * r.uniform(.8, 2.6)) * np.sin(s * .37 + r.uniform(0, 6)) + r.normal(0, .3)]
            o += lay(P, q, .45, S)
    o += run(P, (12, 250), turtle(prog(r, 620, moods=["sweep", "straight"]), .4, -.7), S, w=1.3, c=RED, maxjump=30)
    save("wild", "f04-ledger", clean(o + [{"p": A, "w": 2.2}, {"p": B, "w": 1.1}]), S, 54)
