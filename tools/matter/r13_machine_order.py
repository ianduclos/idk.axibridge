"""Matter r13, machine. ORDER: the lines are given, all of them, whole, edge to edge. The only thing left to decide is which goes down first.
With opaque ink the last pen over a place owns it. Given a wanted picture (a score for every colour at every place), find the order (and, if asked, the colour of each line) that comes nearest.
Each step takes one line out and puts it back at its best place in the queue: exact for that line, because only the top line of the others matters. Repeat until no line wants to move.
With rows and columns only this is the minimum feedback arc set of a two-sided tournament, which is hard in general: the picture is what an order can afford, not what was asked."""
from r13_machine_press import *

def cover(strokes, W, H, k=1.):
    "Which strokes lie over which cell (k cells per mm). Two index lists: by stroke and by cell."
    nx, ny = int(W * k), int(H * k); S, C = [], []
    for i, s in enumerate(strokes):
        q = res(s["p"], .5 / k) * k; r = max(.51, s["w"] * k / 2); m = int(np.ceil(r)); o = A([(a, b) for a in range(-m, m + 1) for b in range(-m, m + 1) if a * a + b * b <= r * r + .01] or [(0, 0)])
        c = (np.floor(q)[:, None] + o[None]).reshape(-1, 2).astype(int); c = c[(c[:, 0] >= 0) & (c[:, 1] >= 0) & (c[:, 0] < nx) & (c[:, 1] < ny)]; f = np.unique(c[:, 1] * nx + c[:, 0]); S.append(np.full(len(f), i)); C.append(f)
    S, C = np.concatenate(S), np.concatenate(C); a = np.r_[0, np.cumsum(np.bincount(S, minlength=len(strokes)))]; o = np.argsort(C, kind="stable"); b = np.r_[0, np.cumsum(np.bincount(C, minlength=nx * ny))]
    return a.astype(np.int64), C.astype(np.int64), b.astype(np.int64), S[o].astype(np.int64), (ny, nx)

@nb.njit(cache=True)
def _sweep(perm, rank, col, a, C, b, S, score, free):
    n = len(rank); gain = 0.; K = score.shape[1]
    for s in perm:
        m = a[s + 1] - a[s]
        if m == 0: continue
        r1 = np.empty(m); base = np.empty(m)
        for j in range(m):
            c = C[a[s] + j]; best = -1e18; w = -1
            for t in S[b[c]:b[c + 1]]:
                if t != s and rank[t] > best: best = rank[t]; w = t
            r1[j] = best; base[j] = 0. if w < 0 else score[c, col[w]]
        o = np.argsort(r1); now = 0.
        for j in range(m):
            if rank[s] > r1[j]: now += score[C[a[s] + j], col[s]] - base[j]
        top = -1e18; tr = rank[s]; tk = col[s]
        for k in range(K):
            if not free and k != col[s]: continue
            run_ = 0.; j = 0
            while j < m:
                r = r1[o[j]]
                while j < m and r1[o[j]] == r: run_ += score[C[a[s] + o[j]], k] - base[o[j]]; j += 1
                if run_ > top + 1e-9: top = run_; hi = r1[o[j]] if j < m else r + 2.; lo = r if r > -1e17 else hi - 2.; tr = (lo + hi) / 2; tk = k
        # below everything: worth nothing, but allowed
        if top < 0.: top = 0.; tr = r1[o[0]] - 1. if r1[o[0]] > -1e17 else rank[s]; tk = col[s]
        if top > now + 1e-7: rank[s] = tr; col[s] = tk; gain += top - now
    return gain

def order(strokes, score, W, H, k=1., colours=None, free=False, seed=0, sweeps=60, start=None, tries=1):
    """score(xy) -> (n, K) worth of each colour at a place. strokes carry 'col', an index into colours. Returns strokes in drawing order, the value, and the picture it makes."""
    a, C, b, S, (ny, nx) = cover(strokes, W, H, k); Y, X = np.mgrid[:ny, :nx]; sc = score(np.c_[(X.ravel() + .5) / k, (Y.ravel() + .5) / k]).astype(float); best = None
    for t in range(tries):
        r = np.random.default_rng(seed + t); rank = (r.permutation(len(strokes)) if start is None or t else A(start)).astype(float); col = A([s["col"] for s in strokes], np.int64)
        for i in range(sweeps):
            g = _sweep(r.permutation(len(strokes)), rank, col, a, C, b, S, sc, free); rank = np.argsort(np.argsort(rank)).astype(float)
            if g < 1e-6: break
        top = np.full(ny * nx, -1); rr = np.full(ny * nx, -1.)
        for s in np.argsort(rank): top[C[a[s]:a[s + 1]]] = s
        v = sc[np.arange(ny * nx)[top >= 0], col[top[top >= 0]]].sum()
        if best is None or v > best[1]: best = (np.argsort(rank), v, col.copy(), top.reshape(ny, nx), i + 1)
    o, v, col, top, i = best; most = sc[top.ravel() >= 0].max(1).sum(); shown = np.unique(top[top >= 0]); print(f"order: {len(strokes)} lines, {v / most:.1%} of what was asked, after {i} sweeps; {len(strokes) - len(shown)} lines buried", flush=True)
    return [{**strokes[j], "col": int(col[j]), "id": int(j)} for j in o], v / most, top

@nb.njit(cache=True)
def _turns(perm, at, bc, a, C, b, S, score):
    "One round of moving each line to its best turn. bc: colour of each turn. at: which turn each line is in."
    gain = 0.; N = len(bc)
    for s in perm:
        m = a[s + 1] - a[s]
        if m == 0: continue
        val = np.zeros(N + 1)
        for j in range(m):
            c = C[a[s] + j]; best = -1
            for t in S[b[c]:b[c + 1]]:
                if t != s and at[t] > best: best = at[t]
            base = 0. if best < 0 else score[c, bc[best]]
            for k in range(max(0, best), N): val[k] += score[c, bc[k]] - base
        k = 0
        for j in range(1, N):
            if val[j] > val[k] + 1e-9: k = j
        if val[k] > val[at[s]] + 1e-7: gain += val[k] - val[at[s]]; at[s] = k
    return gain

@nb.njit(cache=True)
def _both(perm, at, bc, a, C, b, S, front, back):
    "As _turns, but the first line laid counts as much as the last: the sheet is clear and will be seen from behind too."
    gain = 0.; N = len(bc)
    for s in perm:
        m = a[s + 1] - a[s]
        if m == 0: continue
        val = np.zeros(N)
        for j in range(m):
            c = C[a[s] + j]; hi = -1; lo = N
            for t in S[b[c]:b[c + 1]]:
                if t != s:
                    if at[t] > hi: hi = at[t]
                    if at[t] < lo: lo = at[t]
            f0 = 0. if hi < 0 else front[c, bc[hi]]; b0 = 0. if hi < 0 else back[c, bc[lo]]
            for k in range(N):
                if k >= hi: val[k] += front[c, bc[k]] - f0
                if k <= lo: val[k] += back[c, bc[k]] - b0
        k = np.argmax(val)
        if val[k] > val[at[s]] + 1e-7: gain += val[k] - val[at[s]]; at[s] = k
    return gain

def two_sides(strokes, front, back, W, H, colours, k=1., seed=0, tries=4):
    "One queue on clear film, two pictures: what the last pens leave on the front, what the first pens leave on the back (asked for in front coordinates; mirror it to look at it)."
    a, C, b, S, (ny, nx) = cover(strokes, W, H, k); Y, X = np.mgrid[:ny, :nx]; q = np.c_[(X.ravel() + .5) / k, (Y.ravel() + .5) / k]; F, G = front(q).astype(float), back(q).astype(float); bc = A(colours, np.int64); best = None
    for t in range(tries):
        r = np.random.default_rng(seed + t); at = r.integers(0, len(bc), len(strokes))
        for i in range(80):
            if _both(r.permutation(len(strokes)), at, bc, a, C, b, S, F, G) < 1e-6: break
        hi, lo = np.full(ny * nx, -1), np.full(ny * nx, -1)
        for s in np.argsort(at): hi[C[a[s]:a[s + 1]]] = at[s]
        for s in np.argsort(-at): lo[C[a[s]:a[s + 1]]] = at[s]
        on = np.flatnonzero(hi >= 0); v = F[on, bc[hi[on]]].sum() / F[on].max(1).sum(), G[on, bc[lo[on]]].sum() / G[on].max(1).sum()
        if best is None or sum(v) > sum(best[0]): best = (v, at.copy())
    v, at = best; print(f"two sides: front {v[0]:.1%}, back {v[1]:.1%} of what was asked; lines per turn {np.bincount(at, minlength=len(bc)).tolist()}", flush=True); return [{**strokes[j], "col": int(bc[at[j]]), "turn": int(at[j])} for j in np.argsort(at, kind="stable")], v

def turns(strokes, score, W, H, colours, k=1., seed=0, tries=4, own=None):
    """ORDER for a person who has to change the pens. The pens come in a fixed list of turns, each one colour (colours: index per turn); every line is drawn once, in whichever turn suits it best, and takes that pen's colour.
    Returns strokes in drawing order with 'col' and 'turn', the value, the picture of turns."""
    a, C, b, S, (ny, nx) = cover(strokes, W, H, k); Y, X = np.mgrid[:ny, :nx]; sc = score(np.c_[(X.ravel() + .5) / k, (Y.ravel() + .5) / k]).astype(float); bc = A(colours, np.int64); best = None
    for t in range(tries):
        r = np.random.default_rng(seed + t); at = r.integers(0, len(bc), len(strokes))
        for i in range(80):
            if _turns(r.permutation(len(strokes)), at, bc, a, C, b, S, sc) < 1e-6: break
        top = np.full(ny * nx, -1)
        for s in np.argsort(at): top[C[a[s]:a[s + 1]]] = at[s]
        on = top >= 0; v = sc[np.flatnonzero(on), bc[top[on]]].sum() / sc[on].max(1).sum()
        if best is None or v > best[0]: best = (v, at.copy(), top.reshape(ny, nx), i + 1)
    v, at, top, i = best; print(f"turns: {len(strokes)} lines in {len(bc)} pen turns, {v:.1%} of what was asked, {i} rounds; lines per turn {np.bincount(at, minlength=len(bc)).tolist()}", flush=True)
    return [{**strokes[j], "col": int(bc[at[j]]), "turn": int(at[j]), "id": int(j)} for j in np.argsort(at, kind="stable")], v, top

def bare(S, W, H, k=.5, least=.08):
    "Leave out lines that would end up (almost) entirely under others: wasted paint. S in drawing order. Says how deep the paint lies before and after."
    deep = lambda s: (lambda b: (int(np.diff(b).max()), round(float(np.percentile(np.diff(b)[np.diff(b) > 0], 95)), 1)))(cover(s, W, H, k)[2]); d0 = deep(S); n = len(S)
    while True:
        a, C, b, _, (ny, nx) = cover(S, W, H, k); top = np.full(nx * ny, -1)
        for s in range(len(S)): top[C[a[s]:a[s + 1]]] = s
        vis = np.bincount(top[top >= 0], minlength=len(S)) / np.maximum(1, np.diff(a)); bad = np.flatnonzero(vis < least)
        if not len(bad): break
        bad = set(bad[np.argsort(vis[bad])][:max(1, len(bad) // 2)].tolist()); S = [s for i, s in enumerate(S) if i not in bad]
    print(f"bare: {n} lines -> {len(S)}; deepest paint {d0[0]} -> {deep(S)[0]} passes, 95 % of the sheet under {d0[1]} -> {deep(S)[1]}", flush=True); return S

def lifted(S, W, H, k=.5, deep=3, most=9.):
    """The pen lifts where its line will end up under `deep` or more later lines: the picture stays, the paper lives. S in drawing order. Pieces shorter than `most` mm between two lifts are not worth lowering the pen for unless seen."""
    a, C, b, L, (ny, nx) = cover(S, W, H, k); above = np.zeros(nx * ny, int); o = [None] * len(S); d0 = np.diff(b)
    for s in range(len(S) - 1, -1, -1):
        c = C[a[s]:a[s + 1]]; need = np.zeros(nx * ny, bool); need[c] = above[c] < deep; p = res(S[s]["p"], .8); q = np.clip((p * k).astype(int), 0, [nx - 1, ny - 1]); on = nd.maximum_filter(need.reshape(ny, nx), 3)[q[:, 1], q[:, 0]] & (np.arange(len(p)) >= 0); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); o[s] = [{**S[s], "p": p[x:y]} for x, y in zip(e[::2], e[1::2]) if y - x > 2]
        for z in o[s]: ii = cover([z], W, H, k)[1]; above[ii] += 1
    R = [z for l in o for z in l]; d1 = np.diff(cover(R, W, H, k)[2]); print(f"lifted: {len(S)} lines in {len(R)} pieces; deepest paint {d0.max()} -> {d1.max()}, 95 % of the sheet under {np.percentile(d0[d0 > 0], 95):.0f} -> {np.percentile(d1[d1 > 0], 95):.0f}", flush=True); return R

def check():
    import itertools
    r = np.random.default_rng(1); bad = 0
    for t in range(12):
        L = [dict(p=[[0, y + .5], [4, y + .5]], w=.9, col=0) for y in range(4)] + [dict(p=[[x + .5, 0], [x + .5, 4]], w=.9, col=1) for x in range(4)]; z = r.integers(0, 2, (4, 4)); sc = lambda q: np.eye(2)[z[q[:, 1].astype(int), q[:, 0].astype(int)]]
        _, v, _ = order(L, sc, 4, 4, tries=12); best = 0
        for p in itertools.permutations(range(8)): R = np.argsort(p); best = max(best, sum((R[4 + x] > R[y]) == z[y, x] for y in range(4) for x in range(4)))
        bad += abs(v * 16 - best) > 1e-6
    print("worse than the best of all 40320 orders:", bad, "of 12")
    n = 60; ry, cx = r.random(n), r.random(n); L = [dict(p=[[0, y + .5], [n, y + .5]], w=.9, col=0) for y in range(n)] + [dict(p=[[x + .5, 0], [x + .5, n]], w=.9, col=1) for x in range(n)]
    order(L, lambda q: np.eye(2)[(cx[q[:, 0].astype(int)] > ry[q[:, 1].astype(int)]).astype(int)], n, n); print("a picture made by a hidden order must come back at 100 %")
if __name__ == "__main__" and "check" in sys.argv: check()
