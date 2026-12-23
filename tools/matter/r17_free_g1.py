from r17_free_grow import *
import time
T = "r17-free"; rng = np.random.default_rng(1); G = Ground()
t0 = time.time(); a = G.grow(np.vstack([star(150, 150, 14, 0, 0, rng=rng), star(420, 300, 12, 90, 1, rng=rng), star(470, 90, 10, 160, 2, rng=rng)]), sep=.75, wav=.012, br=.10, spread=.16, life=900)
print(len(a), sum(len(p) for p, g in a), time.time() - t0)
S = ink(a, .3, "#1C1A17"); print(show("g1", S, T, boxes=[(270, 180, 60, 45), (150, 150, 60, 45)]))
