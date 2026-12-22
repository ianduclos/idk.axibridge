"Matter r13, machine, C: two plates that would rather agree."
from r13_machine_register import *
def slipped(sheet, u):
    n = np.cumsum([len(p) for p in sheet])[:-1]; q = np.vstack(sheet); return np.split(q + u(q), n)
def c01_two_plates():
    """A sheet of keys in blue, the same sheet in red on paper that grew by 3 % and turned a little. The red one holds on wherever it can fall exactly on the blue."""
    W, H = 420, 300; cw, rh = 9., 10.; S = rows("crook", W, H, cw, 7.5, rowh=rh, x0=12, x1=W - 10, y0=20, y1=H - 10)
    f = lambda q: np.c_[(q[:, 0] - 150) * .035 - (q[:, 1] - 190) * .03, (q[:, 1] - 190) * .03 + (q[:, 0] - 150) * .03] * 2.
    u, _ = plate(W, H, (cw, rh), f, K=60, V=1., h=1.5, steps=5000); st = [dict(p=p, pen="b") for p in S] + [dict(p=p, pen="r") for p in slipped(S, u)]
    show("c01-two-plates", st, dict(b=dict(c=BLUE, w=.8), r=dict(c=RED, w=.8)), (W, H), c01_two_plates.__doc__)
def c02_unglued():
    """The same, but the paper holds unevenly: there are places where the red plate has no grip at all and one place where it is pulled away by forty millimetres."""
    W, H = 700, 500; cw, rh = 8., 9.; S = rows("latch", W, H, cw, 6.5, rowh=rh, x0=12, x1=W - 10, y0=20, y1=H - 10)
    c = A([470., 210.]); f = lambda q: (q - c) * (-.9 * np.exp(-((q - c) ** 2).sum(1) / 2 / 95 ** 2))[:, None] + np.c_[.02 * q[:, 1], -.035 * q[:, 0]]
    w = Wire(hand("river_oxbow", 2, 3, (30, 40, 600, 420))); V = lambda q: .05 + 1. * ease((w.near(q)[0] - 12) / 8)
    u, _ = plate(W, H, (cw, rh), f, K=40, V=V, h=1.5, steps=5000); st = [dict(p=p, pen="b") for p in S] + [dict(p=p, pen="r") for p in slipped(S, u)]
    show("c02-unglued", st, dict(b=dict(c=BLUE, w=.8), r=dict(c=RED, w=.8)), (W, H), c02_unglued.__doc__)
def grown(k, c, turn=0., by=(0, 0)):
    ca, sa = np.cos(turn), np.sin(turn); M = A([[ca, -sa], [sa, ca]]) * (1 + k) - np.eye(2); return lambda q: (q - c) @ M.T + by
def inside(st, W, H, m=6.): return [{**s, "p": p} for s in st for p in cut(s["p"], W, H, m)]
def cut(p, W, H, m):
    on = (p[:, 0] > m) & (p[:, 0] < W - m) & (p[:, 1] > m) & (p[:, 1] < H - m); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); return [p[a:b] for a, b in zip(e[::2], e[1::2]) if b - a > 3]
def c03_wrong_lines():
    """One drawing, printed four times on papers that grew by different amounts. Every plate grips the black one wherever two lines run side by side, and does not ask whether it is the right line."""
    W, H = 860, 620; S = sum([hand(n, s, 5, b) for n, s, b in (("marden", 3, (-20, -20, 900, 660)), ("marden", 9, (-20, -20, 900, 660)), ("river_oxbow", 4, (0, 0, 860, 620)))], []); S = [res(p, 1.) for p in S]
    c = A([300., 380.]); st = [dict(p=p, pen="k") for p in S]
    for pen, k, t, by in (("r", .07, .02, (0, 0)), ("b", -.06, .03, (12, 0)), ("y", .13, -.05, (0, -8))):
        u, _ = snap(S, S, W, H, grown(k, c, t, by), K=3., reach=5.); st += [dict(p=p, pen=pen) for p in slipped(S, u)]
    show("c03-wrong-lines", inside(st, W, H), dict(k=dict(c=INK, w=.8), r=dict(c=RED, w=.8), b=dict(c=BLUE, w=.8), y=dict(c=YELLOW, w=.8)), (W, H), c03_wrong_lines.__doc__)
def ruled(W, H, ang, gap, m=0.):
    from r13_machine_b import straight
    return [s["p"] for s in straight(W, H, ang, gap, 1., 0, m)]
def c04_ruled_paper():
    """Three sheets of ruled paper, each in its own colour and direction, each gripping a tangle that is not printed. A ruled line lies down on a line of the tangle wherever they run the same way."""
    W, H = 860, 620; T_ = [res(p, 1.) for n, s, b in (("marden", 3, (-20, -20, 900, 660)), ("matisse", 9, (30, -20, 800, 660))) for p in hand(n, s, 6, b)]; st = []
    for pen, ang, k in (("k", 0., 1.2), ("r", 1.15, .5), ("b", 2.2, .5)):
        L = ruled(W + 0, H + 0, ang, 7., -60.); u, _ = snap(T_, L, W, H, lambda q: 0 * q, K=k, reach=9., rounds=14, h=4.); st += [dict(p=p, pen=pen) for p in slipped(L, u)]
    show("c04-ruled-paper", inside(st, W, H, 14), dict(k=dict(c=INK, w=.7), r=dict(c=RED, w=.7), b=dict(c=BLUE, w=.7)), (W, H), c04_ruled_paper.__doc__)
def c05_centimetres_out():
    """One sheet of a long mark, printed in three colours on three papers: one grew, one turned, one was pulled. Each plate grips the black-making agreement wherever it can; where it cannot it slips by a whole mark, nearly four centimetres, and grips again. Along a few hidden lines nothing holds at all."""
    W, H = 900, 640; r = np.random.default_rng(4); q = B.snips("river_oxbow", 8, 24); cw, rh = 38., 17.; one = np.vstack([(q[i] * [1, .9] + [j, 0]) / [4, 1] for j, i in enumerate(r.choice(len(q), 4, replace=False))]); S = rows(one, W, H, cw, 13., rowh=rh, x0=14, x1=W - 14, y0=26, y1=H - 14)
    loose = Wire(hand("marden", 12, 3, (40, 40, 820, 560))); V = lambda p: .04 + ease((loose.near(p)[0] - 10) / 14); st = [dict(p=p, pen="y") for p in S]; c = A([330., 250.])
    for pen, f in (("r", lambda p: (p - c) * [.1, .035] + np.c_[.02 * (p[:, 1] - c[1]), .03 * (p[:, 0] - c[0])]), ("b", lambda p: np.c_[-.11 * (p[:, 1] - 420), .045 * (p[:, 0] - 560)])):
        u, _ = plate(W, H, (cw, rh), f, K=45., V=V, h=3., steps=3500); st += [dict(p=p, pen=pen) for p in slipped(S, u)]
    show("c05-centimetres-out", inside(st, W, H, 8), dict(y=dict(c=YELLOW, w=1.1), r=dict(c=RED, w=1.1), b=dict(c=BLUE, w=1.1)), (W, H), c05_centimetres_out.__doc__)
if __name__ == "__main__": run(globals())
