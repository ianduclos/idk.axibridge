"""One pen, one colour. The form is only where the bars were laid again: twice, three times, four."""
from r17_rib_kit import *
rng = np.random.default_rng(11); SZ = (420, 594); W = 3.; pitch = 3.28; C = sys.argv[2] if len(sys.argv) > 2 else "#EE9C88"
P, r, b = limb([(330, -30, 6), (318, 40, 7), (286, 110, 17), (228, 180, 58), (196, 262, 92), (208, 350, 78), (262, 430, 36), (302, 486, 9), (298, 530, 5), (290, 580, 5)])
def press(f, dx): return body(P + [dx, 0], np.maximum(r * f, .1)) if isinstance(f, float) else body(P + np.c_[dx * r, 0 * r], np.maximum(f, .1))
u = np.linspace(0, 1, len(P)); at = lambda *q: np.interp(u, *zip(*q))
L = [b, body(P - np.c_[.2 * r, 0 * r], r * at((0, .0), (.2, .0), (.3, .76), (.62, .76), (.74, .4), (.8, 0), (1, 0)) + .01), body(P - np.c_[.5 * r, 0 * r], r * at((0, 0), (.28, .0), (.4, .42), (.55, .46), (.68, .2), (.72, 0), (1, 0)) + .01)]
def slip(n, rng, lo=3, hi=12):
    "Stick and slip: 0..1, climbing for a few bars, then back at once."
    o = []
    while len(o) < n: k = int(rng.integers(lo, hi)); o += list(rng.uniform(.5, 1) * (np.arange(k) / k) ** 1.6 + rng.uniform(0, .04, k))
    return A(o[:n])
S = []; Y = np.arange(10, 536, pitch); MISS = 109
V = [slip(len(Y), rng), slip(len(Y), rng, 2, 6), rng.random(len(Y)) ** 2.2 * .55 + .45 * slip(len(Y), rng, 2, 5)]
n1 = gaussian_filter1d(rng.normal(size=len(Y)), 5); n1 /= np.abs(n1).max()
for i, y in enumerate(Y):
    if i == MISS: continue
    S.append(seg(1, y, 10, 332, W, C))
    if i == MISS - 0: continue
    for k, g in enumerate(L):
        for a, z in spans(g, 1, y):
            h = z - a
            if h < 5: continue
            z += V[k][i] * min((3, 34, 96)[k], (.5, .5, .8)[k] * h)
            S.append(seg(1, y, max(a + W / 2, 10), min(z - W / 2, 332), W, C))
if sys.argv[1] == 'save': L_save = __import__('r14_lib').save('a02-the-same-bar-again', S, 'One coral pen. The form is only where the bars were laid a second, third and fourth time; each deeper pass is less sure where to stop. One bar is missing.', T, SZ)
else: show(sys.argv[1], S, T, SZ, boxes=[(120, 120, 130, 90), (200, 330, 130, 90)])
