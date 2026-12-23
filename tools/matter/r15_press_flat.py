"""Press (round 15), probe a: a wound body laid flat with its rim pinned to the sheet (Tutte embedding and relatives).

  body(name)            the lines of a round 14 sheet, as [(points, colour)]
  rim(lines)            the outline of the body, one closed polygon
  Mesh(poly, h, cut)    triangles over it; cut: a polyline along which the mesh is opened, so that it gets a second rim
  M.lay(pins, k, ...)   every free vertex at the weighted average of its neighbours. pins: {vertex: (x, y)}.
                        k: one number per triangle (or a 2 x 2 tensor), large = holds together, small = gives way, negative = folds
                        stiff: groups of vertices that keep their shape and may only be moved (turned and scaled if free=True)
  M.move(p)             points through the map, smooth across triangles
"""
import sys
from r14_lib import *
import shapely
from scipy import ndimage as nd, sparse as sp
from scipy.sparse.linalg import splu
from scipy.spatial import Delaunay, cKDTree
from skimage import measure
from r14_built_lib import spare, even_steps
T = "r15-press"; WORK = OUT / T / "work"; WORK.mkdir(parents=True, exist_ok=True); A = np.array
INK, RED, BLUE, YELLOW, GREEN, ORANGE = "#100F0F", "#D14D41", "#4385BE", "#D0A215", "#879A39", "#DA702C"

def body(name, thread="r14-built", step=.6):
    "Lines of a saved sheet, resampled evenly."
    return [(even_steps(A(s["p"]), step), s["c"]) for s in json.loads((OUT / thread / "all" / f"{name}.json").read_text())["strokes"]]

def rim(L, close=4., grow=.5, soft=1.5, q=5):
    "Outline of everything drawn, `grow` mm outside the outermost line; notches narrower than 2 * close are bridged."
    X = np.vstack([even_steps(p, .15) for p, _ in L]); lo = X.min(0) - 12; n = np.ceil((X.max(0) + 12 - lo) * q).astype(int); m = np.ones(n, bool); i = ((X - lo) * q).astype(int); m[i[:, 0], i[:, 1]] = 0
    d = nd.binary_fill_holes(nd.distance_transform_edt(m) / q < close); e = nd.distance_transform_edt(d) / q; lab, _ = nd.label(e > close - grow); k = np.argmax(np.bincount(lab.ravel())[1:]) + 1; e = np.where((lab == k) | (lab == 0), e, 0)
    c = max(measure.find_contours(nd.gaussian_filter(e, 1.5), close - grow), key=len)[:-1]; return nd.gaussian_filter1d(c, soft * q, axis=0, mode="wrap") / q + lo + .5 / q

class Mesh:
    def __init__(s, poly, h=2.5, cut=None, holes=(), h0=.7, seams=()):
        ring = lambda q, h: even_steps(np.vstack([q, q[:1]]), h)[:-1]
        B = ring(A(poly), h); s.rim = np.arange(len(B)); V = [B]; n = len(B); s.holes = []
        for q in holes: q = ring(A(q), h); V.append(q); s.holes.append(np.arange(n, n + len(q))); n += len(q)
        for q in seams: q = ring(A(q, float), h); V.append(q); n += len(q)          # vertices along a border inside, so that triangles do not straddle it
        c = None if cut is None else even_steps(A(cut, float), h0)
        if c is not None: V.append(c); s.cut = np.arange(n, n + len(c)); n += len(c)
        P = shapely.Polygon(poly, [q for q in holes]); shapely.prepare(P); lo, hi = poly.min(0), poly.max(0)
        def hexa(h): y = np.arange(lo[1], hi[1], h * .866); return np.vstack([np.c_[np.arange(lo[0] + (i % 2) * h / 2, hi[0], h), np.full(len(np.arange(lo[0] + (i % 2) * h / 2, hi[0], h)), t)] for i, t in enumerate(y)])
        if c is None: G = hexa(h); near_ = None
        else:                                                    # finer towards the cut, h0 there
            tc = cKDTree(c); G = []; hs = [h0 * 2 ** i for i in range(8) if h0 * 2 ** i < h] + [h]
            for i, x in enumerate(hs): g = hexa(x); t = h0 + .16 * tc.query(g)[0]; G.append(g[(t >= (0 if i == 0 else x)) & (t < (hs[i + 1] if i + 1 < len(hs) else 1e9))])
            G = np.vstack(G)
        G = G + np.random.default_rng(1).normal(0, .04 * (h if c is None else h0), G.shape); G = G[shapely.contains_xy(P, G)]; dd = cKDTree(np.vstack(V)).query(G)[0]; loc = h if c is None else np.minimum(h, h0 + .16 * cKDTree(c).query(G)[0]); G = G[dd > .78 * loc]; s.V = np.vstack(V + [G]); s.D = Delaunay(s.V); F = s.D.simplices; m = s.V[F].mean(1); a = s.area2(s.V, F); keep = shapely.contains_xy(P, m) & (np.abs(a) > (.02 * h * h if c is None else 1e-3 * h0 * h0)); s.number = np.where(keep, np.cumsum(keep) - 1, -1); F = F[keep].copy(); a = a[keep]; F[a < 0] = F[a < 0][:, [0, 2, 1]]
        if c is not None:                                        # triangles on the right of the cut get their own copy of its inner vertices
            inner = s.cut[1:-1]; new = {v: len(s.V) + i for i, v in enumerate(inner)}; d = np.gradient(c, axis=0); mm = s.V[F].mean(1)
            for f in np.flatnonzero(np.isin(F, inner).any(1)):
                for j in range(3):
                    v = F[f, j]
                    if v in new: i = v - s.cut[0]; w = mm[f] - c[i]; near = np.argmin(np.hypot(*(c - mm[f]).T)); e = d[np.clip(near, 1, len(c) - 2)]; w = mm[f] - c[near]; F[f, j] = new[v] if e[0] * w[1] - e[1] * w[0] > 0 else v
            s.V = np.vstack([s.V, s.V[inner]]); s.lips = np.r_[s.cut, [new[v] for v in inner[::-1]]]      # once round the cut
        if c is not None:
            E = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); E = set(map(tuple, E.tolist())); k = len(s.lips); lost = sum(tuple(sorted((int(s.lips[i]), int(s.lips[(i + 1) % k])))) not in E for i in range(k)); print("cut edges lost:", lost)
        s.inside = (A([8.1, 8.1]), A([585.9, 411.9])); s.F = F; s.mid = s.V[F].mean(1); s.a = s.area2(s.V, F) / 2; q = s.V[F]; e = A([q[:, 2] - q[:, 1], q[:, 0] - q[:, 2], q[:, 1] - q[:, 0]]).transpose(1, 0, 2); s.g = np.stack([-e[..., 1], e[..., 0]], -1) / (2 * s.a)[:, None, None]; s.U = s.V.copy()
    @staticmethod
    def area2(V, F): q = V[F]; u, v = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]; return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    def matrix(s, k=None, uniform=False):
        n = len(s.V); F = s.F
        if uniform: i = np.r_[F[:, 0], F[:, 1], F[:, 2]]; j = np.r_[F[:, 1], F[:, 2], F[:, 0]]; W = sp.coo_matrix((np.ones(len(i)), (i, j)), (n, n)).tocsr(); W = ((W + W.T) > 0).astype(float); return sp.diags(np.asarray(W.sum(1)).ravel()) - W
        k = np.ones(len(F)) if k is None else k; Kt = k[:, None, None] * np.eye(2) if k.ndim == 1 else k; loc = np.einsum("fia,fab,fjb->fij", s.g, Kt, s.g) * s.a[:, None, None]; return sp.coo_matrix((loc.ravel(), (np.repeat(F, 3, 1).ravel(), np.tile(F, (1, 3)).ravel())), (n, n)).tocsr()
    def lay(s, pins, k=None, uniform=False, stiff=(), free=False):
        "stiff: [(vertices, scale, turn in degrees)]; they keep their shape. free=True lets turn and scale settle too."
        n = len(s.V); K = s.matrix(k, uniform); K2 = sp.block_diag([K, K]).tocsr(); base = np.zeros(2 * n); own = np.full(n, -1); fixed = np.zeros(n, bool); v = A(list(pins)); fixed[v] = 1; base[v], base[v + n] = A(list(pins.values())).T; r, c, d = [], [], []; m = 0
        for idx, sc, tu in stiff:
            idx = A([i for i in idx if not fixed[i]]); own[idx] = 1; q = s.V[idx] - s.V[idx].mean(0); one = np.ones(len(idx))
            if free: r += [idx, idx, idx, idx + n, idx + n, idx + n]; c += [0 * idx + m, 0 * idx + m + 1, 0 * idx + m + 2, 0 * idx + m, 0 * idx + m + 1, 0 * idx + m + 3]; d += [q[:, 0], -q[:, 1], one, q[:, 1], q[:, 0], one]; m += 4
            else: t = np.radians(tu); z = q @ A([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]) * sc; base[idx], base[idx + n] = z.T; r += [idx, idx + n]; c += [0 * idx + m, 0 * idx + m + 1]; d += [one, one]; m += 2
        f = np.flatnonzero(~fixed & (own < 0)); r += [f, f + n]; c += [m + np.arange(len(f)), m + len(f) + np.arange(len(f))]; d += [np.ones(len(f))] * 2; m += 2 * len(f); Z = sp.coo_matrix((np.concatenate(d), (np.concatenate(r), np.concatenate(c))), (2 * n, m)).tocsr(); x = splu((Z.T @ K2 @ Z).tocsc()).solve(-Z.T @ (K2 @ base)); u = Z @ x + base; s.U = np.c_[u[:n], u[n:]]; b = s.area2(s.U, s.F) / 2; s.info = dict(vertices=n, folded=round(float((b < 0).mean()), 4), stretch=np.percentile(np.sqrt(np.abs(b / s.a)), [1, 25, 50, 75, 99]).round(2).tolist()); print(s.info, flush=True); return s
    def jac(s): return np.einsum("fic,fia->fca", s.U[s.F], s.g)
    def find(s, p, near=1.5):
        f = s.D.find_simplex(p); f = np.where(f >= 0, s.number[f], -1); o = np.flatnonzero(f < 0)
        if len(o): d, i = cKDTree(s.mid).query(p[o]); f[o] = np.where(d < 3 + near, i, -1)
        return f
    def move(s, p):
        "Vertex gradients, blended: smooth over the triangles, and it knows about the cut. Points outside give nan."
        if not hasattr(s, "_G") or s._for is not s.U: J = s.jac(); G = np.zeros((len(s.V), 2, 2)); w = np.zeros(len(s.V)); [np.add.at(G, s.F[:, j], J * s.a[:, None, None]) for j in range(3)]; [np.add.at(w, s.F[:, j], s.a) for j in range(3)]; s._G = G / np.maximum(w, 1e-9)[:, None, None]; s._for = s.U
        f = s.find(p); ok = f >= 0; F = s.F[f]; q = p[:, None] - s.V[F]; b = 1 / 3 + np.einsum("na,nia->ni", p - s.mid[f], s.g[f]); b = np.clip(b, 0, 1); b /= b.sum(1)[:, None]; w = b * b * (3 - 2 * b); w /= w.sum(1)[:, None]; o = (w[..., None] * (s.U[F] + np.einsum("nica,nia->nic", s._G[F], q))).sum(1); flat = (b[..., None] * s.U[F]).sum(1); size = np.abs(s.U[F] - s.U[F].mean(1)[:, None]).max((1, 2)); d = o - flat; o = flat + d * np.minimum(1, .15 * size / np.maximum(np.hypot(*d.T), 1e-9))[:, None]; o[~ok] = np.nan; return o
    def draw(s, L, w, soft=.8, step=.6, most=60., rel=0.):
        "Lines through the map; split where they leave it or where the cut parts them."
        out = []
        for p, c in L:
            u = s.move(p); f = s.find(p); j = np.hypot(*np.diff(u, axis=0).T); J = np.sqrt((s.jac()[f] ** 2).sum((1, 2))) if not hasattr(s, "_n") else s._n[f]; e = np.maximum(J[1:], J[:-1]) * np.hypot(*np.diff(p, axis=0).T); br = np.flatnonzero(np.isnan(j) | (j > 2.5 * e + .5)) + 1; u = np.clip(u, *s.inside)
            for q, jj in zip(np.split(u, br), np.split(np.maximum(soft, rel * J / 1.414), br)):
                ok = ~np.isnan(q[:, 0]); q = q[ok]; jj = jj[ok]
                if len(q) < 4: continue
                if rel:                                             # smoothing in step with the stretch: a stretched mesh shows its triangles
                    l = np.hypot(*np.diff(q, axis=0).T); g = nd.gaussian_filter1d(jj, 6); a = np.r_[0, np.cumsum(l * 2 / (g[1:] + g[:-1]))]; m = max(8, int(a[-1] / .12)); t = np.linspace(0, a[-1], m + 1); z = np.c_[np.interp(t, a, q[:, 0]), np.interp(t, a, q[:, 1])]; e = z[[0, -1]].copy(); q = nd.gaussian_filter1d(z, m / max(a[-1], 1e-6), axis=0, mode="nearest"); q[0], q[-1] = e; out.append(dict(p=spare(q), w=w, c=c)); continue
                q = even_steps(q, step)
                if len(q) < 4: continue
                shut = np.hypot(*(q[0] - q[-1])) < 1.5
                if soft: e = q[[0, -1]].copy(); q = nd.gaussian_filter1d(q, soft / step, axis=0, mode="wrap" if shut else "nearest"); q = np.vstack([q, q[:1]]) if shut else np.vstack([e[:1], q[1:-1], e[1:]])
                out.append(dict(p=spare(q), w=w, c=c))
        return out

def frame(M, corners=None, box=(8.6, 8.6, 594 - 8.6, 420 - 8.6), idx=None, flip=None):
    "Pins: the rim spread evenly over a rectangle, side by side. corners: four fractions of the rim that become the corners (default: where the rim is nearest to them)."
    idx = M.rim if idx is None else idx; q = M.V[idx]; n = len(q); a = M.area2(q, A([[0, i, i + 1] for i in range(1, n - 1)])).sum(); C = A([[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]]], float)
    C = C if a > 0 else C[[0, 3, 2, 1]]
    if corners is None: lo, hi = q.min(0), q.max(0); z = (q - lo) / (hi - lo); t = (C - C.min(0)) / (C.max(0) - C.min(0)); i = [int(np.argmin(np.hypot(*(z - x).T))) for x in t]
    else: i = [int(x * n) % n for x in corners]
    out = {}; L = np.r_[0, np.cumsum(np.hypot(*np.diff(np.vstack([q, q[:1]]), axis=0).T))]
    for j in range(4):
        a, b = i[j], i[(j + 1) % 4]; b = b + n if b <= a else b; ks = np.arange(a, b + 1); l = np.where(ks < n, L[ks % n], L[ks % n] + L[-1]); t = (l - l[0]) / (l[-1] - l[0])
        for k, x in zip(ks[:-1], t[:-1]): out[int(idx[k % n])] = tuple(C[j] + x * (C[(j + 1) % 4] - C[j]))
    return out
