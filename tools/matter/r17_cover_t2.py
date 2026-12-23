"Two masses pressed against each other; one blade goes through both and drags the paint over the gap between them."
from r17_cover_paint import *
OCH, RUST, PLUM, SLATE = "#DFB468", "#C9673F", "#8A4768", "#56788A"
def arc(c, r, a0, a1, n=80): t = np.radians(np.linspace(a0, a1, n)); return np.c_[c[0] + r * np.cos(t), c[1] + r * np.sin(t)]
def a():
    M = Mat(); x, y = M.x, M.y
    big = Polygon(np.vstack([[(20, 62), (196, 20)], arc((60, 252), 262, -48, 22), [(262, 322), (270, 392), (150, 400), (128, 330), (20, 350)]])).buffer(0)
    small = Polygon(np.vstack([[(318, 24), (568, 44), (560, 214)], [(430, 262)], arc((60, 252), 266.5, 7, -45)])).buffer(0).difference(big.buffer(1.1))
    cb = np.where(x > 230, 1., np.where(y > 300, -.6, np.where(x < 60, 0., .4 - (y > 60) * 1.0))); cb = gaussian_filter(np.where(y < 90, 1., cb), 14)
    cs = gaussian_filter(np.where(x < 380, 1., np.where(y > 170, -1., .2)), 16)
    T1, t1, d1 = edge(M, big, cb, 1, 9, 60); T2, t2, d2 = edge(M, small, cs, 2, 10, 90); on = np.maximum(T1, T2); near = d1 > d2; T_ang = lambda q: np.where(near, t1(q), t2(q))
    D1, w1, a1, p1 = blade(M, [(52, 300), (150, 226), (290, 170), (420, 150), (590, 168)], (30, 44), .8, 21, 1.2, 110, .3, .6, .25); D2, w2, a2, p2 = blade(M, [(110, 14), (128, 90), (112, 180)], (20, 13), .55, 22, 1.2, 60, .26, .5, -.2)
    crust = M.fract(6, 10, 4, .8); low = M.fract(70, 30, 3); depth = -.1 + .16 * low + D1 + D2 * (1 - w1); pile = p1 + p2 * (1 - w1)
    drag = w1 * sig((x - 300) / 6) * (T1 < .5) * .8 * (streaks(*M.path([(52, 300), (150, 226), (290, 170), (420, 150), (590, 168)])[:2], 77, 60, 1.) > .1); on = np.maximum(on, drag * sig((470 - x) / 20))
    left = lambda e, soft, k: sig((e - depth - k * crust) / soft); A_ = lambda q, k=1.: T_ang(mix(mix(q, a2, w2 * k), a1, w1 * k))
    S = lay(on * (.66 + .1 * low + .2 * pile).clip(.15, 1), A_(M.curl(50, 5), .5), .7, OCH, 300000, (5, 30), .5, 1)
    S += lay(on * (left(.86, .1, .16) * (.66 + .14 * M.fract(16, 60)) + .3 * pile).clip(0, 1.15), A_(M.curl(12, 7), .9), .5, RUST, 400000, (3, 20), .8, 2)
    S += lay(on * (left(.52, .1, .18) * (.58 + .2 * M.noise(3, 70) + .16 * low) + .35 * pile).clip(0, 1.1), A_(.9 + .5 * M.noise(40, 8)), .7, PLUM, 300000, (2, 10), .5, 3)
    S += lay(on * (left(.2, .12, .2) * (.5 + .22 * M.fract(26, 80)) + .35 * pile).clip(0, 1.), A_(M.curl(90, 9) + 1.2), .4, SLATE, 500000, (3, 16), .4, 4)
    return crop(S, (10, 10, 574, 400))
if __name__ == "__main__":
    import time; t = time.time()
    if "a" in sys.argv: S = a(); print(len(S), time.time() - t); crops("t2a", S, L.A2, [(290, 130, 60, 45), (60, 60, 60, 45), (440, 80, 60, 45)])
def b():
    "The left mass is cold, the right one warm; the blade leans, so one side of its way is cut to the ground and the other hardly touched, and it carries cold paint into the warm."
    M = Mat(); x, y = M.x, M.y; C = ("#E2BC74", "#CC6B47", "#8E4A6C", "#4F7C91")
    big = Polygon(np.vstack([[(12, 96), (214, 14)], arc((52, 268), 300, -58, 14), [(300, 356), (236, 330), (196, 406), (96, 404), (60, 300), (12, 290)]])).buffer(0)
    small = Polygon(np.vstack([[(292, 12), (470, 30), (582, 120), (582, 250), (470, 268), (450, 330)], arc((52, 268), 304.5, 9, -57)])).buffer(0).difference(big.buffer(1.4))
    cb = gaussian_filter(np.where((x > 215) | (y < 100), 1., np.where(y > 340, -1., -.1)), 12); cs = gaussian_filter(np.where((x < 372) | ((x > 440) & (y > 235) & (x < 500)), 1., np.where(y < 60, .1, -.9)), 12)
    T1, t1, d1 = edge(M, big, cb, 1, 9, 40); T2, t2, d2 = edge(M, small, cs, 5, 11, 30); on = np.maximum(T1, T2); near = d1 > d2; T_ang = lambda q: np.where(near, t1(q), t2(q))
    P1 = [(70, 60), (170, 150), (290, 214), (392, 236), (470, 236)]; D1, w1, a1, p1 = blade(M, P1, (74, 34), .56, 21, 1.2, 60, .24, .8, .62)
    crust = M.fract(6, 10, 4, .8); low = M.fract(70, 30, 3); mid = M.fract(24, 33, 3); depth = -.16 + .14 * low + D1; g = streaks(*M.path(P1)[:2], 78, 120, 1.6)
    warm = lambda X, Y: sig((X - 316 - .3 * (Y - 200) + 34 * low + 16 * mid) / 34); W = warm(x, y) * (1 - w1) + w1 * warm(x - 100 - 46 * g, y - 40)
    gap = shapely.contains_xy(Polygon(np.vstack([arc((52, 268), 299, -58, 14), arc((52, 268), 306, 14, -58)])), x, y); on = np.maximum(on, gap * w1 * (g > .55) * .9)
    left = lambda e, soft, k: sig((e - depth - k * crust) / soft); A_ = lambda q, k=1.: T_ang(mix(q, a1, w1 * k)); pile = p1
    S = lay(on * (.72 + .12 * low + .1 * pile).clip(.2, 1), A_(M.curl(50, 5), .5), 1., C[0], 300000, (8, 44), .5, 1)
    S += lay(on * (left(.86, .1, .16) * (.3 + .5 * W + .12 * mid) + .25 * pile * W).clip(0, 1.1), A_(M.curl(13, 7), .9), .7, C[1], 400000, (5, 28), .8, 2)
    S += lay(on * (left(.52, .11, .18) * (.06 + .74 * W + .14 * M.noise(4, 70)) + .4 * pile).clip(0, 1.1), A_(.9 + .5 * M.noise(40, 8)), .7, C[2], 300000, (4, 15), .5, 3)
    S += lay(on * (left(.24, .13, .2) * (.98 - .74 * W + .16 * M.fract(26, 80)) + .4 * pile).clip(0, 1.1), A_(M.curl(90, 9) + 1.2), .5, C[3], 500000, (5, 24), .45, 4)
    return crop(S, (10, 10, 574, 400))
if __name__ == "__main__" and "b" in sys.argv: S = b(); crops("t2b", S, L.A2, [(280, 180, 60, 45), (90, 80, 60, 45), (420, 90, 60, 45)])
