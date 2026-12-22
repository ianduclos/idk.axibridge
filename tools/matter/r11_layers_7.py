"""Q7. Loaded coins: unanimous on one side, falling apart on the other."""
from r11_layers_tangle import *
W, H = 880, 620
Z = tangle_hands(W, H, [("dance_thrusting", 12, 5, -.25, -.3, .95, 1.5, .5), ("river_oxbow", 4, 4, .1, -.25, 1.2, 1.3, .2), ("matisse", 8, 5, .3, .05, .95, 1.2, -.4), ("mime_mantis", 5, 5, -.1, .2, .9, 1.0, 1.2), ("marden", 3, 4, .35, -.35, .9, 1.2, .9)])
t0 = time.time(); K = Tangle(Z); print("crossings", len(K.X), time.time() - t0); L = noise(W, H, 110, 5)
loose = lambda q: ease((q[:, 0] / W - .36) * 1.7 + .28 * L.at(q)); base = np.random.default_rng(2).integers(0, 2, len(K.X)); out = []
for i, c in enumerate((YELLOW, RED, BLUE)):
    r = np.random.default_rng(70 + i); R = K.rings(coins(K, base, loose, 50 + i)); print(len(R))
    for q, cl in R:
        out += pen([close(q, cl)], c, .5); n = int(r.choice([0, 3, 8, 22], p=[.35, .25, .2, .2])); out += pen(letgo(q, cl, loose, r.uniform(1.4, 3.) * r.uniform(1., 1.12) ** np.arange(n)), c, .5)
put("q07-agreed-then-not", trim(out, W, H, 11), (W, H), "Five hands tangled. On one side the three pens take every turn together and the line is nailed down, black; on the other each turns as it likes and lets go.", (430, 230, 200, 150))
