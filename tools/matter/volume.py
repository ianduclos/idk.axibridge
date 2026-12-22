"""volume: bodies that are never drawn. Curves meet them, slide on them, are bent by them, or are thrown about by them.
World is mm, x right, y down, z towards the viewer."""
import sys, math
from pathlib import Path
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter1d as gf1, distance_transform_edt as edt
sys.path.insert(0, str(Path(__file__).parent))
import ink
RED, BLUE = "#AF3029", "#205EA6"

def out(name, S, size=(300, 218), seed=None, params=None, **k):
    S = [s for s in S if len(s["p"] if isinstance(s, dict) else s) > 1]
    ink.save("volume", name, S, size, seed, params, **k)
    print(name, len(S), "lines", round(sum(np.hypot(*np.diff(np.asarray(s["p"] if isinstance(s, dict) else s), axis=0).T).sum() for s in S)/1000, 1), "m")

def rotm(r):
    q = r.normal(size=4); q /= np.linalg.norm(q); return qm(q)
def qm(q):
    w, x, y, z = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])

def body(kind, c, R, dims, rnd=3.):
    """row: kind, centre, R(9), dims(3), round. 0 box, 1 ellipsoid, 2 capsule(len,_,rad), 3 torus(R,_,r), 4 cylinder(h,_,rad)"""
    return np.r_[kind, c, R.ravel(), dims, rnd].astype(float)

@njit(cache=True)
def sd1(b, x, y, z):
    X = x-b[1]; Y = y-b[2]; Z = z-b[3]
    u = b[4]*X+b[7]*Y+b[10]*Z; v = b[5]*X+b[8]*Y+b[11]*Z; w = b[6]*X+b[9]*Y+b[12]*Z
    k = int(b[0]); a, bb, c, r = b[13], b[14], b[15], b[16]
    if k == 0:
        qx = abs(u)-a+r; qy = abs(v)-bb+r; qz = abs(w)-c+r
        return math.sqrt(max(qx, 0)**2+max(qy, 0)**2+max(qz, 0)**2)+min(max(qx, qy, qz), 0)-r
    if k == 1:
        q = math.sqrt((u/a)**2+(v/bb)**2+(w/c)**2)+1e-9; g = math.sqrt((u/a/a)**2+(v/bb/bb)**2+(w/c/c)**2)+1e-9
        return q*(q-1)/g
    if k == 2:
        uu = u-min(max(u, -a), a); return math.sqrt(uu*uu+v*v+w*w)-c
    if k == 3:
        q = math.sqrt(u*u+v*v)-a; return math.sqrt(q*q+w*w)-c
    qx = abs(u)-a+r; qy = math.sqrt(v*v+w*w)-c+r
    return math.sqrt(max(qx, 0)**2+max(qy, 0)**2)+min(max(qx, qy), 0)-r

@njit(cache=True)
def sd(B, x, y, z, sm=0.):
    m = 1e9
    for i in range(len(B)):
        d = sd1(B[i], x, y, z)
        if sm > 0 and i > 0:
            h = max(sm-abs(m-d), 0.)/sm; m = min(m, d)-h*h*sm/4
        else: m = min(m, d)
    return m

@njit(cache=True)
def grad(B, x, y, z, sm=0.):
    e = .05
    a = sd(B, x+e, y, z, sm)-sd(B, x-e, y, z, sm); b = sd(B, x, y+e, z, sm)-sd(B, x, y-e, z, sm); c = sd(B, x, y, z+e, sm)-sd(B, x, y, z-e, sm)
    n = math.sqrt(a*a+b*b+c*c)+1e-12
    return a/n, b/n, c/n

@njit(cache=True)
def walk(B, sm, p, d, n, ds, turn, corr, grip, reach, box, seed, stiff, planar):
    """a stiff free line in space. It leans at random, is pulled weakly back to the box, and when it meets a body
    it cannot go in: it slides, holds on for a while (grip), and leaves along the tangent."""
    np.random.seed(seed)
    P = np.zeros((n, 5)); om = np.zeros(3); hold = 0; lazy = 0
    x = p.copy(); t = d/np.sqrt((d*d).sum())
    for i in range(n):
        if lazy <= 0 and np.random.random() < ds/stiff: lazy = int(np.random.exponential(stiff*.8)/ds)
        lazy -= 1
        om = om*(1-ds/corr)+np.random.normal(0, 1, 3)*turn*math.sqrt(2*ds/corr)
        k = .12 if lazy > 0 else 1.
        # turn
        a = np.array([om[1]*t[2]-om[2]*t[1], om[2]*t[0]-om[0]*t[2], om[0]*t[1]-om[1]*t[0]])*k
        a[2] *= planar
        # home
        for j in range(3):
            e = abs(x[j]-box[j, 0])-box[j, 1]
            if e > 0: a[j] -= math.copysign(min(e*.0015, .05), x[j]-box[j, 0])
        f = sd(B, x[0], x[1], x[2], sm)
        if f < reach:
            g = np.array(grad(B, x[0], x[1], x[2], sm))
            if hold == 0 and f < .3: hold = int(np.random.exponential(grip)/ds)+1
            if hold > 1:
                hold -= 1; a -= g*.05*min(f, 2.)
                tn = (t*g).sum(); a -= g*tn*.25
            elif f > reach*.8: hold = 0
        else: hold = 0
        t = t+a*ds; t /= math.sqrt((t*t).sum())
        x = x+t*ds
        f = sd(B, x[0], x[1], x[2], sm); on = 0.
        if f < 0:
            g = np.array(grad(B, x[0], x[1], x[2], sm)); x = x-g*f; tn = (t*g).sum()
            if tn < 0: t = t-g*tn; t /= math.sqrt((t*t).sum())+1e-9
            on = 1.
        P[i, :3] = x; P[i, 3] = on or f < .5; P[i, 4] = f
    return P

@njit(cache=True)
def _halo(A, cid, idx, g0, g1, cap, far, cell, H, W, head, nxt, tx, ty, sinmin):
    n = len(A); ok = np.ones(n, np.bool_); R = int(cap/cell)+1
    for i in range(n):
        cx = int(A[i, 0]/cell); cy = int(A[i, 1]/cell)
        if cx < 0 or cy < 0 or cx >= W or cy >= H: continue
        for yy in range(max(cy-R, 0), min(cy+R+1, H)):
            for xx in range(max(cx-R, 0), min(cx+R+1, W)):
                j = head[yy, xx]
                while j >= 0:
                    dz = A[j, 2]-A[i, 2]
                    if dz > .5 and (cid[j] != cid[i] or abs(idx[i]-idx[j]) > far):
                        g = min(g0+g1*dz, cap)
                        if (A[i, 0]-A[j, 0])**2+(A[i, 1]-A[j, 1])**2 < g*g and abs(tx[i]*ty[j]-ty[i]*tx[j]) > sinmin: ok[i] = False; break
                    j = nxt[j]
                if not ok[i]: break
            if not ok[i]: break
    return ok

def halo(C, size, g0=.6, g1=.03, cap=2.5, far=30, sinmin=.35):
    """C: list of (N,3). A nearer line interrupts a farther one, by more when it is farther."""
    A = np.vstack(C); cid = np.concatenate([np.full(len(c), i) for i, c in enumerate(C)]); idx = np.concatenate([np.arange(len(c)) for c in C])
    T = np.vstack([np.gradient(c[:, :2], axis=0) for c in C]); T /= np.hypot(*T.T)[:, None]+1e-9
    cell = 1.; W, H = int(size[0])+1, int(size[1])+1; head = np.full((H, W), -1); nxt = np.full(len(A), -1)
    _link(A, cell, H, W, head, nxt)
    ok = _halo(A, cid, idx, g0, g1, cap, far, cell, H, W, head, nxt, T[:, 0], T[:, 1], sinmin)
    o = np.cumsum([0]+[len(c) for c in C]); return [ok[o[i]:o[i+1]] for i in range(len(C))]

@njit(cache=True)
def _link(A, cell, H, W, head, nxt):
    for i in range(len(A)):
        x = int(A[i, 0]/cell); y = int(A[i, 1]/cell)
        if 0 <= x < W and 0 <= y < H: nxt[i] = head[y, x]; head[y, x] = i

def runs(p, ok, least=4):
    """pieces of p where ok"""
    o = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0])); return [p[a:b] for a, b in zip(o[::2], o[1::2]) if b-a >= least]
def inside(p, size, m=5): return (p[:, 0] > m) & (p[:, 1] > m) & (p[:, 0] < size[0]-m) & (p[:, 1] < size[1]-m)

@njit(cache=True)
def seen(B, sm, P, zfar, eps):
    """is each 3D point visible from +z, with bodies opaque"""
    ok = np.ones(len(P), np.bool_)
    for i in range(len(P)):
        z = P[i, 2]+eps
        while z < zfar:
            f = sd(B, P[i, 0], P[i, 1], z, sm)
            if f < .02: ok[i] = False; break
            z += max(f, .3)
    return ok

def soft(p, s=1.5): return np.c_[tuple(gf1(p[:, i], s, mode="nearest") for i in range(p.shape[1]))] if len(p) > 6 else p

def some(r, n, size, rad=(18, 50), kinds=(0, 1, 2, 4), depth=40, mid=.25):
    B = []; W, H = size
    for i in range(n):
        s = r.uniform(*rad); k = int(r.choice(kinds)); c = (*r.uniform([mid*W, mid*H], [(1-mid)*W, (1-mid)*H]), r.uniform(-depth, depth))
        d = {0: s*r.uniform([.7, .4, .15], [1.2, .9, .7]), 1: s*r.uniform([.8, .5, .3], [1.3, 1, .8]), 2: (s, 0, s*r.uniform(.2, .5)), 3: (s, 0, s*r.uniform(.15, .4)), 4: (s*r.uniform(.2, 1), 0, s*r.uniform(.4, .8))}[k]
        B.append(body(k, c, rotm(r), d, min(3, .1*s) if k in (0, 4) else 0))
    return np.array(B)

def throw(r, B, n, L, size, sm=0., ds=.5, turn=.03, corr=40, grip=120, reach=2, stiff=120, depth=50, planar=1., spread=.42):
    W, H = size; box = np.array([[W/2, W*spread], [H/2, H*spread], [0, depth]]); C = []
    for i in range(n):
        for _ in range(500):
            p = r.uniform([10, 10, -depth], [W-10, H-10, depth])
            if sd(B, *p, sm) > 3: break
        # aim roughly at a body so that the free line does meet something
        q = B[r.integers(len(B)), 1:4]+r.normal(0, 14, 3); C.append(walk(B, sm, p, q-p, int(L/ds), ds, turn, corr, grip, reach, box, int(r.integers(1 << 30)), stiff, planar))
    return C
