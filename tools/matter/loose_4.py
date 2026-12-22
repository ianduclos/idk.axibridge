from loose_ops import *; from loose_body import *
from scipy.ndimage import gaussian_filter1d as gf
H, V, Q = (300, 218), (218, 300), (240, 240)
one = lambda t, n: max(logged(t, n)[0], key=len)
def out(n, ps, size, pen=.35, **k): zz(n, sheetfit(ps, size), size=size, pen=pen, **k)
# rope page of f-past-2, larger; two window lengths and both senses
g = [rs(x, .2) for x in logged("rope", "f-past-2")[0]]
out("d01-capital", [sort_steps(x, 160) for x in g], V)
out("d02-capital-both-ways", [sort_steps(x, 90, (1, -1)) for x in g], V)
# solids chained into one line, sorted
s = rs(chain(logged("edge", "a-solids-3")[0]), .2); print(len(s))
out("d03-solid-in-order", [sort_steps(s, 120)], Q); out("d04-solid-patience", [patience(s, 150)], Q)
# stretches between meetings
s = rs(one("wild", "a05-reads-itself"), .25); out("d05-meets-itself", [meet_sort(s, 1, 6)], H, .4)
out("d06-every-loop-in-order", [loops_sort(s)], H, .4)
B = bvh(C / "dance/e2mb-unusual/Anna_Raiola.bvh", 1, 6000, 7500); x = gf(rel(B, "RightHand", "LeftFoot"), 3, axis=0)
h = rs(sheetfit([x[:, [0, 2]]], H)[0], .2); out("d07-hand-loops", [loops_sort(h)], H, .4); out("d08-hand-patience", [patience(h, 260)], H, .4)
# errand, larger and out of step
s = rs(one("tool", "p2-ridge_errand"), .1); n = len(s)
out("d09-suitcase-late", [slip(s, np.linspace(0, 1500, n))], H, .3); out("d10-suitcase-sorted-late", [slip(sort_steps(s, 500, (1, -1)), 420)[420:]], H, .3)
s = rs(one("tool", "s1-long_scroll"), .15); out("d11-scroll-patience", [patience(s, 400)], (450, 170), .3)
