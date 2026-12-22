from r13_oehlen_polke_lib import *
def dashes(img, W, H, pitch, long, seed, curl=.03, angle=None, lo=.06, gamma=1.):
    "A raster of short strokes: length = darkness. Direction along the picture's own edges, or angle(q)."
    r = np.random.default_rng(seed); g = Grid(img, W, H); b = Grid(img, W, H, blur=5.); o = []; j = 0
    for y in np.arange(pitch, H - pitch / 2, pitch * .866):
        j += 1
        for x in np.arange(pitch * (1 if j % 2 else 1.5), W - pitch / 2, pitch):
            q = A([[x, y]]); d = float(1 - g.at(q)[0]) ** gamma
            if d < lo: continue
            s = b.slope(q)[0]; a = angle(q[0]) if angle else np.arctan2(s[1], s[0]) + np.pi / 2; n = 12; k = r.normal(0, curl); L = long * d; t = np.linspace(-.5, .5, n) * L; th = a + k * t; p = np.c_[np.cumsum(np.cos(th)), np.sin(th).cumsum()] * L / n; o.append(p - p.mean(0) + q[0])
    return o
def level(a, lo=2, hi=98): l, h = np.percentile(a, [lo, hi]); return np.clip((a - l) / (h - l), 0, 1)
RIV = "earth/eo-92370/ISS052-E-39523_lrg.jpg"
def c01_none():
    """A photograph as short strokes, longer where it is dark. A corrector follows with one rule: no line may stop in the open. In the dark the strokes meet at once; in the light they must travel, so the light fills up."""
    W, H = 720, 480; a = level(photo(RIV, 700)); s = [dict(p=p, w=.7, c=INK) for p in dashes(1 - a, W, H, 7.5, 9., 1, .02)]; print(len(s))
    s, _ = correct(s, W, H, [(RED, .35)], curl=.02); return s, (W, H), (200, 120, 180, 130)
def c02_none():
    """Same rule; the machine hall."""
    W, H = 640, 480; a = level(photo("earth/bc-16/bc-16.jpg", 700)); s = [dict(p=p, w=.7, c=INK) for p in dashes(a, W, H, 7., 9., 1, .02)]; print(len(s))
    s, _ = correct(s, W, H, [(RED, .35)], curl=.02); return s, (W, H), (200, 120, 180, 130)
def n02_no_line_may_stop():
    """An enlarged raster of a river seen from orbit, in short strokes. The corrector's one rule: no line may stop in the open. Where the picture is dark the strokes meet at once; where it is light they must travel, so the light fills with journeys."""
    W, H = 720, 540; a = level(photo(RIV, 700, (.02, .05, .72, .95))); s = [dict(p=p, w=2., c=INK) for p in dashes(1 - a, W, H, 15., 19., 1, .02, lo=.12, gamma=1.5)]; print(len(s))
    s, _ = correct(s, W, H, [(RED, .7)], curl=.02); return s, (W, H), (200, 120, 180, 130)
def n03_dust_goes_on():
    """The positron plate: white almost everywhere, so the correction is nearly the whole drawing."""
    W, H = 600, 600; a = level(photo("earth/cc-positron-1932/cc-positron-1932.jpg", 700), 1, 60); s = [dict(p=p, w=1.6, c=INK) for p in dashes(a, W, H, 11., 15., 1, .03, lo=.1, gamma=1.3)]; print(len(s))
    s, _ = correct(s, W, H, [(BLUE, .6)], curl=.03); return s, (W, H), (200, 220, 180, 130)
if __name__ == "__main__": run(globals())
