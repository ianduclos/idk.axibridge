from r12_lib import *
W, H = 800, 580; box = lambda a, b, c, d: (a * W, b * H, c * W, d * H); one = lambda q: np.ones(len(q))
def a01_what_shows():
    """The slits again, but colour is laid only where a slit will show it, so a pen can really draw it."""
    p = 6.; w = noise(W, H, 130, 3); R = rows_of(W, H, p, lambda q: np.c_[0 * q[:, 0], 5 * w.at(q)]); s = 1.3
    I = [(YELLOW, near(hand("matisse", 4, 2.2, box(.06, .05, .88, .9)), 26, 60)), (RED, near(hand("dance_thrusting", 9, 2.2, box(.05, .08, .9, .86)), 16, 50)), (BLUE, near(hand("river_oxbow", 3, 2.4, box(.03, .1, .94, .8)), 14, 45))]
    return trim(glow(R, p, s, I, seed=1) + black(R, p, s), W, H, 12), (W, H)
def a02_opening():
    """The slits themselves open and close. A body nobody drew is where the light gets in."""
    p = 6.; w = noise(W, H, 110, 8); R = rows_of(W, H, p, lambda q: np.c_[0 * q[:, 0], 9 * w.at(q)]); B = near(hand("matisse", 11, 1.7, box(.12, .1, .76, .8)), 24, 85); N = noise(W, H, 45, 5); s = lambda q: .35 + 3.6 * B(q) * np.clip(.75 + .35 * N.at(q), 0, 1)
    I = [(YELLOW, near(hand("marden", 5, 2.4, box(.0, .0, 1, 1)), 34, 70)), (RED, near(hand("hokusai", 7, 2.2, box(.05, .05, .9, .9)), 22, 60)), (CYAN, near(hand("mime_mantis", 9, 2.6, box(.0, .05, 1, .9)), 18, 60))]
    return trim(glow(R, p, s, I, seed=2) + black(R, p, s), W, H, 12), (W, H)
def a03_two_blinds():
    """Two black grids, almost parallel. They drift in and out of step, and light comes only where both are open."""
    p = 6.; w = noise(W, H, 150, 4); v = noise(W, H, 120, 14); R = rows_of(W, H, p, lambda q: np.c_[0 * q[:, 0], 6 * w.at(q)]); D = rows_of(W, H, p * 1.035, lambda q: np.c_[0 * q[:, 0], 5 * w.at(q) + 5 * v.at(q) + .045 * q[:, 0]])
    I = [(YELLOW, near(hand("river_oxbow", 9, 2.2, box(.05, .1, .9, .8)), 44, 80)), (RED, near(hand("matisse", 14, 2.2, box(.05, .05, .9, .9)), 26, 60)), (BLUE, near(hand("dance_thrusting", 21, 2.2, box(.05, .05, .9, .9)), 22, 70))]
    return trim(glow(R, p, 3.4, I, seed=3) + black(R, p, 3.4) + black(D, p * 1.035, 3.7), W, H, 12), (W, H)
def a04_rings():
    """The slits run round a place outside the sheet, and grow wider away from it."""
    p = 6.; w = noise(W, H, 90, 6); R = rings_of((W * .82, -60), 20, 960, p, lambda q: 7 * np.c_[w.at(q), w.at(q[:, ::-1])]); far = lambda q: np.hypot(q[:, 0] - W * .82, q[:, 1] + 60) / 900; s = lambda q: .5 + 3.2 * far(q) ** 2.2
    I = [(MAGENTA, near(hand("dance_thrusting", 9, 2.4, box(.02, .05, .95, .9)), 26, 80)), (YELLOW, near(hand("hokusai", 3, 2.2, box(.0, .1, 1, .9)), 36, 80)), (CYAN, near(hand("marden", 12, 2.4, box(.0, .0, 1, 1)), 22, 60))]
    return trim(glow(R, p, s, I, seed=4) + black(R, p, s), W, H, 12), (W, H)
def a05_standing():
    """Upright slits that lean and crowd together. Two colours, one large and one small."""
    W, H = 580, 820; p = 5.; w = noise(H, W, 120, 31); R = [q[:, ::-1] for q in rows_of(H, W, p, lambda q: np.c_[0 * q[:, 0], 16 * w.at(q)])]; N = noise(W, H, 70, 9); s = lambda q: np.clip(.9 + 1.1 * N.at(q), .3, 3.4)
    I = [(RED, near(hand("matisse", 4, 1.6, (40, 60, 500, 700)), 46, 90)), (YELLOW, near(hand("mime_mantis", 9, 1.8, (20, 20, 540, 780)), 30, 90)), (BLUE, near(hand("hokusai", 3, .8, (200, 380, 340, 380)), 24, 60))]
    return trim(glow(R, p, s, I, seed=6) + black(R, p, s), W, H, 12), (W, H)
if __name__ == "__main__": run(globals())
