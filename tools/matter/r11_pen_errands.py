"""Errands, second version: many directions instead of eight, places with room to land, places that open and close."""
from r11_pen_lib import *
import numba as nb, heapq
OFF = A([(a, b) for a in range(-3, 4) for b in range(-3, 4) if (a or b) and np.gcd(abs(a), abs(b)) == 1])
@nb.njit(cache=True)
def way(cost, a, b, off, low):
    "Cheapest way from cell a to cell b in 32 directions (A*, low = the cheapest a cell can be). Cells come back from a to b."
    h, w = cost.shape; D = np.full(h * w, 1e18); F = np.full(h * w, -1); done = np.zeros(h * w, np.bool_); s = a[0] * w + a[1]; e = b[0] * w + b[1]; D[s] = 0.; q = [(0., s)]
    while len(q):
        _, c = heapq.heappop(q)
        if done[c]: continue
        done[c] = True
        if c == e: break
        y, x = c // w, c % w
        for k in range(len(off)):
            v, u = y + off[k, 0], x + off[k, 1]
            if v < 0 or u < 0 or v >= h or u >= w or done[v * w + u]: continue
            m = max(abs(off[k, 0]), abs(off[k, 1])); z = 0.
            for t in range(1, m + 1): z += cost[int(round(y + off[k, 0] * t / m)), int(round(x + off[k, 1] * t / m))]
            d = D[c] + z / m * np.hypot(off[k, 0], off[k, 1]); n = v * w + u
            if d < D[n]: D[n] = d; F[n] = c; heapq.heappush(q, (d + low * np.hypot(v - b[0], u - b[1]), n))
    out = [e]
    while out[-1] != s: out.append(F[out[-1]])
    r = np.empty((len(out), 2), np.int64)
    for i in range(len(out)): r[i, 0] = out[-1 - i] // w; r[i, 1] = out[-1 - i] % w
    return r
def errands(places, W, H, metres, seed=0, cell=3., easy=.7, takes=6., refuse=.5, m=20, secs=55, rough=.5, room=20., reach=260., alive=None, walls=None):
    """places (n, 2) mm. takes: passes the paper bears. room: radius of the landing ground of a place. alive(i, t): is place i open at t (0..1).
    Returns legs [(t, line)] and the wear grid. One leg starts where the last one ended, so the pen need never lift."""
    r = np.random.default_rng(seed); nx, ny = int(W / cell), int(H / cell); wear = np.zeros((ny, nx)); hill = sum(nd.gaussian_filter(r.normal(size=(ny, nx)), z) * z for z in (6, 14)); hill = np.exp(rough * hill / hill.std() * .5); b = int(m / cell); Y, X = np.mgrid[:ny, :nx]; X, Y = (X + .5) * cell, (Y + .5) * cell
    alive = alive or (lambda i, t: True); L = 0.; t0 = time.time(); legs = []; i0 = next(i for i in range(len(places)) if alive(i, 0.)); here = A(places[i0], float)
    def spot(i):
        d = np.hypot(X - places[i][0], Y - places[i][1]); ok = d < room; c = np.flatnonzero(ok); s = wear.ravel()[c] + r.uniform(0, 3, len(c)); k = c[np.argmin(s)]; return A([X.ravel()[k], Y.ravel()[k]])
    while L < metres * 1000 and time.time() - t0 < secs:
        t = L / (metres * 1000); op = [i for i in range(len(places)) if i != i0 and alive(i, t)]; p = A([np.exp(-np.hypot(*(places[i] - here)) / reach) for i in op]); to = op[r.choice(len(op), p=p / p.sum())]; end = spot(to)
        soft = nd.gaussian_filter(wear, .7); cost = hill * (1 - easy * np.clip(soft / (takes * .5), 0, 1)) + refuse * np.clip(soft - takes, 0, None); cost[:b] = cost[-b:] = 90; cost[:, :b] = cost[:, -b:] = 90
        ix = lambda q: (int(q[1] / cell), int(q[0] / cell)); q = res((way(cost, ix(here), ix(end), OFF, cost.min())[:, ::-1] + .5) * cell, 1.)
        n0 = len(q); z = min(9, n0 / 8); q = np.c_[nd.gaussian_filter1d(q[:, 0], z, mode="nearest"), nd.gaussian_filter1d(q[:, 1], z, mode="nearest")]; w = np.minimum(1, np.minimum(np.arange(n0), np.arange(n0)[::-1]) / 12.)[:, None]
        tn = np.gradient(q, axis=0); tn /= np.maximum(1e-9, np.hypot(*tn.T))[:, None]; q = q + np.c_[-tn[:, 1], tn[:, 0]] * (w[:, 0] * (r.normal(0, .9) + 14 * nd.gaussian_filter1d(r.normal(0, 1, n0), 40, mode="nearest")))[:, None]; q = np.vstack([here, q[1:-1], end]) if n0 > 3 else A([here, end])
        lay = np.zeros(wear.shape); c = np.clip((res(q, 1.) / cell).astype(int), 0, [nx - 1, ny - 1]); lay[c[:, 1], c[:, 0]] = 1; wear += lay; legs.append((t, q)); L += arc(q)[-1]; here = end; i0 = to
    return legs, wear
