"""Badly behaved instruments. Each takes an intention (a polyline the hand means) and returns what the paper got."""
import numpy as np
from numba import njit

BLUE, RED, OLIVE, INK = "#205EA6", "#AF3029", "#66800B", "#100F0F"


def res(p, d=0.5):
    p = np.asarray(p, float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    k = np.r_[True, np.diff(s) > 1e-9]
    n = max(2, int(s[-1] / d) + 1)
    u = np.linspace(0, s[-1], n)
    return np.c_[np.interp(u, s[k], p[k, 0]), np.interp(u, s[k], p[k, 1])]


def box(x, y, w, h, start=0, turns=1.0, a=0):
    c = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], float)
    m = c.mean(0)
    R = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    c = (c - m) @ R + m
    n = int(round(4 * turns))
    return np.array([c[(start + i) % 4] for i in range(n + 1)])


def ring(x, y, rx, ry, a0=0, turns=1.0):
    t = np.linspace(a0, a0 + 2 * np.pi * turns, int(200 * abs(turns)) + 2)
    return np.c_[x + rx * np.cos(t), y + ry * np.sin(t)]


@njit(cache=True)
def ridge(I, W, own, step=0.02, k=1.0, S=6.0, r=1.5, lean=0.02, reach=6.0, mass=0.6, damp=1.2, v=1.0, selfgap=60, nmax=400000):
    """Every inked line is a ridge the nib must be pulled over. The hand waits for the
    nib when it falls behind, and leans harder the longer it waits."""
    n = len(I); p = I[0].copy(); u = np.zeros(2); hi = 0.0; pull = 1.0
    out = np.empty((nmax, 2)); m = 0; own_n = 0
    O = np.empty((60000, 2))
    nw = len(W); last = p.copy(); F = np.zeros(2)
    for it in range(nmax * 8):
        i = min(int(hi), n - 1)
        e = I[i] - p
        L = np.sqrt(e[0]**2 + e[1]**2)
        if L < reach and i < n - 1:
            hi += v * step * 2 * 10
            pull += (1.0 - pull) * 0.02
        elif L >= reach:
            pull += lean * step * 10
        if i >= n - 1:
            pull += lean * step * 5
            if L < 0.4: break
        F[:] = 0.0
        best = r; bx = 0.0; by = 0.0
        for j in range(nw):
            dx = p[0] - W[j, 0]
            if dx > best or dx < -best: continue
            dy = p[1] - W[j, 1]
            d = np.sqrt(dx*dx + dy*dy)
            if d < best: best = d; bx = dx; by = dy
        for j in range(own_n - selfgap if own else 0):
            dx = p[0] - O[j, 0]
            if dx > best or dx < -best: continue
            dy = p[1] - O[j, 1]
            d = np.sqrt(dx*dx + dy*dy)
            if d < best: best = d; bx = dx; by = dy
        if best < r and best > 1e-6:
            f = S * (1 - best / r)
            F[0] += f * bx / best; F[1] += f * by / best
        for c in range(2):
            u[c] += step * 10 * (k * pull * e[c] + F[c] - damp * 4 * u[c]) / mass / 4
            p[c] += step * 10 * u[c] * 0.5
        dd = np.sqrt((p[0]-last[0])**2 + (p[1]-last[1])**2)
        if dd > 0.12:
            out[m] = p; m += 1; last = p.copy()
            if own_n < 60000 and m % 3 == 0:
                O[own_n] = p; own_n += 1
            if m >= nmax: break
    return out[:m].copy()


def draw_ridges(intents, **kw):
    """Draw intentions in order; everything already inked is in the way."""
    W = np.zeros((1, 2)) - 999; got = []
    for I in intents:
        o = dict(kw)
        if isinstance(I, dict):
            o.update({a: b for a, b in I.items() if a not in ("p", "w", "c", "raw")}); d = I; I = I["p"]
        else: d = {}
        q = res(I, 0.4) if d.get("raw") else ridge(res(I, 0.4), W, o.pop("own", True), **o)
        if len(q) < 2: continue
        got.append({"p": q, **{a: d[a] for a in ("w", "c") if a in d}})
        W = np.vstack([W, res(q, 0.35)])
    return got


@njit(cache=True)
def slack(I, L, see=0.0):
    """Nib on a string. see>0: the hand looks at the nib and aims past the target to compensate."""
    p = I[0].copy(); out = np.empty_like(I); off = np.zeros(2)
    for i in range(len(I)):
        off += see * ((I[i] - p) - off * 0.2)
        h = I[i] + off
        d = h - p; l = np.sqrt((d**2).sum())
        if l > L: p = p + d * (1 - L / l)
        out[i] = p
    return out


@njit(cache=True)
def wheel(P, R=8.0, v=0.4, tol=0.8, patience=900, th=0.0, nmax=200000):
    """A wheel that only rolls and can't turn tighter than R. Must touch each point; backs up to try again."""
    x, y = P[0]; out = np.empty((nmax, 2)); m = 0; d = 1.0
    for i in range(1, len(P)):
        t = 0; since = 0; bestL = 1e9
        while m < nmax:
            ex = P[i, 0] - x; ey = P[i, 1] - y; L = np.sqrt(ex*ex + ey*ey)
            if L < tol: break
            a = np.arctan2(ey, ex) - th - (0 if d > 0 else np.pi)
            a = (a + np.pi) % (2*np.pi) - np.pi
            # target inside the unreachable circle or behind: change direction, but only after a committed run
            if since > int(R * 0.9 / v) and abs(a) > 1.75: d = -d; since = 0; continue
            w = max(-1/R, min(1/R, a * 3 / max(L, R) * d if d > 0 else a * 3 / max(L, R)))
            x += v * d * np.cos(th); y += v * d * np.sin(th)
            th += w * v
            out[m, 0] = x; out[m, 1] = y; m += 1; since += 1; t += 1
            if t > patience: break
    return out[:m].copy()


@njit(cache=True)
def heavy(P, m=30.0, f=1.0, c=0.05, late=20, tol=1.0, dt=0.25, nmax=100000, still=0.4, wear=0.0):
    """A heavy tool with a weak hand that sees late. Full force always; must arrive and stop at each point."""
    H = np.zeros((late + 1, 4)); p = P[0].copy(); u = np.zeros(2); out = np.empty((nmax, 2)); n = 0; i = 1; t = 0
    for j in range(late + 1): H[j, :2] = p
    while i < len(P) and n < nmax:
        s = H[(t + 1) % (late + 1)]
        e = P[i] - s[:2]; L = np.sqrt((e**2).sum()) + 1e-9
        sp = np.sqrt((s[2:]**2).sum())
        a = f / m * (1 - wear * i / len(P))
        want = e / L * min(np.sqrt(2 * a * L) * .9, 6.0)
        g = want - s[2:]; G = np.sqrt((g**2).sum()) + 1e-9
        u += dt * (g / G * a * min(1, G * 4) - c * u / m)
        p = p + dt * u; t += 1
        H[t % (late + 1), :2] = p; H[t % (late + 1), 2:] = u
        out[n] = p; n += 1
        q = P[i] - p
        if np.sqrt((q**2).sum()) < tol and np.sqrt((u**2).sum()) < still: i += 1
    return out[:n].copy()


def arm(I, base, l1, l2, d1=0., d2=0., play1=0.02, play2=0.05, elbow=1, stick=0.0, grow=0.0, lim=None):
    """Two-link arm. The hand believes l1,l2; the real links are l1+d1,l2+d2, and each joint has play."""
    b = np.asarray(base, float); q = np.asarray(I) - b
    D = np.clip(np.hypot(*q.T), abs(l1 - l2) + 1e-6, l1 + l2 - 1e-6)
    c = np.clip((D**2 - l1**2 - l2**2) / (2 * l1 * l2), -1, 1)
    t2 = elbow * np.arccos(c)
    t1 = np.unwrap(np.arctan2(q[:, 1], q[:, 0])) - np.arctan2(l2 * np.sin(t2), l1 + l2 * np.cos(t2))
    if lim: t2 = np.clip(t2, *lim)
    def lash(t, w):
        o = t.copy(); s = t[0]
        for i, a in enumerate(t):
            ww = w * (1 + grow * i / len(t))
            if a - s > ww: s = a - ww
            elif s - a > ww: s = a + ww
            o[i] = s
        return o
    t1, t2 = lash(t1, play1), lash(t2, play2)
    return b + np.c_[(l1 + d1) * np.cos(t1) + (l2 + d2) * np.cos(t1 + t2), (l1 + d1) * np.sin(t1) + (l2 + d2) * np.sin(t1 + t2)]


def learn(I, tool, n=8, gain=0.7, ahead=0):
    """The hand sees what came out, and aims next time past it by what was missed. Returns (aims, results).
    ahead: how many samples early it (rightly or wrongly) believes it has to act."""
    aim = I.copy(); A, Q = [aim.copy()], [tool(aim)]
    for _ in range(n):
        e = I - Q[-1]
        if ahead: e = np.vstack([e[ahead:], np.repeat(e[-1:], ahead, 0)])
        aim = aim + gain * e
        A.append(aim.copy()); Q.append(tool(aim))
    return A, Q


@njit(cache=True)
def sprung(I, w=0.1, z=0.25, umax=1e9):
    """Nib on a spring: rings, overshoots; umax caps its speed (samples are time)."""
    p = I[0].copy(); u = np.zeros(2); out = np.empty_like(I)
    for i in range(len(I)):
        for _ in range(4):
            u += 0.25 * (w * w * (I[i] - p) - 2 * z * w * u)
            s = np.sqrt((u**2).sum())
            if s > umax: u *= umax / s
            p += 0.25 * u
        out[i] = p
    return out


def errand(rng, W, H, n=9, m=18):
    """A list of exact demands in one unbroken line: go there, close this, tooth it evenly, run beside what you did, come home."""
    g = lambda lo, hi, q=6: lo + q * rng.integers(0, max(1, int((hi - lo) / q)) + 1)
    x, y = g(m, W / 3), g(m, H / 3); home = (x, y); P = [(x, y)]; axis = 0
    for k in range(n):
        c = rng.choice(["go", "go", "box", "comb", "beside", "frame"]) if 0 < k else "frame"
        tx, ty = g(m, W - m), g(m, H - m)
        if c == "frame":
            tx = W - m if x < W / 2 else m; ty = H - m if y < H / 2 else m
            P += [(tx, y), (tx, ty), (x, ty), (x, y), (tx, y)]; x = tx
        elif c == "go":
            P += [(tx, y), (tx, ty)] if rng.random() < .5 else [(x, ty), (tx, ty)]; x, y = tx, ty
        elif c == "box":
            w, h = rng.choice([8, 14, 30, 48]), rng.choice([8, 14, 30]); sx = 1 if x < W / 2 else -1; sy = 1 if y < H / 2 else -1
            P += [(x + sx * w, y), (x + sx * w, y + sy * h), (x, y + sy * h), (x, y), (x + sx * w, y)]; x += sx * w
        elif c == "comb":
            t = rng.integers(5, 12); s = rng.choice([4, 6, 9]); h = rng.choice([9, 20, 40]); d = 1 if x < W / 2 else -1; v = 1 if y < H / 2 else -1
            for i in range(t): P += [(x, y + v * h), (x + d * s, y + v * h), (x + d * s, y), (x + 2 * d * s, y)]; x += 2 * d * s
        elif c == "beside":
            j = rng.integers(0, max(1, len(P) - 4)); Q = [(a + 3.5, b + 3.5) for a, b in P[j:j + 5]]
            P += [(Q[0][0], y)] + Q; x, y = Q[-1]
    P += [home]
    return np.array(P, float)


def fit(strokes, W, H, m=14, stretch=False):
    """Slide/scale a whole set of strokes onto the sheet together."""
    a = np.vstack([s["p"] if isinstance(s, dict) else s for s in strokes]); lo, hi = a.min(0), a.max(0)
    k = min((W - 2 * m) / (hi - lo)[0], (H - 2 * m) / (hi - lo)[1]); o = (np.array([W, H]) - k * (hi + lo)) / 2
    return [{**s, "p": s["p"] * k + o} if isinstance(s, dict) else s * k + o for s in strokes]


def clean(p, e=0.02):
    from shapely.geometry import LineString
    return np.array(LineString(p).simplify(e).coords)
