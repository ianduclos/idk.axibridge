"A cover that covers a cover."
from r17_cover_b import *
FIG, RUST, SLATE, PUTTY, OLIVE = "#4F1F33", "#A84E30", "#3F4E5C", "#CFC3AE", "#7C7A4A"
def a():
    F = rect(-20, -20, 440, 614)
    # 1 the top sheet: rust. Ripped away towards the lower right corner. It goes off the paper on three sides.
    t1 = tear([(420, 118), (352, 150), (300, 238), (214, 262), (190, 352), (98, 398), (76, 470), (96, 520), (60, 600)], 2.2, 3); top = poly([(0, 0), (430, 0)], t1, [(0, 600)])
    u = along(t1) / along(t1)[-1]; k = np.interp(u, [0, .12, .3, .42, .6, .75, 1], [3, 15, 4, 24, 6, 13, 3]) + 1.6 * rough(len(t1), .4, 5); n = np.gradient(gaussian_filter1d(t1, 12, axis=0), axis=0); n = np.c_[-n[:, 1], n[:, 0]] / np.hypot(*n.T)[:, None]; lipline = t1 + n * -np.maximum(k, 1.)[:, None]
    lip1 = poly(t1, lipline[::-1]).buffer(.4).difference(top.buffer(0)); cand = poly(t1, (t1 + n * np.maximum(k, 1.)[:, None])[::-1]).buffer(.4)
    if lip1.area < cand.difference(top).area: lip1 = cand.difference(top)
    # 2 below: a slate sheet, cut straight, with a square window cut in it, pasted askew
    s2 = rotate(rect(120, 190, 470, 640), -5, origin=(300, 400)); win = rotate(rect(232, 372, 330, 508), -5, origin=(300, 400)); two = s2.difference(win)
    # 3 below that: bare paper with a fig form, itself ripped open inside the window
    t3 = tear([(300, 340), (292, 388), (270, 416), (262, 462), (240, 530)], 1.3, 9); t4 = tear([(303, 340), (296, 390), (281, 420), (277, 464), (249, 530)], .7, 12); three_low = poly(t3, t4[::-1]); lip3 = three_low.union(poly(t3, (t3 - [1, 0] * np.interp(t3[:, 1], [340, 380, 420, 470, 530], [1, 3, 7, 2, 5])[:, None])[::-1]).buffer(.3)).buffer(.6)
    fig = Polygon([(40, 300), (330, 300), (372, 440), (352, 520), (212, 566), (60, 520)]).buffer(-14).buffer(14)
    S = []; r = 1
    up = top.union(lip1)
    S += fill(top, RUST, 1.45, .95, .7, 1, 1.0)
    rumour = two.intersection(top); S += fill(top.intersection(s2).difference(win).buffer(-1), RUST, 1.45, .95, .7, 2, 7, .47, .25, lambda z: .62)     # what is one sheet down
    S += fill(top.intersection(fig).difference(two), RUST, 1.45, .95, .7, 5, 5, .47, .6, lambda z: .25)
    v2 = two.difference(up.buffer(.5)); S += fill(v2, SLATE, .35, .95, .7, 3, .3)
    S += fill(v2.intersection(top.buffer(26).union(lip1.buffer(9))).difference(lip1.buffer(.3)), SLATE, .35, .95, .7, 4, 6, .47)
    S += fill(v2.intersection(fig), SLATE, .35, .95, .7, 6, 6, .47, .3, lambda z: .7)
    v3 = win.difference(up.buffer(.5)).buffer(-.6); S += fill(v3.intersection(fig).difference(lip3), FIG, -.9, .8, .7, 7, .2)
    S += fill(v3.intersection(three_low), OLIVE, .2, 1.4, 1., 8, .2)
    out = F.difference(up).difference(s2).buffer(-1); S += fill(out.intersection(fig), FIG, -.9, .8, .7, 9, 2)
    S += fill(out.intersection(rect(0, 520, 420, 600)).difference(fig.buffer(2)), PUTTY, 0, 1.6, .5, 10, 4)
    return crop(S, (11, 11, 398, 572))
if __name__ == "__main__" and "a" in sys.argv: go("b1a", a(), (420, 594), [(200, 350, 150, 120), (290, 120, 110, 90)])
if __name__ == "__main__" and "keep" in sys.argv: save("a08-a-cover-that-covers-a-cover", a(), "Four sheets lie on each other. The rust one is ripped and gives away a slate one; a window is cut in that, and the fig one behind it is ripped too. What lies further down shows on top as a second pass, weaker with every sheet.", T, (420, 594))
