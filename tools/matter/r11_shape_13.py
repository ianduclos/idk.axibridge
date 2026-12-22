from r11_shape_8 import *
W, H = 900, 640; n, k = src[12]; z = 1750; p = one_line(tangle(n, 370., 0., k), 1, 4)[0][0] * z / 370; p += A([390, 250]) - (p.min(0) + p.max(0)) / 2
p0 = slack(p, (8,), 1.)[0]; tr, into, end = journeys(p0, 9000, 2.0, 1.); near = [x for x in tr if ((x > -30) & (x < [W + 30, H + 30])).all(1).any()]; print(tr.shape, len(near)); m = tr.shape[1]; out = []
t_at = np.linspace(0, 1, m); paths = uncrowd(near, W, H, .7, 2, 4)
for full_, x in zip(near, paths):
    if len(x) < 8: continue
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(full_, axis=0).T))]; a, b = np.interp((.09, .4), t_at, s); i, j = int(a / .3), int(b / .3)
    out += [dict(p=q, c=c, w=.5) for q, c in ((x[:i + 1], YELLOW), (x[i:j + 1], RED), (x[j:], INK)) if len(q) > 4]
out = keep(out, lambda q: (q > 0).all(1) & (q < [W, H]).all(1)); stage("q13-only-the-cost", out, (W, H), "No shape is drawn. A closed line from a rope drawing, much larger than the paper, goes slack; these are the ways its points went. Yellow first, then red, then black. The bare paper is what never had to move.")
