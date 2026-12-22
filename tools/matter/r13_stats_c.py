"Never the same movement twice: sheets c.."
from r13_stats_lib import *
def snake(W, H, p, m=14):
    q = []
    for i, y in enumerate(np.arange(m, H - m + .1, p)): r = [[m, y], [W - m, y]]; q += r[::-1] if i % 2 else r
    return A(q)
def _count(S, k):
    from collections import Counter
    c = Counter(); [c.update(tuple(s[i:i + k]) for i in range(1, len(s) - k + 1)) for s in S]; return len(c), max(c.values())
def c01_never_twice():
    "One line is asked for level rows, but may never make the same five turns in a row a second time. It begins level and uses up the ways of doing so."
    W, H = 700, 500; p, s = never_twice(snake(W, H, 5.), A([-1.1, -.55, -.22, 0, .22, .55, 1.1]), 2.2, 5); print("different fives, most often made:", _count(s, 5), "lines", len(p), "of", 7 ** 5); return pen(p, INK, .5), (W, H)
def c02_eighth(): 
    "The same with eight sharp directions, words of five."
    W, H = 500, 500; p, s = never_twice(snake(W, H, 9.), A([-3, -2, -1, 0, 1, 2, 3]) * np.pi / 4, 3., 5); print(_count(s, 5), len(p)); return pen(p, INK, .5), (W, H)
def c03_drawing_uses_itself_up():
    "An old drawing, traced line by line in its first order, by a pen that may never make the same six turns twice. The first lines cost nothing; the last ones are paid for."
    l, (W, H) = lines_of("liquid/b-melt"); f = 2.6; T5 = [-.9, -.3, 0, .3, .9]; u = np.zeros(5 ** 6, np.int32); S = []; ss = []
    for p in l: a, s = never_twice(p * f, T5, 2., 6, used=u, ahead=5); S += pen(a, INK, .5); ss += s
    print(_count(ss, 6), "of", 5 ** 6, "used", (u > 0).mean()); return S, (W * f, H * f)
def c04_missed_the_empty_place():
    "Made to land in a place on the map of 3583 earlier drawings where none is: all over the sheet, very uneven, and never the same movement twice."
    W, H = 600, 600; u = np.zeros(7 ** 5, np.int32); T7 = [-.6, -.34, -.12, 0.02, .15, .37, .63]; S = []
    way = lambda q: gauss(q, 1.5); big = way(hand("ingres", 7, 5., (22, 22, 556, 556))[0])
    for i, (x, y, r) in enumerate([(130, 430, 150), (330, 300, 90), (470, 480, 70), (395, 90, 120), (60, 130, 60)]):
        for p in hand(["matisse", "ingres", "hokusai", "matisse", "ingres"][i], 11 + i, 6., (x - r / 2, y - r / 2, r, r))[:3]: S += pen(never_twice(p, T7, 2., 5, used=u)[0], INK, .5)
    S += pen(never_twice(big, T7, 2., 5, used=u)[0], INK, .5)
    for j, h in enumerate(("fly_open", "dance_thrusting")):
        for p in hand(h, 5 + j, 5., (15, 15, 570, 570)): S += pen(never_twice(p, T7, 2., 5, used=u)[0], RED if j else BLUE, .5)
    print("stock used", (u > 0).mean(), u.max()); return S, (W, H)
def gauss(q, s): return np.c_[nd.gaussian_filter1d(q[:, 0], s, mode="nearest"), nd.gaussian_filter1d(q[:, 1], s, mode="nearest")]
def c05_two_pens_one_stock():
    "Two pens rule the same sheet, black across and red down, taking turns row by row from one stock of movements. What one has done the other can no longer do."
    W, H = 600, 600; u = np.zeros(7 ** 5, np.int32); T7 = [-1.1, -.55, -.22, 0, .22, .55, 1.1]; S = []; Y = np.arange(16, H - 14, 13.)
    for i, y in enumerate(Y):
        S += pen(never_twice(A([[14, y], [W - 14, y]]), T7, 2.2, 5, used=u)[0], INK, .5); S += pen(never_twice(A([[y, H - 14], [y, 14]]), T7, 2.2, 5, used=u)[0], RED, .5)
    print("stock used", (u > 0).mean()); return S, (W, H)
def c06_the_empty_place():
    "Aimed at a place on the map of 3583 earlier drawings where none is: all over the sheet, very uneven, and hardly ever the same movement. It comes to the edge of it and not in. The loose lines spend the stock first; the slabs are ruled with what is left."
    W, H = 600, 600; u = np.zeros(7 ** 5, np.int32); T7 = [-1.1, -.55, -.22, 0, .22, .55, 1.1]; S = []
    for h, sd, c in (("ingres", 7, INK), ("fly_open", 5, BLUE)):
        for p in hand(h, sd, 4.4, (15, 15, 570, 570)): S += pen(never_twice(gauss(p, 1.5), T7, 2., 5, used=u)[0], c, .5)
    for w, h, at, a in ((62, 262, (180, 330), .35), (40, 176, (455, 170), -.5)):
        q = snake(w, h, 1.5, 1); q = res(q, 1.) - [w / 2, h / 2]; q = q + turn_(q, a) + A(at); S += pen(never_twice(q, T7, 2., 5, used=u)[0], INK, .5)
    print("stock used", (u > 0).mean()); return S, (W, H)
def turn_(q, a): return turn(q, A([0., 0.]), a)
def c07_floor_spent():
    "Threads on a stage that somebody walked over (taken from the photo bench), laid again from the top by a pen that may never make the same six turns twice. The dance is in the middle; the poverty comes from below."
    l, (W, H) = lines_of("r13-photo/n12-the-floor-afterwards"); l = sorted((max((q for q in l), key=len),) and l, key=lambda q: q[:, 1].mean()); l = [q for q in l if np.hypot(*(q[-1] - q[0])) > 30][::1]
    T6 = [-1., -.42, -.12, .12, .42, 1.]; u = np.zeros(6 ** 6, np.int32); S = []
    for q in l: S += pen(never_twice(q, T6, 2.4, 6, used=u)[0], INK, .4)
    print(len(l), "threads, stock used", (u > 0).mean()); return S, (W, H)
if __name__ == "__main__": run(globals())
