from r17_free_w3 import *
rng = np.random.default_rng(11); tops = [1, 134, 36, 5, 44]
bends = [[(0, 0), (90, 0), (170, -10), (250, 6), (350, 58), (430, 62), (520, 44), (600, 64), (670, 118), (720, 128)],
         [(0, 0), (140, 1), (305, 30), (425, 14), (512, -38), (632, -118), (722, -172)], [(0, 0), (170, -4), (320, -26), (450, -8), (560, 30)], [(0, 0), (200, 4), (330, -22), (480, -66)], [(0, 0), (150, -3), (300, -30), (440, -46), (580, -10)]]
dry = lambda b, x: ease((x - [0, 505, 380, 340, 400][b]) / [1, 230, 160, 120, 160][b]) * (b > 0)
S = hang2(tops, 1.6, 325, bends, [690, 722, 495, 430, 520], rng, .4, "#17150F", (210, 18), dry=dry)
P = np.vstack([s["p"] for s in S]); print(P.min(0), P.max(0))
if "save" in sys.argv: save("a02-wet-rows", S, "calm rows get wet and cling to each other until they are a few black tails; the largest dries open again", T, size=(420, 594))
else: print(show("w4", S, T, size=(420, 594), boxes=[(150, 340, 90, 80), (300, 330, 90, 80)]))
