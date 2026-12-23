"""Q6: a dark line that comes apart. Four broad pens walk the same long path; each forgets it in its own way, a little more with every metre."""
from r14_mixing_lib import *
def forget(w=5.):
    n = 9; P = []; r = np.random.default_rng(5)
    for i in range(n):                     # a long switchback, wide turns, uneven
        y = 62 + i * 37; a, b = 70 + r.uniform(0, 60), 520 - r.uniform(0, 70); row = [(a, y), (a * .65 + b * .35, y + r.normal(0, 9)), (a * .35 + b * .65, y + r.normal(0, 9)), (b, y)]; P += row if i % 2 == 0 else row[::-1]
    p = smooth(P, False); L = np.linspace(0, 1, len(p)); S = []
    for i, c in enumerate(("y200", "m300", "c300", "p300")):
        r = np.random.default_rng(20 + i); d = np.c_[[nd.gaussian_filter1d(np.cumsum(r.normal(0, 1, len(p))), 120) for _ in range(2)]].T; d -= d[0]; d *= 34 / np.abs(d).max(); d *= (L ** 1.3)[:, None]
        S += pen(cut([p + d], None, edge=14), c, w)
    return S
if __name__ == "__main__": keep("a04-forgetting-the-line", forget(), "One dark line that no pen drew: four pens walk one path, and each forgets it in its own way, a little more with every metre.", boxes=[(350, 90, 140, 100)])
