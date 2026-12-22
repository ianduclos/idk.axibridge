from r11_shape_12 import *
W, H = 900, 660; M = 200; g = aff.translate(bodyno(16, 1250, 16, turn=62), 545 + M, 330 + M); nail = np.array(g.exterior.interpolate(g.exterior.project(shapely.Point(700 + M, 30 + M))).coords[0]); print(nail - M)
G, D = load([g], [tuple(nail)], W + 2 * M, H + 2 * M, nail[1] + 5.5, 2., 9.); r = np.random.default_rng(8); x0, y0, x1, y1 = g.bounds
inn = r.uniform((max(x0, M - 20), max(y0, M - 20)), (min(x1, W + M + 20), min(y1, H + M + 20)), (5200, 2)); sd = np.vstack([res(A(g.exterior.buffer(0.01).exterior.coords), 3.), inn]); sd = sd[shapely.contains(g, shapely.points(sd))]
tr = [until(p, [tuple(nail)], nail[1], 9.) for p in runs(G, sd, 1.1, 2400)]; L = A([len(p) for p in tr]); n = np.zeros((H + 2 * M, W + 2 * M), int); out = []
for k in np.argsort(-L):
    if len(tr[k]) < 9: continue
    p = res(tr[k], .4)
    if len(p) < 20: continue
    ij = np.clip((p[:, ::-1] / 1.25).astype(int), 0, A(n.shape) - 1); hit = np.flatnonzero(n[ij[:, 0], ij[:, 1]] >= 1); e = hit[0] if len(hit) else len(p)
    if e < 20: continue
    u = np.unique(ij[:e], axis=0); n[u[:, 0], u[:, 1]] += 1; out.append(dict(p=p[:e] - M, c=INK, w=.7))
out = keep(out, lambda q: (q > 0).all(1) & (q < [W, H]).all(1)); stage("q15-one-nail", out, (W, H), "One body from an old x-ray drawing, larger than the paper, one pen. All of it hangs from one point at the top; every line is the way the weight gets there. There is no outline.")
