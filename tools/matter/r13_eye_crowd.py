"""Crowding. Away from where you look, the eye keeps WHAT is there and loses WHERE it is: features are pooled over patches about half as wide as
their distance from the gaze (Freeman and Simoncelli 2011: 0.46). Here that is done to lines. A drawing is cut along the patches; inside each patch the pieces
change places (angles stay as they were); then loose ends are joined again to whichever end nearby points the right way. The hand believes what the eye tells it."""
from r13_eye_lens import *
def patches(q, g, scale=.46, clear=30., seed=0):
    "Patch number for each place: rings growing with distance, staggered sectors. 0 = inside `clear`, seen as it is."
    v = q - A(g); r = np.hypot(*v.T); k = np.log((1 + scale / 2) / (1 - scale / 2)); i = np.floor(np.log(np.maximum(r, 1e-6) / clear) / k).astype(int); n = max(4, int(round(2 * np.pi / scale * .85))); j = np.floor((np.arctan2(v[:, 1], v[:, 0]) / (2 * np.pi) + .5 * (i % 2) / n + seed * .37) % 1 * n).astype(int); return np.where(r < clear, 0, 1 + np.clip(i, 0, 60) * n + j)
def cut(strokes, lab, longest=None, seed=0):
    r = np.random.default_rng(seed); o = []
    for p in strokes:
        p = res(p, .5); l = lab(p); e = np.r_[0, np.flatnonzero(np.diff(l)) + 1, len(p)]
        for a, b in zip(e[:-1], e[1:]):
            if b - a < 5: continue
            if l[a] and longest:
                m = max(1, int(np.ceil((b - a) * .5 / longest(p[a:b].mean(0))))); c = np.linspace(a, b, m + 1).astype(int)
                for x, y in zip(c[:-1], c[1:]):
                    if y - x > 4: o.append((int(l[a]), p[x:y]))
            else: o.append((int(l[a]), p[a:b]))
    return o
def shuffle(pieces, seed=0, loose=1.):
    "In each patch the middles of the pieces are dealt out again, with a little play."
    r = np.random.default_rng(seed); o = []; by = {}
    for l, p in pieces: by.setdefault(l, []).append(p)
    for l, ps in by.items():
        if l == 0: o += ps; continue
        m = A([(p[0] + p[-1]) / 2 if len(ps) > 1 else p.mean(0) for p in ps]); c = m.mean(0); s = m.std(0).mean() + 1e-6; k = r.permutation(len(ps))
        for p, a, b in zip(ps, m, m[k]): o.append(p - a + b + loose * r.normal(0, .25, 2) * (s if len(ps) > 1 else 8.))
    return o
def rejoin(ps, reach, fit=.25, seed=0):
    """Join ends. reach(xy): how far an end may look. Cheapest pairs first: distance, and how badly the directions fit. A join is one smooth curve."""
    E = A([e for p in ps for e in (p[0], p[-1])]); D = A([d / max(1e-9, np.hypot(*d)) for p in ps for d in (p[0] - p[min(4, len(p) - 1)], p[-1] - p[-min(5, len(p))])]); R = reach(E); t = cKDTree(E); C = []
    for i, nb_ in enumerate(t.query_ball_point(E, R)):
        for j in nb_:
            if j <= i or j == i ^ 1 and len(ps[i // 2]) < 60: continue
            v = E[j] - E[i]; L = np.hypot(*v); u = v / max(L, 1e-9); bad = 0. if L < .8 else (2 - D[i] @ u + D[j] @ u) / 2; bad += (1 + D[i] @ D[j]) / 2
            if bad < 1.3: C.append((L / R[i] * (1 - fit) + fit * bad * 2, i, j))
    C.sort(); mate = {}; 
    for c, i, j in C:
        if i not in mate and j not in mate: mate[i] = j; mate[j] = i
    used = np.zeros(len(ps), bool); o = []
    def chain(e):
        q = []
        while True:
            k = e // 2
            if used[k]: return q
            used[k] = True; p = ps[k] if e % 2 == 0 else ps[k][::-1]; q.append(p); x = e ^ 1
            if x not in mate: return q
            f = mate[x]; L = np.hypot(*(E[f] - E[x])); 
            if L > .6 and not used[f // 2]: s = np.linspace(0, 1, max(3, int(L / .5)))[1:-1, None]; q.append((2 * s ** 3 - 3 * s ** 2 + 1) * E[x] + (s ** 3 - 2 * s ** 2 + s) * D[x] * L + (3 * s ** 2 - 2 * s ** 3) * E[f] - (s ** 3 - s ** 2) * D[f] * L)
            e = f
    for e in [i for i in range(2 * len(ps)) if i not in mate] + list(range(2 * len(ps))):
        if not used[e // 2]:
            q = chain(e)
            if q: o.append(np.vstack(q))
    return o
def crowded(strokes, g, scale=.46, clear=30., seed=0, loose=1., fit=.25, look=.35):
    d = lambda q: np.hypot(*(np.atleast_2d(q) - A(g)).T); ps = cut(strokes, lambda q: patches(q, g, scale, clear, seed), lambda m: max(8., .55 * scale * d(m)[0]), seed)
    return [np.c_[nd.gaussian_filter1d(p[:, 0], 1.2), nd.gaussian_filter1d(p[:, 1], 1.2)] for p in rejoin(shuffle(ps, seed, loose), lambda q: np.maximum(2., look * scale * d(q)), fit) if len(p) > 6]
def stats(strokes, size, g, scale=.46, clear=30.):
    "How much line of each angle lies in each patch, and in each 6 mm square: what crowded sight keeps, and what it loses."
    a, b = {}, {}
    m = np.vstack([(p[1:] + p[:-1]) / 2 for p in strokes]); v = np.vstack([np.diff(p, axis=0) for p in strokes]); L = np.hypot(*v.T); f = ((np.arctan2(v[:, 1], v[:, 0]) % np.pi) / np.pi * 6).astype(int) % 6
    P = np.zeros((900, 6)); np.add.at(P, (np.minimum(patches(m, g, scale, clear), 899), f), L); i = np.clip((m / 6).astype(int), 0, 199); Q = np.zeros((200, 200, 6)); np.add.at(Q, (i[:, 1], i[:, 0], f), L); return P.ravel(), Q.ravel()
