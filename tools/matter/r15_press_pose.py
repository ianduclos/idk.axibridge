"""Press (round 15), probe b: a drawing as a robot's walk (pose graph, SE(2), Gauss-Newton, sparse).

  Walk(paths)              every point of every path is a pose (x, y, heading). Steps along a path are measured from the drawing itself.
  W.near(r, every)         true recognitions: poses on other passes that lie within r of each other and know their relative position
  W.belief(i, j, ...)      a false one: pose j is where pose i is (offset, turn; heading optional)
  W.solve(kernel=...)      least squares. kernel=c lets a recognition go (Geman-McClure, weight c2/(c2+e2)) when it disagrees by much more than c mm
"""
from r15_press_flat import *
wrap = lambda a: (a + np.pi) % (2 * np.pi) - np.pi
class Walk:
    def __init__(s, paths, step=3.):
        s.paths = []; X = []; n = 0
        for p in paths: p = even_steps(A(p, float), step); s.paths.append(np.arange(n, n + len(p))); n += len(p); d = np.gradient(p, axis=0); X.append(np.c_[p, np.unwrap(np.arctan2(d[:, 1], d[:, 0]))])
        s.X0 = np.vstack(X); s.X = s.X0.copy(); i = np.concatenate([q[:-1] for q in s.paths]); s.E = [(i, i + 1, *s.rel(i, i + 1), np.ones(len(i)) * 1., np.ones(len(i)) * 60., np.zeros(len(i), int))]; s.pins = [0]
    def rel(s, i, j, X=None): X = s.X0 if X is None else X; d = X[j, :2] - X[i, :2]; c, t = np.cos(X[i, 2]), np.sin(X[i, 2]); return np.c_[c * d[:, 0] + t * d[:, 1], -t * d[:, 0] + c * d[:, 1]], wrap(X[j, 2] - X[i, 2])
    def stiff(s, move=None, turn=None):
        "Weights of the steps, one number or one per step: how sure the robot is of its distances, and of its turns."
        i, j, z, a, w, q, k = s.E[0]; s.E[0] = (i, j, z, a, w if move is None else np.broadcast_to(move, w.shape).astype(float), q if turn is None else np.broadcast_to(turn, q.shape).astype(float), k)
    def near(s, r, w=.3, q=5., gap=20, each=1):
        t = cKDTree(s.X0[:, :2]); P = t.query_pairs(r, output_type="ndarray"); P = P[(np.abs(P[:, 0] - P[:, 1]) > gap)][::each]; i, j = P.T; o = np.ones(len(i)); s.E.append((i, j, *s.rel(i, j), w * o, q * o, np.ones(len(i), int))); return P
    def at(s, x, y): return int(np.argmin(np.hypot(*(s.X0[:, :2] - [x, y]).T)))
    def belief(s, i, j, w=50., q=0., off=(0, 0), turn=0., patch=0):
        "patch: how many poses before and after also take part, each with its counterpart."
        n = np.arange(-patch, patch + 1); o = np.ones(len(n)); s.E.append((i + n, j + n, np.tile(A(off, float), (len(n), 1)), np.radians(turn) * o, w * o, q * o, np.full(len(n), 2)))
    def solve(s, kernel=None, rounds=12, kinds=(1,), say=True, damp=1e-6, limit=None, anneal=None):
        n = len(s.X); I, J, Z, Th, w, q, kind = (np.concatenate([e[k] for e in s.E]) for k in range(7)); X = s.X; s.kept = np.ones(len(I)); soft = np.isin(kind, kinds)
        for r in range(rounds):
            c, t = np.cos(X[I, 2]), np.sin(X[I, 2]); d = X[J, :2] - X[I, :2]; R = np.stack([np.stack([c, t], -1), np.stack([-t, c], -1)], 1); e = np.einsum("nab,nb->na", R, d) - Z; et = wrap(X[J, 2] - X[I, 2] - Th)
            if kernel:
                kk = kernel if not anneal else kernel * max(1, anneal * .6 ** r); s.kept = np.where(soft, (kk ** 2 / (kk ** 2 + (e ** 2).sum(1))) ** 2, 1)
            W, Q = w * s.kept, q * s.kept; dR = np.stack([-t * d[:, 0] + c * d[:, 1], -c * d[:, 0] - t * d[:, 1]], -1); m = len(I); k = np.arange(m)
            row, col, val = [], [], []; sw, sq = np.sqrt(W), np.sqrt(Q)
            for a in (0, 1):
                for b in (0, 1): row += [3 * k + a] * 2; col += [3 * I + b, 3 * J + b]; val += [-R[:, a, b] * sw, R[:, a, b] * sw]
                row.append(3 * k + a); col.append(3 * I + 2); val.append(dR[:, a] * sw)
            row += [3 * k + 2] * 2; col += [3 * I + 2, 3 * J + 2]; val += [-sq, sq]; M = sp.coo_matrix((np.concatenate(val), (np.concatenate(row), np.concatenate(col))), (3 * m, 3 * n)).tocsr(); res = np.zeros(3 * m); res[0::3], res[1::3], res[2::3] = e[:, 0] * sw, e[:, 1] * sw, et * sq
            fr = np.setdiff1d(np.arange(3 * n), np.concatenate([[3 * p, 3 * p + 1, 3 * p + 2] for p in s.pins])); H = M.T @ M; g = M.T @ res; H = H[fr][:, fr] + damp * sp.eye(len(fr)); x = np.zeros(3 * n); x[fr] = -splu(H.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0., options=dict(SymmetricMode=True)).solve(g[fr]); u = x.reshape(-1, 3)
            big = max(np.abs(u[:, 2]).max() / .6, 1.); X = X + u / big
            if np.hypot(*u[:, :2].T).max() < .02 and not anneal: break
        s.X = X; s.edges = (I, J, e, kind); 
        if say: b = kind == 2; print("rounds", r + 1, "poses", n, "moved", np.percentile(np.hypot(*(X - s.X0)[:, :2].T), [50, 90, 100]).round(1), "false beliefs off by", np.hypot(*e[b].T).round(1)[:12], "let go", round(float((s.kept[soft] < .25).mean()) if soft.any() else 0, 3), flush=True)
        return s
    def draw(s, w=.3, c=INK, X=None, step=.5, cuts=()):
        "Cubic Hermite through the poses, so that a line keeps its heading."
        X = s.X if X is None else X; out = []
        from scipy.interpolate import CubicSpline
        for q in s.paths: p = X[q, :2]; k = np.arange(len(q)); f = CubicSpline(k, p); t = np.linspace(0, k[-1], int(k[-1] * 6) + 1); out.append(dict(p=spare(f(t)), w=w, c=c))
        return out
def rows(pitch=3., box=(14, 14, 580, 406), r=None):
    "Calm rows as one walk: to and fro, round turns."
    x0, y0, x1, y1 = box; h = pitch / 2; ys = np.arange(y0, y1 + .01, pitch); p = []
    for i, y in enumerate(ys):
        a = [(x0 + h, y), (x1 - h, y)]; a = a if i % 2 == 0 else a[::-1]; p += a
        if i < len(ys) - 1: sg = 1 if i % 2 == 0 else -1; cx = a[1][0]; t = np.linspace(-90, 90, 9)[1:-1]; p += [(cx + sg * h * np.cos(np.radians(z)), y + h + h * np.sin(np.radians(z))) for z in t]
    return A(p)
