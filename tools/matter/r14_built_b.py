"""Question 3: what can more be? One line only; more bells; bodies."""
from r14_built_lib import *
def b1(rows=8):
    "one closed line, first a ring round bells 3 and 4, and eight rows"
    Q = bells(rows, W=430, H=300); P = rung(Q, [(3, 2)]); print("strands", P.total(), sound(P)); L = laid("b1", P, .8, 2.); print("closed lines", len(L), [len(q) for _, q in L]); return middle(strokes(smooth(L, P), .3, (INK,)))
def tower(n, rows, W, H, seed, miss=(), wrong=(2, 3), at=(0, 0), groups=None, **k):
    r = np.random.default_rng(seed); xs = .15 + .7 * ((np.arange(n) * .618 + r.random()) % 1); return bells(rows, miss, W, H, n, xs, seed, wrong=wrong, at=at, **k)
def b2():
    "sixteen bells, half of them silent for a while: rings round neighbours, many colours"
    Q = tower(14, 6, 420, 330, 3, (3,), (5, 6)); P = rung(Q, [(0, 2), (4, 2), (8, 2), (12, 2)]); print("strands", P.total(), [P.total(k) for k in range(P.k)], sound(P)); L = laid("b2", P, 1.0, 2.); return middle(strokes(smooth(L, P), .4, (INK, RED, BLUE, YELLOW)))
if __name__ == "__main__":
    for a in sys.argv[1:]:
        S = globals()[a]()
        try: look(a, S, T)
        except ValueError as e: print(e); look(a, crop(S, (9, 9, 576, 402)), T)
