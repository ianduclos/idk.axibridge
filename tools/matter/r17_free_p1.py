from r17_free_soft import *
from scipy.ndimage import map_coordinates
T = "r17-free"; SC = "/private/tmp/claude-501/s/843255232581/scratchpad/"
def sdf(g, box, step=1.5):
    X, Y_ = np.meshgrid(np.arange(box[0], box[2], step), np.arange(box[1], box[3], step)); q = shapely.points(X, Y_); shapely.prepare(g); d = shapely.distance(g.boundary, q) * np.where(shapely.contains(g, q), 1, -1); gy, gx = np.gradient(d, step); return d, gx, gy, box, step
def weight(field, path, hold, B, K=3.):
    "A stiff shape (its place at the end is `field`) comes in along path (ends at 0,0) and pushes everything out of its way."
    d, gx, gy, box, st = field; s = along(path) / along(path)[-1]
    def f(X, k):
        t = A([np.interp(k, s, path[:, 0]), np.interp(k, s, path[:, 1])]); c = [(X[:, 1] - t[1] - box[1]) / st, (X[:, 0] - t[0] - box[0]) / st]; v = map_coordinates(d, c, order=1, cval=-99); G = np.zeros_like(X); m = v > 0
        G[m, 0] = K * v[m] * map_coordinates(gx, c, order=1)[m]; G[m, 1] = K * v[m] * map_coordinates(gy, c, order=1)[m]; E = K / 2 * (v[m] ** 2).sum(); e = X[hold] - B.R[hold]; G[hold] += 50 * e; return E + 25 * (e**2).sum(), G
    return f
if __name__ == "__main__":
    g = shapely.box(60, 120, 534, 385).buffer(-14).buffer(14); B = Soft(g, 4.5); print(len(B.R))
    ax = silk(A([(120, -60), (190, 60), (262, 175), (345, 232), (425, 205)], float), 30); s = along(ax) / along(ax)[-1]
    lump = body(ax, np.interp(s, [0, .3, .6, .82, 1], [16, 20, 34, 50, 40])); 
    fld = sdf(lump, (-300, -400, 900, 500)); hold = B.R[:, 1] > 380
    B.solve(weight(fld, A([(-60., -190.), (0., 0.)]), hold, B), mu=1., la=.6, steps=14, it=160)
    y = np.arange(120.5, 384, 1.05); cols = ["#F2C14E", "#F29CA3"]; S = []
    for i, v in enumerate(y): S.append(dict(p=A([(60.5, v), (533.5, v)]), w=.7, c=cols[i % 2]) if i % 9 else dict(p=A([(60.5, v), (533.5, v)]), w=.7, c="#7FA6C9"))
    S = B.carry(inside(S, g), 2.); P = np.vstack([q["p"] for q in S]); print(P.min(0), P.max(0))
    print(show("p1", crop(S, (12, 12, 570, 396)), T, boxes=[(300, 230, 90, 80), (150, 120, 90, 80)]))
