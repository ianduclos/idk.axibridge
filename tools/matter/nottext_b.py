from nottext_core import *
import shapely
from scipy.spatial import ConvexHull
# b: other ways of handling a small thing
def resample(c, n):
    c = np.r_[c, c[:1]]; d = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]; u = np.linspace(0, d[-1], n, endpoint=False)
    return np.c_[np.interp(u, d, c[:, 0]), np.interp(u, d, c[:, 1])]
def area(c): x, y = c.T; return .5*np.sum(x*np.roll(y, -1)-y*np.roll(x, -1))
def normals(c):
    t = np.roll(c, -1, 0)-np.roll(c, 1, 0); t /= np.hypot(*t.T)[:, None]+1e-9; return np.c_[t[:, 1], -t[:, 0]]*np.sign(area(c))
def knead(P, r, n=60, gap=.07, deep=.3, wide=.16, soft_=.6, fav=2):
    """soft thing in the hand. the finger presses, what goes in here comes out elsewhere. unit size."""
    N = 240; c = resample(np.array(P.exterior.coords)[:-1], N); A = abs(area(c)); T = []; at = r.integers(N); spots = r.integers(0, N, fav); snaps = [c.copy()]
    for k in range(n):
        to = int(spots[r.integers(fav)]+r.normal(0, N*.05)) % N if r.random() < .6 else int(r.integers(N))
        d = (to-at+N//2) % N-N//2; nn = normals(c); idx = (at+np.arange(0, abs(d)+1)*np.sign(d)).astype(int) % N
        T += list(c[idx]+nn[idx]*gap*(1+.3*np.sin(np.arange(len(idx))/9+k))[:, None])
        q = deep*r.uniform(.3, 1); w = np.exp(-.5*(np.linalg.norm(c-c[to], axis=1)/wide)**2); v = -nn[to]*q
        T += [c[to]+v*u for u in np.linspace(0, 1, 6)]; c = c+w[:, None]*v
        lap = np.roll(c, 1, 0)+np.roll(c, -1, 0)-2*c; c = c+.45*soft_*lap
        for _ in range(4): c = c+normals(c)*((A-abs(area(c)))/np.sum(np.hypot(*np.diff(np.r_[c, c[:1]], axis=0).T)))
        c = resample(c, N); s = np.argmin(np.linalg.norm(c-T[-1], axis=1)); at = int(s)
        spots = (spots+0) % N; snaps.append(c.copy())
    return np.array(T), snaps
def R3(a, b, c):
    ca, sa, cb, sb, cc, sc = *(f(a) for f in (math.cos, math.sin)), *(f(b) for f in (math.cos, math.sin)), *(f(c) for f in (math.cos, math.sin))
    return np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]]) @ np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
def turned(P, h, r, n=200, pose=(.7, .5, .2), sway=.12, memory=.7, walk=.02):
    """a slab with thickness, turned a little in the hand while a finger runs along the edges it can see"""
    rings = [np.array(g.coords)[:-1] for g in [P.simplify(.03).exterior, *[i.simplify(.03) for i in P.interiors]]]; V = []; E = []
    for c in rings:
        o = len(V); m = len(c); V += [(*p, -h/2) for p in c]+[(*p, h/2) for p in c]
        for i in range(m): j = (i+1) % m; E += [(o+i, o+j), (o+m+i, o+m+j), (o+i, o+m+i)]
    V = np.array(V); nb = {i: [] for i in range(len(V))}
    for a, b in E: nb[a].append(b); nb[b].append(a)
    use = {}; Q = P.buffer(-.012); S = []; cur = []; at = int(r.integers(len(V))); prev = -1; a = np.array(pose, float); a0 = a.copy()
    for k in range(n):
        a = a+r.normal(0, sway*.35, 3)+(a0-a)*.1; a0 = a0+r.normal(0, walk, 3)
        w = np.array([(.15 if b == prev else 1)*(1+memory*use.get((min(at, b), max(at, b)), 0)) for b in nb[at]]); b = nb[at][r.choice(len(w), p=w/w.sum())]
        M = R3(*a); u = np.linspace(-.02, 1.02, max(4, int(np.linalg.norm(V[b]-V[at])/.05)))[:, None]; p = V[at]*(1-u)+V[b]*u
        ray = M[2]; vis = np.ones(len(p), bool)
        for s in np.linspace(.03, 2.6, 40):
            z = p+ray*s; hit = (np.abs(z[:, 2]) < h/2-.01) & shapely.contains_xy(Q, z[:, 0], z[:, 1]); vis &= ~hit
        xy = (p @ M.T)[:, :2]
        for q, ok in zip(xy, vis):
            if ok: cur.append(q)
            elif cur: S.append(np.array(cur)); cur = []
        key = (min(at, b), max(at, b)); use[key] = use.get(key, 0)+1; prev, at = at, b
    if cur: S.append(np.array(cur))
    return [q for q in S if len(q) > 2]
def clip(S, B, keep=False):
    out = []
    for q in S:
        g = LineString(q); g = g.intersection(B) if keep else g.difference(B)
        for h in getattr(g, "geoms", [g]):
            if h.geom_type == "LineString" and h.length > .004: out.append(np.array(h.coords))
    return out
def bound(r, n=14, pts=9, turns=(6, 18), d=.035, squash=None):
    """a hard lump wound with thread, one bundle over another. only the near side is seen."""
    X = r.normal(size=(pts, 3)); X = X/np.linalg.norm(X, axis=1)[:, None]*r.uniform(.6, 1, pts)[:, None]*(np.array([1, .75, .8]) if squash is None else squash)
    H = ConvexHull(X); front = [t for t, e in zip(H.simplices, H.equations) if e[2] > 1e-6]; S = []
    def cut(nv, off):
        segs = []
        for t in front:
            q = X[t]; s = q @ nv-off; p = []
            for i in range(3):
                j = (i+1) % 3
                if s[i]*s[j] < 0: p.append(q[i]+(q[j]-q[i])*s[i]/(s[i]-s[j]))
            if len(p) == 2: segs.append(p)
        if not segs: return None
        L = shapely.line_merge(shapely.MultiLineString([[tuple(np.round(a[:2], 7)), tuple(np.round(b[:2], 7))] for a, b in segs])); L = max(getattr(L, "geoms", [L]), key=lambda g: g.length)
        return np.array(L.coords)
    ax = r.normal(size=3)
    for b in range(n):
        ax = ax*.35+r.normal(size=3)*[1, 1, .35]; nv = ax/np.linalg.norm(ax); lim = X @ nv; o = r.uniform(lim.min()*.8, lim.max()*.6); m = int(r.integers(*turns)); L = []
        for i in range(m):
            tilt = nv+r.normal(0, .012, 3); c = cut(tilt/np.linalg.norm(tilt), o+i*d*r.uniform(.8, 1.2))
            if c is not None: L.append(c)
        if len(L) < 2: continue
        e = L[-1] if np.dot(L[0][-1]-L[0][0], L[-1][-1]-L[-1][0]) > 0 else L[-1][::-1]
        B = Polygon(np.r_[L[0], e[::-1]]).buffer(d*.5); S = clip(S, B)+L
    return S
def rehearse(r, n=30, nodes=6, k=70, damp=9, drift=.03):
    """a short movement done over and over. it copies what the hand did last time more than what it was meant to be"""
    a = r.normal(0, .6, (nodes, 2)); a[:, 0] += np.linspace(-.5, .5, nodes); p = a[0].copy(); v = np.zeros(2); T = []
    for j in range(n):
        for i in range(nodes):
            near = 9
            for t in range(90):
                v += ((a[i]-p)*k-v*damp)*.012; p = p+v*.012; T.append(p.copy()); dd = np.hypot(*(p-a[i]))
                if dd > near and near < .3: break
                near = dd
            a[i] += (p-a[i])*.12+r.normal(0, drift, 2)
    return np.array(T)
def at(S, x, y, s): return [np.asarray(q)*s+[x, y] for q in S]
if __name__ == "__main__":
    w = sys.argv[2]; r = np.random.default_rng(7); S = []
    if w == "knead":
        for i in range(6): T, sn = knead(body(r, 1, [0, 3, 6, 2, 4, 5][i]), r, 25+i*18); S += at([soft(T, .7)], 42+88*(i % 3), 45+80*(i//3), 26)
        go("b01-knead", S, (260, 170), 7)
        S = []; T, sn = knead(body(r, 1, 6), r, 220, gap=.05, deep=.4, wide=.2, fav=4); go("b02-knead-one", at([soft(T)], 110, 105, 72), (220, 210), 7)
    if w == "turned":
        for i in range(6): S += at(turned(body(r, 1, i+1 if i < 6 else 0), r.uniform(.3, .9), r, 160, pose=r.uniform(-1, 1, 3)), 45+85*(i % 3), 45+80*(i//3), 28)
        go("b03-turned", S, (260, 170), 7)
        go("b04-turned-one", at(turned(body(r, 1, 6), .7, r, 700, pose=(.8, .5, .3), sway=.1, walk=.012), 110, 105, 72), (220, 210), 7)
    if w == "bound":
        for i in range(6): S += at(bound(r, 5+i*4), 45+85*(i % 3), 45+80*(i//3), 32)
        go("b05-bound", S, (260, 170), 7, pen=.3)
        go("b06-bound-one", at(bound(r, 26, 12, (8, 40), .013), 110, 105, 90), (220, 210), 7, pen=.3)
    if w == "rehearse":
        for i in range(12): S += at([rehearse(r, 8+i*3, 4+i % 4)], 35+50*(i % 5)+10*(i//5), 35+55*(i//5), 15)
        go("b07-rehearse", S, (280, 180), 7, pen=.3)
        go("b08-rehearse-one", at([rehearse(r, 90, 9, drift=.02)], 110, 105, 55), (220, 210), 7, pen=.3)
    if w == "rub":   # one line rubbed to and fro over things under the paper; it catches on their edges
        Bs = [af.translate(body(r, 24), 45+75*(i % 3)+r.normal(0, 5), 42+72*(i//3)+r.normal(0, 5)) for i in range(6)]; U = unary_union(Bs).boundary; y = 8.; T = []; sgn = 1
        while y < 165:
            L = LineString([(8, y), (232, y+r.normal(0, 1.5))]); g = L.intersection(U); xs = sorted((h.centroid.x for h in getattr(g, "geoms", [g]) if not g.is_empty), key=lambda x: sgn*x); T.append((8 if sgn > 0 else 232, y))
            for x in xs:
                for j in range(int(r.integers(4, 9))): T += [(x+sgn*2.6*r.uniform(.4, 1)*(1 if j % 2 == 0 else -1), y+j*.22)]
            T.append((232 if sgn > 0 else 8, y)); sgn = -sgn; y += 1.9
        go("b09-rub", [res(T, .7)+r.normal(0, .06, (len(res(T, .7)), 2))], (240, 172), 7, pen=.3)
