"b03. Bent metal sheets heaped until nothing of the floor shows, one long lamp over them. Each is a piece of a cone, so the lamp's reflection is a wedge that narrows towards that cone's point; the light is bare paper."
from r19_cover_forms import *
from scipy.ndimage import gaussian_filter as _gf0, distance_transform_edt as _edt
# outline, cone's point, where the reflection sits (radians round the point), how tight the bend is, how the reflection curls with distance, brushed how much
HEAPS = {"a": ((594, 420), [
    (rect(-60, -60, 660, 480), (-420, 760), -.60, 5.2, .0006, .7),
    (cad((330, -60, 0), (660, -60, 0), (660, 300, -.12), (300, 214, -.2)), (250, 330), -.62, 1.9, -.0012, 1.),
    (cad((-60, -60, 0), (300, -60, -.18), (392, 236, -.08), (120, 300, .1), (-60, 210, 0)), (470, 330), -2.62, 2.6, .0010, .8),
    (cad((250, 250, -.16), (640, 170, 0), (640, 480, 0), (330, 480, -.1)), (180, 190), .62, 2.3, -.0014, 1.),
    (cad((-60, 262, -.1), (236, 236, .2), (486, 480, 0), (-60, 480, 0)), (300, 150), 2.36, 2.0, .0012, .9),
    (cad((206, 196, -.22), (330, 60, .1), (470, 262, -.1), (356, 372, -.26)), (396, -40), 1.78, 3.4, -.002, 1.)])}
def a(key="a", PENS=(("#7488A6", .7), ("#4E2A35", .5)), sd=2):
    size, P = HEAPS[key]; M = Mat(size, 10.); own = np.zeros(M.x.shape, int); E = np.full(M.x.shape, 99.); occ = np.zeros(M.x.shape); L = np.zeros(M.x.shape); an = np.zeros(M.x.shape); G_ = np.zeros(M.x.shape); warm = np.zeros(M.x.shape); lit = np.zeros(M.x.shape); room = (.14, .08, .2, .18, .09, .15); wa = (.25, .75, .1, .2, .85, .45); up = (0, 9, 16, 15, 22, 30)
    for q, (g, c, t0, k, curl, br) in enumerate(P):
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y); dx, dy = M.x - c[0], M.y - c[1]; r = np.hypot(dx, dy); th = np.angle(np.exp(1j * (np.arctan2(dy, dx) - t0))); dent = .05 * M.fract(150, sd + 10 * q, 2) + .012 * M.fract(26, sd + 10 * q + 3, 2)
        s = k * (th + curl * (r - 200) + dent); line = M.fract(1, 1, 1) if 0 else np.sin(0 * r); gr = map_coordinates(_gf0(np.random.default_rng(sd + q).normal(size=(4000, 64)), (1.6, 6), mode="wrap") * 9, [(np.arctan2(dy, dx) * 420 + 2000) % 3999, (r / 9) % 63], order=1, mode="wrap")
        # what the sheet sees at this tilt: the lamp (hard on one side, a glow on the other), a dark room, a weak second light from behind
        lamp = sig((s + .16) / .012) * sig((.16 - s) / .03); glow = .8 * np.exp(-np.clip(s - .16, 0, 9) / .46) * (s > 0) + .6 * np.exp(-np.clip(-.16 - s, 0, 9) / .16) * (s < 0); back = .42 * np.exp(-((s + 1.25) / .16) ** 2) + .3 * np.exp(-((s - 1.7) / .5) ** 2)
        l = np.clip(room[q] * (1 + .5 * np.sin(1.3 * s + q)) + glow + back + .055 * br * gr, 0, 1); l = np.where(lamp > .5, 1.6, l)
        di = _edt(on) * H; gy, gx = np.gradient(_gf0(np.where(on, np.minimum(di, 12), 0), 2)); face = -(gx * -.45 + gy * -.9) / np.maximum(np.hypot(gx, gy), 1e-6); lit = np.where(on, (di < 1.5) * (face < -.35) * (q > 0), lit); warm = np.where(on, wa[q] * sig((np.abs(s) - .9) / .25), warm)
        w = _gf0(on.astype(float), 2 * up[q] * .8); near = _gf0(on.astype(float), 6); sh = np.clip(1.15 * w + .5 * near, 0, 1); occ = np.where(on, 0, np.maximum(occ, sh)) if q else occ; L = np.where(on, l, L); an = np.where(on, np.arctan2(dy, dx), an); own = np.where(on, q, own); E = np.where(on, _edt(on) * H, np.minimum(E, _edt(~on) * H))
    full = L > 1.2; L = np.clip(L, 0, 1) * (1 - .82 * occ); rim = np.exp(-((E - 1.2) / .8) ** 2); white = (full & (occ < .52)) | ((lit > 0) & (occ < .3)); D = np.where(full, .2 + .8 * occ, 1 - L); wear = M.fract(70, sd + 90, 4)
    x = [np.interp(D, [0, .12, .35, .6, 1], [0, .17, .5, .82, .85]) * (1 - .62 * warm * sig((D - .55) / .06)) * (1 + .1 * wear), np.interp(D, [0, .16, .5, .8, 1], [0, 0, .25, .74, 1.06]) * (1 + .1 * wear)]; S = []
    for i, ((c_, w), lg) in enumerate(zip(PENS, ((4, 26), (3, 18)))):
        v = x[i] + (.0, .065)[i] * M.noise(.9, 60 + i) * np.exp(-((x[i] - .16) / .2) ** 2) * (x[i] > .01); y = np.where((E > .5 * w - .05) & ~white, v, 0).clip(0, 1.08); S += lay(np.where(y > .05, y, 0) * M.on, an + (.0, .16)[i], w, c_, (900000, 1500000)[i], lg, .13, 3 + i, thr=(.2, .18)[i], clear=.15)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(sys.argv[-1]); look9("3-" + sys.argv[-1], S, z, [(250, 190)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a("a"); L18.save("b03-one-lamp", S, "Bent metal sheets heaped until no floor shows, one long lamp over them. Each sheet is a piece of a cone, so the lamp comes back as a wedge that narrows towards that cone's point. Two inks; the light is the bare paper.", T9, z)
