"""a rigid solid thrown about; it is never drawn, only the ways its points went."""
from volume import *

@njit(cache=True)
def ground(kind, x, z, prm):
    """floor height (y down) at x,z"""
    if kind == 0: return prm[0]
    if kind == 1:  # stairs going down to the right
        return prm[0]+prm[2]*math.floor(max(min((x-prm[3])/prm[1], prm[4]), 0))
    return prm[0]+prm[1]*math.sin(x/prm[2]+z/prm[3])

@njit(cache=True)
def tumble(cor, I, x, v, q, w, n, dt, g, kind, prm, wall, kn, damp, mu, sub):
    """penalty contacts at the corners; walls keep x and z. y down. records pose"""
    O = np.zeros((n, 7)); x = x.copy(); v = v.copy(); q = q.copy(); w = w.copy()
    for i in range(n):
        for _ in range(sub):
            a, b, c, d = q
            R = np.array([[1-2*(c*c+d*d), 2*(b*c-d*a), 2*(b*d+c*a)], [2*(b*c+d*a), 1-2*(b*b+d*d), 2*(c*d-b*a)], [2*(b*d-c*a), 2*(c*d+b*a), 1-2*(b*b+c*c)]])
            F = np.array([0., g, 0.]); T = np.zeros(3)
            for k in range(len(cor)):
                r = R@cor[k]; p = x+r; vp = v+np.cross(w, r)
                y = ground(kind, p[0], p[2], prm); pen = p[1]-y
                if 0 < pen:
                    pen = min(pen, 6.)
                    N = max(kn*pen+damp*vp[1], 0.); s = math.sqrt(vp[0]**2+vp[2]**2)+1.
                    f = np.array([-mu*N*vp[0]/s, -N, -mu*N*vp[2]/s]); F += f; T += np.cross(r, f)
                for ax in (0, 2):
                    e = p[ax]-min(max(p[ax], wall[ax]), wall[ax+1])
                    if e != 0:
                        f = np.zeros(3); f[ax] = -kn*max(min(e, 6.), -6.)-damp*vp[ax]*.3; F += f; T += np.cross(r, f)
            L = R.T@T; wb = R.T@w
            wb = wb+dt*(L-np.cross(wb, I*wb))/I
            w = R@wb; v = v+dt*F; x = x+dt*v
            dq = np.array([-w[0]*b-w[1]*c-w[2]*d, w[0]*a+w[1]*d-w[2]*c, -w[0]*d+w[1]*a+w[2]*b, w[0]*c-w[1]*b+w[2]*a])*.5
            q = q+dt*dq; q /= math.sqrt((q*q).sum())
        O[i, :3] = x; O[i, 3:] = q
    return O

def trace(O, p): return np.array([o[:3]+qm(o[3:])@p for o in O])
def resample(p, d=.5):
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p[:, :3], axis=0), axis=1))]; u = np.arange(0, s[-1], d)
    return np.c_[tuple(np.interp(u, s, p[:, i]) for i in range(p.shape[1]))]
def box8(a, b, c): return np.array([[i*a, j*b, k*c] for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], float)
def cam(p, ay=.5, ax=.35, about=(150, 109, 0)):
    a = np.array(about, float); q = p-a
    c, s = math.cos(ay), math.sin(ay); q = np.c_[c*q[:, 0]+s*q[:, 2], q[:, 1], -s*q[:, 0]+c*q[:, 2]]
    c, s = math.cos(ax), math.sin(ax); q = np.c_[q[:, 0], c*q[:, 1]+s*q[:, 2], -s*q[:, 1]+c*q[:, 2]]
    return q+a
def run(r, dims, x, v, n=1400, g=600., kind=0, prm=(190., 0, 1, 1, 0), wall=(20., 280., -60., 60.), w=None, mu=.4, damp=6., kn=4000., shape=None, dt=1/4000, sub=10):
    cor = box8(*dims) if shape is None else shape; a, b, c = dims; I = np.array([b*b+c*c, a*a+c*c, a*a+b*b])/3
    q = r.normal(size=4); q /= np.linalg.norm(q)
    return cor, tumble(cor, I, np.array(x, float), np.array(v, float), q, r.normal(0, 6, 3) if w is None else np.array(w, float), n, dt, g, kind, np.array(prm, float), np.array(wall, float), kn, damp, mu, sub)
