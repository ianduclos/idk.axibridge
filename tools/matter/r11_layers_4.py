"""Q4. Three honeycomb nets, turned a little, that pull each other into place (as twisted crystal sheets do)."""
from r11_layers_lib import *
def comb(W, H, a, m=50):
    "Honeycomb net as long zigzags plus rungs. a = lattice step."
    b = a / 3 ** .5; out = []; rows_ = int((H + 2 * m) / (1.5 * b)) + 1; n = int((W + 2 * m) / a) + 1
    for j in range(rows_):
        y = -m + j * 1.5 * b; x0 = -m + (j % 2) * a / 2; k = np.arange(2 * n + 1); out.append(np.c_[x0 + k * a / 2, y + np.where(k % 2, 0, b / 2)]); out += [A([[x0 + i * a, y + b / 2], [x0 + i * a, y + 1.5 * b]]) for i in range(n)]
    return out, a
def want(W, H, maps, a, pull, stiff, steps=900, h=3., m=50):
    """maps: per sheet a function xy -> displacement it starts with. Each sheet may stretch; neighbours in the stack seek the resting fit.
    Returns a Grid pair per sheet with the total displacement."""
    x, y = np.meshgrid(np.arange(-m, W + m, h), np.arange(-m, H + m, h)); q = np.c_[x.ravel(), y.ravel()]; D = [f(q).reshape(*x.shape, 2) for f in maps]; U = [np.zeros_like(d) for d in D]
    g = 4 * np.pi / (3 ** .5 * a) * A([[0, 1], [3 ** .5 / 2, -.5], [-3 ** .5 / 2, -.5]])
    def force(d): return -sum(np.sin(d @ G)[..., None] * G for G in g) * -1.
    for _ in range(steps):
        T_ = [d + u for d, u in zip(D, U)]; F = [np.zeros_like(u) for u in U]
        for i in range(len(U) - 1): f = force(T_[i + 1] - T_[i]); F[i + 1] += f; F[i] -= f
        for u, f in zip(U, F):
            p = np.pad(u, ((1, 1), (1, 1), (0, 0)), mode="edge"); u += .2 * (p[2:, 1:-1] + p[:-2, 1:-1] + p[1:-1, 2:] + p[1:-1, :-2] - 4 * u) + pull / stiff * f
    def at(Z): return lambda q: np.c_[[nd.map_coordinates(Z[..., k], [(q[:, 1] + m) / h, (q[:, 0] + m) / h], order=1, mode="nearest") for k in (0, 1)]].T
    return [at(d + u) for d, u in zip(D, U)]
if __name__ == "__main__":
    W, H, a = 860, 640, 8.; s, _ = comb(W, H, a); s = [res(p, .35) for p in s]; w = [noise(W, H, 150, k) for k in range(4)]; c = A([W * .4, H * .55])
    tw = lambda deg, k, amp: (lambda q: turn(q, c, np.radians(deg)) + amp * np.c_[w[k].at(q), w[k + 1].at(q)])
    f = want(W, H, [tw(-1.1, 0, 5), tw(1.1, 1, 0), tw(3.6, 2, 6)], a, .06, 1., 900, h=5.)
    out = sum((pen(s, col, .6, g) for col, g in zip((RED, BLUE, YELLOW), f)), [])
    put("q04-nets-that-give-way", trim(out, W, H, 12), (W, H), "Three honeycomb nets, turned a little against each other, each pulled by its neighbours until it settles.", (300, 200, 160, 120))
