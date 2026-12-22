"""Q9. Two families of lines, very unevenly spaced and ending where they like, crossed by a hand. All crossings are opened by coin: a maze that dies out into a tangle."""
from r11_layers_tangle import *
def uneven(a, b, near, far, n=400):
    "Positions from a to b with steps growing from near to far."
    out = [a]; k = (far / near) ** (1 / n)
    while out[-1] < b: out.append(out[-1] + near * (far / near) ** ((out[-1] - a) / (b - a)))
    return A(out)
if __name__ == "__main__":
    W, H = 900, 640; r = np.random.default_rng(3); w = [noise(W, H, 130, k) for k in (11, 12)]; Z = []
    for y in uneven(-20, H + 20, 5, 58): Z.append(np.c_[np.arange(-40, W * r.uniform(.45, .8) + 1, 3.), np.zeros(1)] if 0 else (lambda x: np.c_[x, np.full(len(x), y)])(np.arange(-40, W * r.uniform(.35, .85), 3.)))
    for x in uneven(-20, W * .8, 6, 74): Z.append((lambda y: np.c_[np.full(len(y), x), y])(np.arange(-40, H * r.uniform(.5, 1.1), 3.)))
    Z = bend(Z, lambda q: 26 * np.c_[w[0].at(q), w[1].at(q)]); Z += tangle_hands(W, H, [("dance_thrusting", 31, 4, .25, -.1, 1., 1.25, .4), ("matisse", 22, 3, .3, .2, .95, .9, -.6)])
    K = Tangle(Z); print("crossings", len(K.X)); L = noise(W, H, 90, 15); loose = lambda q: ease(.42 + .62 * L.at(q)); base = np.random.default_rng(6).integers(0, 2, len(K.X)); out = []
    for i, c in enumerate((RED, CYAN, YELLOW)):
        t = np.random.default_rng(90 + i)
        for q, cl in K.rings(coins(K, base, loose, 100 + i)):
            size = np.ptp(q, axis=0).max(); st = letgo(q, cl, lambda z: np.ones(len(z)), [.9]); st = st or [close(q, cl)]; out += pen(st, c, .6)
            n = int(t.choice([0, 4, 12], p=[.55, .25, .2])); out += pen(letgo(st[0][:-1] if cl else st[0], cl, loose, t.uniform(1.5, 3.4) * 1.08 ** np.arange(n)), c, .6)
    put("q09-maze-running-out", trim(out, W, H, 11), (W, H), "Two families of lines, dense in one corner and wide in the other, meet two hands. At every crossing each pen turns by coin: a maze of uneven cells that runs out into a tangle.", (120, 90, 190, 140))
