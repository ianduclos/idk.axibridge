"One drop through a stack of papers; its colours come apart; then the stack is pulled apart."
from r18_cover_5 import *
from scipy.ndimage import distance_transform_edt as _edt
def a(size=(420, 594), PENS=(("#DDD8BE", 1.5), ("#A9A0C6", 1.), ("#41716F", .5))):
    # sheets, top first: outline, where the drop sits on it now, how far the stack turned under it, how far the wet got
    T_ = [(thing(687, 380, 60, (150, 150)), (196, 196), 0., 104), (thing(765, 330, 100, (322, 262)), (300, 262), .7, 86), (thing(529, 330, 20, (120, 372)), (150, 352), -.5, 70), (thing(717, 230, 140, (330, 470)), (306, 446), 1.5, 54), (thing(552, 250, 10, (120, 540)), (120, 520), 2.4, 36)]
    M = Mat(size, 10.); taken = np.zeros(M.x.shape, bool); am = [np.zeros(M.x.shape) for _ in PENS]; ang = np.zeros(M.x.shape); r0 = M.fract(60, 3, 3); r1 = M.noise(2.2, 5, across=26, angle=.5); base = .5 + .5 * M.fract(120, 8, 2)
    for k, (g, at, turn, reach) in enumerate(T_):
        shapely.prepare(g); on = shapely.contains_xy(g, M.x, M.y) & ~taken; de = _edt(on) * H; gap = _edt(~(shapely.contains_xy(g, M.x, M.y))) * H; taken |= gap < 1.6
        dx, dy = M.x - at[0], M.y - at[1]; c, s = np.cos(turn), np.sin(turn); u, v = c * dx + s * dy + 210, -s * dx + c * dy + 297; S_ = lambda F: map_coordinates(F, [v / H - .5, u / H - .5], order=1, mode="grid-wrap")
        n = S_(r0); d = np.hypot((u - 210) * .86, v - 297) * (1 + .2 * n) + 2.2 * S_(r1); q = d / reach                                   # wet front in the stack's own place
        tide = lambda at_, w: np.exp(-((d - at_ * reach) / w) ** 2) * (d < at_ * reach + .5 * w); inside = sig((1 - q) / .012); side = .62 + .38 * np.tanh(1.5 * S_(M.fract(70, 17, 2)))
        pink = inside * (.34 + .44 * np.exp(-((q - .78) / .3) ** 2) * side) + .55 * tide(1., 2.6) * side; blue = inside * (.86 * np.exp(-(np.clip(q - .06, 0, 9) / .46) ** 2) * (1.05 - .25 * k / 4) * (.8 + .25 * S_(M.fract(24, 37, 4))) + .1) + .34 * tide(.66, 3.) * (1.3 - side) + .3 * tide(1., 1.3); paper = .6 + .16 * S_(M.fract(60, 27, 3)) - .16 * inside * side * sig((.9 - q) / .1)
        gy, gx = np.gradient(gaussian_filter(d, 3)); ring = np.arctan2(gy, gx) + np.pi / 2; fib = base + turn + .5 * n * .3; near = np.exp(-(np.abs(q - 1) / .06) ** 2) + np.exp(-(np.abs(q - .66) / .05) ** 2); an = mix(fib, ring, np.clip(.25 + near, 0, 1) * (q < 1.1)); ang = np.where(on, an, ang)
        for i, (x, (_, w)) in enumerate(zip((paper, pink, blue), PENS)): am[i] = np.where(on & (de > .52 * w + .3), np.clip(x, 0, 1.3), am[i])
    from scipy.ndimage import label
    lb, _ = label(am[0] > 0); ok = (np.bincount(lb.ravel()) * H * H)[lb] > 700; am = [x * ok for x in am]
    S = []
    for i, ((c, w), lg) in enumerate(zip(PENS, ((16, 90), (9, 60), (5, 34)))): S += lay(am[i] * M.on, ang, w, c, 260000, lg, .16, 3 + i)
    return crop(S, (10, 10, size[0] - 20, size[1] - 20)), size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("9a", S, z, [(140, 100), (240, 250), (90, 330)])
if __name__ == "__main__" and "keep" in sys.argv: S, z = a(); L18.save("a08-one-drop-through-the-stack", S, "One drop fell on a stack of papers and soaked down through it, its colours coming apart on the way out. Then the stack was pulled apart: each sheet has its own, smaller stain.", T8, z)
