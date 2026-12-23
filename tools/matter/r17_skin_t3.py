from r17_skin_pile import *
from r17_skin_t2 import border, pool
import sys
GR = [("#E0A79C", 1.5), ("#A9B79B", 1.5)]; UN = [("#A8323F", .5), ("#2F7364", .5), ("#B07A34", .5)]; DE = [("#4A1626", .3), ("#12322F", .3)]
def sweeps(f, th, L_, seed=0):
    for (a, z, b, R, g_) in L_:
        a, z = A(a, float), A(z, float); t = np.linspace(-1, 1, 400)[:, None]; m = A([(z - a)[1], -(z - a)[0]]); th = rub(f, th, (a + z) / 2 + (z - a) / 2 * t + m * b * (1 - t * t), R, g_)[0]
    return th
def d1():
    f = Field(); n1, n2, n3 = cloud(f.shape, 170, 271, 2), cloud(f.shape, 60, 272, 2), cloud(f.shape, 17, 273, 2); th = 1.35 + .5 * n1
    th = sweeps(f, th, [((-60, 130), (420, 40), .18, 80, .22), ((640, 90), (250, 470), -.12, 74, .24), ((70, 460), (300, 150), .10, 46, .3), ((330, 200), (640, 330), .16, 60, .26)]); th = th + .22 * n2 + .10 * n3; matt = gaussian_filter(np.clip(-meet(th) / .3, 0, 1), 2.2); light = -2.4; sh = gaussian_filter(.5 - .5 * np.cos(th - light), 1.5)
    P = [pool(f, 190, 260, 260, 120, n2, a=.4) + .25, pool(f, 470, 180, 230, 190, n1), .7 * pool(f, 330, 90, 190, 80, n2) + .45 * pool(f, 120, 380, 140, 60, n1)]; P = dragged([p + .10 for p in P], th, 90, seed=6); t = sum(P); P = [p / t for p in P]; B = border(f, 80); f.th = th
    S = dye(wool(f, B * (1.25 - .45 * sh) * (1 + .25 * n3), 1.5, 26, 9, 1.75, 1, .10), GR, lambda X, Y: [.15 + at(P[0], X, Y) + .7 * at(P[2], X, Y), .15 + 1.1 * at(P[1], X, Y) + .3 * at(P[2], X, Y)])
    S += dye(wool(f, B * (.12 + 1.35 * sh ** 1.4) * (1 + .4 * n3).clip(.2), .5, 13 * (1 - .4 * matt), 5.5, .72, 2, .12 + .8 * matt, wob=.3 + .8 * matt), UN, lambda X, Y: [at(p, X, Y) ** 1.4 for p in P])
    S += dye(wool(f, B * (.06 + .95 * sh ** 2.6 + .7 * matt) * (1 + .5 * n3).clip(.1), .3, 15 * (1 - .5 * matt), 4., .55, 3, .14 + .9 * matt, wob=.35 + matt), DE, lambda X, Y: [at(P[0], X, Y) + .6 * at(P[2], X, Y), at(P[1], X, Y) + .3 * at(P[2], X, Y)])
    return L.crop(S, (9, 9, 576, 402)), [(250, 180), (120, 70), (440, 270)]
def d2():
    f = Field(); n1, n2, n3 = cloud(f.shape, 170, 271, 2), cloud(f.shape, 60, 272, 2), cloud(f.shape, 17, 273, 2); th = 1.35 + .5 * n1
    th = sweeps(f, th, [((-60, 130), (420, 40), .18, 80, .22), ((640, 90), (250, 470), -.12, 74, .24), ((70, 460), (300, 150), .10, 46, .3), ((330, 200), (640, 330), .16, 60, .26)]); th = th + .22 * n2 + .10 * n3; matt = gaussian_filter(np.clip(-meet(th) / .3, 0, 1), 2.2); light = -2.4; sh = gaussian_filter(.5 - .5 * np.cos(th - light), 1.5)
    P = [pool(f, 190, 260, 260, 120, n2, a=.4) + .25, pool(f, 470, 180, 230, 190, n1), .7 * pool(f, 330, 90, 190, 80, n2) + .45 * pool(f, 120, 380, 140, 60, n1)]; P = dragged([p + .10 for p in P], th, 90, seed=6); t = sum(P); P = [p / t for p in P]; B = border(f, 80); f.th = th
    S = dye(wool(f, B * (1.45 - .45 * sh), 1.5, 22, 9, 1.65, 1, .10), GR, lambda X, Y: [.15 + at(P[0], X, Y) + .7 * at(P[2], X, Y), .15 + 1.1 * at(P[1], X, Y) + .3 * at(P[2], X, Y)])
    S += dye(wool(f, B * (.10 + 1.05 * sh ** 1.5) * (1 + .3 * n3).clip(.2), .5, 13 * (1 - .4 * matt), 5.5, .72, 2, .12 + .8 * matt, wob=.3 + .8 * matt), UN, lambda X, Y: [at(p, X, Y) ** 1.4 for p in P])
    S += dye(wool(f, B * (.03 + .5 * sh ** 3. + .45 * matt) * (1 + .4 * n3).clip(.1), .3, 15 * (1 - .5 * matt), 4., .55, 3, .14 + .9 * matt, wob=.35 + matt), DE, lambda X, Y: [at(P[0], X, Y) + .6 * at(P[2], X, Y), at(P[1], X, Y) + .3 * at(P[2], X, Y)])
    return L.crop(S, (9, 9, 576, 402)), [(250, 180), (120, 70), (440, 270)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(crops("t3-" + n, r[0], r[2] if len(r) > 2 else L.A2, r[1]))
