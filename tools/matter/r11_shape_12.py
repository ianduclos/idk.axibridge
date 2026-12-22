from r11_shape_8 import *
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
def load(gs, contacts, W, H, floor, c=2., r=5.):
    "Every bit of the bodies weighs the same, and its weight can only leave through the places where they touch. -> Grid of the potential; flows run down it"
    D = np.any([mask(g, W, H, c) for g in gs], 0); yy, xx = np.indices(D.shape); X = xx * c + 1; Y = yy * c + 1; sink = np.zeros_like(D)
    for x, y in contacts:
        k = np.hypot(X - x, Y - y) < r; D |= k & (Y < floor)
        if abs(y - floor) < 6: sink |= k & (Y < floor)
    lab, n = nd.label(D); good = np.unique(lab[sink]); D &= np.isin(lab, good[good > 0]); sink &= D; idx = -np.ones(D.shape, int); idx[D] = np.arange(D.sum()); R, C, V = [], [], []; n = D.sum(); dg = np.zeros(n)
    for a, b in ((idx[1:], idx[:-1]), (idx[:, 1:], idx[:, :-1])): m = (a >= 0) & (b >= 0); a, b = a[m], b[m]; R += [a, b]; C += [b, a]; V += [-np.ones(len(a))] * 2; np.add.at(dg, a, 1); np.add.at(dg, b, 1)
    dg[idx[sink]] += 50; R.append(np.arange(n)); C.append(np.arange(n)); V.append(dg); u = spsolve(coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), (n, n)).tocsc(), np.ones(n))
    f = np.zeros(D.shape); f[D] = u; i = nd.distance_transform_edt(~D, return_distances=False, return_indices=True); return Grid(np.sqrt(f[tuple(i)]), W, H), D
def runs(G, seeds, step=.8, n=2600):
    z = seeds.copy(); tr = [z.copy()]
    for _ in range(n): v = -G.slope(z); m = np.hypot(*v.T); z = z + np.where(m[:, None] > 1e-7, v / np.maximum(m, 1e-9)[:, None], 0) * step; tr.append(z.copy())
    return np.array(tr).transpose(1, 0, 2)
def until(p, contacts, floor, c=3.):
    f = [q for q in contacts if abs(q[1] - floor) < 6]; k = np.flatnonzero(cKDTree(f).query(p)[0] < c); return p[:k[0]] if len(k) else p
if __name__ == "__main__":
    W, H, F = 860, 860, 815; c = 2.; occ = np.zeros((H // 2, W // 2), bool); gs, ct = [], []
    for i, z, a, x in ((24, 560, 180, 350), (19, 560, 60, 570)): g, k, ok = settle(aff.translate(bodyno(i, z, 16, turn=a), x, -100), occ, W, H, F); print(i, ok, g.bounds); occ |= mask(g, W, H); gs.append(g); ct += [tuple(q) for q in k]
    G, D = load(gs, ct, W, H, F); r = np.random.default_rng(3); out = []
    for g, col, w in ((gs[1], RED, .7), (gs[0], INK, .7)):
        x0, y0, x1, y1 = g.bounds; e = res(A(g.exterior.coords), 2.2); inn = r.uniform((x0, y0), (x1, y1), (5000, 2)); sd = np.vstack([e, inn]); sd = sd[shapely.contains(g.buffer(-1.2), shapely.points(sd))] if 0 else np.vstack([res(A(g.buffer(-1.2).exterior.coords), 2.2) if g.buffer(-1.2).geom_type == "Polygon" else e, inn[shapely.contains(g, shapely.points(inn))]])
        tr = [until(p, ct, F) for p in runs(G, sd)]; L = A([np.hypot(*np.diff(p, axis=0).T).sum() if len(p) > 2 else 0 for p in tr]); o = np.argsort(-L); tr = [tr[k] for k in o if L[k] > 6]
        n = np.zeros((H, W), int)                                                 # long ways first; a way ends where another runs
        for p in tr:
            p = res(p, .4); ij = np.clip((p[:, ::-1] / 1.05).astype(int), 0, A(n.shape) - 1); hit = np.flatnonzero(n[ij[:, 0], ij[:, 1]] >= 1); k = hit[0] if len(hit) else len(p)
            if k * .4 < 5: continue
            u = np.unique(ij[:k], axis=0); n[u[:, 0], u[:, 1]] += 1; out.append(dict(p=p[:k], c=col, w=w))
    B = unary_union(gs).buffer(2.5)
    for x in np.arange(12, W - 10, 3.6):
        l = LineString([(x, 0), (x, F)]).intersection(B); y = l.bounds[1] if not l.is_empty else F
        if y > 3: out.append(dict(p=A([[x, 0], [x, y]]), c=BLUE, w=.5))
    out = cut(out, sbox(0, 0, W, H))
    stage("q12-who-holds-whom", out, (W, H), "Two shapes, really balanced: the upper one toppled until its weight stood over a knob of the lower. Inside them every line is the way the weight goes to the places where they touch, the red weight on through the black body to the floor. Blue falls straight and stops on what it meets.")
