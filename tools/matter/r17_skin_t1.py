from r17_skin_pile import *
import sys, shapely.affinity as F
def s1():
    "swatch: three naps meeting in a 200 x 150 patch"
    f = Field(); x, y = f.x, f.y; inn = (x > 190) & (x < 400) & (y > 130) & (y < 290)
    A_ = (x - 190) * .6 + (y - 130) < 95 + 14 * np.sin(x / 23); B_ = ~A_ & (np.hypot(x - 420, y - 300) > 118); f.reg = np.where(A_, 1, np.where(B_, 2, 3)) * inn
    n1, n2 = cloud(f.shape, 60, 1, 2), cloud(f.shape, 16, 2, 2); f.th = np.choose(f.reg, [0, .5, 2.5, 4.2]) + .5 * n1 + .25 * n2; f.den = inn * (1.15 + .5 * n2).clip(.25); f.len = 13 + 5 * n1; f.mess = .13 + .06 * n2; f.tuft[:] = .85
    H = grow(f, 5); pens = [("#D0A215", .4), ("#AF3029", .4), ("#24837B", .4), ("#5E409D", .3), ("#100F0F", .3)]
    def share(X, Y, h):
        q = np.array([[.1, .5, .0, .1, .06], [.5, .2, .1, .0, .04], [.05, .1, .5, .3, .08]])[h["reg"].clip(1, 3) - 1].T.copy(); d = at(n1, X, Y); q[0] *= 1 + d; q[4] *= 1 + 3 * (h["l1"] < .3); q[2] *= 1 + .8 * h["a2"].clip(0); return q
    S = L.crop(ink(H, pens, share), (12, 12, 570, 396)); return S, [(240, 170), (330, 200), (210, 230)]
def shapes_a():
    a = cad((46, 70, .04), (330, 34, .30), (404, 178, 0), (300, 150, -.30), (196, 300, .0), (60, 236, .10))
    b = cad((306, 158, 0), (420, 188, .22), (470, 330, .0), (338, 300, .26), (214, 386, .0), (206, 306, .27))
    c = cad((342, 36, 0), (452, 20, .24), (548, 170, 0), (424, 182, -.30))
    d = cad((344, 308, 0), (474, 340, .0), (556, 180, .12), (566, 396, .05), (300, 398, -.05))
    return [a, b, c, d]
def look_shapes():
    return L.crop([s for k, g in enumerate(shapes_a()) for s in flat1(g, (.3, 1.6, 2.6, .9)[k])], (10, 10, 574, 400)), []
def a1():
    f = Field(); gs = shapes_a(); gs[2] = F.translate(gs[2], -13, 3); x, y = f.x, f.y
    for k, g in enumerate(gs): f.reg[mask(f, g) & (f.reg == 0)] = k + 1
    R_ = f.reg; n1, n2, n3 = cloud(f.shape, 90, 11, 2), cloud(f.shape, 14, 12, 2), cloud(f.shape, 34, 13, 2)
    f.th = np.choose(R_, [0, .25 + .0022 * (y - 60) + .4 * n1, 1.75 - .004 * (x - 300) + .35 * n1, -.55 + .3 * n1, np.arctan2(y - 250, x - 470) + 1.25 + .3 * n1])            # combed / hanging / short / swirled
    f.len = np.choose(R_, [1, 24 + 6 * n3, 15 + 5 * n3, 5.5 + 1.2 * n3, 12 + 4 * n3]).clip(3); L_ = f.len; cover_ = np.choose(R_, [0, 1.75, 1.7, 1.45, 1.7]) * (1 + .28 * n2 + .22 * n3).clip(.35, 1.7); f.den = np.where(R_ > 0, cover_ / (L_ * .5), 0)
    f.mess = np.choose(R_, [0, .10, .14, .22, .5]) + .03 * n2; f.tuft = np.choose(R_, [0, 1., .9, .25, .6]); f.curl = np.choose(R_, [0, .15, -.3, 0, 1.1]) + .3 * n1
    H = grow(f, 21, 13., 4., extra=roots(list(enumerate(gs, 1)), f, .9)); u = lambda X, Y: ease(np.clip((X * .8 - Y * .75 + 10 + 60 * at(n1, X, Y) + 26 * at(n3, X, Y)) / 330 + .12, 0, 1))
    pens = [("#D0A215", .5), ("#D14D41", .5), ("#3AA99F", .5), ("#4385BE", .5), ("#5E409D", .4), ("#100F0F", .3)]
    def share(X, Y, h):
        c = u(X, Y); lo = (h["l1"] < .22) | (h["l2"] < .12); m = np.exp(-((c - .5) / .22) ** 2); return .62 * (1 - c) ** 1.2 + .28 * m, .55 * np.exp(-((c - .18) / .24) ** 2) + .10 * m, .55 * np.exp(-((c - .68) / .2) ** 2), .75 * c ** 2.2, .16 * m + .22 * c + .22 * lo, .02 + .20 * lo
    return L.crop(ink(H, pens, share), (9, 9, 576, 402)), [(180, 140), (390, 130), (330, 290)]
def arc(a, z, b, n=300): "from a to z, height b times the length"; q = shapely.get_coordinates(cad((*a, b), (*z, 0)).exterior) if False else None; a, z = A(a, float), A(z, float); t = np.linspace(-1, 1, n)[:, None]; m = A([(z - a)[1], -(z - a)[0]]); c = 4 * b * b + 1; return res((a + z) / 2 + (z - a) / 2 * t + m * b * (1 - t * t), 1.)
PENS = [("#D0A215", .7), ("#D14D41", .7), ("#3AA99F", .7), ("#8B7EC8", .7), ("#6F320D", .3), ("#1C6C66", .3), ("#5E409D", .3), ("#100F0F", .3)]
def body_of(v, f, seed, under=1.15, top=.8, Lu=6.5, Lt=9., light=-2.3):
    "Thick short under-hairs in the wet colours, fine hairs over them; darker where the nap points away from the light."
    n2, n5 = cloud(f.shape, 9, seed + 40, 2), cloud(f.shape, 3.2, seed + 41); sh = .5 - .5 * np.cos(v.th - light); amt = v.on * v.h * (.62 + .75 * sh) * (1 + .22 * n2 + .22 * n5) + v.r * .9 * (v.on > .05); S = []
    f.th = v.th + .16 * cloud(f.shape, 22, seed + 42, 2); f.mess = .14 + .7 * v.r; f.tuft[:] = .55; f.curl = .25 * cloud(f.shape, 12, seed + 43)
    f.len = Lu * (.75 + .35 * v.h) * (1 - .3 * v.r); f.den = (under * amt / (f.len * .7)).clip(0); H = grow(f, seed, 9., 2.8); P = v.P
    S += ink(H, PENS[:4], lambda X, Y, h: [at(p, X, Y) ** 1.35 for p in P])
    f.len = Lt * (.6 + .5 * v.h); f.den = (top * amt * (.35 + 1.1 * sh + 1.2 * v.r) / (f.len * .3) * .5).clip(0); H = grow(f, seed + 7, 8., 2.6)
    S += ink(H, PENS[4:], lambda X, Y, h: [.8 * at(P[0], X, Y) + .9 * at(P[1], X, Y), 1. * at(P[2], X, Y), .9 * at(P[3], X, Y) + .2 * at(P[1], X, Y), .10 + .55 * at(sh, X, Y) ** 2 + .5 * at(v.r, X, Y)]); return S
def b1():
    f = Field(); gs = [cad((40, 60, 0), (336, 26, .16), (380, 214, 0), (258, 236, -.22), (120, 330, 0), (28, 300, .05)), cad((392, 60, .20), (560, 214, 0), (470, 250, -.12), (420, 390, .06), (150, 392, 0), (272, 250, .10), (400, 224, 0))]
    a, b = [mask(f, g) for g in gs]; n1, n3 = cloud(f.shape, 70, 3, 2), cloud(f.shape, 20, 4, 2); k = ease(np.clip((f.x - 150 + .6 * (f.y - 180) + 50 * n1) / 26, 0, 1))
    P = [np.where(a, .12 + .55 * k, .10), np.where(a, .95 * (1 - .75 * k), .06 + .25 * (n3 > .7)), np.where(a, .03, .85), np.where(a, .30 * (1 - k), .34 + .2 * n3)]; v = Velvet(f, P, np.where(a, 1.9, 1.35) + .3 * n1); v.on = (a | b) * 1.
    v.wipe(arc((70, 116), (500, 190), .13), 92, 1, drag=95, lift=120, press=.30, out=.8)
    v.wipe(arc((232, 378), (330, 60), -.20), 58, 2, drag=80, lift=0, press=.42, slant=.45, out=.6)
    v.wipe(arc((548, 200), (300, 330), .16), 34, 3, drag=60, lift=70, press=.35, slant=-.3, out=.6)
    S = body_of(v, f, 31); return L.crop(S, (9, 9, 576, 402)), [(220, 150), (290, 50), (400, 200)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(crops("t1-" + n, r[0], r[2] if len(r) > 2 else L.A2, r[1]))
