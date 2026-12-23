"""Q13: what if each ink simply runs out? Four inks hang from the top edge in strands; every strand of every ink ends where it likes. Deep above, one ink at a time below."""
from r14_mixing_lib import *
V = (420, 594)
def curtains(seed=7):
    r = np.random.default_rng(seed); S = []; xs = np.arange(24, 398, 5.2); lean = field(V, scale=300, seed=5)
    for i, (c, base, amp) in enumerate((("y200", 420, 105), ("o200", 330, 120), ("m300", 300, 150), ("b300", 250, 130))):
        k = r.uniform(.6, 1.6, 3); ph = r.uniform(0, 7, 3); n = nd.gaussian_filter1d(r.normal(0, 1, len(xs)), 1.1) * 26
        for j, x in enumerate(xs):
            h = base + amp * np.mean([np.sin(x / 60 * k[q] + ph[q]) for q in range(3)]) * 1.5 + n[j] + r.exponential(14); y = np.arange(26 + r.uniform(0, 5), np.clip(h, 60, 570), .5)
            q = np.c_[np.full(len(y), x), y]; q[:, 0] += 22 * at(lean, q) * ease((y - 40) / 420) + i * .0; S += pen(cut([q], None, edge=16, size=V), c, 5.)
    return S
def ease(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)
if __name__ == "__main__": keep("a10-each-ink-runs-out", curtains(), "Four inks hang from the top edge in strands and each ends where it likes: brown-black above, and it comes apart into its own ingredients on the way down.", V, boxes=[(180, 280, 140, 100)])
