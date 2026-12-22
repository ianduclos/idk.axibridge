"""solids2 (matter-o3). Carried from `mechanism`: a shape is moved along a path and takes from the rest exactly the room it
needed. Here in space: the mover is a flat outline with a thickness, a pose is (R, c), `room()` is all of its poses together.
usage: solids2_o_pass.py q01-3 q02-1 ...
"""
from solids_o_push import *
from numba import njit
S = (300, 218); I3 = np.eye(3)

@njit(cache=True, fastmath=True)
def _sw(P, F, k, L, R, C, T, lo, hi):
    """distance to the union of poses lo..hi, the pose that owns the point, and its side (0) or cap (1, 2)"""
    n = len(P); N = F.shape[0]; D = np.empty(n, np.float32); J = np.zeros(n, np.int32); K = np.zeros(n, np.int32)
    for i in range(n):
        b = 1e9
        for j in range(lo, hi):
            a0 = P[i, 0] - C[j, 0]; a1 = P[i, 1] - C[j, 1]; a2 = P[i, 2] - C[j, 2]
            z = a0 * R[j, 0, 2] + a1 * R[j, 1, 2] + a2 * R[j, 2, 2]; c = abs(z) - T
            if c >= b: continue
            x = a0 * R[j, 0, 0] + a1 * R[j, 1, 0] + a2 * R[j, 2, 0]; y = a0 * R[j, 0, 1] + a1 * R[j, 1, 1] + a2 * R[j, 2, 1]
            ex = max(abs(x) - L, 0.); ey = max(abs(y) - L, 0.)
            u = min(max((x + L) * k, 0.), N - 1.001); v = min(max((y + L) * k, 0.), N - 1.001); iu = int(u); iv = int(v); fu = u - iu; fv = v - iv
            s = (F[iv, iu] * (1 - fu) + F[iv, iu + 1] * fu) * (1 - fv) + (F[iv + 1, iu] * (1 - fu) + F[iv + 1, iu + 1] * fu) * fv
            if ex > 0 or ey > 0: s = max(s, 0.) + np.sqrt(ex * ex + ey * ey)
            d = max(s, c)
            if d < b: b = d; J[i] = j; K[i] = 0 if s >= c else (1 if z > 0 else 2)
        D[i] = b
    return D, J, K
@njit(cache=True, fastmath=True)
def _part(P, F, k, L, R, C, T, J, kind):
    n = len(P); N = F.shape[0]; D = np.empty(n, np.float32)
    for i in range(n):
        j = J[i]; a0 = P[i, 0] - C[j, 0]; a1 = P[i, 1] - C[j, 1]; a2 = P[i, 2] - C[j, 2]
        if kind: z = a0 * R[j, 0, 2] + a1 * R[j, 1, 2] + a2 * R[j, 2, 2]; D[i] = (z if kind == 1 else -z) - T; continue
        x = a0 * R[j, 0, 0] + a1 * R[j, 1, 0] + a2 * R[j, 2, 0]; y = a0 * R[j, 0, 1] + a1 * R[j, 1, 1] + a2 * R[j, 2, 1]
        u = min(max((x + L) * k, 0.), N - 1.001); v = min(max((y + L) * k, 0.), N - 1.001); iu = int(u); iv = int(v); fu = u - iu; fv = v - iv
        D[i] = (F[iv, iu] * (1 - fu) + F[iv, iu + 1] * fu) * (1 - fv) + (F[iv + 1, iu] * (1 - fu) + F[iv + 1, iu + 1] * fu) * fv
    return D
def raw(a):
    """the outline's distance picture without the spline"""
    if not hasattr(a, "R"): 
        g = np.arange(a.N) / (a.N - 1) * 2 * L2 - L2; X, Y = np.meshgrid(g, g); a.R = a(X.ravel(), Y.ravel()).reshape(a.N, a.N).astype(np.float32)
    return a.R
def room(a, t, poses, block=None, size=1.):
    """a: outline, t: half thickness, poses: [(R, c)]. block: so many poses share a face; a sharp turn makes a new ridge."""
    F = raw(a) * size; L = L2 * size; k = (a.N - 1) / (2 * L); R = np.array([p[0] for p in poses], np.float32); C = np.array([p[1] for p in poses], np.float32); n = len(poses); block = block or max(1, n // 6); B = [(i, min(i + block, n)) for i in range(0, n, block)]
    def ev(p): p = np.ascontiguousarray(p, np.float32); D, J, K = _sw(p, F, k, L, R, C, t, 0, n); return D, 3 * (J // block) + K
    def face(b, kind):
        def f(p): p = np.ascontiguousarray(p, np.float32); _, J, _ = _sw(p, F, k, L, R, C, t, *B[b]); return _part(p, F, k, L, R, C, t, J, kind)
        return f
    return Node([face(b, q) for b in range(len(B)) for q in range(3)], ev)
def path(r, R0, c0, turn=1., go=1.5, n=40, away=None, tremble=0., hinge=None):
    """a way out: a hinge first, then more and more away. tremble: the hand that took it out was not steady."""
    R0 = np.asarray(R0); c0 = np.asarray(c0, float); ax = unit(r); d = away if away is not None else unit(r); d = np.asarray(d, float); h = c0 + (hinge if hinge is not None else unit(r) * .8); o = []; w = gaussian_filter1d(r.normal(size=(n, 6)), 1., axis=0) * tremble
    for i, u in enumerate(np.linspace(0, 1, n)):
        q = axis(ax, turn * u) @ rotm(*(w[i, :3] * .5)); o.append((q @ R0, h + q @ (c0 - h) + d * go * u ** 1.4 + w[i, 3:]))
    return o
def axis(a, t):
    a = np.asarray(a, float); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); return I3 + np.sin(t) * K + (1 - np.cos(t)) * K @ K
def body(r, kind="soft"):   # what the two outlines agree on, fat
    return ext(outline(r, kind), I3) & ext(outline(r, "soft"), AX[1] @ anyR(r, .2)) & ext(outline(r, "soft|cut"), AX[2] @ anyR(r, .2))
# ---- ridges of a rubbed face: where side and cap of the mover change places all the time there is no ridge, only one rubbed face
import scipy.sparse as sp
from scipy.spatial import cKDTree
def rub(s, near=3, sure=.8, ang=20, sm=2.):
    """relabel a mesh so that flickering faces become one, then the lines between faces, kept where the surface really turns"""
    n = len(s.v); e = s.e; A = sp.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr() + sp.eye(n, format="csr"); A = sp.diags(1 / np.asarray(A.sum(1)).ravel()) @ A
    u, l = np.unique(s.lab, return_inverse=True); X = np.zeros((n, len(u)), np.float32); X[np.arange(n), l] = 1
    for _ in range(near): X = A @ X
    w = X.argmax(1); w = np.where(X.max(1) < sure, -1, w)
    # a thin unsure strip is only the border between two faces; a wide one is a rubbed face
    deep = (w < 0).astype(float); 
    for _ in range(near + 2): deep = A @ deep
    core = (deep > .72) & (w < 0); reach = core.astype(float)
    for _ in range(near + 3): reach = A @ (reach > 0)
    lab = np.where((w < 0) & (reach > 0), len(u), X.argmax(1)); s.rub = lab == len(u); s.lab0 = s.lab; out = []; N = s.n.copy()
    vn = np.zeros((n, 3)); 
    for k in range(3): np.add.at(vn, s.t[:, k], s.fn)
    for _ in range(2): vn = A @ vn
    vn /= np.linalg.norm(vn, axis=1)[:, None] + 1e-9; T = cKDTree(s.v); pairs = np.unique(np.sort(lab[s.e][lab[s.e[:, 0]] != lab[s.e[:, 1]]], axis=1), axis=0); tl = lab[s.t]
    for a, b in pairs:
        g = (lab == a).astype(float); 
        for _ in range(2): g = A @ g
        for c in s.level(g, .5, tmask=((tl == a) | (tl == b)).all(1)):
            if len(c) < 8: continue
            c = np.c_[tuple(gaussian_filter1d(c[:, k], sm, mode="wrap" if np.allclose(c[0], c[-1]) else "nearest") for k in range(3))]; q = T.query(c, 24)[1]; L = lab[q]; na = (vn[q] * (L == a)[..., None]).sum(1); nb = (vn[q] * (L == b)[..., None]).sum(1)
            t = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", na, nb) / (np.linalg.norm(na, axis=1) * np.linalg.norm(nb, axis=1) + 1e-9), -1, 1))); out += [z for f, z in runs(c, med(t > ang, 4)) if f and len(z) > 6]
    s.lab = lab; s.n = np.where(s.rub[:, None], vn, s.n); return out
def draw(node, r, M=None, fill=.8, n=170, half=1.7, w=.4, eps=1.2, size=S):
    s = Solid(node, half, n); s.crz = rub(s) if CLEAN else s.creases(); return size, look(fit(s, M if M is not None else cam(r), size, fill), size, w, eps=eps)
CLEAN = True
def q01(r):   # a fat body; something flat was turned out of it
    a = outline(r, "cut|tool|soft"); return draw(body(r) - room(a, U(r, .08, .2), path(r, rrot(r), [0, 0, 0], U(r, .6, 1.6), 1.6), size=.8), r)
def q02(r):   # only the room: every place where a flat thing has been
    a = outline(r, "cut|soft|arch"); return draw(room(a, U(r, .05, .12), path(r, rrot(r), [0, 0, 0], U(r, 1.2, 2.6), U(r, .3, 1.2), 60), size=.75), r, half=2.4, n=230)
def q03(r, back=False):   # three plates through each other leave one by one; what stays has been taken from
    P = [(outline(r, k), U(r, .15, .4), M @ anyR(r, .2)) for k, M in (("soft|cut", I3), ("soft|cut", AX[1]), ("arch|cut", AX[2]))]; N = [room(a, t, [(M, [0, 0, 0])]) for a, t, M in P]
    for i in (0, 1):
        a, t, M = P[i]; w = room(a, t + .02, path(r, M, [0, 0, 0], U(r, .4, 1.1), 2.6, 50))
        for j in range(i + 1, 3): N[j] = N[j] - w
    return draw(union(*N) if back else N[1] | N[2], r)
def q04(r): return q03(r, True)
def q05(r):   # two bodies have been rubbed past each other: both show it
    a, b = outline(r, "soft|cut"), outline(r, "soft|cut"); ta, tb = U(r, .35, .6), U(r, .35, .6); Ra, Rb = I3, rrot(r); c = unit(r) * .5; pb = path(r, Rb, c, U(r, .5, 1.3), 2.2, 50); A = room(a, ta, [(Ra, [0, 0, 0])]) - room(b, tb, pb)
    pa = [(Rb @ R.T @ Ra, c + Rb @ R.T @ (-np.asarray(q))) for R, q in pb]; B = room(b, tb, [(Rb, c)]) - room(a, ta, pa)
    sa, sb = Solid(A, 1.7, 150), Solid(B, 2.2, 190); sa.crz, sb.crz = rub(sa), rub(sb); M = cam(r); return S, look([place3(sa, M, 58, [88, 116, 0]), place3(sb, M @ anyR(r, .4), 58, [212, 102, 0])], S)
def q06(r):   # it came out in jerks
    a = outline(r, "cut|arch"); return draw(body(r) - room(a, U(r, .1, .22), path(r, rrot(r), [0, 0, 0], U(r, .8, 1.8), 1.8, 6), 1, size=.8), r)
def q07(r):   # an unsteady hand
    a = outline(r, "cut|soft"); return draw(body(r) - room(a, U(r, .1, .25), path(r, rrot(r), [0, 0, 0], U(r, .6, 1.4), 1.7, 26, tremble=.05), 2, size=.8), r)
def q08(r):   # a slab wider than the sheet; things of one kind went through it, each its own way
    b = box(3.2, 2.3, .5)
    for i in range(6): a = outline(r, "cut|soft|arch"); c = [U(r, -2.4, 2.4), U(r, -1.7, 1.7), .2]; b = b - room(a, U(r, .06, .25), path(r, rrot(r), c, U(r, .5, 1.6), U(r, .6, 1.8), 40, away=[r.normal() * .5, r.normal() * .5, 1]), size=U(r, .5, .9))
    s = Solid(b, [3.3, 2.4, .7], 270); s.crz = rub(s); return S, look(place3(s, rotm(.1, .5, .15), 56, [150, 109, 0]), S)
def q09(r):   # only what the passing did is drawn, and as much of the body as touches it
    a = outline(r, "cut|soft"); B = body(r); nb = len(B.fs); s = Solid(B - room(a, U(r, .1, .25), path(r, rrot(r), [0, 0, 0], U(r, .6, 1.5), 1.7), size=.85), 1.7, 180); s.crz = rub(s); q = fit(s, cam(r), S, .85); o = look(q, S)
    from scipy.spatial import cKDTree
    T = cKDTree(q.v[q.lab >= nb][:, :2]) if (q.lab >= nb).any() else None; out = []
    for x in o:
        p = resample(x["p"], .5); near = T.query(p)[0] < 9 if T else np.ones(len(p), bool); out += [{**x, "p": thin(z)} for l, z in runs(p, near) if l and len(z) > 5]
    return S, out
def q10(r):   # the room, broken into by another room
    a, b = outline(r, "cut|soft"), outline(r, "cut|soft|arch"); return draw(room(a, U(r, .1, .3), path(r, rrot(r), [0, 0, 0], U(r, 1, 2.2), .8, 50), size=.8) - room(b, U(r, .1, .25), path(r, rrot(r), [0, 0, 0], U(r, .8, 2), 1.4, 50), size=.8), r, half=2.4, n=230)
def leaving(r, n=5, k=(.9, 1.5), spread=(1.5, 1.), out=2, turn=(.5, 1.4), tremble=0.):
    """n plates stand through each other; `out` of them leave one after another, each through whatever still stands"""
    P = []; 
    for i in range(n): M = AX[int(r.choice(3))] @ anyR(r, .35); P.append((outline(r, "soft|cut|arch" if i else "soft|cut"), U(r, .06, .34), M, np.array([U(r, -spread[0], spread[0]), U(r, -spread[1], spread[1]), U(r, -.5, .5)]), U(r, *k)))
    N = [room(a, t, [(M, c)], size=z) for a, t, M, c, z in P]
    for i in range(out):
        a, t, M, c, z = P[i]; w = room(a, t + .015, path(r, M, c, U(r, *turn), 3.4, 60, tremble=tremble), size=z)
        for j in range(i + 1, n): N[j] = N[j] - w
    return P, N
def big(node, r, k=66, n=250, half=(3.2, 2.6, 2.2), M=None, w=.4):
    s = Solid(node, half, n); s.crz = rub(s); return S, look(place3(s, M if M is not None else rotm(U(r, -.5, .5), U(r, .3, .8), 0), k, [150, 109, 0]), S, w)
def q11(r): P, N = leaving(r, 5); return big(union(*N[2:]), r)
def q12(r): P, N = leaving(r, 7, out=3); return big(union(*N[3:]), r, 78)
def q13(r):   # one large plate, and everything else has gone through it
    a = outline(r, "soft"); N = room(a, U(r, .3, .6), [(I3, [0, 0, 0])], size=1.7)
    for i in range(4): b = outline(r, "cut|soft|arch"); c = np.array([U(r, -1.6, 1.6), U(r, -1.1, 1.1), 0]); N = N - room(b, U(r, .05, .3), path(r, rrot(r), c, U(r, .6, 2.), 2., 50), size=U(r, .6, 1.1))
    return big(N, r, 60, half=(2.8, 2.8, .9))
def q14(r):   # what is left when nearly everything was taken: rooms cross in a lump until it is only what nobody needed
    N = body(r).scale(1.15)
    for i in range(5): N = N - room(outline(r, "cut|soft|arch"), U(r, .08, .3), path(r, rrot(r), r.normal(size=3) * .5, U(r, .5, 1.6), 1.8, 40), size=U(r, .6, 1.))
    return draw(N, r, fill=.85, half=1.9, n=190)
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); fn, sd = nm.split("-")
        try: sz, o = globals()[fn](np.random.default_rng(int(sd))); save("solids2", "o-" + nm, crop(o, sz), sz, int(sd), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
