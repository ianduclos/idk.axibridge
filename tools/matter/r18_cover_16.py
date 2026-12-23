"Small heavy things dragged through dust by one pull."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
def a(size=(594, 420), PENS=(("#CFCBBE", 1.), ("#7E4A3A", .7), ("#252C3E", .5))):
    # plate, size, turn at the end, end place, how far it came, how much it turned on the way; the pull swings round one far point
    P = [(2576, 92, 20, (196, 128), 1.05, .9), (2533, 74, -60, (322, 96), .8, -.7), (2611, 84, 100, (300, 250), 1.2, 1.3), (2449, 60, 10, (452, 206), .95, -1.5), (2293, 46, 30, (430, 330), .7, .5)]
    C = A([-90, 560]); M = Mat(size, 10.); shape = [(-1)] * len(P); lane = np.zeros(M.x.shape); ridge = np.zeros(M.x.shape); body = np.zeros(M.x.shape, int); wake = np.full(M.x.shape, 9.); th = np.arctan2(M.y - C[1], M.x - C[0]) + np.pi / 2
    for q, (sd, sz, dg, at, came, turn) in enumerate(P):
        for k in np.linspace(1, 0, 70):
            r = A(at) - C; b = -came * .55 * k; c, s = np.cos(b), np.sin(b); p = C + A([c * r[0] - s * r[1], s * r[0] + c * r[1]]); g = cut(sd, sz, dg + np.degrees(b) + np.degrees(turn) * k ** 1.6, p); shapely.prepare(g); x0, y0, x1, y1 = [int(v / H) for v in g.bounds]; sl = (slice(max(y0 - 2, 0), max(y1 + 3, 0)), slice(max(x0 - 2, 0), max(x1 + 3, 0)))
            on = shapely.contains_xy(g, M.x[sl], M.y[sl]); lane[sl] = np.where(on, np.maximum(lane[sl], 1 - .55 * k ** 1.4), lane[sl]); wake[sl] = np.where(on, k, wake[sl])
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); body = np.where(on, q + 1, body); u = A([np.cos(np.arctan2(at[1] - C[1], at[0] - C[0]) + np.pi / 2), np.sin(np.arctan2(at[1] - C[1], at[0] - C[0]) + np.pi / 2)]); d = _edt(~on) * H; ahead = np.zeros(M.x.shape)
        for step in range(1, 15): ahead = np.maximum(ahead, np.exp(-step / 5.) * shapely.contains_xy(g, M.x - u[0] * step, M.y - u[1] * step))
        ridge = np.maximum(ridge, np.where(on, 0, _gf0(ahead, 1.5)))
    free = (body == 0); side = _gf0(lane, 5) * (lane < .05); st = M.noise(150, 5, across=1.6, angle=0.); st = map_coordinates(st, [np.hypot(M.x - C[0], M.y - C[1]) / H % (st.shape[0] - 1), (th * 420 / H) % (st.shape[1] - 1)], order=1, mode="grid-wrap")
    dust = (.3 + .16 * M.fract(120, 9, 3) + .12 * M.fract(18, 10, 4)); dust = np.where(lane > .05, dust * (1 - lane) + .16 * (st > 1.1), dust) + .8 * side + .9 * ridge
    de = _edt(body > 0) * H; am = [np.where(free, dust, .8).clip(0, 1.2), np.where(free, .75 * ridge * (1 + .3 * M.fract(8, 11, 3)) + .14 * (st > 1.5) * (lane > .3), .9 * (1 + .1 * M.fract(12, 12, 4))), np.where(free, .34 * ridge ** 2, (.5 + .55 * sig((M.fract(16, 13, 4) + .25) / .3)) * (de > .5))]
    dang = 1.2 * M.fract(60, 21, 3) + .5; ang = np.where(lane > .05, th, dang); ang = np.where(ridge > .12, th + 1.45 + .3 * M.fract(12, 23, 2), ang); bang = sum((body == q + 1) * v for q, v in enumerate((.5, 2.0, 1.2, -.4, 2.6))); ang = np.where(free, ang, bang + .2 * M.fract(30, 24, 2)); am[0] = dith(am[0], M, .5, 31) * free + am[0] * ~free; S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((5, 34), (5, 30), (4, 24)))): S += lay(np.where(am[i] > .1, am[i], 0) * M.on, ang + (0, .1, .7)[i], w, c, 400000, lg, (.3, .2, .15)[i], 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "d" in sys.argv: S, z = a(); look("16a", S, z, [(170, 105), (270, 225), (60, 150)])
