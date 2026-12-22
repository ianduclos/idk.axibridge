"""r13 photo, second go, 13: LAMPS. Only shadows are recorded, as when things are laid on film. Every pen is a lamp in its own place, and stops wherever its lamp is covered. What lies on the paper leaves white; what floats comes apart into colours, the wider the higher."""
from r13_photo_lib import *
from r13_photo_6 import film, floor_path
from r13_photo_4 import pieces
from scipy.spatial import cKDTree
def light(wire, z, lamp, W, H, r=2.5, soft=.06, step=1., part=60):
    "How much of a lamp each place still sees, 0..1. wire (n, 2) with height z (n). lamp: mm the shadow moves for each mm of height. soft: size of the lamp, so high things have blurred edges."
    ny, nx = int(H / step), int(W / step); o = np.ones((ny, nx)); sh = wire + z[:, None] * A(lamp)
    for i in range(0, len(sh) - 1, part):
        q = sh[i:i + part + 1]; b = soft * z[i:i + part + 1].mean() + .3; m = r + 2 * b; x0, y0 = np.maximum(0, ((q.min(0) - m) / step).astype(int)); x1, y1 = np.minimum([nx, ny], ((q.max(0) + m) / step).astype(int) + 1)
        if x1 <= x0 or y1 <= y0: continue
        y, x = np.mgrid[y0:y1, x0:x1]; d, _ = cKDTree(q).query(np.c_[(x.ravel() + .5) * step, (y.ravel() + .5) * step], distance_upper_bound=m); o[y0:y1, x0:x1] = np.minimum(o[y0:y1, x0:x1], np.clip((d - r + b) / (2 * b), 0, 1).reshape(x.shape))
    return o
def lamp_pen(L, W, H, ang, gap, w, c, seed, m=8.):
    "One pen's ruling: goes where its lamp shines. In half shadow some lines stop sooner than others."
    r = np.random.default_rng(seed); d = A([np.cos(ang), np.sin(ang)]); n = A([-d[1], d[0]]); R = np.hypot(W, H) / 2; t = np.arange(-R, R, .4); G = nd.map_coordinates; o = []
    for a in np.arange(-R, R, gap):
        q = A([W / 2, H / 2]) + n * a + np.outer(t, d); ok = (q[:, 0] > m) & (q[:, 0] < W - m) & (q[:, 1] > m) & (q[:, 1] < H - m)
        if ok.sum() < 5: continue
        v = G(L, [q[:, 1] - .5, q[:, 0] - .5], order=1, mode="nearest"); on = ok & (v > r.uniform(.12, .88)); o += pieces([q], on[None], w, c, 9)
    return o
def even(p, z, d=1.): s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; k = np.r_[True, np.diff(s) > 1e-6]; t = np.arange(0, s[-1], d); return np.c_[np.interp(t, s[k], p[k, 0]), np.interp(t, s[k], p[k, 1])], np.interp(t, s[k], z[k])
def n27_forty_minutes_off_the_ground():
    "A wire follows where one performer walked. It lies on the paper when the film begins and climbs evenly for forty minutes. Three lamps, three pens, and each pen draws only where its own lamp reaches."
    W, H = 780., 560.; p = floor_path(film("a")[2], W, H, 70.); p, z = even(p, np.linspace(0, 110, len(p))); o = []
    for i, (c, ang) in enumerate(((CYAN, .12), (MAGENTA, 1.2), (YELLOW, 2.2))): a = -np.pi / 2 + i * 2.1; o += lamp_pen(light(p, z, (.42 * np.cos(a), .42 * np.sin(a)), W, H, 2.6), W, H, ang, 1.35, .9, c, i)
    return o, (W, H)
def n28_how_far_each_thread_was_carried():
    "Threads on the floor after one performer danced through them and another tried to undo it. Each bit of thread is lifted as high as it was carried from home. Three lamps: what never left lies white on dark, what was taken far hangs in three colours."
    from r13_photo_9 import ruled
    from r13_photo_6 import rake
    W, H = 780., 560.; a, b = (floor_path(film(k)[2], W, H) for k in "ab"); o = []; Ls = [np.ones((int(H), int(W))) for _ in range(3)]; q0 = ruled(W, H, 24., m=16.); q, _ = rake(q0, a, r=20., grip=.6, step=1.); q, _ = rake(q, b, r=20., grip=.6, step=1., undo=True)
    for p, h in zip(q, q0):
        z = nd.gaussian_filter1d(np.abs(p[:, 1] - h[0, 1]), 6) * 1.1
        for i in range(3): t = -np.pi / 2 + i * 2.1; Ls[i] = np.minimum(Ls[i], light(p, z, (.6 * np.cos(t), .6 * np.sin(t)), W, H, 1.9, part=40))
    for i, (c, ang) in enumerate(((BLUE, .12), (RED, 1.2), (YELLOW, 2.2))): o += lamp_pen(Ls[i], W, H, ang, 1.35, .9, c, i)
    return o, (W, H)
if __name__ == "__main__":
    if "check" in sys.argv:
        z = np.full(300, 50.); y = np.linspace(50, 250, 300); L = light(np.c_[np.full(300, 100.), y], z, (.4, 0), 300, 300, 3.); r = L[150]; e = np.flatnonzero(r < .5); print("wire at x = 100, 50 mm up, lamp .4: shadow should lie at 120, 6 wide:", e.mean() + .5, len(e), "; penumbra should be 3.3 each side... total soft cells", int(((r > .01) & (r < .99)).sum()))
    run(globals())
