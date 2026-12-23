"""Q5: can the order of a sheet lie ONLY in how layers miss each other? One set of random dots, printed three times, each printing turned a little about its own point."""
from r14_mixing_lib import *
def poisson(d, seed, size=A2, m=12):
    r = np.random.default_rng(seed); g = {}; o = []
    for q in np.c_[r.uniform(m, size[0] - m, 60000), r.uniform(m, size[1] - m, 60000)]:
        k = tuple((q // d).astype(int)); 
        if all(np.hypot(*(q - z)) > d for i in (-1, 0, 1) for j in (-1, 0, 1) for z in g.get((k[0] + i, k[1] + j), [])): g.setdefault(k, []).append(q); o.append(q)
    return A(o)
def turned(d=8.6, w=5., seed=3):
    P = poisson(d, seed, m=-40); S = []
    for c, ctr, a, z in (("y200", (170, 210), 0., 1.), ("m300", (170, 210), 2.2, 1.0), ("b300", (420, 230), 0., 1.035)):
        t = np.radians(a); R = A([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]]); q = (P - ctr) @ R.T * z + ctr; q = q[(q[:, 0] > 20) & (q[:, 0] < 574) & (q[:, 1] > 20) & (q[:, 1] < 400)]
        S += [dict(p=A([p, p + [.05, 0]]), w=w, c=F[c]) for p in q]
    return S
if __name__ == "__main__": keep("a06-where-dots-agree", turned(), "One set of random dots three times, each printing hardly turned or stretched. The places where two printings agree appear by themselves, each in its own mixture.", boxes=[(350, 90, 140, 100)])
