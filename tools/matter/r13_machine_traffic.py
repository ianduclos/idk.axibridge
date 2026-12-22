"""Matter r13, machine. TRAFFIC, backwards. A road map is given (every piece of line between two crossings of some drawing) and a picture. How many times must each road have been walked, 0 to `most`, for the wear to be that picture,
and what is the ONE walk, never lifting, that leaves exactly this wear? Three steps:
  1 counts  round(wanted passes) on each road
  2 parity  a walk that closes needs an even number of road ends at every crossing. Odd crossings are mended by adding or taking one pass along the cheapest tree of roads (a T-join on a minimum spanning tree)
  3 route   islands are tied on with a there-and-back road; at each crossing the ends are paired so that the walker goes as straight as possible; separate loops are then joined where they meet."""
from r13_machine_press import *
import networkx as nx
from shapely.geometry import LineString
from shapely.ops import unary_union

def roads(strokes, tidy=1.2):
    "Cut drawn lines at all their crossings. -> list of edges (node, node, points), node positions."
    g = unary_union([LineString(p).simplify(.05) for p in strokes if len(p) > 1]); g = list(getattr(g, "geoms", [g])); ends = A([[l.coords[0], l.coords[-1]] for l in g]).reshape(-1, 2)
    k = cKD(ends); root = np.arange(len(ends))
    def find(i):
        while root[i] != i: root[i] = root[root[i]]; i = root[i]
        return i
    for i, j in k.query_pairs(tidy): root[find(i)] = find(j)
    lab = A([find(i) for i in range(len(ends))]); ids, inv = np.unique(lab, return_inverse=True); pos = A([ends[inv == i].mean(0) for i in range(len(ids))]) if len(ids) < 3000 else np.c_[np.bincount(inv, ends[:, 0]), np.bincount(inv, ends[:, 1])] / np.bincount(inv)[:, None]
    E = []
    for i, l in enumerate(g):
        a, b = inv[2 * i], inv[2 * i + 1]
        if l.length < tidy: continue
        p = res(A(l.coords), .8); f = np.linspace(0, 1, len(p))[:, None]; E.append((int(a), int(b), p + (pos[a] - p[0]) * (1 - f) + (pos[b] - p[-1]) * f))
    return E, pos
from scipy.spatial import cKDTree as cKD

def walk(E, want, most=5, seed=0):
    """want: wished passes for each road (float). -> node/edge walk [(edge, forward?)], the passes used, a report."""
    n = max(max(a, b) for a, b, _ in E) + 1; L = A([len(p) for *_, p in E], float); w = np.clip(want, 0, most); c = np.clip(np.round(w), 0, most).astype(int); err = lambda x: np.abs(x - w) * L
    deg = np.zeros(n, int)
    for i, (a, b, _) in enumerate(E): deg[a] += c[i]; deg[b] += c[i]
    up, dn = err(c + 1) + 1e9 * (c + 1 > most), err(c - 1) + 1e9 * (c < 1); alt = np.where(up <= dn, 1, -1); cost = np.minimum(up, dn) - err(c); G = nx.Graph()
    for i, (a, b, _) in enumerate(E):
        if a != b and (not G.has_edge(a, b) or cost[i] < G[a][b]["weight"]): G.add_edge(a, b, weight=cost[i], e=i)
    odd = deg % 2; F = nx.minimum_spanning_tree(G)
    for comp in nx.connected_components(F):
        r = next(iter(comp)); par = {r: None}; o = [r]
        for v in o:
            for u in F[v]:
                if u not in par: par[u] = v; o.append(u)
        for v in o[:0:-1]:
            if odd[v]: e = F[v][par[v]]["e"]; c[e] += alt[e]; odd[v] ^= 1; odd[par[v]] ^= 1
    # tie the islands together, there and back
    M = nx.Graph(); M.add_nodes_from(range(n)); M.add_edges_from((a, b) for i, (a, b, _) in enumerate(E) if c[i] > 0); live = [x for x in nx.connected_components(M) if len(x) > 1 or any(c[i] > 0 and a in x for i, (a, b, _) in enumerate(E) if a == b)]; live.sort(key=len, reverse=True); main_ = max(nx.connected_components(G), key=len); lost = 0; tied = 0
    for i, (a, b, _) in enumerate(E):
        if a not in main_ and c[i]: c[i] = 0; lost += 1
    lab = np.full(n, -1); live = [x for x in live if next(iter(x)) in main_]
    for j, x in enumerate(live): lab[list(x)] = j
    Q = nx.Graph()
    for a, b, d in G.edges(data=True): Q.add_edge(a, b, weight=1e-6 if c[d["e"]] > 0 else err(2)[d["e"]] - err(0)[d["e"]] + 1e-3, e=d["e"])
    if len(live) > 1:
        T_ = nx.algorithms.approximation.steiner_tree(Q.subgraph(main_), [next(iter(x)) for x in live], weight="weight") if len(live) < 400 else nx.minimum_spanning_tree(Q.subgraph(main_))
        for a, b, d in T_.edges(data=True):
            if c[d["e"]] == 0: c[d["e"]] = 2; tied += 1
    # ends at each node, one per pass
    at = [[] for _ in range(n)]; S = []
    for i, (a, b, p) in enumerate(E):
        ha, hb = p[min(3, len(p) - 1)] - p[0], p[max(-4, -len(p))] - p[-1]
        for j in range(c[i]): s = len(S); S.append((i, j)); at[a].append((s, 0, ha / max(1e-9, np.hypot(*ha)))); at[b].append((s, 1, hb / max(1e-9, np.hypot(*hb))))
    mate = {}; r = np.random.default_rng(seed)
    for v in range(n):
        l = at[v]; m = len(l)
        if not m: continue
        D = A([x[2] for x in l]); K = D @ D.T + r.random((m, m)) * .02; K += 3 * A([[S[x[0]][0] == S[y[0]][0] for y in l] for x in l]); K = (K + K.T) / 2; left = np.ones(m, bool)
        for f in np.argsort(K + np.triu(np.full((m, m), 0.)), axis=None):
            i, j = divmod(int(f), m)
            if i != j and left[i] and left[j]: left[i] = left[j] = False; mate[l[i][:2]] = l[j][:2]; mate[l[j][:2]] = l[i][:2]
    def loops():
        lab = np.full(len(S), -1); k = 0
        for s in range(len(S)):
            if lab[s] >= 0: continue
            x = (s, 0)
            while lab[x[0]] < 0: lab[x[0]] = k; x = mate[(x[0], 1 - x[1])]
            k += 1
        return lab, k
    lab, k = loops(); first = k; root = list(range(k))
    def find(i):
        while root[i] != i: root[i] = root[root[i]]; i = root[i]
        return i
    for v in range(n):
        for x in at[v]:
            x = x[:2]
            for y in at[v]:
                y = y[:2]
                if find(lab[x[0]]) != find(lab[y[0]]): mx, my = mate[x], mate[y]; mate[x] = y; mate[y] = x; mate[mx] = my; mate[my] = mx; root[find(lab[x[0]])] = find(lab[y[0]])
    lab, k2 = loops(); out = []; x = (0, 0)
    for _ in range(len(S)): out.append((S[x[0]][0], S[x[0]][1], x[1] == 0)); x = mate[(x[0], 1 - x[1])]
    e = (np.abs(c - w) * L).sum() / max(1e-9, (w * L).sum()); e0 = (np.abs(np.clip(np.round(w), 0, most) - w) * L).sum() / max(1e-9, (w * L).sum())
    print(f"walk: {len(E)} roads, {n} crossings, {len(S)} passes; error {e:.1%} of the ink (rounding alone {e0:.1%}); {tied} roads added to reach islands, {lost} out of reach; {first} loops joined into {k2}; every pass walked once: {len(set(o[:2] for o in out)) == len(S)}", flush=True); return out, c

def route(E, out, c, w, spread=.8, round_=1.5, sway=0.):
    "The walk as one drawn line. Passes over one road lie side by side, `spread` pen widths apart; corners are rounded by round_ mm."
    P = []
    for e, j, fwd in out:
        p = E[e][2]; t = np.gradient(p, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; f = np.minimum(1, np.minimum(np.arange(len(p)), np.arange(len(p))[::-1]) / 5.); q = p + np.c_[-t[:, 1], t[:, 0]] * ((j - (c[e] - 1) / 2) * spread * w * f)[:, None]; P.append(q if fwd else q[::-1])
    q = np.vstack(P); return res(np.c_[nd.gaussian_filter1d(q[:, 0], round_ / .8), nd.gaussian_filter1d(q[:, 1], round_ / .8)], .6)
