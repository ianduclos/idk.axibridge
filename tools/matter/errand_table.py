"""A table of flat uneven things and one or more hands. Things shove each other; hands knock what they
pass. Each hand has its own idea of where everything belongs, and learns each thing's weight by pushing it."""
from errand_push import *
from errand_hands import Rope

class Thing:
    def __init__(s, shp, q, r, lop=.45):
        s.shp = np.asarray(shp, float)
        if not Polygon(s.shp).is_valid: s.shp = np.array(Polygon(s.shp).convex_hull.exterior.coords)[:-1]
        s.R = np.hypot(*s.shp.T).max(); s.q = np.array(q, float)
        s.P = Polygon(s.shp); s.com = np.array([r.uniform(-lop, lop), r.uniform(-lop, lop)*.6])*s.R; s.c2 = (s.R*.55)**2
        s.log = [s.q.copy()]; s.when = [0]
        ring = LineString(np.r_[s.shp, s.shp[:1]]); s.con = []; n = 26
        for i in range(n):
            u = i*ring.length/n+.3*s.R/20; a = np.array(ring.interpolate(u).coords[0]); b = np.array(ring.interpolate(u+.05).coords[0])
            t = (b-a)/np.hypot(*(b-a)); nn = np.array([-t[1], t[0]])
            s.con.append((a, nn if s.P.contains(Point(a+nn*.02*s.R)) else -nn))
    def poly(s): return Polygon(rot(s.shp, s.q[2])+s.q[:2])
    def shove(s, p, v, t):
        rb = rot((p-s.q[:2])[None], -s.q[2])[0]; s.q = step(s.q, s.com, s.c2, rb, v); s.log.append(s.q.copy()); s.when.append(t)

class Table:
    def __init__(s, things, size, rim=None): s.things, s.size, s.t, s.walkers = things, size, 0, []; s.rim = rim
    def tick(s):
        s.t += 1
        for w in s.walkers: w.step(s)
    def settle(s, k, depth=0):
        """k has moved: whatever it overlaps gets shoved"""
        if depth > 3: return
        A = s.things[k]; PA = None
        if s.rim is not None:                 # the table has a rim
            m = np.minimum(rot(A.shp, A.q[2]).min(0)+A.q[:2]-s.rim, 0); M = np.maximum(rot(A.shp, A.q[2]).max(0)+A.q[:2]-np.array(s.size)+s.rim, 0)
            if m.any() or M.any(): A.q = A.q-np.array([*(m+M), 0]); A.log[-1] = A.q.copy()
        for i, B in enumerate(s.things):
            if i == k or np.hypot(*(A.q[:2]-B.q[:2])) > A.R+B.R: continue
            PA = PA or A.poly(); hit = False
            for _ in range(5):
                I = PA.intersection(B.poly())
                if I.is_empty or I.area < .05: break
                c = np.array(I.centroid.coords[0]); d = B.q[:2]-A.q[:2]; d /= np.hypot(*d)+1e-9
                B.shove(c, d*min(2.5, .3+I.area/(math.sqrt(I.area)+2)), s.t); hit = True
            if hit: s.settle(i, depth+1)

class Hand:
    def __init__(s, p, goals, r, gap=3, turn=0, walk=.02, learn=(.05, .35), clumsy=True, fuss=4, speed=.8, rope=None, greedy=.5):
        s.p = np.array(p, float); s.goals, s.r, s.gap, s.turn, s.walk, s.learn = goals, r, gap, turn, walk, learn
        s.clumsy, s.fuss, s.speed, s.greedy = clumsy, fuss, speed, greedy
        s.tr = [s.p.copy()]; s.kind = [0]; s.guess = {}; s.tired = {}; s.tight = []; s.rope = rope; s.when = [0]
    def go(s, T, q, kind, skip=None):
        """move the finger, knocking things if it is clumsy"""
        q = np.asarray(q, float); n = max(1, int(np.hypot(*(q-s.p))/1.2)); a = s.p.copy()
        for i in range(1, n+1):
            c = a+(q-a)*i/n; v = c-s.p; T.tick()
            if s.clumsy and kind == 0:
                for k, B in enumerate(T.things):
                    if k != skip and np.hypot(*(c-B.q[:2])) < B.R and B.poly().contains(Point(c)):
                        B.shove(c, v, T.t); T.settle(k)
            if s.rope is not None: s.rope.move(s.p, c)
            s.p = c; s.tr.append(c.copy()); s.kind.append(kind); s.when.append(T.t)
    def want(s, T):
        """what bothers it most, less so if far away or tried too often"""
        best = None
        for k, g in s.goals.items():
            B = T.things[k]; e = err(B.q, g, B.R)
            if e < s.fuss: continue
            v = e**s.greedy/(1+s.tired.get(k, 0)*.25)/(30+np.hypot(*(B.q[:2]-s.p)))
            if best is None or v > best[0]: best = (v, k)
        return None if best is None else best[1]
    def act(s, T, k=None):
        k = s.want(T) if k is None else k
        if k is None: return False
        B, g = T.things[k], s.goals[k]; s.tired[k] = s.tired.get(k, 0)+1; gs = s.guess.get(k, np.zeros(2)); e0 = err(B.q, g, B.R); best = None
        h = max(2., B.R/12)
        for a, nn in B.con:
            for da in (-.45, 0, .45):
                d = nn*math.cos(da)+np.array([-nn[1], nn[0]])*math.sin(da); q = B.q.copy(); m = e0
                for i in range(16):
                    q = step(q, gs, B.c2, a, rot(d[None], q[2])[0]*h); e = err(q, g, B.R)
                    if e > m: break
                    m = e
                gain = e0-m-s.walk*np.hypot(*(rot(a[None], B.q[2])[0]+B.q[:2]-s.p))
                if best is None or gain > best[0]: best = (gain, a, d)
        _, a, d = best; P = B.poly(); c = rot(a[None], B.q[2])[0]+B.q[:2]
        rg = P.buffer(s.gap).exterior; p0 = np.array(rg.interpolate(rg.project(Point(s.p))).coords[0])
        if np.hypot(*(p0-s.p)) > .5: s.go(T, p0, 0, k)
        for q in s.round(P, p0, c): s.go(T, q, 0, k)
        s.go(T, c, 0, k); m = e0; worse = 0
        for i in range(400):
            B.shove(s.p, rot(d[None], B.q[2])[0]*s.speed, T.t); T.settle(k)
            s.go(T, rot(a[None], B.q[2])[0]+B.q[:2], 1, k); e = err(B.q, g, B.R)
            worse = worse+1 if e > m-1e-3 else 0; m = min(m, e)
            if worse > 3+B.R/12: break
        s.guess[k] = gs+(B.com-gs)*s.r.uniform(*s.learn); s.go(T, s.p-rot(d[None], B.q[2])[0]*s.gap, 0, k)
        if s.rope is not None: s.tight.append(s.rope.line(s.p))
        return True
    def round(s, P, a, b):
        ring = P.buffer(s.gap, quad_segs=6).exterior; T = ring.length; sa, sb = ring.project(Point(a)), ring.project(Point(b)); d = (sb-sa) % T
        if s.turn == 0: d = d-T if d > T/2 else d
        elif s.turn < 0: d = d-T
        n = max(2, int(abs(d)/1.2))
        return [np.array(ring.interpolate((sa+d*i/n) % T).coords[0]) for i in range(1, n+1)]
    def line(s, sg=.8): return soft(np.array(s.tr), sg)

def drag(B, p, mn=3):
    """the path of a point of a thing, broken where it was left alone a while"""
    L = at(np.array(B.log), p); return L if np.hypot(*np.diff(L, axis=0).T).sum() > mn else None


class Checker:
    """Keeps going back to see whether things are still where it last saw them. They often are not."""
    def __init__(s, p, T, r, speed=1.6, turn=.09, pick=None, loop=True):
        s.p = np.array(p, float); s.r, s.speed, s.turn0 = r, speed, turn; s.h = r.uniform(0, 6.28); s.tr = [s.p.copy()]; s.when = [0]
        s.mem = {k: B.q[:2].copy() for k, B in enumerate(T.things) if pick is None or k in pick}; s.last = {k: -r.uniform(0, 300) for k in s.mem}
        s.worry = {k: 1. for k in s.mem}; s.k = None; s.look = None; s.found = 0; s.loop = loop
    def step(s, T):
        if s.k is None:
            s.k = max((x for x in s.mem), key=lambda k: (T.t-s.last[k])*s.worry[k]/(40+np.hypot(*(s.mem[k]-s.p)))); s.look = None
        B = T.things[s.k]; g = s.mem[s.k]; near = np.hypot(*(B.q[:2]-s.p)) < B.R*.45+3; at_mem = np.hypot(*(g-s.p)) < 7
        if s.look is None and at_mem and not near: s.look = [0., math.atan2(s.p[1]-g[1], s.p[0]-g[0]), s.r.choice([-1, 1])]
        if near:
            moved = np.hypot(*(g-B.q[:2])); s.worry[s.k] = .75*s.worry[s.k]+.03*moved+.1; s.mem[s.k] = B.q[:2].copy(); s.last[s.k] = T.t
            s.found += 1; s.k = None; return
        if s.look is not None:           # not here: go round wider and wider
            L = s.look; rad = 7+4.2*L[0]; L[0] += s.speed/(2*math.pi*rad); L[1] += L[2]*s.speed/rad
            g = g+rad*np.array([math.cos(L[1]), math.sin(L[1])]); g = np.clip(g, 6, np.array(T.size)-6)
        a = math.atan2(*(g-s.p)[::-1]); d = (a-s.h+math.pi) % (2*math.pi)-math.pi; m = s.turn0*(2.2 if s.look is not None else 1)
        s.h += max(-m, min(m, d*.35)); s.p = s.p+s.speed*np.array([math.cos(s.h), math.sin(s.h)]); s.tr.append(s.p.copy()); s.when.append(T.t)

def pose_at(B, t):
    i = np.searchsorted(B.when, t, side="right")-1; return np.array(B.log)[np.maximum(i, 0)]

def lay(T, tr, when, over=True, dens=.5, final=True, seam=True):
    """where a line ends up: on the paper, or on whatever was lying there, which has since been moved"""
    from matplotlib.path import Path as MP
    tr = np.asarray(tr, float); when = np.asarray(when, float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(tr, axis=0).T))]
    n = max(2, int(s[-1]/dens)); u = np.linspace(0, s[-1], n); p = np.c_[np.interp(u, s, tr[:, 0]), np.interp(u, s, tr[:, 1])]; t = np.floor(np.interp(u, s, when)+1e-6)
    who = np.full(n, -1); out = p.copy()
    if over:
        for k, B in enumerate(T.things):
            q = pose_at(B, t); d = p-q[:, :2]; c, sn = np.cos(q[:, 2]), np.sin(q[:, 2]); b = np.c_[d[:, 0]*c+d[:, 1]*sn, -d[:, 0]*sn+d[:, 1]*c]
            m = MP(B.shp).contains_points(b) & (who < 0); who[m] = k; f = B.q; out[m] = rot(b[m], f[2])+f[:2]
    hide = np.zeros(n, bool)
    if final:
        for k, B in enumerate(T.things): hide |= (who < 0) & MP(rot(B.shp, B.q[2])+B.q[:2]).contains_points(p)
    key = np.where(hide, -2, who); L = []; i = 0
    while i < n:
        j = i+1
        while j < n and (key[j] == key[i] or (not seam and key[i] != -2 and key[j] != -2 and np.hypot(*(out[j]-out[j-1])) < .8)) and np.hypot(*(out[j]-out[j-1])) < 4: j += 1
        if key[i] != -2 and j-i > 2: L.append(out[i:j])
        i = j
    return L

class Rounds:
    """The same round, again and again, beside its own last footprints. Calls where it last saw each
    thing; if it is gone, looks about briefly, gives up, and learns of the new place only by passing it."""
    def __init__(s, T, r, stops=None, speed=4., turn=.1, lane=3., give=2.0, sub=1.2, start=None, sight=.6, eager=.3, extra=(), heavy=0., arrive=9.):
        s.arrive = arrive
        s.heavy, s.om = heavy, 0.; s.nT = len(T.things)
        P = np.array([B.q[:2] for B in T.things]+[np.array(e, float) for e in extra]); s.r, s.lane, s.give, s.sub, s.sight, s.eager = r, lane, give, sub, sight, eager
        left = list(range(len(P))) if stops is None else list(stops); s.order = [left.pop(int(r.integers(len(left))))]
        while left: k = min(left, key=lambda k: np.hypot(*(P[k]-P[s.order[-1]]))); s.order.append(k); left.remove(k)
        s.mem = {k: P[k].copy() for k in s.order}; s.i, s.lap = 0, 0; s.speed, s.turn0 = speed, turn
        s.p = np.array(P[s.order[-1]] if start is None else start, float); g = s.mem[s.order[0]]-s.p; s.h = math.atan2(g[1], g[0]); s.tr = [s.p.copy()]; s.when = [0]; s.look = None; s.acc = 0; s.lost = 0
        s.side = r.choice([-1, 1]); s.off = 0.
    def step(s, T):
        s.acc += s.speed
        while s.acc > s.sub: s.acc -= s.sub; s.one(T)
    def one(s, T):
        k = s.order[s.i]; g = s.mem[k]; B = T.things[k] if k < s.nT else None
        for j in s.order:                       # notices what it happens to pass
            if j != k and j < s.nT and np.hypot(*(T.things[j].q[:2]-s.p)) < T.things[j].R*s.sight: s.mem[j] = T.things[j].q[:2].copy()
        a0 = s.mem[s.order[s.i-1]]; b0 = s.mem[s.order[(s.i+1) % len(s.order)]]; u = b0-a0; u = u if np.hypot(*u) > 1 else g-a0; u = u/(np.hypot(*u)+1e-6); nn = np.array([-u[1], u[0]])*s.side
        aim = g+nn*s.off; aim = np.clip(aim, 7, np.array(T.size)-7); d = np.hypot(*(aim-s.p)); here = B is None or np.hypot(*(B.q[:2]-g)) < B.R*.5
        if s.look is None and d < s.arrive:
            if here or np.hypot(*(B.q[:2]-s.p)) < B.R:
                if B is not None: s.mem[k] = B.q[:2].copy()
                s.next(); return
            if s.heavy: s.look = [0., [g+s.r.normal(0, 1, 2)*B.R*1.1 for _ in range(int(s.r.integers(2, 5)))]]
            else: s.look = [0., s.h-math.pi/2*s.side, s.side]; s.lost += 1
        if s.look is not None and s.heavy:       # try a few places near by
            if np.hypot(*(B.q[:2]-s.p)) < B.R*s.sight+4: s.mem[k] = B.q[:2].copy(); s.next(); return
            aim = np.clip(s.look[1][0], 7, np.array(T.size)-7); s.look[0] += 1
            if np.hypot(*(aim-s.p)) < s.arrive or s.look[0] > 90: s.look[1].pop(0); s.look[0] = 0
            if not s.look[1]: s.next(); return
        elif s.look is not None:
            L = s.look; rad = 8+s.r.uniform(8, 12)*L[0]; L[0] += s.sub/(2*math.pi*rad); L[1] += L[2]*s.sub/rad; aim = g+rad*np.array([math.cos(L[1])*1.5, math.sin(L[1])]); aim = np.clip(aim, 7, np.array(T.size)-7)
            if np.hypot(*(B.q[:2]-s.p)) < B.R*s.sight+4: s.mem[k] = B.q[:2].copy(); s.next(); return
            if L[0] > s.give: s.next(); return
        a = math.atan2(*(aim-s.p)[::-1]); d = (a-s.h+math.pi) % (2*math.pi)-math.pi; w = max(-s.turn0, min(s.turn0, d*s.eager)); s.om = s.om*s.heavy+w*(1-s.heavy); s.h += s.om; s.p = s.p+s.sub*np.array([math.cos(s.h), math.sin(s.h)]); s.tr.append(s.p.copy()); s.when.append(T.t)
    def next(s):
        s.look = None; s.i += 1
        if s.i == len(s.order): s.i = 0; s.lap += 1; s.off += s.lane*s.r.uniform(.6, 1.4)
