"""winding: a body with height, seen from above, known only by the thread wound round it.
A turn of thread is a level line of (direction . (x, y, height)). Later bundles cover earlier ones."""
from nottext_core import *
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter as gf, map_coordinates as mc
from skimage.measure import find_contours
import shapely
def lump(P, n=260, round_=.35, flat=.5, tilt=0., r=None, dents=0):
    """height field of an inflated or chamfered body. returns grid, extent"""
    a, b, c, d = P.bounds; m = .12*max(c-a, d-b); a, b, c, d = a-m, b-m, c+m, d+m; h = max(c-a, d-b)/n
    xs, ys = np.arange(a, c, h), np.arange(b, d, h); X, Y = np.meshgrid(xs, ys); M = shapely.contains_xy(P, X, Y); D = edt(M)*h; z = np.minimum(D, flat)
    if round_: z = np.sqrt(np.maximum(0, 1-(1-z/flat)**2))*flat*round_+z*(1-round_)
    if dents:
        for _ in range(dents): i = r.choice(np.flatnonzero(M)); z = z-r.uniform(.1, .35)*np.exp(-((X-X.flat[i])**2+(Y-Y.flat[i])**2)/r.uniform(.02, .09))
    return dict(X=X, Y=Y, z=z, M=M, h=h, o=(a, b))
def bundle(L, th, tip, off, m, d, r, jit=.12):
    """m turns, direction th, leaning by tip, starting at off. returns lines and the ground they cover"""
    f = (np.cos(th)*L["X"]+np.sin(th)*L["Y"])*math.cos(tip)+L["z"]*math.sin(tip); lo, hi = off, off+m*d; S = []; M = L["M"]; g = np.where(M, f, np.nan)
    for i in range(m+1):
        for c in find_contours(g, lo+(i+r.normal(0, jit))*d):
            if len(c) > 5: S.append(c[:, ::-1]*L["h"]+L["o"])
    return S, (f, lo-.5*d, hi+.5*d)
def cover(S, cov, L):
    f, lo, hi = cov; out = []; h = L["h"]
    for q in S:
        g = mc(f, ((q-L["o"])/h)[:, ::-1].T, order=1, mode="nearest"); ok = (g < lo) | (g > hi); cut = np.flatnonzero(np.diff(ok.astype(int)))+1
        for a, b in zip(np.r_[0, cut], np.r_[cut, len(q)]):
            if ok[a] and b-a > 3: out.append(q[a:b])
    return out
def wind(P, r, n=10, d=.03, turns=(5, 25), habit=.6, tips=.9, fine=None, bare=0, **kw):
    L = lump(P, r=r, **kw); S = []; th = r.uniform(0, 6.3); Mz = L["M"]; a0 = th
    for k in range(n):
        th = a0+r.normal(0, .35) if r.random() < habit else r.uniform(0, 6.3); tip = r.uniform(-tips, tips); dd = d*(r.choice(fine) if fine is not None else 1)
        f = (np.cos(th)*L["X"]+np.sin(th)*L["Y"])*math.cos(tip)+L["z"]*math.sin(tip); v = f[Mz]; m = int(r.integers(*turns)); lo = r.uniform(v.min(), max(v.min()+1e-3, v.max()-m*dd*.7))
        B, cov = bundle(L, th, tip, lo, m, dd, r); S = cover(S, cov, L)+B
    return S
def place(S, x, y, s, t=0): return [rot(np.asarray(q), t)*s+[x, y] for q in S]
