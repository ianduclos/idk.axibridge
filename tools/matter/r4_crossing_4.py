"""q04: rows carried past machine parts by a stream that keeps every area. The same sheaf of rows, before, during and after."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink, shapely
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from scipy.ndimage import map_coordinates, spline_filter, binary_dilation
from shapely.geometry import Polygon, Point, box
from shapely.affinity import rotate
from shapely.ops import unary_union

def stream(W, H, parts, turn, h=1.):
    """psi for unit flow downward, parts impermeable, each with a given circulation (mm of flow speed times mm)."""
    nx, ny = int(W / h) + 1, int(H / h) + 1; X, Y = np.meshgrid(np.arange(nx) * h, np.arange(ny) * h)
    lab = np.zeros((ny, nx), int)
    for i, g in enumerate(parts): lab[shapely.contains_xy(g, X, Y)] = i + 1
    edge = np.zeros_like(lab, bool); edge[[0, -1]] = True; edge[:, [0, -1]] = True
    free = (lab == 0) & ~edge; idx = -np.ones_like(lab); n = free.sum(); idx[free] = np.arange(n)
    r, c = np.where(free); rows, cols, B = [], [], np.zeros((n, len(parts) + 1)); base = X.copy()
    for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        q = idx[r + dr, c + dc]; ok = q >= 0; me = idx[r, c]
        rows.append(me[ok]); cols.append(q[ok])
        l = lab[r + dr, c + dc]; e = edge[r + dr, c + dc]
        np.add.at(B[:, 0], me[e], base[r + dr, c + dc][e])
        for i in range(len(parts)): B[me[(l == i + 1) & ~e], i + 1] += 1
    A = sp.csc_matrix((-np.ones(sum(map(len, rows))), (np.concatenate(rows), np.concatenate(cols))), (n, n)) + 4 * sp.eye(n, format="csc")
    sol = splu(A.tocsc()).solve(B); F = []
    for k in range(len(parts) + 1):
        f = np.zeros(lab.shape); f[free] = sol[:, k]
        if k == 0: f[edge] = base[edge]
        else: f[lab == k] = 1
        F.append(f)
    def circ(f, i):
        m = lab == i + 1; s = 0
        for ax in (0, 1):
            d = np.diff(f, axis=ax); a = m.take(range(m.shape[ax] - 1), ax); b = m.take(range(1, m.shape[ax]), ax)
            s += d[a & ~b].sum() - d[b & ~a].sum()
        return s
    M = np.array([[circ(F[k + 1], i) for k in range(len(parts))] for i in range(len(parts))])
    v = np.linalg.solve(M, np.array(turn, float) - [circ(F[0], i) for i in range(len(parts))])
    return F[0] + sum(a * f for a, f in zip(v, F[1:])), lab

def carry(lines, psi, T, dt=.4, h=1., most=1.0):
    vx = -np.gradient(psi, h, axis=0); vy = np.gradient(psi, h, axis=1)     # down is +y
    def vel(p):
        c = [p[:, 1] / h, p[:, 0] / h]
        return np.c_[map_coordinates(vx, c, order=1, mode="nearest"), map_coordinates(vy, c, order=1, mode="nearest")]
    P = [l.copy() for l in lines]
    for _ in range(int(T / dt)):
        cut = np.cumsum([len(p) for p in P])[:-1]; q = np.concatenate(P)
        a = vel(q); b = vel(q + dt / 2 * a); q = q + dt * vel(q + dt / 2 * b)
        P = np.split(q, cut)
        for i, p in enumerate(P):
            d = np.hypot(*np.diff(p, axis=0).T); w = np.where(d > most)[0]
            if len(w) and len(p) < 40000: P[i] = np.insert(p, w + 1, (p[w] + p[w + 1]) / 2, axis=0)
    return P

if __name__ == "__main__":
    W, H = 420., 640.
    dog = unary_union([Point(150, 250).buffer(44), rotate(box(150, 232, 262, 266), 28, origin=(150, 250)), box(92, 262, 132, 336)]).difference(box(128, 180, 166, 232))
    foot = Polygon([(300, 236), (352, 214), (366, 330), (334, 352), (322, 300), (286, 292)])
    t0 = time.time(); psi, lab = stream(W, H, [dog, foot], [0, 130]); print("flow", time.time() - t0)
    x = np.arange(34, 387, 1.); rows = [np.c_[x, np.full_like(x, 34 + 3.4 * k)] for k in range(24)]
    S = list(rows); mid = carry(rows, psi, 185); S += mid; end = carry(mid, psi, 215); S += end
    print([len(p) for p in end], time.time() - t0)
    print(ink.save("r4-crossing", "q04-same-rows-three-times", S, size=(W, H), pen=.35, px=3200, params=dict(turn=[0, 130], t=[0, 185, 400])))
