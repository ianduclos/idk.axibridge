from r12_lib import *
W, H = 860, 620; al = lambda i: True
def b01_same_roads():
    """Yellow and blue share every road from the start. Each minds only its own ink, so they run through each other and make a green nobody holds."""
    P = scatter(W, H, 18, 125, 4, -50); return strokes(crowd(P, W, H, 330, [(YELLOW, lambda t: 1.15, al), (BLUE, lambda t: .75, al)], 4)), (W, H)
def b02_slow_change():
    """One colour hands over to the next so slowly that there is no border between them. The roads run off the paper."""
    P = scatter(W, H, 26, 120, 9, 55); g = lambda m, s: lambda t: np.exp(-((t - m) / s) ** 2)
    return trim(strokes(crowd(P, W, H, 420, [(YELLOW, g(.0, .4), al), (MAGENTA, g(.45, .35), al), (CYAN, g(1., .4), al)], 9, takes=5., refuse=.5, others=.35)), W, H, 0), (W, H)
def b03_wide():
    """The paper soaks quickly, so the roads spread into fields. Each colour has its own side of the sheet and they meet in the middle."""
    P = scatter(W, H, 15, 165, 3, 40); x = P[:, 0] / W + .35 * P[:, 1] / H
    return trim(strokes(crowd(P, W, H, 560, [(YELLOW, lambda t: 1, lambda i: x[i] < .75), (RED, lambda t: 1, lambda i: .3 < x[i] < 1.02), (BLUE, lambda t: 1, lambda i: x[i] > .6)], 3, takes=2., refuse=1.1, others=.15, wander=22., room=45., reach=320.)), W, H, 0), (W, H)
def b04_round_a_body():
    """Something heavy lies on the paper. Nobody draws it, everybody goes round it."""
    B = Wire(hand("matisse", 11, 1.3, (W * .24, H * .2, W * .52, H * .6))); d = lambda q: B.near(q)[0]; P = scatter(W, H, 60, 78, 12, 40); P = P[(d(P) > 62)]; gr = lambda q: 1 + 60 * ease(1 - (d(q) - 34) / 24); x = P[:, 1] / H
    return trim(strokes(crowd(P, W, H, 430, [(ORANGE, lambda t: 1, lambda i: x[i] < .7), (BLUE, lambda t: 1, lambda i: x[i] > .3)], 12, takes=3., refuse=.8, others=.2, ground=gr, reach=240., easy=.6)), W, H, 0), (W, H)
def b05_own_addresses():
    """Each pen has addresses of its own and a few shared ones. Colours mix only where their lives overlap."""
    P = scatter(W, H, 27, 110, 21, 40); x = P[:, 0] / W; m = [lambda i: x[i] < .55, lambda i: .25 < x[i] < .8, lambda i: x[i] > .45]
    return trim(strokes(crowd(P, W, H, 420, [(YELLOW, lambda t: 1, m[0]), (RED, lambda t: 1, m[1]), (BLUE, lambda t: 1, m[2])], 21, takes=5., reach=330.)), W, H, 0), (W, H)
def b06_rings_that_blend():
    """The first errands again: age lies in rings. But each colour hands over to the next slowly, so the rings run into each other."""
    P = scatter(W, H, 17, 125, 6, -45); g = lambda m, s: lambda t: np.exp(-((t - m) / s) ** 2)
    return strokes(crowd(P, W, H, 420, [(YELLOW, g(.0, .3), al), (RED, g(.42, .24), al), (BLUE, g(.85, .28), al), (INK, lambda t: .5 * (t > .9), al)], 6, takes=6., refuse=1., others=1., wander=9.)), (W, H)
if __name__ == "__main__": run(globals())
