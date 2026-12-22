"""nottext: small bodies that are never drawn, only handled.
A flat unevenly weighted thing lies on the paper. A finger pushes it towards a place it never quite
reaches, walks round it at a small distance, pushes again. Only the finger leaves ink."""
import sys, math
from pathlib import Path
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter1d as gf1
from shapely.geometry import Polygon, LineString, Point, MultiPolygon, box
from shapely import affinity as af
from shapely.ops import unary_union
sys.path.insert(0, str(Path(__file__).parent))
import ink
PY = "nottext"

def rot(p, t):
    c, s = math.cos(t), math.sin(t); return np.c_[p[:, 0]*c - p[:, 1]*s, p[:, 0]*s + p[:, 1]*c]
def soft(p, s=.8):
    p = np.asarray(p, float); return gf1(p, s, axis=0, mode="nearest") if len(p) > 3 else p
def big(P):
    return max(P.geoms, key=lambda g: g.area) if hasattr(P, "geoms") else P
def res(xy, d):
    L = LineString(xy); n = max(2, int(L.length/d)); return np.array([L.interpolate(i/n, normalized=True).coords[0] for i in range(n+1)])

def body(r, s, kind=None):
    """one thing: a few plain pieces stuck together, then something taken out of it. Unit ~ radius s."""
    k = r.integers(7) if kind is None else kind
    def bx(w, h, x=0, y=0, a=0): return af.rotate(box(x-w/2, y-h/2, x+w/2, y+h/2), a, origin=(x, y))
    def dc(q, x=0, y=0): return Point(x, y).buffer(q, quad_segs=10)
    def tri(a, x=0, y=0, w=1, h=1): return af.rotate(Polygon([(x-w/2, y+h/2), (x+w*r.uniform(-.5, .5), y-h/2), (x+w/2, y+h/2)]), a, origin=(x, y))
    u = r.uniform
    if k == 0:   # slab with a heel and a bite
        P = bx(1.7, u(.5, .8), 0, 0, u(-12, 12)).union(bx(u(.4, .7), u(.7, 1.1), u(-.7, -.4), -.5, u(-20, 20))).difference(dc(u(.18, .32), u(.1, .5), u(.2, .45)))
    elif k == 1: # collar: disc, off-centre hole, flat cut
        P = dc(.95).difference(dc(u(.25, .45), u(-.3, .3), u(-.3, .3))).difference(bx(2.4, .6, 0, u(.85, 1.0), u(-25, 25))).union(bx(u(.4, .8), .4, u(.6, .9), u(-.6, -.2), u(-30, 30)))
    elif k == 2: # wedge with slot
        P = tri(u(-25, 25), 0, 0, 1.9, u(1.2, 1.8)).difference(bx(u(.16, .28), 1.1, u(-.2, .3), u(.4, .8), u(-20, 20)))
    elif k == 3: # two lumps and a neck
        P = dc(u(.45, .65), -.55, u(-.3, .3)).union(bx(1.1, u(.25, .4), 0, 0, u(-20, 20))).union(bx(u(.6, .9), u(.7, 1.3), .65, 0, u(-30, 30)))
    elif k == 4: # window frame gone wrong
        P = bx(1.6, u(1.2, 1.7), 0, 0, u(-8, 8)).difference(bx(u(.5, .9), u(.4, .7), u(-.15, .2), u(-.2, .2), u(-20, 20))).difference(tri(u(0, 360), u(.5, .9), u(-.9, -.5), .9, .9))
    elif k == 5: # faceted stone
        a = np.sort(u(0, 2*np.pi, 6) * .35 + np.arange(6)*np.pi/3); q = u(.6, 1.1, 6); P = Polygon(np.c_[np.cos(a)*q, np.sin(a)*q*u(.6, 1)])
    else:        # hook: bent bar with a foot
        P = bx(.45, 1.7, -.4, 0, u(-10, 10)).union(bx(1.2, .42, .1, -.7, u(-15, 15))).union(tri(u(150, 210), .6, -.35, .7, .8)).union(bx(.8, .3, -.4, .75, u(-20, 10)))
    P = big(P.buffer(0)); c = P.centroid; P = af.rotate(af.translate(P, -c.x, -c.y), r.uniform(-180, 180) if kind is None else 0, origin=(0, 0))
    return af.scale(P, s, s, origin=(0, 0))

@njit(cache=True)
def _step(q, cx, cy, c2, bx, by, vx0, vy0):
    t = q[2]; cs, sn = math.cos(t), math.sin(t); dx, dy = bx-cx, by-cy; rx, ry = dx*cs-dy*sn, dx*sn+dy*cs
    D = c2+rx*rx+ry*ry; vx = ((c2+rx*rx)*vx0+rx*ry*vy0)/D; vy = (rx*ry*vx0+(c2+ry*ry)*vy0)/D; w = (rx*vy-ry*vx)/c2
    gx = q[0]+cx*cs-cy*sn+vx; gy = q[1]+cx*sn+cy*cs+vy; T = t+w; C, S = math.cos(T), math.sin(T)
    return np.array([gx-(cx*C-cy*S), gy-(cx*S+cy*C), T])
@njit(cache=True)
def _err(q, g, L):
    d = (q[2]-g[2]+math.pi) % (2*math.pi)-math.pi; return math.hypot(q[0]-g[0], q[1]-g[1])+.55*L*abs(d)
@njit(cache=True)
def _plan(q, g, L, gx, gy, c2, A, N, hand, look, step, reach):
    e0 = _err(q, g, L); best = -1e9; bi = 0; bd = 0.
    cs, sn = math.cos(q[2]), math.sin(q[2])
    for i in range(len(A)):
        px, py = A[i, 0]*cs-A[i, 1]*sn+q[0], A[i, 0]*sn+A[i, 1]*cs+q[1]; far = math.hypot(px-hand[0], py-hand[1])
        for da in (-.45, 0., .45):
            c, s = math.cos(da), math.sin(da); dx, dy = N[i, 0]*c-N[i, 1]*s, N[i, 0]*s+N[i, 1]*c
            qq = q.copy(); m = e0
            for k in range(look):
                C, S = math.cos(qq[2]), math.sin(qq[2])
                qq = _step(qq, gx, gy, c2, A[i, 0], A[i, 1], (dx*C-dy*S)*step, (dx*S+dy*C)*step); e = _err(qq, g, L)
                if e > m: break
                m = e
            v = e0-m-reach*far
            if v > best: best, bi, bd = v, i, da
    return bi, bd

class Thing:
    def __init__(s, P, r, gap=2.5, lop=.45, ncon=28):
        s.P = P; s.r = r; s.gap = gap; s.L = np.hypot(*np.array(P.exterior.coords).T).max()
        s.com = np.array([r.uniform(-lop, lop), r.uniform(-lop, lop)*.6])*s.L; s.guess = np.zeros(2); s.c2 = (s.L*.55)**2
        s.rings = []; A = []; N = []; K = []
        def ring(line, off, sign, idx):
            T = line.length; n = max(5, int(ncon*T/P.exterior.length))
            for i in range(n):
                a = np.array(line.interpolate((i+.3)*T/n).coords[0]); b = np.array(line.interpolate(((i+.3)*T/n+.05*s.L/10) % T).coords[0])
                t = (b-a)/max(1e-9, np.hypot(*(b-a))); nn = np.array([-t[1], t[0]])
                if not P.contains(Point(a+nn*.03*s.L)): nn = -nn
                A.append(a); N.append(nn); K.append(idx)
            s.rings.append(off)
        ring(LineString(P.exterior.coords), LineString(big(P.buffer(gap, quad_segs=6)).exterior.coords), 1, 0)
        for h in P.interiors:
            q = Polygon(h).buffer(-gap*.45)
            if q.is_empty: continue
            ring(LineString(h.coords), LineString(big(q).exterior.coords), -1, len(s.rings))
        s.A, s.N, s.K = np.array(A), np.array(N), np.array(K)
    def world(s, p, q=None):
        q = s.q if q is None else q; return rot(np.atleast_2d(p), q[2])+q[:2]
    def local(s, p):
        return rot(np.atleast_2d(np.asarray(p)-s.q[:2]), -s.q[2])
    def walk(s, a, b, k):
        R = s.rings[k]; T = R.length; sa, sb = R.project(Point(a)), R.project(Point(b)); d = (sb-sa) % T
        if d > T/2: d -= T
        n = max(2, int(abs(d)/1.)); return np.array([R.interpolate((sa+d*i/n) % T).coords[0] for i in range(n+1)])
    def handle(s, start, goal, hand, n=40, tol=.5, look=13, reach=.018, learn=(.05, .35), over=3, wob=0., goals=None):
        """push n times. returns list of strokes (new stroke when the finger must lift into a hole), poses"""
        r = s.r; s.q = np.array(start, float); goal = np.array(goal, float); T = [[np.array(hand, float)]]; poses = [s.q.copy()]; ring = -1
        for k in range(n):
            if goals is not None: goal = np.array(goals(k), float)
            g = goal+np.r_[r.normal(0, wob, 2), r.normal(0, wob/s.L)] if wob else goal
            if _err(s.q, g, s.L) < tol: 
                if goals is None: break
                continue
            i, da = _plan(s.q, g, s.L, *s.guess, s.c2, s.A, s.N, T[-1][-1], look, 2., reach)
            a, nn, kk = s.A[i], s.N[i], s.K[i]; d = nn*math.cos(da)+np.array([-nn[1], nn[0]])*math.sin(da)
            h = s.local(T[-1][-1])[0]
            if kk != ring and (ring > 0 or kk > 0):
                R = s.rings[kk]; h = np.array(R.interpolate(R.project(Point(a))+s.r.uniform(-.5, .5)*R.length).coords[0]) if kk else a; T.append([])
            ring = kk
            T[-1] += list(s.world(s.walk(h, a, kk)))
            m = _err(s.q, g, s.L); worse = 0
            for _ in range(400):
                wd = rot(d[None], s.q[2])[0]*.8; s.q = _step(s.q, *s.com, s.c2, *a, *wd); T[-1].append(s.world(a)[0]); poses.append(s.q.copy())
                e = _err(s.q, g, s.L); worse = worse+1 if e > m-1e-3 else 0; m = min(m, e)
                if worse > over: break
            s.guess = s.guess+(s.com-s.guess)*r.uniform(*learn); T[-1].append(T[-1][-1]-rot(d[None], s.q[2])[0]*s.gap*.9)
        return [np.array(t) for t in T if len(t) > 1], np.array(poses)

def go(name, S, size, seed, pen=.35, **p):
    f = ink.save(PY, name, S, size, seed=seed, params=p, pen=pen); print(f.stem, len(S), flush=True); return f
def look(names, out, cell=760, cols=3):
    from PIL import Image
    ims = [Image.open(ink.ROOT/PY/"all"/f"{n}.jpg") for n in names]; rows = math.ceil(len(ims)/cols); W = Image.new("RGB", (cell*cols, cell*rows), "#888")
    for i, m in enumerate(ims): m.thumbnail((cell-8, cell-8)); W.paste(m, ((i % cols)*cell, (i//cols)*cell))
    W.save(out)
