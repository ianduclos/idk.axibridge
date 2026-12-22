from loose_ops import *; from loose_body import *
r = np.random.default_rng(2)
s = rs(fit([max(logged("tool", "r1-seed01")[0], key=len)], (25, 12, 193, 288))[0], .4); print(len(crossings(s)))
zz("c01-uncrossed-page", uncross(s, .7), size=(218, 300), pen=.35)
s = rs(fit([logged("tool", "p3-ledger_aim")[0][0]], (25, 12, 193, 288))[0], .4)
zz("c02-uncrossed-ledger", uncross(s, .8), size=(218, 300), pen=.35)
B = bvh(C / "dance/e2mb-unusual/Anna_Raiola.bvh", 1, 6000, 7500); x = rel(B, "RightHand", "LeftFoot")[:, [0, 2]]
from scipy.ndimage import gaussian_filter1d as gf
zz("c03-uncrossed-hand", uncross(rs(fit([gf(x, 3, axis=0)], (20, 15, 280, 203))[0], .4), 1.2), pen=.45)
w = logged("wild", "a05-reads-itself")[0][0]; zz("c04-uncrossed-reads-itself", uncross(rs(w, .4), 1.), pen=.45)
# frames
def lattice(nx, ny, sx, sy, ox, oy): 
    N = [(ox + i * sx, oy + j * sy) for j in range(ny) for i in range(nx)]
    return N, [[j * nx + i for i in range(nx)] for j in range(ny)] + [[j * nx + i for j in range(ny)] for i in range(nx)]
N, R = lattice(13, 9, 20, 20, 30, 29)
P, path = frame(N, R, lambda a, b, m: 1 + 1.1 * ((m[0] - 30) / 240) ** 2); zz("c05-lied-lattice-slow", [P[i] for i in path], pen=.4)
f = {}
def lie(a, b, m): return f.setdefault((a, b), float(np.exp(r.normal(0, .35))))
P, path = frame(N, R, lie); zz("c06-lied-lattice-random", [P[i] for i in path], pen=.4)
