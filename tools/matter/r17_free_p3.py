from r17_free_p1 import *
import pickle
def limb(pts, rs, s=30): a = silk(A(pts, float), s); t = along(a) / along(a)[-1]; return body(a, gaussian_filter1d(np.interp(t, *rs), 25))
def pressed(g, limbs, ends, h=5., steps=18, it=200, la=.7, mu=1., name="p3"):
    "limbs: (shape at its end place, path in). ends(R) -> mask loosely kept."
    B = Soft(g, h); bx = (-500, -600, 1200, 1100); no = np.zeros(len(B.R), bool); F = [weight(sdf(l, bx, 1.25), A(p, float), no, B, 4.) for l, p in limbs]; e_ = ends(B.R)
    def f(X, k):
        E = 0.; G = np.zeros_like(X)
        for q in F: a, b = q(X, k); E += a; G += b
        d = np.zeros_like(X); d[e_] = X[e_] - B.R[e_]; w = A([1, .15]); return E + .5 * (w * d**2).sum(), G + w * d
    B.solve(f, mu=mu, la=la, steps=steps, it=it); return B
def relieve(S, limit=4, cell=.2, step=.15, order=None):
    "Lift the pen where the paper already has `limit` passes: walk every stroke, count, cut. Keeps runs over 3 mm."
    N = np.zeros((int(600 / cell) + 4, int(600 / cell) + 4), np.int16); out = []
    for q in S:
        p = res(q["p"], step); r = max(0, int(round(q["w"] / cell / 2 - .3))); ij = (p / cell).astype(int); full = N[ij[:, 0], ij[:, 1]] >= limit; on = gaussian_filter1d((~full).astype(float), 8) > .5
        for t in np.split(np.arange(len(p)), np.where(np.diff(on.astype(int)))[0] + 1):
            if on[t[0]] and len(t) * step > 3:
                out.append({**q, "p": p[t]}); c = np.unique(ij[t], axis=0)
                m = np.unique((c[:, None, :] + np.stack(np.meshgrid(range(-r, r + 1), range(-r, r + 1)), -1).reshape(-1, 2)[None]).reshape(-1, 2), axis=0); N[m[:, 0], m[:, 1]] += 1
    return out
def rowed(B, y0, y1, pitch, a, b, fray, cols, rng, w=.5): return B.carry([dict(p=A([(a + rng.exponential(fray), v), (b - rng.exponential(fray), v)]), w=w, c=cols[i % len(cols)]) for i, v in enumerate(np.arange(y0 + .8, y1 - .4, pitch))], 2.5)
if __name__ == "__main__":
    up = limb([(-40, -150), (60, -40), (190, 60), (300, 128)], ([0, .4, .8, 1], [70, 80, 112, 80])); dn = limb([(470, 640), (452, 480), (438, 360), (398, 262)], ([0, .5, .85, 1], [15, 17, 24, 17]))
    print(up.distance(dn)); g = shapely.box(-40, 60, 640, 380); pk = Path(SC + "p3.pkl")
    if pk.exists() and "new" not in sys.argv: B = pickle.loads(pk.read_bytes())
    else: B = pressed(g, [(up, [(-120, -260), (0, 0)]), (dn, [(20, 260), (0, 0)])], lambda R: (R[:, 0] < -34) | (R[:, 0] > 634)); pk.write_bytes(pickle.dumps(B))
    rng = np.random.default_rng(3); S = relieve(rowed(B, 60, 380, 1.45, 20, 572, 26, ["#F3A6B4", "#8CC3DC"], rng)); P = np.vstack([q["p"] for q in S]); print(P.min(0), P.max(0))
    print(show("p3", crop(S, (12, 12, 570, 396)), T, boxes=[(330, 190, 90, 80), (300, 280, 90, 80)]))
