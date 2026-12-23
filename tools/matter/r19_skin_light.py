"""Light got in (after r18 a12). One dark mass, the way a plate goes dark where it was exposed; the clear parts are where something lay on it, sharp along one edge, out of focus along others.
What shows inside is only light on a folded sheet nobody can name: shading and cast shadow of a height field, focus that comes and goes, grain. No bands, no motif."""
from r19_skin_base import *
def relief(M, seed, big=120., rough=.22, fold=1.0, dirs=(.6, 1.9, 2.7)):
    "Height (mm) of a sheet that was folded and let go: a few soft ridges that stop, and slow swells."
    r = np.random.default_rng(seed); x, y = M.x, M.y; h = 9 * M.fract(big, 200 + seed, 2, .45)
    for k in range(7):
        a = r.choice(dirs) + r.normal() * .22; c = A([r.uniform(.1, .9) * M.W, r.uniform(.05, .85) * M.Hh]); u = (x - c[0]) * np.cos(a) + (y - c[1]) * np.sin(a); v = -(x - c[0]) * np.sin(a) + (y - c[1]) * np.cos(a) + 16 * M.noise(70, 220 + seed + k) + .0016 * r.normal() * u ** 2; wd = r.uniform(9, 30); ln = r.uniform(70, 190); soft_ = np.sqrt(v ** 2 + (wd * .16) ** 2); h = h + fold * r.uniform(9, 20) * r.choice([1, 1, -1]) * np.exp(-soft_ / wd) * np.exp(-(u / ln) ** 4)
    return h + rough * M.fract(9, 240 + seed, 3)
def lit(M, h, sun=(-.8, -.5), high=.50, amb=.10, pen=4.):
    "Brightness 0..1: how squarely light falls, and shadow cast by whatever stands in its way."
    gy, gx = np.gradient(gaussian_filter(h, 1.6), .5); s = A(sun, float); s /= np.hypot(*s); n = np.sqrt(1 + gx ** 2 + gy ** 2); lam = np.clip((-(gx * -s[0] + gy * -s[1]) * -1 * -1 + high) / n / np.sqrt(1 + high ** 2), 0, None); sh = np.full_like(h, -99.); 
    J, I = np.mgrid[0:h.shape[0], 0:h.shape[1]].astype(np.float32)
    for d in np.r_[np.arange(2, 40, 2.), np.arange(40, 130, 5.)]: sh = np.maximum(sh, map_coordinates(h, [J + s[1] * d / .5, I + s[0] * d / .5], order=1, mode="nearest") - high * d - h)
    return lam * (amb + (1 - amb) * sig(-sh / (pen * .35))) + amb * .35
def focus(M, t, where, wide=14.):
    "where 0: sharp, 1: lost."
    lv = [t] + [gaussian_filter(t, q / .5) for q in (wide * .2, wide * .5, wide)]; w = np.clip(where, 0, 1) * 3; o = np.zeros_like(t)
    for k in range(4): o += lv[k] * np.clip(1 - abs(w - k), 0, 1)
    return o
def light(mass, gone, size, C, w=(.7, .3, 1.5, .5), sd=1, nap=1., sun=(-.8, -.5), high=.5, boxes=(), fold=1., gamma=1., blur=26., hs=None):
    "gone: (template, how open 0..1, (x, y, r) where its edge is out of focus, height seed)"
    M = Mat(size, 9.); x, y = M.x, M.y; mid, low, fine, hair = M.fract(30, 11 + sd, 4), M.fract(130, 1 + sd, 3), M.fract(4, 21 + sd, 3), M.noise(.8, 31 + sd); on = M.inside(mass); B = np.zeros_like(x); warm = np.zeros_like(x); DIR = np.zeros_like(x) + nap; IN = np.zeros_like(x)
    for g, op, (fx, fy, fr), hsd in gone:
        h = relief(M, hsd, fold=fold); t = lit(M, h, sun, high); i = M.inside(g); lo, hi = np.percentile(t[i > .5], (3, 97)); t = np.clip((t - lo) / (hi - lo), 0, 1.05) ** gamma; lost = sig((fr - np.hypot(x - fx, y - fy)) / (fr * .22)); t = focus(M, t, np.clip(.62 * lost + .10 * low, 0, 1), 9.); e = focus(M, i, lost * .999, blur); gx = np.gradient(gaussian_filter(h, 5)); an = np.arctan2(gx[0], gx[1]) + np.pi / 2
        b = op * e * t * .95; k = e > .02; B = np.where(k, np.maximum(B * (1 - e), b), B); IN = np.maximum(IN, e); DIR = np.where(k, mix(DIR, nap + .10 * low, np.clip(e, 0, 1)), DIR)
    grain = 1 + .22 * hair + .16 * fine; T = np.clip(1 - B, 0, 1); outside = on * (1 - IN); inn = on * IN
    D = T ** 1.0; deep = on * np.clip((D - .52) / .48, 0, 1) ** 1.15 * (.86 + .08 * low + .05 * mid + .05 * fine); half = inn * np.clip(D - .10, 0, 1) ** 1.25 * 1.12 * (1 - np.clip((D - .60) / .4, 0, 1) * .55) * grain * .74; veil = inn * np.clip((D - .10) / .34, 0, 1) * np.clip(1.25 - D, 0, 1) * (.62 + .1 * mid); tint = inn * np.exp(-((D - .55) / .22) ** 2) * .30 * (1 + .4 * mid) + outside * (.10 + .08 * low + .05 * mid)
    S = lay(np.clip(veil, 0, 1) * M.on, DIR + .1, w[2], C[2], 300000, (5, 40), .2, 91 + sd, thr=.14) + lay(np.clip(tint, 0, 1) * M.on, DIR - .30, w[3], C[3], 300000, (2, 9), .2, 83 + sd, thr=.16)
    S += lay(np.clip(deep * 1.12, 0, .98) * M.on * (IN < .3), DIR, w[0], C[0], 500000, (7, 46), .25, 60 + sd, thr=.18) + lay(np.clip(.60 + .10 * low + .06 * mid, 0, .8) * on * (IN < .3) * sig((.25 - IN) / .05) * M.on, DIR + .9, w[0], C[0], 500000, (6, 34), .3, 71 + sd, thr=.25) + lay(np.clip(deep, 0, .85) * M.on * (IN >= .3), DIR, w[0], C[0], 500000, (2., 10), .2, 66 + sd, thr=.14) + lay(np.clip(np.clip(half, 0, .8) + 0, 0, .8) * M.on, DIR + .32, w[1], C[1], 700000, (1.3, 6), .22, 75 + sd, thr=.09)
    al = mass.intersection(shapely.box(9, 9, size[0] - 9, size[1] - 9)); return trim(clip(S, al.buffer(-.3)), size, 5, .18), size, boxes
W_ = lambda *a: whole(wax(*a))
CV = ("#2B2440", "#2B2440", "#D6CDBE", "#4C7C86")
def l1():
    z = (420., 594.); m = whole(unary_union([wax(1640, 700, 35, 215, 250), wax(1079, 520, 215, 250, 420)]).buffer(1)); return light(m, [(W_(556, 330, 128, 215, 165), 1., (330, 200, 90), 3), (W_(717, 230, 215, 335, 440), .85, (300, 400, 45), 5)], z, CV, boxes=((130, 160), (230, 130), (290, 420)))
def pick(sd, foc, hs, op=(1., .85), **k): z, m, g = layout(sd); return light(m, [(q, o, f, h) for q, o, f, h in zip(g, op, foc, hs)], z, CV, **k)
def l8(): return pick(8, ((190, 60, 85), (270, 440, 34)), (3, 5), boxes=((150, 60), (250, 130), (225, 400)))
def turned(hs=(3, 9), foc=((150, 400, 95), (120, 210, 45)), **k):
    z = (420., 594.); T = lambda g: F.rotate(g, 180, origin=(210, 297)); m = whole(unary_union([wax(1640, 700, 35, 215, 250), wax(1079, 520, 215, 250, 420)]).buffer(1)); a = T(W_(556, 330, 128, 215, 165)); b = T(W_(717, 230, 215, 335, 440)); return light(T(m), [(a, 1., foc[0], hs[0]), (b, .9, foc[1], hs[1])], z, CV, boxes=((150, 330), (260, 400), (60, 130)), **k)
def lights(first, sun=(.7, -.6), high=.42):
    from PIL import Image, ImageDraw
    z = (420., 594.); M = Mat(z, 9.); T = lambda g: F.rotate(g, 180, origin=(210, 297)); G = [T(W_(556, 330, 128, 215, 165)), T(W_(717, 230, 215, 335, 440))]; Z = Image.new("L", (6 * 220, 3 * 305), 128); I_ = [M.inside(g) for g in G]
    for k in range(18):
        t = lit(M, relief(M, first + k), sun, high); o = np.full(t.shape, .1)
        for i in I_: lo, hi = np.percentile(t[i > .5], (3, 97)); o = np.where(i > .5, np.clip((t - lo) / (hi - lo), 0, 1), o)
        im = Image.fromarray((o * 255).astype(np.uint8)).resize((210, 297)); ImageDraw.Draw(im).text((4, 280), str(first + k), fill=255); Z.paste(im, (k % 6 * 220, k // 6 * 305))
    f = L8.OUT / T9 / "work" / f"lights-{first}.png"; Z.save(f); print(f)
def t1(): return turned()
def t2(): return turned((12, 14), sun=(.7, -.6), high=.42)
def t3(): return turned((22, 23), sun=(.7, -.6), high=.42)
def t4(): return turned((18, 23), sun=(.7, -.6), high=.42)
def l4(): return pick(4, ((370, 150, 95), (180, 440, 40)), (3, 5), boxes=((130, 60), (250, 130), (130, 380)))
def l12(): return pick(12, ((330, 170, 80), (360, 460, 40)), (3, 5), boxes=((150, 280), (250, 180), (280, 380)))
def l21(): return pick(21, ((170, 130, 80), (60, 420, 34)), (4, 6), boxes=((160, 200), (260, 130), (250, 300)))
def shapes(first):
    "Masses with one or two openings, flat, to choose outlines from."
    from PIL import Image, ImageDraw
    Z = Image.new("RGB", (7 * 218, 3 * 305), "#888"); d0 = ImageDraw.Draw(Z)
    for k in range(21):
        o, m, g = layout(first + k); im = Image.new("RGB", (210, 297), "#FFFCF0"); d = ImageDraw.Draw(im)
        for q, c in ((m, "#2B2440"), *[(a, "#E8DFEA") for a in g]):
            for p in shapely.get_parts(q):
                if p.geom_type == "Polygon": d.polygon([(a * .5, b * .5) for a, b in p.exterior.coords], fill=c); [d.polygon([(a * .5, b * .5) for a, b in r.coords], fill="#FFFCF0") for r in p.interiors]
        d.text((4, 4), str(first + k), fill="red"); Z.paste(im, (k % 7 * 218, k // 7 * 305))
    f = L8.OUT / T9 / "work" / f"openings-{first}.png"; Z.save(f); print(f)
def layout(sd):
    r = np.random.default_rng(sd); z = (420., 594.); pool = (1640, 1079, 552, 687, 583, 717, 813, 989, 1087, 683, 556, 529, 1613); pa = shapely.box(9, 9, 411, 585)
    for t in range(60):
        try:
            m = whole(unary_union([wax(int(r.choice(pool)), r.uniform(560, 760), r.uniform(0, 360), r.uniform(150, 270), r.uniform(180, 300)), wax(int(r.choice(pool)), r.uniform(380, 560), r.uniform(0, 360), r.uniform(150, 290), r.uniform(330, 470))]).buffer(1)); s = m.intersection(pa).area / pa.area
            if not .52 < s < .78 or m.interiors: continue
            g = whole(wax(int(r.choice(pool)), r.uniform(290, 400), r.uniform(0, 360), r.uniform(150, 280), r.uniform(150, 300))); q = g.intersection(m).intersection(pa)
            if q.area < 26000 or q.area > 60000 or g.area - q.area < 500: continue
            h = whole(wax(int(r.choice(pool)), r.uniform(120, 230), r.uniform(0, 360), r.uniform(90, 340), r.uniform(330, 500))).difference(g.buffer(14)); h = max(shapely.get_parts(h), key=lambda a: a.area)
            if h.intersection(m).area < 3500: continue
            return z, m, [g.intersection(m), h.intersection(m)]
        except Exception: continue
    return z, pa, []
if __name__ == "__main__":
    if sys.argv[1] == "shapes": shapes(int(sys.argv[2]))
    elif sys.argv[1] == "lights": lights(int(sys.argv[2]))
    else: main(globals())
