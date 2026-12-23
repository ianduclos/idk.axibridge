"The black is only what the line pushed aside."
from r17_swell_lib import *
import time
P = silk(hand("dancer_zachary", 1, 2.2, (0, 0, 100, 100))[0], 0, .1)
def gap(p, m, hair, k=1.): q = calm(p, m); q = p + (q - p) * k; return q, between_(p, q, hair)
def edges(p, q, a, lift=1.2):
    "source points just outside each edge: d is the signed gap, ink goes out on the side the hand went"
    n = normal(p); d = ((p - q) * n).sum(1); return p + n * (np.sign(d) * lift)[:, None], q - n * (np.sign(d) * lift)[:, None], d
if __name__ == "__main__":
    t = time.time(); W = (0, 0, 420, 594); p = silk(fit(hand("dancer_zachary", 2, 2.2, (0, 0, 100, 100)), (20, -30, 420, 660), .3)[0], 3); q, g = gap(p, 60, .8); a, b, d = edges(p, q, 0); k = np.clip(np.abs(d) / 22, 0, 1.6)
    s = Seep(g, [(a, .06 + k), (b, .5 * k)], UP, 0., 70, 9); print("solved", time.time() - t)
    S = outside(give_up((10, 10, 400, 574), .46, .4, INK, 0., s.at), g); show("q6a", S, T, UP, [(200, 90, 90, 90), (120, 330, 90, 90)])
