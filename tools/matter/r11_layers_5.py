"""Q5. A maze and its exact opposite, slipping. The lattice fits again and again; the coin tosses fit only once."""
from r11_layers_2 import *
if __name__ == "__main__":
    W, H, c, m = 760, 760, 6.5, 80; n = int((W + 2 * m) / c); a = np.random.default_rng(14).integers(0, 2, (n, n)); w = [noise(W, H, 170, k) for k in (31, 32)]; o = A([W * .63, H * .39])
    A0, A1 = ([p - m for p in maze(x, c, 6)] for x in (a, 1 - a))
    slip = lambda q: turn(q, o, .038) + 5 * np.c_[w[0].at(q) - w[0].at(o[None]), w[1].at(q) - w[1].at(o[None])]
    out = pen(A0, RED, .7, lambda q: -.5 * slip(q)) + pen(A1, INK, .7, lambda q: .5 * slip(q))
    put("q05-right-only-once", trim(out, W, H, 14), (W, H), "A random maze and its exact opposite, turned a little. The grid fits in many places, the coin tosses fit in one.", (410, 220, 150, 150))
