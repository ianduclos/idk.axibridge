"""Descriptors of a line and of a sheet. They describe; none of them is a grade.

    from vectors import describe, Habit, felt
    describe(strokes, size)      -> {name: number}, about 0.2 s a sheet
    felt(strokes, size)          -> where along the lines the surprise is
    h = Habit(); h.bits(turn)    -> online: how surprised a line should be by
                                    its own next turn (use this inside a loop)

strokes as in ink.py. Lengths are in units of the sheet's diagonal (D), and lines are
resampled to a step h = D/400 (0.93 mm on a 300 x 218 sheet), so a small drawing
and a large one compare. Ink order is drawing order. NAMES says what each number means.
"""
import math
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")      # nine threads share this machine
import numpy as np
from numba import njit
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

NAMES = {
 # a line against its own past
 "surprise_1": "bits per step a line owes its own recent habits, looking 1 mm at a time",
 "surprise_4": "the same at 4 mm: small forms",
 "surprise_16": "the same at 15 mm: large forms",
 "calm_and_fuss": "how much the surprise rises and falls along the line; 0 = one even temper",
 # what kind of line
 "stiff": "share of length that is plainly straight",
 "soft": "share of length that bends steadily one way without corners",
 "corners": "sharp turns per D of line",
 "tremor": "turning that cancels itself, per step",
 "reach": "spread (in octaves) of the distances between bends: long spans beside fuss",
 # how many kinds, and where they live
 "kinds": "effective number of different kinds of line on the sheet",
 "change_inside": "share of the variety that is found within lines, not between them",
 "gradual": "1 = neighbouring passages resemble each other, 0 = the kind changes at random",
 "breath": "mean length of one unbroken line, log2 of D",
 # lines near each other
 "company": "share of length running beside another passage",
 "even_gap": "1 = the gap to that neighbour is constant",
 "crossings": "share of length lying close to a passage at another angle",
 "echo": "how nearly the best earlier passage repeats this one (0 to 1)",
 "echo_drift": "of what repeats, how much the repeat has changed",
 # the sheet
 "joined": "share of ink belonging to the largest touching body",
 "loose_ends": "ends touching nothing, per D of line",
 "whites": "number of enclosed white shapes, log2",
 "white_range": "spread of white shape sizes, octaves",
 "open": "largest circle that fits in the white, over D",
 "clotted": "unevenness of ink over the sheet, 0 even to 1 one spot",
 "off_centre": "distance of the ink's centre from the sheet's, over D",
 "ink": "length of line over D, log2",
 "economy": "bounding area claimed per length of line",
 "nearly_mirror": "best match of the blurred sheet with its own mirror or half turn",
 # pens
 "heaviest": "heaviest pen over D, x1000",
 "weight_range": "octaves between light and heavy ink",
}
STEP = 400
EDGES = np.array([-1.1, -.35, -.06, .06, .35, 1.1])


class Habit:
    """Predicts a turn from the last two. Forgets, so habits can be broken and remade."""

    def __init__(self, keep=.96, alpha=.15):
        self.c = np.zeros((7, 7, 7)); self.a = self.b = 3; self.keep, self.alpha = keep, alpha

    def bits(self, turn, learn=True):
        s = int(np.searchsorted(EDGES, turn)); r = self.c[self.a, self.b]
        q = -math.log2((r[s] + self.alpha) / (r.sum() + 7 * self.alpha))
        if learn:
            r *= self.keep; r[s] += 1; self.a, self.b = self.b, s
        return q


@njit(cache=True)
def _habit(sym, start, keep=.96, alpha=.15):
    c = np.zeros((7, 7, 7)); out = np.zeros(len(sym)); a = b = 3
    for i in range(len(sym)):
        if start[i]:
            a = b = 3
        r = c[a, b]; s = sym[i]
        out[i] = -np.log2((r[s] + alpha) / (r.sum() + 7 * alpha))
        r *= keep; r[s] += 1
        a, b = b, s
    return out


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def clean(strokes, size, h):
    """Stitch pieces that continue one another (a line passing under), clip, resample."""
    raw = []
    for s in strokes:
        p = np.asarray(s["p"] if isinstance(s, dict) else s, float).reshape(-1, 2)
        w = float(s.get("w", .4)) if isinstance(s, dict) else .4
        c = s.get("c", "") if isinstance(s, dict) else ""
        ok = np.ones(len(p), bool); ok[1:] = np.hypot(*np.diff(p, axis=0).T) > 1e-6
        p = p[ok]
        if len(p) > 1:
            raw.append([p, w, c])
    # stitch: an end and a start that point at each other, same pen, gap under 7 h
    n = len(raw); used = set(); nxt = {}
    if 1 < n < 4000:
        def arrow(p, end):
            q = p[::-1] if not end else p
            d = q[-1] - q[max(0, len(q) - 6)]; return q[-1], d / (np.hypot(*d) + 1e-9)
        E = [arrow(p, e) for p, _, _ in raw for e in (0, 1)]
        X = np.array([e[0] for e in E]); T = np.array([e[1] for e in E]); cand = []
        for i, j in cKDTree(X).query_pairs(7 * h):
            if i // 2 == j // 2 or raw[i // 2][2] != raw[j // 2][2]: continue
            g = X[j] - X[i]; l = np.hypot(*g); f = -(T[i] @ T[j])
            along = 1. if l < .4 * h else min(T[i] @ g, -(T[j] @ g)) / l
            if f > .8 and along > .8: cand.append((l - f, i, j))
        for _, i, j in sorted(cand):
            if i not in nxt and j not in nxt: nxt[i] = j; nxt[j] = i
    out = []
    order = [k for k in range(n) if 2 * k not in nxt or 2 * k + 1 not in nxt] + list(range(n))
    for k in order:
        if k in used: continue
        e = 2 * k if 2 * k not in nxt else 2 * k + 1      # start at a free end
        chain = []; w = []
        while True:
            m = e // 2
            if m in used: break
            used.add(m); p, wi, c = raw[m]; chain.append(p if e % 2 == 0 else p[::-1]); w.append(wi)
            far = e ^ 1
            if far not in nxt: break
            e = nxt[far]
        out.append([np.vstack(chain), float(np.mean(w)), c])
    lines = []
    W, H = size
    for p, w, c in out:
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        if d[-1] < h: continue
        t = np.linspace(0, d[-1], max(2, int(round(d[-1] / h)) + 1))
        q = np.c_[np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])]
        inside = (q[:, 0] > -h) & (q[:, 0] < W + h) & (q[:, 1] > -h) & (q[:, 1] < H + h)
        cut = np.flatnonzero(np.diff(np.r_[0, inside.astype(int), 0]))
        for a, b in zip(cut[::2], cut[1::2]):
            if b - a > 2: lines.append((q[a:b], w, c))
    return lines


def _turns(lines, k):
    sym, st, own, at = [], [], [], []
    for i, (q, _, _) in enumerate(lines):
        r = q[::k]
        if len(r) < 4: continue
        a = np.unwrap(np.arctan2(*np.diff(r, axis=0).T[::-1])); t = _wrap(np.diff(a))
        sym.append(t); s = np.zeros(len(t), bool); s[0] = 1; st.append(s); own.append(np.full(len(t), i)); at.append((np.arange(len(t)) + 1) * k)
    if not sym: return np.zeros(0), np.zeros(0, bool), np.zeros(0, int), np.zeros(0, int)
    return tuple(np.concatenate(x) for x in (sym, st, own, at))


def felt(strokes, size, k=2, smooth=9):
    """[(points, local surprise in bits)] for each line: where it departs from its habits."""
    h = math.hypot(*size) / STEP; L = clean(strokes, size, h); t, s, own, at = _turns(L, k)
    b = _habit(np.searchsorted(EDGES, t), s) if len(t) else t; out = []
    for i, (q, w, _) in enumerate(L):
        m = own == i
        out.append((q, w, np.interp(np.arange(len(q)), at[m], ndi.uniform_filter1d(b[m], smooth)) if m.sum() > 1 else np.zeros(len(q))))
    return out


def passages(lines, n=24):
    """Cut every line into passages of n steps; say what each one is like."""
    F, own, A, C = [np.zeros((0, 5))], [np.zeros(0, int)], [np.zeros((0, n))], [np.zeros((0, 2))]
    for i, (q, w, _) in enumerate(lines):
        if len(q) <= n: continue
        dq = np.diff(q, axis=0); an = np.unwrap(np.arctan2(dq[:, 1], dq[:, 0])); hop = n // 2
        an = np.lib.stride_tricks.sliding_window_view(an, n)[::hop]; t = np.diff(an, axis=1); at = np.abs(t); tot = at.sum(1)
        k = np.arange(len(an)) * hop; chord = np.hypot(*(q[k + n] - q[k]).T) / n / max(1e-9, math.hypot(*dq[0]))
        F.append(np.c_[np.minimum(chord, 1.2), np.minimum(tot / 8, 1.5), np.abs(t.sum(1)) / (tot + .3),
                       np.where(at > .6, at, 0).sum(1) / (tot + .3), np.minimum(np.abs(np.diff(t, axis=1)).sum(1) / 12, 1.5)])
        own.append(np.full(len(an), i)); A.append(an - an[:, n // 2 - 4:n // 2 + 4].mean(1, keepdims=True)); C.append(q[k + n // 2])
    return tuple(np.concatenate(x) for x in (F, own, A, C))


def describe(strokes, size):
    D = math.hypot(*size); h = D / STEP; L = clean(strokes, size, h); o = dict.fromkeys(NAMES, 0.0)
    if not L: return o
    rng = np.random.default_rng(0); n = np.array([len(q) for q, _, _ in L]); tot = n.sum() / STEP
    for k in (1, 4, 16):
        t, s, own, at = _turns(L, k)
        if len(t) > 12:
            b = _habit(np.searchsorted(EDGES, t), s); o[f"surprise_{k}"] = b.mean()
            if k == 1:
                o["calm_and_fuss"] = ndi.uniform_filter1d(b, 41)[::20].std()
                o["corners"] = (np.abs(t) > .7).sum() / tot
                o["tremor"] = np.abs(np.diff(t)).mean() - np.abs(np.diff(np.abs(t))).mean()
            if k == 4:
                e = np.flatnonzero((np.abs(t) > .3) | s); g = np.diff(e); o["reach"] = np.log2(g).std() if len(g) > 3 else 0.
                m3 = ndi.uniform_filter1d(np.abs(t), 3); o["stiff"] = (m3 < .05).mean()
                sm = np.abs(ndi.uniform_filter1d(np.sign(t), 5)) > .9; o["soft"] = (sm & (m3 >= .05) & (np.abs(t) < .5)).mean()
    F, own, A, C = passages(L)
    if len(F) > 700: j = np.sort(rng.choice(len(F), 700, 0))
    else: j = np.arange(len(F))
    if len(j) > 5:
        f, w = F[j], own[j]; dd = np.sqrt(((f[:, None] - f[None]) ** 2).sum(-1)); o["kinds"] = 1 / np.exp(-dd / .25).mean()
        same = w[:, None] == w[None]; np.fill_diagonal(same, 0); off = ~np.eye(len(j), dtype=bool)
        if same.any() and dd[off].mean() > 1e-6: o["change_inside"] = min(1.5, dd[same].mean() / dd[off].mean()) if len(L) > 1 else 1.
        nx = own[2:] == own[:-2]
        if nx.any(): o["gradual"] = 1 - np.sqrt(((F[2:] - F[:-2])[nx] ** 2).sum(1)).mean() / (dd[off].mean() + 1e-6)
        a = A[j]; best = np.full(len(j), 9.)
        for s in range(0, len(j), 250):
            e = np.sqrt(np.maximum(0, (a[s:s + 250] ** 2).sum(1)[:, None] + (a ** 2).sum(1)[None] - 2 * a[s:s + 250] @ a.T) / a.shape[1])
            for r in range(len(e)):
                e[r, max(0, s + r - 2):s + r + 3] = 9
            best[s:s + 250] = e.min(1)
        plain = np.abs(a).mean(1) < .06             # two straight passages are not an echo
        if (~plain).sum() > 4:
            v = best[~plain]; hit = v < .45; o["echo"] = np.exp(-v / .3).mean(); o["echo_drift"] = v[hit].mean() if hit.any() else 0.
    o["breath"] = np.log2(np.average(n, weights=n) / STEP); o["ink"] = np.log2(tot)
    P = np.vstack([q for q, _, _ in L]); hd = np.concatenate([np.arctan2(*np.gradient(q, axis=0).T[::-1]) for q, _, _ in L])
    lid = np.repeat(np.arange(len(L)), n); pos = np.concatenate([np.arange(m) for m in n])
    j = rng.choice(len(P), min(1500, len(P)), 0); T = cKDTree(P); d, ix = T.query(P[j], k=min(40, len(P)), distance_upper_bound=8 * h)
    bad = ~np.isfinite(d); ix[bad] = 0
    far = ~bad & ((lid[ix] != lid[j][:, None]) | (np.abs(pos[ix] - pos[j][:, None]) > 14)); ang = np.abs(np.sin(hd[ix] - hd[j][:, None]))
    par = far & (ang < .3) & (d > .15 * h); has = par.any(1); o["company"] = has.mean(); o["crossings"] = (far & (ang > .5) & (d < 1.2 * h)).any(1).mean()
    if has.sum() > 10:
        g = np.where(par, d, 99).min(1)[has]; o["even_gap"] = 1 - min(1, g.std() / g.mean())
    ends = np.array([(i, e) for i, (q, _, _) in enumerate(L) for e in (0, len(q) - 1)]); X = np.array([L[i][0][e] for i, e in ends]); loose = 0
    for (i, e), x in zip(ends, X):
        near = [m for m in T.query_ball_point(x, 2.2 * h) if lid[m] != i or abs(pos[m] - e) > 8]
        loose += not near and h < x[0] < size[0] - h and h < x[1] < size[1] - h
    o["loose_ends"] = loose / tot
    # raster: one cell per step
    c = h; sh = (int(size[1] / c) + 2, int(size[0] / c) + 2); I = np.zeros(sh, np.uint8)
    for q, w, _ in L:
        r = np.vstack([q, (q[1:] + q[:-1]) / 2]); I[np.clip((r[:, 1] / c).astype(int), 0, sh[0] - 1), np.clip((r[:, 0] / c).astype(int), 0, sh[1] - 1)] = 1
    body = ndi.binary_dilation(I, np.ones((3, 3))); lb, m = ndi.label(body, np.ones((3, 3)))
    o["joined"] = np.bincount(lb[I > 0]).max() / I.sum()
    wl, m = ndi.label(I == 0); ar = np.bincount(wl.ravel())[1:]; ar = ar[ar > 3]
    o["whites"] = np.log2(1 + len(ar)); o["white_range"] = np.log2(ar).std() if len(ar) > 1 else 0.
    pad = np.pad(I, 1, constant_values=1); o["open"] = ndi.distance_transform_edt(~pad.astype(bool)).max() / STEP
    b = 20; G = np.add.reduceat(np.add.reduceat(I.astype(float), np.arange(0, sh[0], b), 0), np.arange(0, sh[1], b), 1).ravel(); G.sort()
    o["clotted"] = 1 - 2 * (np.cumsum(G) / G.sum()).mean() + 1 / len(G)
    cy, cx = np.average(np.indices(sh).reshape(2, -1), axis=1, weights=I.ravel()); o["off_centre"] = math.hypot(cx - sh[1] / 2, cy - sh[0] / 2) / STEP
    lo, hi = P.min(0), P.max(0); o["economy"] = np.prod(hi - lo + h) / D / D / tot
    B = ndi.gaussian_filter(I[int(lo[1] / c) * (lo[1] > 0):int(hi[1] / c) + 1, int(lo[0] / c) * (lo[0] > 0):int(hi[0] / c) + 1].astype(float), 3.5)
    if min(B.shape) > 3 and B.std() > 0: o["nearly_mirror"] = max(np.corrcoef(B.ravel(), M.ravel())[0, 1] for M in (B[::-1], B[:, ::-1], B[::-1, ::-1]))
    ws = np.array([w for _, w, _ in L]); o["heaviest"] = ws.max() / D * 1000; o["weight_range"] = np.log2(ws.max() / ws.min())
    return {k: float(v) for k, v in o.items()}
