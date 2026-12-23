"An original pulled by hand while it was scanned, once per ink."
from r18_cover_14 import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
SETS = {"a": [(2293, 300, 70, (130, 170)), (2533, 280, 20, (330, 130)), (2576, 260, 200, (330, 320)), (1613, 260, 60, (520, 240))], "b": [(1996, 320, 100, (150, 200)), (2300, 280, 20, (356, 130)), (2455, 280, 170, (400, 320)), (1924, 200, -70, (540, 200))]}
def a(name="a", size=(594, 420), PENS=(("#D6C08E", 1.5), ("#9A93B0", 1.), ("#A85F4A", .7), ("#24304A", .5)), seed=1, tilt=.12, cap=2.0):
    todo = []
    M = Mat(size, 10.); c, s = np.cos(tilt), np.sin(tilt); X, Y_ = M.x - 297, M.y - 210; t = c * X + s * Y_ + 297; o = -s * X + c * Y_ + 210; own = np.zeros(M.x.shape, int); de = np.zeros(M.x.shape)
    for q, (sd, sz, dg, at) in enumerate(SETS[name]): g = cut(sd, sz, dg, at); shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y) & (_edt(own == 0) * H > 2.); own = np.where(on, q + 1, own)
    r = np.random.default_rng(seed); s_ = np.arange(-100, 800.); shared = [(r.uniform(120, 230), r.uniform(50, 90)), (r.uniform(330, 440), r.uniform(60, 110))]; fields = [M.fract(70, 5, 4), M.fract(26, 6, 4), M.noise(50, 7, across=1.7, angle=.9), M.fract(110, 8, 2)]; S = []
    for i, ((col, w), lg) in enumerate(zip(PENS, ((18, 150), (14, 130), (12, 100), (8, 70)))):
        r = np.random.default_rng(100 * seed + i); du = np.ones(len(s_)); dv = np.zeros(len(s_))
        for a0, L_ in shared: a1, l2 = a0 + r.normal(0, 16), L_ * r.uniform(.7, 1.3); du -= (1 - r.uniform(-.02, .1)) * (sig((s_ - a1) / 1.5) - sig((s_ - a1 - l2) / 1.5)); dv += r.normal(0, .22) * (sig((s_ - a1) / 6) - sig((s_ - a1 - l2) / 6)); du += l2 * .8 / 10 * np.exp(-((s_ - a1 - l2 - 9) / 6) ** 2) / 1.06          # the hand lets go and the sheet springs back
        U = np.cumsum(du) - 100; V = np.cumsum(dv); u, v = np.interp(t, s_, U), o + np.interp(t, s_, V); k = np.interp(t, s_, du); x0 = c * (u - 297) - s * (v - 210) + 297; y0 = s * (u - 297) + c * (v - 210) + 210; P_ = lambda F, o_=1: map_coordinates(F, [y0 / H - .5, x0 / H - .5], order=o_, mode="constant" if o_ == 0 else "nearest")
        ow = P_(own, 0); on = ow > 0; f0, f1, f2, f3 = [P_(F) for F in fields]; pl = A([0, .2, .75, .4, .9])[ow]
        x = (.72 + .2 * f0, .9 * sig((f3 + .5 * f0 + .9 * (pl - .4) + .1) / .3) * (.8 + .2 * f2), .95 * sig((f0 - .7 * (pl - .6) + .25 * f2 - .1) / .25), .95 * sig((f1 + .5 * f3 + .4 * f2 - .75) / .2) + .1 * (f2 > 1.4))[i]
        str_ = sig((.45 - k) / .1); an = mix(np.full(M.x.shape, .9 + .25 * i), np.full(M.x.shape, tilt), str_); d_ = _edt(on) * H; todo.append((np.where(on & (d_ > .5 * w), np.where(x > .12, x, 0), 0).clip(0, 1.05), an + .08 * M.fract(70, 30 + i, 2), w, col, lg))
    tot = sum(t[0] for t in todo); low = np.minimum(1, cap / np.maximum(tot, .01))                      # the four inks share a ceiling
    for i, (x, an, w, col, lg) in enumerate(todo): S += lay(np.where(x * low > .1, x * low, 0) * M.on, an, w, col, 300000, lg, .06, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "j" in sys.argv: n_, k_ = sys.argv[-2:]; S, z = a(n_, seed=int(k_)); look("22-" + n_ + k_, S, z, [(150, 150), (380, 150), (330, 300)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("a", seed=1); L18.save("a17-pulled-while-it-was-scanned", S, "An original with four painted plates was pulled by hand while a line of light passed over it, once for each ink. Where the hand followed the light one line is stretched into streaks; where it lay still the inks agree.", T8, z)
