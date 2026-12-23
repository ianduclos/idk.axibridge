"""Q10: a sheet almost wholly dark, with no black pen. Rows of broad strokes, three of four inks on each spot. An ink that hands over to the next leaves a hole, and there the dark flashes."""
from r14_mixing_lib import *
def handover(seed=3):
    r = np.random.default_rng(seed); inks = ["y400", "r400", "g400", None, "p400"]; S = []; ys = np.arange(26, 396, 5.85); bounds = [[field(scale=120, seed=seed * 100 + 10 * k + j) for j in range(5)] for k in range(3)]
    for y in ys:
        for k in range(3):
            xs = [22] + sorted(np.clip(48 + 98 * j + 34 * float(at(bounds[k][j], [[48 + 98 * j, y]])[0]) + r.normal(0, 5) + k * 28, 30, 566) for j in range(5)) + [572]
            for j in range(6):
                gap = r.exponential(9) + (r.random() < .1) * 40; a, b = xs[j] + 2.6, xs[j + 1] - 2.6 - gap * (j < 5); c = inks[(j * 2 + k * (1 + j % 2) + (j + k) // 3) % 5]
                if b - a > .1: S.append(dict(p=A([[a, y], [b, y]]), w=5., c=F[c]))
    return S
if __name__ == "__main__": keep("a11-dark-with-hand-overs", handover(), "No black pen: three of four strong inks on every spot. Where one hands over to the next it leaves a hole and the dark flashes.", boxes=[(170, 90, 140, 100)])
