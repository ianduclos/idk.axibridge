"""Q6. One tangle, three pens. At every crossing each pen tosses a coin and turns one way or the other, so it draws rings; the rings then relax in steps."""
from r11_layers_lib import *
def crossings(p):
    "Self-crossings of a polyline as pairs of positions along it (index units)."
    a, d = p[:-1], np.diff(p, axis=0); out = []; n = len(d)
    for i in range(0, n - 2):
        j = np.arange(i + 2, n); e = a[j] - a[i]; c = d[i][0] * d[j][:, 1] - d[i][1] * d[j][:, 0]; ok = abs(c) > 1e-9; j, e, c = j[ok], e[ok], c[ok]
        t = (e[:, 0] * d[j][:, 1] - e[:, 1] * d[j][:, 0]) / c; u = (e[:, 0] * d[i][1] - e[:, 1] * d[i][0]) / c; h = (t >= 0) & (t < 1) & (u >= 0) & (u < 1); out += [(i + x, k + y) for x, k, y in zip(t[h], j[h], u[h])]
    return out
def at(p, s): return np.c_[np.interp(s, np.arange(len(p)), p[:, 0]), np.interp(s, np.arange(len(p)), p[:, 1])]
def turns(p, X, coin):
    "The rings and open lines left when crossing k of p is opened way coin[k] (0 follows the direction of travel, 1 turns back)."
    ev = sorted([(s, k, i) for k, x in enumerate(X) for i, s in enumerate(x)]); cut = [0.] + [e[0] for e in ev] + [len(p) - 1.]; n = len(cut) - 1; piece = []
    for a, b in zip(cut, cut[1:]): s = np.r_[a, np.arange(np.ceil(a + 1e-6), b), b]; piece.append(at(p, s))
    pos = {(k, i): m for m, (s, k, i) in enumerate(ev)}; join = {}   # ends: (piece, 0 start / 1 finish)
    for k in range(len(X)):
        a, b = pos[(k, 0)], pos[(k, 1)]; i1, o1, i2, o2 = (a, 1), (a + 1, 0), (b, 1), (b + 1, 0)
        for x, y in ((i1, o2), (i2, o1)) if coin[k] == 0 else ((i1, i2), (o1, o2)): join[x] = y; join[y] = x
    seen = set(); out = []
    for st in [0, n - 1] + list(range(n)):
        if st in seen: continue
        e = (st, 0) if st != n - 1 or n == 1 else (st, 1); q = []; m, side_ = e
        while m not in seen:
            seen.add(m); q.append(piece[m] if side_ == 0 else piece[m][::-1]); nx = join.get((m, 1 - side_))
            if nx is None: break
            m, side_ = nx
        out.append((np.vstack(q), nx is not None))
    return out
def relax(p, closed, gap, most, small=5.):
    "The line and its later states, each about `gap` mm on from the last, as it pulls itself smooth."
    q = res(np.vstack([p, p[:1]]) if closed else p, 1.); q = q[:-1] if closed else q; n = len(q)
    if n < 12: return []
    ln = np.linspace(0, 1, n)[:, None]; base = 0 if closed else q[0] + (q[-1] - q[0]) * ln; z = q if closed else np.vstack([q - base, -(q - base)[::-1]]); F = np.fft.fft(z, axis=0); f = np.fft.fftfreq(len(z)) * 2 * np.pi
    def st(t): return np.fft.ifft(F * np.exp(-f[:, None] ** 2 * t), axis=0).real[:n] + base
    out = [q]; t = .5; last = q
    for _ in range(most):
        lo, hi = t, t * 1.01
        while np.quantile(np.hypot(*(st(hi) - last).T), .93) < gap and hi < 1e7: hi *= 1.25
        if hi >= 1e7: break
        for _ in range(12): m = (lo + hi) / 2; lo, hi = (m, hi) if np.quantile(np.hypot(*(st(m) - last).T), .93) < gap else (lo, m)
        t = hi; last = st(t); out.append(last)
        if np.ptp(last, axis=0).max() < small: break
    return [np.vstack([x, x[:1]]) if closed else x for x in out]
if __name__ == "__main__":
    W, H = 820, 600; p = res(hand("dance_thrusting", 12, 5, (50, 45, W - 100, H - 90))[0], 1.5); X = crossings(p); print(len(p), "crossings", len(X)); out = []
    for i, c in enumerate((RED, BLUE, YELLOW)):
        coin = np.random.default_rng(40 + i).integers(0, 2, len(X)); R = turns(p, X, coin); print(c, len(R)); out += pen([y for q, cl in R for y in relax(q, cl, 2.6, 30)], c, .5)
    put("q06-same-tangle-other-turns", trim(out, W, H, 10), (W, H), "One hand-drawn tangle. At every crossing each pen tosses a coin which way to turn, so each draws its own rings, which then pull themselves smooth in steps.", (330, 220, 180, 140))
