"""probe A: strange solids, each seen from its own viewpoint, depth order decided pair by pair."""
from edge_core import *
from ink import save

def profile(rng, r, n=None):
    """uneven polygon: some long flats, some bites."""
    n = n or rng.integers(5, 11)
    t = np.sort(rng.uniform(0, 2 * np.pi, n)); rr = r * rng.uniform(.25, 1.0, n) ** .8
    return np.c_[rr * np.cos(t), rr * np.sin(t)]

def solid(rng, c, r):
    k = rng.choice([0, 1, 2, 3, 4, 5, 5]); R = rot(rng, rng.uniform(.3, 1.3)); P = Part(r * 2.0)
    u = rng.uniform
    if k == 0: P.add(0, [r * u(.5, 1.2), r * u(.15, .6), r * u(.04, .3), 0, 0, u(-.6, .6) / r, rng.choice([0, 1]) * u(-.9, .9) / r], c, R)
    if k == 1: P.add(1, [r * u(.7, 1.2), r * u(.3, .8), r * u(.3, .6)], c, R)
    if k == 2: P.add(2, [r * u(.1, .7), r * u(.4, .8), r * u(.5, 1.3)], c, R)
    if k == 3: P.add(3, [r * u(.6, .9), r * u(.12, .35)], c, R)
    if k == 4: P.add(4, [r * u(.7, .95), r * .03, r * u(-.2, .5)], c, R)
    if k == 5: P.add(5, [0, 0, r * u(.05, .6), 0, 0, rng.choice([0, 1]) * u(-.5, .5) / r, 0], c, R, profile(rng, r))
    for _ in range(rng.integers(0, 3)):
        cc = np.asarray(c) + rng.normal(size=3) * r * .55
        if rng.random() < .5: P.add(0, [r * u(.2, .7), r * u(.2, .7), r * 2], cc, rot(rng))
        else: P.add(1, [r * u(.25, .7), r * u(.25, .7), r * u(.3, 1.2)], cc, rot(rng))
    return P

def compose(maps, rel):
    """rel(i,j) -> field >0 where i is in front of j. top = the part no other covering part beats; if a cycle, the least beaten."""
    n = len(maps); H, W = maps[0][0].shape
    cov = [m[0] > -1e8 for m in maps]; beat = np.full((n, H, W), 1e9)
    for i in range(n):
        for j in range(n):
            if i != j:
                f = rel(i, j); beat[i] = np.where(cov[j], np.minimum(beat[i], f), beat[i])
        beat[i][~cov[i]] = -1e9
    w = beat.argmax(0); any_ = np.any(cov, 0)
    L = np.where(any_, w + 1, 0); D = np.full((H, W), -1e3); N = np.zeros((H, W, 3))
    for i in range(n):
        m = L == i + 1; D[m] = maps[i][0][m]; N[m] = maps[i][1][m]
    return L, D, N

def strokes(L, D, N, px, jump, crease=28, ghosts=(), s=3.5, minmm=2):
    res = trace(*cracks(L, D, N, jump, crease, ghosts))
    out = []
    for p, o in res:
        if len(p) * px < minmm: continue
        out.append((simplify(smooth(p, s) * px), o))
    return out

if __name__ == "__main__":
    for seed in map(int, sys.argv[1:]):
        rng = np.random.default_rng(seed); size = [(300, 218), (218, 300), (260, 260)][seed % 3]
        px = max(size) / 1500; W, H = int(size[0] / px), int(size[1] / px)
        n = rng.integers(3, 7); parts, maps = [], []
        for i in range(n):
            r = max(size) * rng.choice([.1, .2, .3, .42]) * rng.uniform(.8, 1.2)
            c = [size[0] * rng.uniform(.15, .85), size[1] * rng.uniform(.15, .85), 0]
            P = solid(rng, c, r); maps.append(P.maps(W, H, px, rng.normal(size=2) * .3)); parts.append(P.K)
        yy, xx = np.mgrid[:H, :W] * px
        G = {}
        for i in range(n):
            for j in range(i):
                a = rng.uniform(0, 6.28); g = (np.cos(a) * (xx - size[0] / 2) + np.sin(a) * (yy - size[1] / 2)) * rng.choice([0, 1]) + rng.normal() * 40
                G[i, j] = g; G[j, i] = -g
        L, D, N = compose(maps, lambda i, j: G[i, j])
        ghosts = [int(rng.integers(1, n + 1))] if n > 3 else []
        st = strokes(L, D, N, px, jump=1.2, ghosts=ghosts)
        save("edge", f"a-solids-{seed}b", [p for p, o in st], size, seed, {"ghost": ghosts, "parts": parts}, pen=.55)
        print(seed, size, n, len(st))
