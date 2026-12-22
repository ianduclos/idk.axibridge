"""things thrown at hidden things. flight = curves of a few points; everything else is optional."""
from volume_tumble import *

@njit(cache=True)
def fly(cor, I, x, v, q, w, n, dt, g, B, kn, damp, mu, sub, drag):
    O = np.zeros((n, 8)); x = x.copy(); v = v.copy(); q = q.copy(); w = w.copy()
    for i in range(n):
        hit = 0.
        for _ in range(sub):
            a, b, c, d = q
            R = np.array([[1-2*(c*c+d*d), 2*(b*c-d*a), 2*(b*d+c*a)], [2*(b*c+d*a), 1-2*(b*b+d*d), 2*(c*d-b*a)], [2*(b*d-c*a), 2*(c*d+b*a), 1-2*(b*b+c*c)]])
            F = np.array([0., g, 0.])-drag*v; T = np.zeros(3)
            for k in range(len(cor)):
                r = R@cor[k]; p = x+r; f = sd(B, p[0], p[1], p[2])
                if f < 0:
                    nn = np.array(grad(B, p[0], p[1], p[2])); vp = v+np.cross(w, r); vn = (vp*nn).sum(); vt = vp-nn*vn
                    N = min(max(-kn*max(f, -6.)-damp*vn, 0.), 60000.); s = math.sqrt((vt*vt).sum())+1.
                    G = nn*N-vt*(mu*N/s); F += G; T += np.cross(r, G); hit = max(hit, N)
            L = R.T@T; wb = R.T@w; wb = wb+dt*(L-np.cross(wb, I*wb))/I
            m = math.sqrt((wb*wb).sum())
            if m > 40: wb *= 40/m
            w = R@wb; v = v+dt*F; x = x+dt*v
            dq = np.array([-w[0]*b-w[1]*c-w[2]*d, w[0]*a+w[1]*d-w[2]*c, -w[0]*d+w[1]*a+w[2]*b, w[0]*c-w[1]*b+w[2]*a])*.5
            q = q+dt*dq; q /= math.sqrt((q*q).sum())
        O[i, :3] = x; O[i, 3:7] = q; O[i, 7] = hit
    return O

FLOOR = lambda y: body(0, (150, y+300, 0), np.eye(3), (900, 300, 900), 0)
def toss(r, cor, B, x, v, n=1000, g=600., mu=.35, damp=8., kn=4000., spin=6, w=None, q=None, dt=1/4000, sub=10, drag=0.):
    c = cor-cor.mean(0); I = np.array([(c[:, 1]**2+c[:, 2]**2).mean(), (c[:, 0]**2+c[:, 2]**2).mean(), (c[:, 0]**2+c[:, 1]**2).mean()])+4.
    if q is None: q = r.normal(size=4)
    return fly(c, I, np.array(x, float), np.array(v, float), q/np.linalg.norm(q), r.normal(0, spin, 3) if w is None else np.array(w, float), n, dt, g, np.array(B), kn, damp, mu, sub, drag)
def way(O, p): return np.array([o[:3]+qm(o[3:7])@p for o in O])
def bangs(O, least=8, gap=14):
    h = O[:, 7]; out_ = []
    for i in np.argsort(-h):
        if h[i] <= 0 or len(out_) >= least: break
        if all(abs(i-j) > gap for j in out_): out_.append(i)
    return sorted(out_)
EDGE = [(0, 1), (0, 2), (0, 4), (1, 3), (1, 5), (2, 3), (2, 6), (3, 7), (4, 5), (4, 6), (5, 7), (6, 7)]
FACE = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
def seg(a, b, d=.5): n = max(3, int(np.linalg.norm(b-a)/d)); return a+(b-a)*np.linspace(0, 1, n)[:, None]
def solid_edges(c8):
    """visible edges of a convex box whose corners are already in camera space"""
    vis = set()
    for f in FACE:
        a, b, c = c8[list(f[:3])]; m = np.cross(b-a, c-b)
        if m@(c8[list(f)].mean(0)-c8.mean(0)) < 0: m = -m
        if m[2] > 0: vis |= {tuple(sorted((f[i], f[(i+1) % 4]))) for i in range(4)}
    return [seg(c8[a], c8[b]) for a, b in vis]
def hull(c8):
    from shapely.geometry import MultiPoint
    return MultiPoint(c8[:, :2]).convex_hull
def minus(S, poly):
    """strokes with a region taken out"""
    from shapely import contains_xy, prepare
    prepare(poly); R = []
    for s in S:
        p = s["p"]; R += [dict(s, p=q) for q in runs(p, ~contains_xy(poly, p[:, 0], p[:, 1]))]
    return R
def fit(C, size, m=12, up=9.):
    """move and scale a group of 3D lines to a sheet, together"""
    A = np.vstack(C)[:, :2]; lo, hi = A.min(0), A.max(0); k = min(((np.array(size)-2*m)/(hi-lo)).min(), up); o = np.array(size)/2-(lo+hi)/2*k
    return [np.c_[c[:, :2]*k+o, c[:, 2]*k] for c in C], k, o
CHAIR = np.array([(-20, 0, -20), (20, 0, -20), (-20, 0, 20), (20, 0, 20), (-20, 40, -20), (20, 40, -20), (-20, 40, 20), (20, 40, 20), (-20, -45, -20), (20, -45, -20)], float)
