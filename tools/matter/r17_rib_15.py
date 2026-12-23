"""Worn through. Four coats over one grained matter; friction takes them off, ridges first."""
from r17_rib_grow import *
G = Field(seed=1); r = np.random.default_rng(8)
def kneaded(G, base, seed, folds):
    "Straight grain, pushed about like dough: every push slides matter past itself, so it folds and pinches but never closes into an eye."
    X, Y = G.x.copy(), G.y.copy()
    for k, (mm, amp) in enumerate(folds):
        q = gaussian_filter(G.smooth(mm, seed + k), mm * .16 / G.d); q = (q - q.mean()) / q.std(); gy, gx = np.gradient(q, G.d); U, V = gy * amp * mm * .5, -gx * amp * mm * .5; n = 6
        for _ in range(n): c = [Y / G.d, X / G.d]; X, Y = X + map_coordinates(U, c, order=1, mode="nearest") / n, Y + map_coordinates(V, c, order=1, mode="nearest") / n
    v = -X * np.sin(base) + Y * np.cos(base); gy, gx = np.gradient(gaussian_filter(v, 5), G.d); return v, np.arctan2(gx, -gy), np.hypot(gx, gy)
v, A_, squeeze = kneaded(G, 1.05, 11, [(230, 62), (120, 34), (60, 10)])
f = (v / 8.5 + .5 * G.smooth(60, 4)) % 1; ring = np.where(f < .8, (f / .8) ** 1.5, 1 - (np.clip(f - .8, 0, 1) / .2)); f2 = (v / 1.9 + .8 * G.smooth(14, 5)) % 1; ridge = .62 * ring + .22 * np.abs(2 * f2 - 1) + .16 * (.5 + .4 * G.smooth(1.3, 6))
wear = np.clip(.74 + .22 * np.tanh(np.log(squeeze)) + .40 * G.smooth(170, 21) + .20 * G.smooth(42, 22), .05, 1.35); chip = .5 * G.smooth(7, 23) + .35 * G.smooth(2.6, 24)
T_ = 1.28 - wear * (.45 + 1.15 * ridge) + .13 * chip                                   # what is left of the paint
def coat(level, soft, seed, amp): return np.clip((T_ - level + amp * G.smooth(130, seed)) / soft, 0, 1)
cold = ease(.5 + .62 * G.smooth(150, 41) + .2 * G.smooth(30, 42))                      # where the slate coat is thick it has eaten the red one
S  = grow(G, .58 * coat(.02, .12, 31, .10), A_ + .10, 1.5, "#D8A65C", 1, (12, 80), 4.)
S += grow(G, .56 * coat(.24, .22, 32, .20) * (1 - .82 * cold), A_ - .22, .7, "#B9504C", 2, (8, 50), 3.6)
S += grow(G, .52 * coat(.34, .26, 33, .22) * (.12 + .88 * cold), A_ + .30, .7, "#4E7F8A", 3, (7, 44), 3.4)
S += grow(G, .34 * coat(.92, .42, 34, .16), A_ - .05, .5, "#3A2030", 4, (6, 40), 3.)
S = L.crop(S, (9, 9, 576, 402))
if sys.argv[1] == 'save': L.save('t01-worn-through', S, 'Four coats over one kneaded grain, rubbed through at the ridges first. Every stroke follows the grain and ends where its coat ends; the colours in between belong to no pen.', T)
else: show(sys.argv[1], S, T); close(sys.argv[1], S, [(380, 230), (130, 100), (260, 200), (40, 330)])
