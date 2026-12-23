"""Covered in a hurry. Small exact shapes in fine lines; over them a few very broad see-through strokes, each cover one unlifted zigzag."""
from r18_skin_wax import *
def swath(g, an, w, c, seed, gap=.86, slack=.05, short=0.):
    "One zigzag through g: rows at angle an, gap (in pen widths) apart, turning round without lifting; the turns come a little early or late."
    r = np.random.default_rng(seed); q = F.rotate(g, -an, origin=(0, 0), use_radians=True); x0, y0, x1, y1 = q.bounds; out = []; cur = []; k = 0; runs = []; y = y0 + w * .5; last = None
    while y < y1 - w * .3:
        s = shapely.LineString([(x0 - 5, y), (x1 + 5, y)]).intersection(q); p = [z for z in shapely.get_parts(s) if z.length > max(w * 1.2, short)]
        if p:
            z = max(p, key=lambda z: z.length) if last is None else max(p, key=lambda z: z.length - .5 * abs(z.centroid.x - last)); a, b = z.bounds[0] + w * .5, z.bounds[2] - w * .5; L_ = b - a
            if short and last is not None and (abs((a + b) / 2 - last) > 45): runs.append(cur); cur = []
            if L_ > 1:
                a += r.normal() * slack * min(L_, 90) * .5; b += r.normal() * slack * min(L_, 90) * .5; last = (a + b) / 2; tilt = w * gap * .5; bow = r.normal() * .010 * L_; t = np.linspace(0, 1, max(4, int(L_ / 3))); e = (a + (b - a) * t) if k % 2 == 0 else (b + (a - b) * t); cur.append(np.c_[e, y - tilt + 2 * tilt * t + bow * np.sin(np.pi * t)]); k += 1
        y += w * gap * np.exp(r.normal() * .07)
    if short: runs.append(cur); cur = max(runs, key=len)
    if not cur: return []
    p = soft(res(np.concatenate(cur), .8), 3); p = F.rotate(shapely.LineString(p), an, origin=(0, 0), use_radians=True); return [line(shapely.get_coordinates(p), w, c, .02)]
def fine(gs, size, c, w, seed, T=(.95, .8)):
    M = Mat(size, 9.); S = []; mid, tiny = M.fract(16, 11 + seed, 4), M.fract(3, 21 + seed, 3)
    for k, (g, an) in enumerate(gs):
        on = M.inside(g); from scipy.ndimage import distance_transform_edt as E_
        d = E_(on > .5) * .5; tone = .55 + .30 * mid + .15 * tiny + .55 * np.exp(-(d / 2.2) ** 2)
        for j in range(len(c)): S += clip(lay(np.clip(T[j] * (tone if j == 0 else tone * (.6 + .5 * sig(mid / .3))), 0, 1.05) * on, an + j * .9 + .22 * mid, w[j], c[j], 200000, (3, 24), .3, seed + 7 * k + j), g.buffer(-w[j] * .4))
    return S
def v1(C=("#EFC3A0", "#A9CBD6", "#2B2F55", "#A33A4A"), seed=3):
    z = (420., 594.); small = [(wax(1613, 215, 118, 270, 190), .4), (wax(687, 120, 30, 118, 330), 1.6), (wax(717, 150, 200, 280, 455), 2.4)]
    big = [(wax(1079, 370, 100, 165, 205), .55, 5., 0), (wax(1087, 330, 215, 290, 330), -.95, 5., 1), (wax(556, 220, 60, 130, 470), 1.25, 5., 0)]
    S = fine(small, z, C[2:], (.4, .3), 5)
    for k, (g, an, w, c) in enumerate(big): S += swath(g, an, w, C[c], seed + k)
    return L.crop(S, (9, 9, z[0] - 18, z[1] - 18)), z, ((230, 150), (100, 300), (250, 430))
def body(g, r=9): return max(shapely.get_parts(g.buffer(-r, join_style="mitre").buffer(r, join_style="mitre")), key=lambda q: q.area)
def v2(C=("#E4CE5C", "#B3A6D8", "#17403A", "#C0432F"), seed=3, small=None, big=None, boxes=((190, 170), (170, 300), (260, 400)), short=0.):
    z = (420., 594.); small = small or [(body(wax(1613, 230, 112, 232, 178), 3), .4), (body(wax(687, 135, 30, 186, 338), 2), 1.6), (body(wax(717, 185, 205, 268, 428), 2), 2.4)]
    big = big or [(body(wax(1079, 430, 100, 150, 175)), .55, 5., 0), (body(wax(1087, 380, 215, 300, 325)), -.95, 5., 1), (body(wax(556, 270, 60, 165, 480)), 1.25, 5., 0)]
    S = fine(small, z, C[2:], (.4, .3), 5)
    for k, (g, an, w, c) in enumerate(big): S += swath(g, an, w, C[c], seed + k, gap=.90, short=short)
    S = [q for q in L.crop(S, (9, 9, z[0] - 18, z[1] - 18))]; S.sort(key=lambda q: -q["w"]); return ease_off(S, z, 7, .3), z, boxes
def v3(): return v2(("#F0A48C", "#9CC4B2", "#2A2A5E", "#8E2F6B"), 8, [(body(wax(583, 260, 75, 205, 175), 2), .3), (body(wax(552, 170, 140, 330, 330), 2), 1.4), (body(wax(1079, 120, 300, 150, 440), 2), 2.2)], [(body(wax(982, 420, 40, 170, 190)), .95, 5., 0), (body(wax(717, 380, 250, 295, 330)), -.35, 5., 1), (body(wax(1640, 270, 30, 140, 470)), 1.9, 5., 0)])
K4 = ("#EC9C82", "#93BFAA", "#2A2A5E", "#8E2F6B")
def v4(): return v2(K4, 8, [(body(wax(583, 260, 75, 205, 175), 2), .3), (body(wax(552, 170, 140, 330, 330), 2), 1.4), (body(wax(1079, 135, 215, 262, 462), 2), 2.2)], [(body(wax(982, 430, 40, 165, 185)), .95, 5., 0), (body(wax(717, 380, 250, 295, 330)), -.35, 5., 1), (body(wax(1640, 290, 30, 150, 470), 16), 1.9, 5., 0)], ((200, 200), (290, 260), (240, 440)), 24.)
def v5(): return v2(("#D9C46A", "#8FB3CF", "#4A1F4F", "#B8432F"), 8, [(body(wax(583, 270, 82, 210, 180), 2), .3), (body(wax(552, 170, 140, 330, 330), 2), 1.4), (body(wax(687, 120, 20, 215, 480), 2), 2.2)], [(body(wax(982, 430, 40, 165, 185)), .95, 5., 0), (body(wax(717, 380, 250, 295, 330)), -.35, 5., 1), (body(wax(1640, 300, 38, 130, 455), 16), 1.75, 5., 0)], ((200, 200), (290, 260), (240, 440)), 24.)
def v6(): return v2(K4, 8, [(body(wax(583, 270, 82, 210, 180), 2), .3), (body(wax(552, 170, 140, 330, 330), 2), 1.4), (body(wax(687, 125, 20, 222, 482), 2), 2.2)], [(body(wax(982, 430, 40, 165, 185)), .95, 5., 0), (body(wax(717, 380, 250, 295, 330)), -.35, 5., 1), (body(wax(1640, 300, 38, 130, 455), 16), 1.75, 5., 0)], ((200, 230), (290, 290), (200, 440)), 24.)
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
