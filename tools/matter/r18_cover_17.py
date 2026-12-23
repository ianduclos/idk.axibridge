"One thing moved during a long exposure; the light changes colour with the hours."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
def a(size=(594, 420), PENS=(("#CFA398", 1.5), ("#BE9E56", 1.), ("#5E8285", 1.), ("#33315A", .5)), sd=2293, sz=270,
      rests=((120, 150, -20, 1.0), (236, 262, 38, .7), (330, 128, 122, 1.0), (470, 176, 165, .55), (470, 300, 262, 1.1)), moves=.42):
    M = Mat(size, 10.); Q = max(shapely.get_parts(cut(sd, sz, 0, (0, 0))), key=lambda e: e.area); shapely.prepare(Q); T, U, V = np.zeros((4,) + M.x.shape), np.zeros(M.x.shape), np.zeros(M.x.shape); n = len(rests); total = sum(r[3] for r in rests) + moves * (n - 1); clock = 0.
    lamp = lambda h: A([np.exp(-((h - c) / w) ** 2) for c, w in ((.05, .3), (.38, .26), (.68, .24), (1.02, .26))])
    def put(x, y, dg, dt, h, vel=None):
        c, s = np.cos(np.radians(dg)), np.sin(np.radians(dg)); X, Y_ = M.x - x, M.y - y; on = shapely.contains_xy(Q, c * X + s * Y_, -s * X + c * Y_); T[:, on] += dt * lamp(h)[:, None]
        if vel is not None: vx, vy, om = vel; u, v = vx - om * Y_, vy + om * X; a2 = 2 * np.arctan2(v, u); U[on] += (dt * np.cos(a2))[on]; V[on] += (dt * np.sin(a2))[on]
    for i, (x, y, dg, t) in enumerate(rests):
        for k in range(6): put(x, y, dg, t / 6, (clock + t * (k + .5) / 6) / total)
        clock += t
        if i < n - 1:
            x1, y1, d1, _ = rests[i + 1]; N = 60
            for k in range(N): f = (k + .5) / N; put(x + (x1 - x) * f, y + (y1 - y) * f, dg + (d1 - dg) * f, moves / N * .95, (clock + moves * f) / total, (x1 - x, y1 - y, np.radians(d1 - dg)))
            clock += moves
    flow = .5 * np.arctan2(_gf0(V, 3), _gf0(U, 3)); m = 1 - np.exp(-T * 2.1); tot = T.sum(0); fine = M.noise(70, 5, across=1.7, angle=.6); big = M.fract(60, 6, 4); S = []
    moved = np.hypot(U, V) > .02; ang = np.where(moved, flow, .6)
    for i, ((c, w), lg) in enumerate(zip(PENS, ((16, 120), (14, 100), (12, 90), (7, 56)))):
        v = m[i] * (.98, .95, .92, .9)[i] * (1 + .16 * big + .1 * fine); S += lay(np.where(v > .05, dith(v, M, .6 + .5 * i, 41 + i), 0) * M.on, ang + (.0, .06, -.06, .1)[i], w, c, 300000, lg, .08, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "e" in sys.argv: S, z = a(); look("17a", S, z, [(150, 180), (330, 120), (440, 240)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a13-one-thing-all-day", S, "One single thing was moved four times during one long exposure. It is dense where it rested and only streaks where it moved, and the light changed colour as the hours went by.", T8, z)
