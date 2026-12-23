"Plates under water, each tilted; depth takes the colours one by one and then the edge."
from r18_cover_13 import *
from r18_cover_12 import dith
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
SG = A([.01, 2., 4., 8., 14., 22.])
def soft(on, r):
    "The plate's edge blurred by r (a map)."
    B = np.stack([on.astype(float)] + [_gf0(on.astype(float), s / H) for s in SG[1:]]); k = np.interp(r, SG, np.arange(6.)); j = np.clip(np.floor(k).astype(int), 0, 4); f = k - j; a_ = np.take_along_axis(B, j[None], 0)[0]; b_ = np.take_along_axis(B, j[None] + 1, 0)[0]; return a_ * (1 - f) + b_ * f
def a(size=(594, 420), PENS=(("#CDB07A", 1.5), ("#9E5450", 1.), ("#6B8C94", 1.), ("#2B3550", .5))):
    # plate, the way down (degrees), how deep it starts and how deep it ends
    P = [(cut(2576, 400, 12, (200, 120)), 200, .0, 1.25), (cut(2533, 330, -70, (468, 300)), 62, -.05, 1.15), (cut(2611, 270, 96, (180, 330)), -118, .05, 1.3), (cut(2411, 230, -40, (520, 70)), 180, .3, 1.2)]
    M = Mat(size, 10.); am = [np.zeros(M.x.shape) for _ in PENS]; ang = [np.zeros(M.x.shape) for _ in PENS]; rx, ry = 3.2 * M.fract(44, 61, 2), 3.2 * M.fract(44, 62, 2)
    for q, (g, way, d0, d1) in enumerate(P):
        c, s = np.cos(np.radians(way)), np.sin(np.radians(way)); e = shapely.get_coordinates(g) @ A([c, s]); t = (M.x * c + M.y * s - e.min()) / np.ptp(e); d = np.clip(d0 + (d1 - d0) * t + .05 * M.fract(70, 70 + q, 3), 0, 2)
        shapely.prepare(g); on = shapely.contains_xy(g, M.x + rx * d * 1.6, M.y + ry * d * 1.6); m = soft(on, np.clip(d - .12, 0, 2) ** 1.5 * 17 + .01); m = np.where(d < .2, m * (_edt(on) * H > .9), m)
        own = 1 + .22 * M.fract(36, 80 + q, 4) + .13 * M.noise(60, 90 + q, across=1.8, angle=np.radians(way) + .5); gone = sig((1.12 - d) / .09)
        x = (.95 * np.exp(-(d / .62) ** 2), 1.0 * np.exp(-(d / .36) ** 2), (.2 + .75 * np.exp(-((d - .62) / .36) ** 2)) * gone, .95 * np.exp(-(d / .3) ** 2) * (.7 + .5 * M.fract(20, 100 + q, 4)) + .3 * np.exp(-((d - .7) / .2) ** 2))
        for i in range(4):
            w = np.radians(way) + (.5, .35, 1.57, .62)[i] + .22 * M.fract(80, 110 + q, 2); v = dith(np.clip(x[i] * own * m, 0, 1), M, np.radians(way) + (.5, .35, 1.57, .62)[i], 120 + 5 * q + i); ang[i] = np.where(v > am[i], w, ang[i]); am[i] = np.maximum(am[i], v)
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((14, 90), (10, 64), (10, 70), (6, 40)))): S += lay(am[i] * M.on, ang[i], w, c, 260000, lg, .1, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "b" in sys.argv: S, z = a(); look("14a", S, z, [(120, 60), (420, 220), (160, 300)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a11-sunk", S, "Four plates have sunk under water, each tilted its own way. Depth takes the red first, then the ochre, then the blue, then the edge itself.", T8, z)
