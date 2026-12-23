from r17_free_p1 import *
import pickle
def two_weights(h=5., steps=16, it=200, la=.5):
    g = shapely.box(-20, 70, 614, 350); B = Soft(g, h)
    a1 = silk(A([(60, -160), (110, -20), (190, 90), (262, 158)], float), 30); s = along(a1) / along(a1)[-1]; up = body(a1, np.interp(s, [0, .5, .82, 1], [40, 40, 62, 46]))
    a2 = silk(A([(560, 600), (470, 470), (400, 350), (322, 268)], float), 30); s = along(a2) / along(a2)[-1]; dn = body(a2, np.interp(s, [0, .5, .8, 1], [30, 46, 78, 50]))
    bx = (-400, -500, 1100, 1000); f1 = weight(sdf(up, bx), A([(-40., -190.), (0., 0.)]), np.zeros(len(B.R), bool), B, 4.); f2 = weight(sdf(dn, bx), A([(60., 200.), (0., 0.)]), np.zeros(len(B.R), bool), B, 4.)
    ends = (B.R[:, 0] < -14) | (B.R[:, 0] > 608)
    def f(X, k):
        a, b = f1(X, k), f2(X, k); e = np.zeros_like(X); e[ends, 0] = X[ends, 0] - B.R[ends, 0]; e[ends, 1] = .15 * (X[ends, 1] - B.R[ends, 1]); return a[0] + b[0] + .5 * (e**2).sum(), a[1] + b[1] + A([1, .15]) * e
    B.solve(f, mu=1., la=la, steps=steps, it=it); return B, up, dn
if __name__ == "__main__":
    pk = Path(SC + "p2.pkl")
    if pk.exists() and "new" not in sys.argv: B = pickle.loads(pk.read_bytes())
    else: B, up, dn = two_weights(); pk.write_bytes(pickle.dumps(B)); print(up.distance(dn))
    rng = np.random.default_rng(3); S = []; cols = ["#F3A6B4", "#8CC3DC"]
    for i, v in enumerate(np.arange(70.8, 349.5, 1.5)): a, b = 34 + rng.exponential(22), 560 - rng.exponential(22); S.append(dict(p=A([(a, v), (b, v)]), w=.5, c=cols[i % 2]))
    S = B.carry(S, 2.5); P = np.vstack([q["p"] for q in S]); print(P.min(0), P.max(0))
    print(show("p2", crop(S, (12, 12, 570, 396)), T, boxes=[(250, 160, 90, 80), (60, 120, 90, 80)]))
