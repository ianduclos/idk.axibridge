"""Solid bars whose joint is a stepped face or a labyrinth. Outside plain, inside only as hidden lines."""
from mechanism_o_lib import *
from mechanism_o_5 import *
def mond(r, h, w, n, mn=2):
    """Split a rectangle into n cells of unequal size: integer map."""
    R = [(0, 0, h, w)]
    while len(R) < n:
        k = r.choice(len(R), p=np.array([(a[2] - a[0]) * (a[3] - a[1]) for a in R]) / (h * w)); a = R[k]; ax = int(a[3] - a[1] > a[2] - a[0]); lo, hi = a[ax], a[ax + 2]
        if hi - lo < 2 * mn: 
            if all(max(q[2] - q[0], q[3] - q[1]) < 2 * mn for q in R): break
            continue
        c = r.integers(lo + mn, hi - mn + 1); b1, b2 = list(a), list(a); b1[ax + 2] = c; b2[ax] = c; R.pop(k); R += [tuple(b1), tuple(b2)]
    m = np.zeros((h, w), int)
    for i, a in enumerate(R): m[a[0]:a[2], a[1]:a[3]] = i
    return m, len(R)
def stepped(r, L, h, w, cuts, n, reach, mn=2):
    """A bar along x parted by stepped faces."""
    X = np.arange(L)[:, None, None]; lab = np.zeros((L, h, w), int); D = []
    for c in cuts:
        m, k = mond(r, h, w, n, mn); d = c + r.integers(-reach, reach + 1, k)[m]; lab += X >= d[None]
    return [lab == i for i in range(len(cuts) + 1)]
def e03(seed=3, name="o-e03-pulled", az=.5, el=.42, L=70, h=18, w=18, cuts=(34,), n=7, reach=11, gap=26, scale=2.3, hid=False, at=(150, 112), mn=2):
    r = np.random.default_rng(seed); P = stepped(r, L, h, w, cuts, n, reach, mn); s = Sheet(seed, .25, .03); k = len(P); g = np.r_[0, np.cumsum(np.broadcast_to(gap, k - 1))]; g = g - g[-1] / 2
    drawsolids(s, [(p, np.array([g[i] - L / 2, -h / 2, -w / 2])) for i, p in enumerate(P)], View(az, el, scale, at), hid); s.save(name, seed=seed)
def grow(r, N, k=2):
    """Fill a block with k connected labyrinths that hold each other (coarse grid)."""
    L = -np.ones(N, int); fr = []
    L[0] = 0; L[-1] = k - 1; fr = [tuple(i) + (L[tuple(i)],) for i in np.argwhere(L >= 0)]
    while fr:
        i = r.integers(len(fr)); x, y, z, c = fr[i] if r.random() < .5 else fr[-1]; nb = [(x + a, y + b, z + d) for a, b, d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]; nb = [q for q in nb if all(0 <= q[j] < N[j] for j in range(3)) and L[q] < 0]
        if not nb: fr.remove((x, y, z, c)); continue
        q = nb[r.integers(len(nb))]; L[q] = c; fr.append(q + (c,))
    return L
def e04(seed=4, name="o-e04-plain-outside", az=.38, el=.33, N=(9, 5, 5), u=4, ends=26, scale=2.2, skin=True, pull=0, hid=True, at=(150, 109)):
    """One plain bar. Two parts, each whole, that could never have been put together."""
    r = np.random.default_rng(seed); G = grow(r, N); 
    if skin: G[:, [0, -1], :] = (np.arange(N[0]) >= N[0] // 2)[:, None, None]; G[:, :, [0, -1]] = (np.arange(N[0]) >= N[0] // 2)[:, None, None]
    G = np.repeat(np.repeat(np.repeat(G, u, 0), u, 1), u, 2); G = np.concatenate([np.zeros((ends,) + G.shape[1:], int), G, np.ones((ends,) + G.shape[1:], int)]); L, h, w = G.shape
    s = Sheet(seed, .25, .03); drawsolids(s, [(G == i, np.array([-L / 2 + (i * 2 - 1) * pull / 2, -h / 2, -w / 2])) for i in (0, 1)], View(az, el, scale, at), hid); s.save(name, seed=seed)
if __name__ == "__main__":
    e03(); e03(7, "o-e05-low-long", .22, .16, 104, 16, 16, (22, 40, 58, 82), 6, 8, (7, 15, 3, 10), 1.85)
    e03(9, "o-e06-toward-you", 1.15, .3, 90, 34, 34, (45,), 11, 16, 34, 1.9, mn=4)
    e04(); e04(5, "o-e07-plain-one-seam", .3, .24, (7, 4, 4), 5, 34, 2., True)
    e04(6, "o-e08-opened", .55, .45, (4, 4, 4), 6, 22, 2., False, 30, False)
