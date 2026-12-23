"Two skins from two different breaks, one lying over the other."
from r17_cover_t6 import *
def a(show=False, C=("#DDBF8C", "#C07A62", "#6E8FA0", "#5A3450")):
    M = Mat(L.A2, 9.); c1, l1, s1 = film(513); g1 = pick(c1, 513)[1]; c2, l2, s2 = film(25); g2 = pick(c2, 25)[1]; b1, b2 = g1.bounds, g2.bounds; m = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    P1 = Piece(g1, 500 / (b1[2] - b1[0]), .09, (318, 156), m(b1)); P2 = Piece(g2, 372 / (b2[3] - b2[1]), -.42, (226, 226), m(b2))
    if show: return [line(shapely.get_coordinates(q.g.exterior), .7, k) for q, k in ((P1, C[1]), (P2, C[2]))]
    low, mid, fine, wide, rub = M.fract(110, 203, 3), M.fract(28, 213, 4), M.fract(4, 223, 3), M.fract(170, 233, 2), M.fract(9, 243, 4)
    c = temper(M, [(520, 120, 0., 70), (150, 60, -1., 60)]); T1, t1, d1 = edge(M, P1.g, c, 6, 9, 30); c = temper(M, [(130, 330, 0., 70), (330, 90, -1., 60)]); T2, t2, d2 = edge(M, P2.g, c, 7, 7, 34)
    u, v, ba = M.path([(-40, 60), (200, 150), (420, 170), (660, 90)]); g = streaks(u, v, 95, 120, 1.4); bl = sig((v + 40 + 6 * g) / 7) * sig((34 - v) / .8) * np.clip(.6 + .35 * g + .012 * v, 0, 1.4)
    a1 = t1(mix(M.curl(110, 205), ba, np.clip(bl * 1.3, 0, .9))); both = T1 * T2; a2 = t2(mix(M.curl(70, 207), a1, both * .75)); wash = sig((1.2 * wide + .5 * mid + .3) / .5); hot = sig((1.2 * low + .5 * mid) / .5)
    lip1, lip2 = [np.exp(-((d - 1.) / 1.1) ** 2) for d in (d1, d2)]; press = np.exp(-(np.abs(d1) / 5) ** 2) * T2
    W = Wall(M); W.paint(T1 * (.74 + .14 * mid), a1, 2., C[0], (14, 80), .3); W.paint(T1 * ((.2 + .74 * hot * (.4 + .7 * sig(rub / .4))) * (1 - .85 * bl).clip(0) + .35 * lip1), a1 + .35, 1., C[1], (6, 40), .4)
    W.paint(T2 * (.36 + .46 * (1 - wash) + .14 * fine + .25 * press - .2 * both * sig(rub / .3)), a2 + .3, .7, C[2], (5, 28), .4); W.paint(T2 * (.04 + .74 * wash * sig((rub + .5) / .4) + .3 * lip2 + .5 * press), a2 - .5, .5, C[3], (3, 17), .5)
    return crop(W.draw(260000), (10, 10, 574, 400))
if __name__ == "__main__" and "a0" in sys.argv: L.look("t7-plain", crop(a(True), (9, 9, 576, 402)), T)
if __name__ == "__main__" and "a" in sys.argv: go("t7a", a(), L.A2, [(200, 150, 60, 45), (400, 110, 60, 45), (180, 290, 60, 45)])
def b(C=("#D9C096", "#B06F5E", "#6F8996", "#5A3450")):
    "So near that most of the sheet is the place where both are."
    M = Mat(L.A2, 9.); x, y = M.x, M.y; c1, l1, s1 = film(513); g1 = pick(c1, 513)[1]; c2, l2, s2 = film(25); g2 = pick(c2, 25)[1]; b1, b2 = g1.bounds, g2.bounds; m = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    P1 = Piece(g1, 830 / (b1[2] - b1[0]), .16, (356, 186), m(b1)); P2 = Piece(g2, 640 / (b2[3] - b2[1]), -.62, (262, 262), m(b2))
    low, mid, fine, wide, rub = M.fract(120, 303, 3), M.fract(30, 313, 4), M.fract(4, 323, 3), M.fract(170, 333, 2), M.fract(9, 343, 4)
    T1, t1, d1 = edge(M, P1.g, temper(M, [(470, 330, 0., 90)]), 6, 10, 30); T2, t2, d2 = edge(M, P2.g, temper(M, [(90, 330, 0., 90)]), 8, 8, 34)
    u, v, ba = M.path([(-40, 330), (170, 250), (380, 130), (640, 60)]); g = streaks(u, v, 95, 120, 1.4); bl = sig((v + 62 + 9 * g) / 8) * sig((40 + 3 * mid - v) / .9) * np.clip(.58 + .36 * g + .009 * v, 0, 1.4)
    a1 = t1(mix(M.curl(110, 305), ba, np.clip(bl * 1.3, 0, .9))); both = T1 * T2; a2 = t2(mix(M.curl(64, 307), a1, both * .6 * sig(-mid / .4))); wash = sig((.9 * wide + .7 * mid + .25 + (190 - y) / 150) / .5); hot = sig((1.1 * low + .7 * mid + .45 - (x - 420) / 260) / .5)
    lip1, lip2 = [np.exp(-((d - 1.) / 1.1) ** 2) for d in (d1, d2)]; press = np.exp(-(np.abs(d1) / 5) ** 2) * T2; keep = (1 - .8 * bl).clip(0)
    W = Wall(M); W.paint(T1 * (.7 + .14 * mid) + T2 * (1 - T1) * .34 * sig((low + .4 * mid) / .4), a1, 2., C[0], (14, 80), .35); W.paint(T1 * ((.12 + .7 * hot * (.4 + .7 * sig(rub / .4))) * keep + .3 * lip1), a1 + .35, 1., C[1], (6, 40), .4)
    W.paint(T1 * (1 - hot) * (.12 + .5 * sig((rub + .2) / .3)) * keep * (1 - .5 * T2), a1 - .5, 1., C[2], (6, 30), .4)
    W.paint(T2 * (1 - T1) * (.16 + .62 * sig((mid - .5 * low + (y - 230) / 120) / .5) * (.5 + .5 * sig(rub / .4))), M.curl(18, 311), 1., C[1], (6, 32), .8)
    W.paint(T2 * ((.3 + .48 * (1 - wash) + .14 * fine) * (1 - .45 * bl) + .2 * press), a2 + .3, .7, C[2], (6, 32), .4); W.paint(T2 * ((.1 + .82 * wash * sig((rub + .5) / .4)) * (1 - .7 * bl).clip(0) + .3 * lip2 + .5 * press) + T1 * (1 - T2) * .5 * sig((wide + mid - .35) / .4), a2 - .5, .7, C[3], (4, 20), .45)
    return crop(W.draw(260000), (10, 10, 574, 400))
if __name__ == "__main__" and "b" in sys.argv: go("t7b", b(), L.A2, [(270, 190, 60, 45), (400, 110, 60, 45), (120, 260, 60, 45)])
if __name__ == "__main__" and "keep" in sys.argv: save("t04-two-skins-and-the-one-between", b(), "Two skins from two different breaks, one slid over the other: coarse and warm below, fine and cold above. Where both are there is a third one, in colours no pen has.", T)
