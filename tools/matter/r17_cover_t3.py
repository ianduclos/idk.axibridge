"A wall with a history: paint, a blade, a glaze, another blade. Nothing is outlined."
from r17_cover_paint import *
class Wall:
    "A stack of paints. Each: amount, direction, and how it is to be drawn."
    def __init__(s, M): s.M, s.stack = M, []
    def paint(s, amount, ang, w, c, long, turn): s.stack.append(dict(T=np.clip(amount, 0, 1.25) * s.M.on, a=np.broadcast_to(ang, s.M.x.shape).copy(), w=w, c=c, long=long, turn=turn))
    def blade(s, take, a, carry=60., load=.5, follow=.8, grain=None):
        "take (0 none .. 1 one whole paint .. 2 two): from the top down. What it takes is carried along and left again, streak by streak."
        M = s.M; left = np.clip(take, 0, 9).copy(); on = np.clip(take * 2.2, 0, 1); dx, dy = np.cos(a) * carry / H, np.sin(a) * carry / H; jj, ii = np.mgrid[0:M.J, 0:M.I].astype(float)
        for q in s.stack[::-1]:
            t = np.minimum(left, 1.); left = np.maximum(left - 1., 0) ; up = map_coordinates(q["T"], [jj - dy, ii - dx], order=1, mode="nearest"); q["T"] = q["T"] * (1 - t * .97) + load * on * up * (np.clip(grain, 0, 2) if grain is not None else 1) * (.35 + .65 * t); q["T"] = np.clip(q["T"], 0, 1.25) * M.on; q["a"] = mix(q["a"], a, on * follow)
    def draw(s, n=500000, seed=1):
        S = []
        for k, q in enumerate(s.stack): S += lay(q["T"], q["a"], q["w"], q["c"], n, q["long"], q["turn"], seed + k)
        return S
def sweep(M, pts, half, deep, seed, lean, run=90., grain=.32, rag=5.):
    "A wide leaning stroke of a blade; it bites on one side and floats on the other, starts anywhere and lets go in streaks."
    u, v, a = M.path(pts); g = streaks(u, v, seed, 110, 1.); g2 = streaks(u, v, seed + 7, 26, 5); g3 = streaks(u, v, seed + 9, 200, 14); s = np.clip((v / half + 1) / 2, 0, 1)          # 0 floating side .. 1 biting side
    e = sig((half - v - rag * .35 * M.fract(5, seed + 60, 3)) / .8) * sig((v + half) / (half * .1)); ends = sig((u - 26 - 14 * g) / 5) * sig((u.max() - run * .6 - u + run * .5 * g) / 9)
    t = e * ends * np.clip(deep * ((1 - lean) + lean * s ** 1.3 * 1.5) + grain * g + .16 * g2 + .22 * g3, 0, 3); ridge = (np.exp(-((v - half - 2) / 1.7) ** 2) * (1 + .6 * g2).clip(0, 2) + .7 * np.exp(-((u.max() - run * .6 + run * .5 * g - u) / 7) ** 2) * (np.abs(v) < half)) * sig((u - 26) / 5)
    return t, a, ridge, (.55 + .5 * g).clip(0, 2)
def scratch(M, pts, w): d = shapely.distance(LineString(silk(A(pts, float), 2.)), shapely.points(M.P.reshape(-1, 2))).reshape(M.x.shape); return d < w / 2 * (1 + .25 * M.noise(6, 4))
def a(size=(420, 594), C=("#E0BC7C", "#C96A48", "#8B4A6B", "#567F92")):
    M = Mat(size, 13.); x, y = M.x, M.y; low, mid, fine = M.fract(90, 1, 3), M.fract(26, 11, 4), M.fract(5, 21, 3); W = Wall(M)
    M.on = sig((np.minimum(np.minimum(x, M.W - x), np.minimum(y, M.Hh - y)) - 15 + 3.5 * M.fract(9, 31, 3)) / 1.)
    cold = sig((y - 250 - 60 * low - 24 * mid + .25 * (x - 210)) / 46)
    W.paint(.72 + .14 * mid, M.curl(70, 5), 1., C[0], (9, 46), .5)
    W.paint(.12 + .8 * (1 - cold) + .2 * mid, M.curl(15, 7), .7, C[1], (5, 28), .8)
    W.paint(.5 + .3 * low + .22 * fine, .8 + .5 * M.noise(40, 8), .7, C[2], (3, 13), .55)
    t, a1, r1, g = sweep(M, [(-40, 420), (120, 330), (250, 300), (470, 330)], 88, 1.15, 40, .9, 60); W.blade(t, a1, 80, .45, .85, g)
    W.paint((.08 + .78 * cold + .2 * mid - .1 * fine + .3 * r1) * sig((1.15 - .3 * t + .5 * fine) / .12), M.curl(110, 9) + 1.2, .5, C[3], (6, 30), .45)
    t, a2, r2, g = sweep(M, [(470, 60), (330, 150), (240, 330), (250, 640)], 74, 1.25, 50, .95, 160); W.blade(t, a2, 90, .5, .85, g)
    W.paint(.75 * r2 * (1 - cold) + .5 * r1 * cold * .6, a2, .5, C[2], (4, 14), .3)
    for pts, w in (([(62, 118), (118, 100), (152, 131), (171, 96)], 2.2), ([(300, 470), (322, 540)], 1.6)):
        m = scratch(M, pts, w)
        for q in W.stack[1:]: q["T"][m] = 0
    return crop(W.draw(), (10, 10, M.W - 20, M.Hh - 20))
if __name__ == "__main__" and "a" in sys.argv:
    if "a" in sys.argv: go("t3a", a(), (420, 594), [(200, 270, 60, 45), (90, 90, 60, 45), (290, 180, 60, 45)])
def b(size=(420, 594), C=("#E0BC7C", "#C96A48", "#8B4A6B", "#567F92"), sd=0):
    "Wider blades, half of them off the paper: only what they did is there, not their track."
    M = Mat(size, 12.); x, y = M.x, M.y; low, mid, fine = M.fract(100, 1 + sd, 3), M.fract(28, 11 + sd, 4), M.fract(5, 21 + sd, 3); W = Wall(M)
    M.on = sig((np.minimum(np.minimum(x, M.W - x), np.minimum(y, M.Hh - y)) - 12.5 + 1.1 * M.fract(3, 31, 3)) / .5)
    cold = sig((x * .55 + y * .5 - 262 - 70 * low - 24 * mid) / 52)
    W.paint(.74 + .12 * mid, M.curl(70, 5), 1.5, C[0], (12, 60), .5)
    W.paint(.12 + .78 * (1 - cold) + .2 * mid, M.curl(16, 7), 1., C[1], (7, 36), .8)
    W.paint(.46 + .3 * low + .22 * fine, .8 + .5 * M.noise(40, 8), 1., C[2], (5, 19), .55)
    t, a1, r1, g = sweep(M, [(-60, 520), (90, 400), (250, 330), (480, 318)], 150, 1.25, 40, .95, 60, rag=11); W.blade(t, a1, 100, .45, .85, g)
    W.paint((.06 + .8 * cold + .2 * mid - .1 * fine + .22 * r1) * sig((1.2 - .32 * t + .5 * fine) / .12), M.curl(110, 9) + 1.2, .7, C[3], (8, 40), .45)
    t, a2, r2, g = sweep(M, [(520, 40), (380, 92), (250, 176), (150, 300), (120, 420)], 104, 1.35, 53, 1., 190, .42, 14); W.blade(t, a2, 120, .5, .85, g)
    t, a3, r3, g = sweep(M, [(-30, 610), (120, 560), (300, 520), (480, 470)], 46, .9, 57, 1., 150, .5, 10); W.blade(t, a3, 90, .7, .9, g)
    return crop(W.draw(), (10, 10, M.W - 20, M.Hh - 20))
if __name__ == "__main__" and "b" in sys.argv: go("t3b", b(), (420, 594), [(180, 270, 60, 45), (90, 90, 60, 45), (290, 420, 60, 45)])
if __name__ == "__main__" and "keep" in sys.argv: save("t01-laid-scraped-laid-again", b(), "A surface with a history: three paints, a blade, a glaze, two more blades. Every blade carries what it takes into the next colour. No outline anywhere.", T, (420, 594))
