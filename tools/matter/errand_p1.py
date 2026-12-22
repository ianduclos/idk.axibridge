"""probes 1: carrying a long thing through rooms"""
from errand import *
import time
def rooms(seed, size=(300, 218)):
    r = np.random.default_rng(seed); w = World(size)
    for x in (95, 205):
        g = r.uniform(50, 170); gg = r.uniform(17, 26)
        x += r.uniform(-15, 15); k = r.uniform(-25, 25)
        w.wall((x - k, -55), (x, g - gg), 6); w.wall((x, g + gg), (x + k, 275), 6)
    for _ in range(5): w.blob(r.uniform([30, 20], [270, 200]), r.uniform(8, 17), r)
    w.done(); return w, r
for seed in (1, 2, 3):
    w, r = rooms(seed); t = time.time()
    L = r.uniform(60, 95); body = bodyline([(-L/2, 0), (L/2, 0), (L/2, 28)] if seed != 2 else [(-L/2, 0), (L/2, 0)])
    def free(xr):
        for _ in range(4000):
            q = (r.uniform(*xr), r.uniform(40, 180), r.uniform(0, 6.28))
            if clear(w.sdf, body, *q, w.pad)[0] > 4: return q
    a, b = free((20, 80)), free((225, 280))
    P, h, ok = carry(w, body, a, b)
    P2, h2, ok2 = carry(w, body, tuple(b), a)
    print(seed, len(P), len(h), ok, len(P2), len(h2), ok2, round(time.time() - t, 1))
    S = []
    for q in cut(soft(at(P, (-L/2, 0))), w.size): S.append({"p": q, "w": .5})
    for q in cut(soft(at(P, (L/2, 28 if seed != 2 else 0))), w.size): S.append({"p": q, "w": 1.1})
    for q in cut(soft(at(P2, (0, 0))), w.size): S.append({"p": q, "w": .35, "c": "#205EA6"})
    ink.save("errand", f"p01-rod-{seed}", S, seed=seed, params={"L": L})
