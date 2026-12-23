"""Stroked the other way. One even field of marks over the whole sheet; a shape is only where the nap lies in another direction. Amount of ink is the same everywhere."""
from r18_skin_wax import *
from r18_skin_blade import recipe
def nap(shapes, size, C, w, base=.35, l=((14, 60), (6, 34)), T=(.42, .40), boxes=(), sd=0, field=None, blur=None):
    "shapes: (area, angle, softness in mm on its lee side)"
    M = Mat(size, 9.); x, y = M.x, M.y; mid, low = M.fract(30, 11 + sd, 4), M.fract(140, 1 + sd, 3); a = base + .10 * low + .05 * mid; from scipy.ndimage import distance_transform_edt as E_; lift = np.zeros_like(x)
    for g, an, so in shapes:
        m = M.inside(g) > .5; d = E_(m) * .5; u = A([np.cos(an), np.sin(an)]); c = g.centroid; p = (x - c.x) * u[0] + (y - c.y) * u[1]; p = p / (np.abs(p[m]).max() + 1e-6); s_ = .35 + so * np.clip(.5 + .9 * p, 0, 1) ** 1.5; k = np.where(m, 1 - np.exp(-(d / s_) ** 1.2), 0); a = mix(a, an + .10 * low + .06 * mid, k); lift = np.maximum(lift, np.where(m, np.exp(-(d / 1.4) ** 2) * np.exp(-s_ / 4), 0))
    S = []
    for k in range(len(C)): S += lay(np.clip(T[k] * (1 + .10 * mid) + (.35 * lift if k == len(C) - 1 else 0), 0, 1) * M.on, a + (.0, .12, .2)[k], w[k], C[k], 400000, l[k], .10, 60 + k + sd)
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .2), size, boxes
def q1():
    z = L.A2; sh = [(wax(1079, 420, 20, 170, 180), 1.55, 60), (wax(687, 330, 160, 430, 250), -.75, 40), (wax(583, 200, 70, 330, 90), 2.3, 20), (wax(1613, 230, -20, 300, 350), 1.0, 30), (wax(529, 90, 0, 520, 90), 1.7, 3)]
    return nap(sh, z, ("#C9CFC0", "#7E8C93"), (1., .4), boxes=((150, 150), (330, 200), (490, 70)))
def velvet(shapes, size, C, w, base=.35, light=.35, l=((16, 70), (6, 40), (4, 22)), amt=((.50, .10), (.06, .80), (.0, .30)), boxes=(), sd=0, pw=(1.3, .8), calm=1.):
    "As nap(), but the ink follows the angle between the nap and one light. shapes: (area, angle, softness, lee direction); later ones lie on top."
    M = Mat(size, 9.); x, y = M.x, M.y; mid, low, fine = M.fract(30, 11 + sd, 4), M.fract(140, 1 + sd, 3), M.fract(5, 21 + sd, 3); a = base + calm * (.12 * low + .05 * mid); from scipy.ndimage import distance_transform_edt as E_
    for g, an, so, lee in shapes:
        m = M.inside(g) > .5; d = E_(m) * .5; u = A([np.cos(lee), np.sin(lee)]); q = shapely.get_coordinates(g) @ u; p = np.clip((x * u[0] + y * u[1] - q.min()) / (q.max() - q.min()), 0, 1); s_ = .30 + so * p ** 2; k = np.where(m, 1 - np.exp(-(d / s_) ** 1.3), 0); a = mix(a, an + calm * (.12 * low + .06 * mid), k)
    v = .5 - .5 * np.cos(2 * (a - light)); S = []; v = np.clip(v + calm * .05 * mid + .05 * fine, 0, 1)
    for k in range(len(C)): t = amt[k][0] + amt[k][1] * v ** (pw[0] + pw[1] * k); S += lay(np.clip(t, 0, 1) * M.on * (t > .05), a + (.0, .10, -.16)[k], w[k], C[k], 400000, l[k], .10, 60 + k + sd)
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .2), size, boxes
def q2():
    z = L.A2; sh = [(wax(1079, 540, 20, 190, 190), 1.85, 120, .3), (wax(687, 400, 160, 440, 250), -.55, 90, 2.2), (wax(1613, 300, -20, 330, 330), 1.35, 70, 3.3), (wax(552, 200, 200, 420, 90), 2.5, 25, .2), (wax(583, 74, 40, 250, 165), .75, 3, 0)]
    return velvet(sh, z, ("#E3C9BE", "#4F7F8C", "#7A3B5E"), (1.5, .5, .3), boxes=((150, 150), (330, 200), (240, 140)))
def q3():
    z = (420., 594.); g = [t for _, t in recipe(505, z)]; an = (1.9, -.5, 1.2, 2.6, .8, -1.0); so = (110, 60, 40, 45, 30, 10)
    return velvet([(q, an[k], so[k], (0.4, 2.4, 1.2, 3.6, 5, 0)[k]) for k, q in enumerate(g)], z, ("#E3C9BE", "#4F7F8C", "#7A3B5E"), (1.5, .5, .3), boxes=((230, 230), (290, 330), (100, 130)))
def q4(C=("#D3CFE2", "#5E8A78", "#3A3F86"), sd=1, k_=0):
    z = L.A2; sh = [(wax(1079, 540, 20, 190, 190), 1.25, 130, .3), (wax(687, 420, 160, 440, 250), -.42, 80, 2.2), (wax(1613, 330, -20, 318, 330), 1.02, 90, 3.3), (wax(552, 230, 200, 430, 85), 1.5, 60, .2), (wax(583, 84, 40, 262, 150), -.3, 4, 0)]
    return velvet(sh, z, C, (1.5, .5, .3), light=-.27, amt=((.50, .12), (.0, .86), (.0, .62)), pw=(.8, .9), boxes=((150, 150), (330, 200), (240, 130)), sd=sd)
def q5():
    z = L.A2; sh = [(wax(813, 620, 170, 260, 250), 1.3, 150, 0), (wax(939, 420, 60, 470, 130), -.4, 120, 2.6), (wax(552, 300, 100, 120, 130), -.2, 60, 1.6), (wax(1087, 260, 15, 420, 350), .95, 70, 3.4), (wax(1613, 120, 60, 285, 120), 1.45, 8, 0)]
    return velvet(sh, z, ("#E2D6A8", "#B5654F", "#3C4A78"), (1.5, .5, .3), light=-.27, amt=((.50, .12), (.0, .86), (.0, .62)), pw=(.8, .9), boxes=((150, 150), (330, 200), (240, 130)), sd=2)
def q6(C=("#D3CFE2", "#5E8A78", "#3A3F86"), sd=1):
    z = L.A2; sh = [(wax(1079, 540, 20, 190, 190), .98, 130, .3), (wax(687, 420, 160, 440, 250), -.55, 80, 2.2), (wax(1613, 330, -20, 318, 330), .84, 90, 3.3), (wax(552, 230, 200, 430, 85), 1.04, 60, .2), (wax(583, 84, 40, 262, 150), -.5, 4, 0)]
    return velvet(sh, z, C, (1.5, .5, .3), base=.10, light=-.52, l=((20, 90), (10, 60), (6, 34)), amt=((.50, .10), (.0, .74), (.0, .50)), pw=(.9, 1.1), boxes=((150, 150), (330, 200), (240, 130)), sd=sd, calm=.45)
def q7(): return q6(("#DDD6B4", "#B07A8E", "#2F5A6E"), 4)
def q8(base=.25, C=("#D3CFE2", "#5E8A78", "#3A3F86"), sd=1, calm=.45):
    z = L.A2; sh = [(wax(1079, 540, 20, 190, 190), .98, 130, .3), (wax(687, 420, 160, 440, 250), -.55, 80, 2.2), (wax(1613, 330, -20, 318, 330), .90, 90, 3.3), (wax(552, 230, 200, 430, 85), 1.04, 60, .2), (wax(583, 84, 40, 262, 150), -.5, 4, 0)]
    return velvet(sh, z, C, (1.5, .5, .3), base=base, light=-.52, l=((20, 90), (10, 60), (6, 34)), amt=((.50, .10), (.0, .78), (.0, .56)), pw=(.75, 1.15), boxes=((150, 150), (330, 200), (240, 130)), sd=sd, calm=calm)
def q9(): return q8(.33, sd=6, calm=.35)
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
