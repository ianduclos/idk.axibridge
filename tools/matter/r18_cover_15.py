"A heap of plates in the dark and one beam over it. Two inks; the light is the paper."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
def a(size=(420, 594), PENS=(("#7A7A52", 1.), ("#4A3A66", .7)), way=1.12, at=(214, 300), wide=21., k=1.5):
    # from the floor up: plate, height at its middle, slope across x and y
    P = [(rect(-50, -50, 470, 650), 0, .02, -.03), (cut(1924, 470, 35, (110, 130)), 24, .10, .05), (cut(2648, 430, 70, (320, 470)), 34, -.12, .06), (cut(2300, 330, -28, (330, 190)), 60, .06, -.16), (cut(2293, 380, 100, (130, 430)), 74, .15, .08), (cut(1613, 420, 24, (236, 318)), 112, -.05, .13)]
    M = Mat(size, 10.); Z = np.zeros(M.x.shape); own = np.zeros(M.x.shape, int); E = np.full(M.x.shape, 99.); occ = np.zeros(M.x.shape)
    for q, (g, z0, sx, sy) in enumerate(P):
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); c = g.centroid; z = z0 + sx * (M.x - c.x) + sy * (M.y - c.y); up = np.where(on, np.clip(z - Z, 0, 60), 0); up_ = _gf0(up, 14); wgt = _gf0(on.astype(float), 14)                 # the lower thing darkens where something hangs over it
        occ = np.where(on, 0, occ + np.clip(wgt * 2.1, 0, 1) * np.clip(up_ / np.maximum(wgt, .02) / 26, .1, 1)); Z = np.where(on, z, Z); own = np.where(on, q, own); E = np.where(on, _edt(on) * H, np.minimum(E, _edt(~on) * H))
    n = A([-np.sin(way), np.cos(way)]); d = (M.x - at[0]) * n[0] + (M.y - at[1]) * n[1] + k * (Z - 60) * .62; far = np.abs(d); ragged = 1.2 * M.fract(30, 5, 3); beam = sig((wide / 2 - far + ragged) / 1.1); glow = np.exp(-np.clip(far - wide / 2, 0, None) / 58)
    face = A([.62, .2, .8, .3, .9, .42])[own]; wear = M.fract(60, 7, 4); scr = np.zeros(M.x.shape); ang = np.zeros(M.x.shape); base = (1.2, .5, 2.2, 1.7, -.3, .42)
    for q in range(6): m = own == q; scr = np.where(m, M.noise(90, 20 + q, across=1.6, angle=base[q]), scr); ang = np.where(m, base[q] + .22 * M.fract(120, 30 + q, 2), ang)
    dark = np.clip(1 - .72 * glow, 0, 1); warm = (.2 + .5 * face + .62 * glow) * (1 + .22 * wear + .16 * scr); cold = (-.05 + 1.05 * dark ** 1.4 * (1.12 - face) + 1.0 * occ.clip(0, 1) ** 1.3) * (1 + .16 * wear - .2 * scr)
    lit = 1 - beam * (1 - .5 * np.clip(occ - .75, 0, .25) * 4 * 0); S = []
    for i, ((c, w), lg, x) in enumerate(zip(PENS, ((16, 110), (12, 80)), (warm, cold))): S += lay(np.where((E > .5 * w - .1) & (lit > .5), np.where(x > .1, x, 0).clip(0, 1.25) * lit, 0) * M.on, ang + (.0, .34)[i], w, c, 400000, lg, .07, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "c" in sys.argv: S, z = a(); look("15a", S, z, [(180, 270), (60, 380), (290, 160)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a12-one-beam", S, "Six large plates lie heaped in the dark and one beam falls across them. It jumps wherever one plate lies higher than the next. Two inks; the light is the bare paper.", T8, z)
