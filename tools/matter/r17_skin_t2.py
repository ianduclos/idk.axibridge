from r17_skin_pile import *
import sys
PENS = [("#D0A215", 1.), ("#D14D41", 1.), ("#3AA99F", 1.), ("#8B7EC8", 1.), ("#6F320D", .4), ("#1C6C66", .4), ("#5E409D", .4), ("#100F0F", .4)]
def field2(f, seed=0):
    "Two ways of lying: one comes down from upper right and turns, one rises from lower left; who holds which ground is decided at many sizes at once."
    x, y = f.x, f.y; a = 2.5 - .9 * ease(np.clip((560 - x) / 420, 0, 1)) - .35 * ease(np.clip((y - 200) / 220, 0, 1)) + .3 * cloud(f.shape, 170, seed + 1); b = -.45 + .75 * ease(np.clip((x - 60) / 420, 0, 1)) + .35 * cloud(f.shape, 190, seed + 2)
    who = (y - 250 + .28 * (x - 297) + 60 * np.sin((x - 40) / 118.)) / 60 + 1. * cloud(f.shape, 95, seed + 3) + .42 * cloud(f.shape, 30, seed + 4) + .2 * cloud(f.shape, 9, seed + 5); return np.where(who > 0, b, a), who
def c1():
    f = Field(); f.th, who = field2(f, 60); D = meet(f.th); part, clash = np.clip(D / .5, 0, 1), np.clip(-D / .5, 0, 1); x, y = f.x, f.y; n1, n2 = cloud(f.shape, 150, 71, 2), cloud(f.shape, 60, 72, 2)
    e = lambda cx, cy, rx, ry, k=0.: np.exp(-(np.hypot((x - cx) / rx, (y - cy) / ry) + .35 * n2 + k * n1).clip(0) ** 2.4)
    P = [.95 * e(150, 330, 190, 120) + .5 * e(420, 60, 90, 60), 1.1 * e(330, 250, 130, 66) + .3 * e(60, 90, 80, 90), .95 * e(500, 170, 190, 210) + .25 * e(60, 200, 120, 100), .8 * e(130, 80, 220, 110) + .25 * e(520, 380, 120, 70)]; P = [p + .05 for p in P]; P = dragged(P, f.th, 55, seed=5); t = sum(P); P = [p / t for p in P]
    edge = np.minimum(np.minimum(x - 12, 582 - x), np.minimum(y - 12, 408 - y)); amt = np.clip((edge + 9 * n2 + 4 * cloud(f.shape, 9, 77)) / 12, 0, 1) * (1 - .9 * part)
    S = weave(f, np.clip(1.25 * gaussian_filter(part, 1.5) - .12, 0, 1) * (edge > 3), 3, "#878580", "#6F320D") if False else []
    S += nap(f, P, amt, 41, PENS, matt=gaussian_filter(clash, 2.) * 1.3); return L.crop(S, (9, 9, 576, 402)), [(250, 190), (110, 60), (430, 280)]
G2 = [("#E8BE55", 3.), ("#BFB3DB", 3.)]; U2 = [("#D14D41", 1.), ("#3AA99F", 1.), ("#7E6CC0", 1.)]; O2 = [("#6F2A14", .4), ("#1B5C63", .4), ("#38205C", .4)]
def velvet(f, th, P, amt, seed, light, matt=None, under=1.0, top=.42, ground=.8, Lu=7.5, Lt=10.5):
    "P: yellow, red, teal, violet pools. Tone is only the lean of the nap: towards the light almost bare ground, away from it deep."
    sh = gaussian_filter(.5 - .5 * np.cos(th - light), .8); n3, n12 = cloud(f.shape, 3.6, seed + 41), cloud(f.shape, 12, seed + 42, 2); matt = np.zeros(f.shape) if matt is None else matt; S = []
    f.th = th.copy(); S += wash(f, ground * amt * (.75 + .35 * sh), seed, G2, lambda X, Y, h: [.15 + at(P[0], X, Y) + .5 * at(P[1], X, Y), .08 + .9 * at(P[3], X, Y) + .35 * at(P[2], X, Y)])
    f.th = th + .13 * cloud(f.shape, 24, seed + 43, 2); f.mess = .09 + .7 * matt; f.tuft = np.full(f.shape, .9); f.curl = .25 * cloud(f.shape, 16, seed + 44) + matt * cloud(f.shape, 6, seed + 45)
    a = (amt * (.38 + 1.1 * sh ** 1.2) * (1 + .3 * n12 + .3 * n3)).clip(0, 2); f.len = Lu * (1 + .3 * n12) * (1 - .4 * matt); f.den = under * a / f.len; H = grow(f, seed + 3, 11., 3.4); S += ink(H, U2, lambda X, Y, h: [at(P[1], X, Y) ** 1.3 + .16 * at(P[0], X, Y), at(P[2], X, Y) ** 1.3, at(P[3], X, Y) ** 1.3])
    b = (amt * (.05 + 1.7 * sh ** 2.2 + 1.2 * matt) * (1 + .45 * n12 + .3 * n3)).clip(0, 2.6); f.len = Lt * (1 + .3 * n12) * (1 - .45 * matt); f.den = top * b / (f.len * .4); H = grow(f, seed + 5, 9., 3.); S += ink(H, O2, lambda X, Y, h: [at(P[1], X, Y) + .8 * at(P[0], X, Y), at(P[2], X, Y) + .15 * at(P[0], X, Y), at(P[3], X, Y) + .35 * at(P[1], X, Y) + .2 * (h["l1"] < .2)]); return S
def border(f, seed, d=11., rough=9.): return np.clip((np.minimum(np.minimum(f.x - d, f.size[0] - d - f.x), np.minimum(f.y - d, f.size[1] - d - f.y)) + rough * cloud(f.shape, 60, seed, 2) + .45 * rough * cloud(f.shape, 9, seed + 1)) / 12, 0, 1)
def pool(f, cx, cy, rx, ry, n, k=.35, a=0.): X, Y = f.x - cx, f.y - cy; return np.exp(-(np.hypot((X * np.cos(a) + Y * np.sin(a)) / rx, (Y * np.cos(a) - X * np.sin(a)) / ry) + k * n).clip(0) ** 2.6)
def c2():
    f = Field(); n1, n2 = cloud(f.shape, 150, 71, 2), cloud(f.shape, 50, 72, 2); th = 1.75 + .35 * n1; q = hand("marden", 9, 4., (40, 20, 520, 380))[0]; print("hand", len(q), q.min(0), q.max(0), along(q)[-1])
    th, w = rub(f, th, silk(q, 3), 37., .42); D = meet(gaussian_filter1d(th, .01)); matt = gaussian_filter(np.clip(-D / .5, 0, 1), 1.6)
    P = [pool(f, 170, 330, 240, 110, n2) + .4 * pool(f, 470, 70, 120, 70, n1), 1.1 * pool(f, 330, 220, 150, 80, n2, a=-.5), pool(f, 500, 220, 170, 200, n2), .9 * pool(f, 110, 110, 220, 120, n1)]; P = dragged([p + .04 for p in P], th, 48, seed=5); t = sum(P); P = [p / t for p in P]
    return L.crop(velvet(f, th, P, border(f, 80), 51, -2.3, matt), (9, 9, 576, 402)), [(250, 180), (120, 70), (440, 270)]
def velvet2(f, th, P, amt, seed, light, matt=None, under=1.0, top=.40, Lu=9., Lt=12., lo=.30, gl=17.):
    "As velvet, but where the nap shines the pale ground is laid nearly twice and the strong inks are only a few fine hairs."
    sh = gaussian_filter(.5 - .5 * np.cos(th - light), 1.2); n3, n12, n30 = cloud(f.shape, 3.4, seed + 41), cloud(f.shape, 11, seed + 42, 2), cloud(f.shape, 34, seed + 46, 2); matt = np.zeros(f.shape) if matt is None else matt; S = []
    f.th = th.copy(); S += wash(f, amt * (1.55 - .95 * sh) * (1 + .25 * n30), seed, G2, lambda X, Y, h: [.10 + at(P[0], X, Y) + .55 * at(P[1], X, Y), .10 + .9 * at(P[3], X, Y) + .45 * at(P[2], X, Y)], L_=gl)
    f.th = th + .12 * cloud(f.shape, 24, seed + 43, 2); f.mess = .10 + .7 * matt; f.tuft = np.full(f.shape, 1.); f.curl = .25 * cloud(f.shape, 16, seed + 44) + matt * cloud(f.shape, 6, seed + 45)
    a = (amt * (lo * .5 + 1.35 * sh ** 1.7) * (1 + .35 * n12 + .3 * n3 + .2 * n30)).clip(0, 1.9); f.len = Lu * (1 + .3 * n12) * (1 - .4 * matt); f.den = under * a / f.len; H = grow(f, seed + 3, 13., 3.8); S += ink(H, U2, lambda X, Y, h: [at(P[1], X, Y) ** 1.2 + .25 * at(P[0], X, Y), at(P[2], X, Y) ** 1.2, at(P[3], X, Y) ** 1.2])
    b = (amt * (lo + 1.5 * sh ** 2.4 + 1.1 * matt) * (1 + .5 * n12 + .3 * n3)).clip(0, 2.4); f.len = Lt * (1 + .3 * n12) * (1 - .45 * matt); f.den = top * b / (f.len * .4); H = grow(f, seed + 5, 10., 3.2); S += ink(H, O2, lambda X, Y, h: [at(P[1], X, Y) + .9 * at(P[0], X, Y), at(P[2], X, Y) + .15 * at(P[0], X, Y), at(P[3], X, Y) + .35 * at(P[1], X, Y) + .15 * (h["l1"] < .2)]); return S
def c3(hn=("matisse", 21), R=64., light=-2.2, seed=61):
    f = Field(); n1, n2 = cloud(f.shape, 160, 171, 2), cloud(f.shape, 55, 172, 2); th = 1.2 + .45 * n1; q = hand(hn[0], hn[1], 4., (-140, -60, 860, 540))[0]; print("hand", q.min(0), q.max(0), along(q)[-1])
    th, w = rub(f, th, silk(q, 3), R, .20); matt = gaussian_filter(np.clip(-meet(th) / .4, 0, 1), 1.6)
    P = [pool(f, 150, 300, 260, 150, n2) + .5 * pool(f, 480, 60, 150, 90, n1), 1.0 * pool(f, 320, 250, 210, 100, n2, a=-.6), pool(f, 500, 250, 210, 230, n2), .85 * pool(f, 160, 70, 300, 130, n1)]; P = dragged([p + .07 for p in P], th, 95, seed=5); t = sum(P); P = [p / t for p in P]
    return L.crop(velvet2(f, th, P, border(f, 80), seed, light, matt), (9, 9, 576, 402)), [(250, 180), (120, 70), (440, 270)]
if __name__ == "__main__":
    for n in sys.argv[1:]: r = globals()[n](); print(crops("t2-" + n, r[0], r[2] if len(r) > 2 else L.A2, r[1]))
