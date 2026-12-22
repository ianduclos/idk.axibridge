"""TANGLE: many lines crossing. At each crossing each pen turns one way or the other; agreement nails the line down, disagreement lets it go."""
from r11_layers_lib import *
from scipy.linalg import solve_banded
from shapely.strtree import STRtree
class Tangle:
    def __init__(s, strands, step=1.5):
        s.S = [res(p, step) for p in strands]; s.S = [p for p in s.S if len(p) > 4]; a = np.vstack([p[:-1] for p in s.S]); b = np.vstack([p[1:] for p in s.S]); who = np.concatenate([np.full(len(p) - 1, i) for i, p in enumerate(s.S)]); num = np.concatenate([np.arange(len(p) - 1) for p in s.S])
        L = shapely.linestrings(np.stack([a, b], 1)); i, j = STRtree(L).query(L, predicate="intersects"); k = (i < j) & ~((who[i] == who[j]) & (abs(num[i] - num[j]) < 3)); i, j = i[k], j[k]
        d, e, c = b[i] - a[i], b[j] - a[j], a[j] - a[i]; x = d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0]; ok = abs(x) > 1e-7; i, j, d, e, c, x = (v[ok] for v in (i, j, d, e, c, x))
        t = (c[:, 0] * e[:, 1] - c[:, 1] * e[:, 0]) / x; u = (c[:, 0] * d[:, 1] - c[:, 1] * d[:, 0]) / x; s.X = [((who[m], num[m] + p), (who[n], num[n] + q)) for m, n, p, q in zip(i, j, t, u)]; s.xy = a[i] + d * t[:, None]
        s.P = []; s.J = {}; ends = {}; ev = {}
        for k, x in enumerate(s.X):
            for m in (0, 1): ev.setdefault(x[m][0], []).append((x[m][1], k, m))
        for w, p in enumerate(s.S):
            E = sorted(ev.get(w, [])); cut = [0.] + [e[0] for e in E] + [len(p) - 1.]; g = np.arange(len(p))
            for n, (lo, hi) in enumerate(zip(cut, cut[1:])):
                q = np.r_[lo, g[(g > lo + 1e-6) & (g < hi - 1e-6)], hi]; m = len(s.P); s.P.append(np.c_[np.interp(q, g, p[:, 0]), np.interp(q, g, p[:, 1])])
                if n: ends[E[n - 1][1:]] = (m - 1, m)
        s.E = ends
    def rings(s, coin):
        "[(points, closed)] for one pen. coin[k] 0: keeps the direction of travel, 1: turns back."
        J = {}
        for k in range(len(s.X)):
            (a, b), (c, d) = s.E[(k, 0)], s.E[(k, 1)]
            for x, y in (((a, 1), (d, 0)), ((c, 1), (b, 0))) if coin[k] == 0 else (((a, 1), (c, 1)), ((b, 0), (d, 0))): J[x] = y; J[y] = x
        seen = set(); out = []; free = [(m, e) for m in range(len(s.P)) for e in (0, 1) if (m, e) not in J]
        for m, e in free + [(m, 0) for m in range(len(s.P))]:
            if m in seen: continue
            q = []; nx = None
            while m not in seen:
                seen.add(m); q.append(s.P[m] if e == 0 else s.P[m][::-1]); nx = J.get((m, 1 - e))
                if nx is None: break
                m, e = nx
            out.append((np.vstack(q), nx is not None))
        return out
def coins(T, base, loose, seed):
    "The shared turns `base`, changed by this pen with chance loose(xy)/2."
    r = np.random.default_rng(seed); f = r.random(len(base)) < np.clip(loose(T.xy), 0, 1) / 2; return np.where(f, 1 - base, base)
def letgo(p, closed, free, gaps, step=1.5):
    "Later states of a line that pulls itself straight only where free(xy) > 0. gaps: mm between states, one per state."
    q = res(np.vstack([p, p[:1]]) if closed else p, step); q = q[:-1] if closed else q; n = len(q)
    if n < 8: return []
    m = np.clip(free(q), 0, 1); m = m if closed else np.where((np.arange(n) == 0) | (np.arange(n) == n - 1), 0, m); out = []; dt = 4.; x = q
    if m.max() < .02: return []
    def go(x, dt):
        a = m * dt; B = np.zeros((3, n)); B[1] = 1 + 2 * a; B[0, 1:] = -a[:-1]; B[2, :-1] = -a[1:]
        if not closed: return solve_banded((1, 1), B, x)
        g = -B[1, 0]; B[1, 0] -= g; B[1, -1] -= a[0] * a[-1] / g; u = np.zeros((n, 1)); u[0] = g; u[-1] = -a[-1]; y = solve_banded((1, 1), B, np.c_[x, u]); z = y[:, 2:]; y = y[:, :2]; v = -a[0] / g; return y - z * (y[:1] + v * y[-1:]) / (1 + z[0] + v * z[-1])
    for g in gaps:
        for _ in range(9):
            y = go(x, dt); w = np.quantile(np.hypot(*(y - x).T)[m > .3], .9) if (m > .3).any() else np.hypot(*(y - x).T).max()
            if .8 < w / g < 1.25 or dt > 1e7: break
            dt *= np.clip(g / max(w, 1e-6), .15, 6)
        if w < .25 * g: break
        x = y; out.append(np.vstack([x, x[:1]]) if closed else x)
        if np.ptp(x, axis=0).max() < 5: break
    return out
def close(q, cl): return np.vstack([q, q[:1]]) if cl else q
def tangle_hands(W, H, spec):
    "spec: (hand, seed, length, x, y, w, h, turn) as parts of the page; may run far over the edge."
    return [p for n, s, l, x, y, w, h, a in spec for p in fit(hand(n, s, l), (x * W, y * H, w * W, h * H), a)]
