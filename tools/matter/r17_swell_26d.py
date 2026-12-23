from r17_swell_26c import *
import r17_swell_26c as C, r17_swell_26b as B26
_hem = B26.hem
def short(S, r, mm=5., p=.75):
    "threads stop a little before the pin, or the pin would get every pass on one spot"
    out = []
    for s in S:
        q = s["p"]; d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; L_ = d[-1]; m = min(mm, L_ / 7); a, b = (r.exponential(m) if r.random() < p else 0 for _ in range(2)); k = (d >= a) & (d <= L_ - b)
        if k.sum() > 2: out.append({**s, "p": q[k]})
    return out
def hem2(pins, pens, seed, *a, **k): return short(_hem(pins, pens, seed, *a, **k), np.random.default_rng(seed + 99))
def bundle2(p, q, pens, seed, n=2, sag=.045):
    r = np.random.default_rng(seed); S = []
    for pn in pens:
        for _ in range(n): S += hem2([(*p, r.normal(0, sag), .001), (*q, 0, 0)], [pn], int(r.integers(1e6)), 1, 1., .4)[:1]
    return S
C.hem = hem2; C.bundle = bundle2
if __name__ == "__main__":
    make("t6d", (420, 594), PINS2, PENS2, 5, tot=.8, thr=(.75, .5, .4, .3), through=((3, 9, 2), (0, 8, 1), (6, 1, 1)), boxes=[(290, 28), (204, 286), (60, 150)],
         save=sys.argv[1] if len(sys.argv) > 1 else None, why="Four skins of scribble on the same pins, one pulled tighter than the next. At a pin all four pens meet, in the slack they come apart, and inside the body each one stays away from a place of its own.")
