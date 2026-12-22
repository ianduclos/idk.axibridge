"Why does e02 stammer with most of its stock unused? Count which movements are left after the state the pen is stuck in."
import r13_stats_e as e
from r13_stats_lib import *
keep_ = {}; o = np.zeros
def spy(shape, *a, **k):
    z = o(shape, *a, **k)
    if shape == 7 ** 5: keep_["u"] = z
    return z
np.zeros = spy; S, _ = e.e02_two_waters(); np.zeros = o; u = keep_["u"].reshape([7] * 5)
short = [s["p"] for s in S if len(s["p"]) <= 6]; w = [tuple(int(np.argmin(np.abs(A(e.T7) - x))) for x in turns(p, 2.2)[2]) for p in short if len(p) > 3]
from collections import Counter
print("used", (u > 0).mean().round(3), "| short lines", len(short), "| their turns", Counter(w).most_common(4)); print("ways on from four level steps, used:", (u[3, 3, 3, 3] > 0).sum(), "of 7"); print("share of 4-turn states with no way on:", (u > 0).all(-1).mean().round(3))
