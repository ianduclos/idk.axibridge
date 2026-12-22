"""One finger putting flat things where they should go. The thing is heavier on one side than the
finger believes, so it swings, and the finger has to walk round and correct."""
from errand import *
from shapely.geometry import Polygon, LineString, Point

def shape(r, s):
    k = r.integers(4)
    if k == 0: p = [(-s, -s*.3), (s, -s*.3), (s, s*.3), (-s, s*.3)]
    elif k == 1: p = [(-s, -s*.7), (s*.2, -s*.9), (s, s*.1), (s*.1, s*.8), (-s*.8, s*.5)]
    elif k == 2: p = [(-s, -s*.8), (-s*.4, -s*.8), (-s*.4, s*.2), (s, s*.2), (s, s*.8), (-s, s*.8)]
    else: p = [(-s, s*.6), (0, -s), (s, s*.6)]
    return np.array(p, float) - np.mean(p, 0)

def rot(p, t):
    c, s = np.cos(t), np.sin(t); return np.c_[p[:, 0]*c - p[:, 1]*s, p[:, 0]*s + p[:, 1]*c]

def step(q, com, c2, rb, v):
    """quasi-static push: contact rb (body), finger velocity v (world)"""
    t = q[2]; cs, sn = math.cos(t), math.sin(t)
    d = rb - com; rx, ry = d[0]*cs - d[1]*sn, d[0]*sn + d[1]*cs
    D = c2 + rx*rx + ry*ry
    vx = ((c2 + rx*rx)*v[0] + rx*ry*v[1]) / D; vy = (rx*ry*v[0] + (c2 + ry*ry)*v[1]) / D
    w = (rx*vy - ry*vx) / c2
    # com moves by (vx,vy); q is the pose of the body origin
    g = np.array([q[0] + com[0]*cs - com[1]*sn + vx, q[1] + com[0]*sn + com[1]*cs + vy])
    T = t + w
    return np.array([g[0] - (com[0]*math.cos(T) - com[1]*math.sin(T)), g[1] - (com[0]*math.sin(T) + com[1]*math.cos(T)), T])

def err(q, g, L, wrap=2*np.pi):
    d = (q[2] - g[2] + wrap/2) % wrap - wrap/2
    return math.hypot(q[0]-g[0], q[1]-g[1]) + .55*L*abs(d)

def around(poly, a, b, gap):
    """walk round the thing without touching it"""
    ring = LineString(np.array(poly.buffer(gap, quad_segs=6).exterior.coords)); T = ring.length
    sa, sb = ring.project(Point(a)), ring.project(Point(b))
    d = (sb - sa) % T
    if d > T/2: d -= T
    n = max(2, int(abs(d)/1.2))
    return np.array([ring.interpolate((sa + d*i/n) % T).coords[0] for i in range(n+1)])

def job(shp, start, goal, r, hand, lop=.45, tol=2.2, maxp=60, gap=3.5, patience=26):
    """returns finger trace, poses, spans of finger trace that were pushes"""
    s = np.hypot(*shp.T).max(); P = Polygon(shp)
    com = np.array([r.uniform(-lop, lop)*s, r.uniform(-lop, lop)*s*.6]); c2 = (s*.55)**2
    guess = np.zeros(2)                       # what the finger believes
    ring = LineString(np.r_[shp, shp[:1]]); n = 28
    con = []
    for i in range(n):
        u = i*ring.length/n + .3; a = np.array(ring.interpolate(u).coords[0]); b = np.array(ring.interpolate(u+.2).coords[0])
        t = (b-a)/np.hypot(*(b-a)); nn = np.array([-t[1], t[0]])
        if not P.contains(Point(a+nn*.5)): nn = -nn
        con.append((a, nn))
    q = np.array(start, float); tr = [np.array(hand, float)]; poses = [q.copy()]; spans = []
    for k in range(maxp):
        e0 = err(q, goal, s)
        if e0 < tol: break
        best = None
        for a, nn in con:
            for da in (-.45, 0, .45):
                d = nn*math.cos(da) + np.array([-nn[1], nn[0]])*math.sin(da)
                qq = q.copy(); m = e0; 
                for i in range(int(patience/2)):
                    wd = rot(d[None], qq[2])[0]*2
                    qq = step(qq, guess, c2, a, wd); e = err(qq, goal, s)
                    if e > m: break
                    m = e
                gain = e0 - m - .06*np.hypot(*(rot(a[None], q[2])[0] + q[:2] - tr[-1]))*.3
                if best is None or gain > best[0]: best = (gain, a, d)
        _, a, d = best
        poly = Polygon(rot(shp, q[2]) + q[:2]); c = rot(a[None], q[2])[0] + q[:2]
        if poly.buffer(gap+2).contains(Point(tr[-1])): tr += list(around(poly, tr[-1], c, gap))
        else:
            ring2 = poly.buffer(gap); p0 = np.array(ring2.exterior.interpolate(ring2.exterior.project(Point(tr[-1]))).coords[0])
            tr.append(p0); tr += list(around(poly, p0, c, gap))
        i0 = len(tr); m = e0; worse = 0
        q0 = q.copy(); th0 = q[2]
        for i in range(160):
            wd = rot(d[None], q[2])[0]*.8
            q = step(q, com, c2, a, wd); tr.append(rot(a[None], q[2])[0] + q[:2]); poses.append(q.copy())
            e = err(q, goal, s)
            worse = worse + 1 if e > m - 1e-3 else 0; m = min(m, e)
            if worse > 3: break
        spans.append((i0, len(tr)))
        guess = guess + (com - guess)*r.uniform(.05, .35)  # it learns the weight, slowly
        wd = rot(d[None], q[2])[0]; tr.append(tr[-1] - wd*gap)
    return np.array(tr), np.array(poses), spans, com
