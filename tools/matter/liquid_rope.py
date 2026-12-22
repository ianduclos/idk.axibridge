"""rope: a small rod simulator (small-step XPBD) plus the way its ropes are drawn.

Units mm. A Rope world is a flat array of beads; each bead knows the next one.
Bending has a rest curvature that creeps when the bead is bent past its yield
(plastic memory). Beads touch: other beads, the paper (Coulomb friction, from a
friction map), and pegs (cylinders that can move and be taken away).
"""
import sys
from pathlib import Path
import numpy as np
from numba import njit
sys.path.insert(0, str(Path(__file__).parent))
from ink import save, sheet, ROOT, INK, PAPER  # noqa


@njit(cache=True)
def pairs(x, r, nx, pv, l0, margin, out):
    n = len(x)
    cs = 2 * r.max() + margin
    lo0 = x[:, 0].min(); lo1 = x[:, 1].min()
    W = int((x[:, 0].max() - lo0) / cs) + 3
    H = int((x[:, 1].max() - lo1) / cs) + 3
    head = np.full(W * H, -1, np.int64); link = np.full(n, -1, np.int64)
    m = 0
    for i in range(n):
        cx = int((x[i, 0] - lo0) / cs) + 1; cy = int((x[i, 1] - lo1) / cs) + 1
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                c = (cy + b) * W + cx + a
                if c < 0 or c >= W * H: continue
                j = head[c]
                while j >= 0:
                    R = r[i] + r[j] + margin
                    d = (x[i, 0]-x[j, 0])**2 + (x[i, 1]-x[j, 1])**2 + (x[i, 2]-x[j, 2])**2
                    if d < R * R:
                        k = i; q = i; near = False
                        for _ in range(max(4, int(1.3*R/l0[i])+1)):
                            if k >= 0: k = nx[k]
                            if q >= 0: q = pv[q]
                            if k == j or q == j: near = True; break
                        if not near and m < len(out):
                            out[m, 0] = i; out[m, 1] = j; m += 1
                    j = link[j]
        c = cy * W + cx
        link[i] = head[c]; head[c] = i
    return m


@njit(cache=True, fastmath=True)
def run(x, v, w, r, B, yl, creep, k0, l0, nx, pv, lock, grip, mumap, mus,
        pegs, hands, steps, dt, g, damp, planar, G, strain, slip, ceil, rolls, plates):
    n = len(x)
    out = np.empty((n * 30, 2), np.int64); m = 0
    p = np.empty_like(x)
    mh, mw = mumap.shape
    dd = np.exp(-damp * dt)
    moved = 1e9
    for s in range(steps):
        if moved > 0.35:
            m = pairs(x, r, nx, pv, l0, 0.8, out); moved = 0.0
        for i in range(n):
            p[i] = x[i]
            if w[i] == 0:
                for k in range(3): x[i, k] += v[i, k] * dt
                continue
            for k in range(3):
                v[i, k] *= dd
            v[i, 0] += G[0]*dt; v[i, 1] += G[1]*dt
            if not planar: v[i, 2] -= g * dt
            sp = np.sqrt(v[i, 0]**2 + v[i, 1]**2 + v[i, 2]**2)
            cap = 0.3 * r[i] / dt
            if sp > cap:
                for k in range(3): v[i, k] *= cap / sp
            for k in range(3): x[i, k] += v[i, k] * dt
        # hands: bead, target xyz, velocity xyz, strength (mm per step^2 scaled)
        for h in range(len(hands)):
            i = int(hands[h, 0]); T = (s + 1) * dt
            dx = hands[h, 1] + hands[h, 4] * T - x[i, 0]
            dy = hands[h, 2] + hands[h, 5] * T - x[i, 1]
            dz = hands[h, 3] + hands[h, 6] * T - x[i, 2]
            d = np.sqrt(dx*dx + dy*dy + dz*dz) + 1e-12
            lim = min(d, hands[h, 7] * dt * dt * w[i]); f = lim / d
            x[i, 0] += dx * f; x[i, 1] += dy * f
            if not planar: x[i, 2] += dz * f
        # rollers: x, y, radius, ux, uy, speed, strength: drive whatever passes through
        for h in range(len(rolls)):
            for i in range(n):
                if w[i] == 0: continue
                dx = x[i, 0]-rolls[h, 0]; dy = x[i, 1]-rolls[h, 1]
                if dx*dx+dy*dy > rolls[h, 2]**2: continue
                f = rolls[h, 5]*dt - ((x[i, 0]-p[i, 0])*rolls[h, 3] + (x[i, 1]-p[i, 1])*rolls[h, 4])
                f = min(max(f, 0.), rolls[h, 6]*dt*dt)
                x[i, 0] += f*rolls[h, 3]; x[i, 1] += f*rolls[h, 4]
        # bending
        rev = s % 2
        for q in range(n):
            b = n - 1 - q if rev else q
            a = pv[b]; c = nx[b]
            if a < 0 or c < 0: continue
            l = 0.5 * (l0[a] + l0[b])
            tx = x[c, 0] - x[a, 0]; ty = x[c, 1] - x[a, 1]
            L = np.sqrt(tx*tx + ty*ty) + 1e-9
            nxx = -ty / L; nyy = tx / L
            kk = k0[b] * l * l
            cx = x[a, 0] + x[c, 0] - 2*x[b, 0]; cy = x[a, 1] + x[c, 1] - 2*x[b, 1]
            cz = x[a, 2] + x[c, 2] - 2*x[b, 2]
            curv = (cx*nxx + cy*nyy) / (l*l)
            e = curv - k0[b]
            if abs(e) > yl[b]:
                k0[b] += (e - np.sign(e) * yl[b]) * creep[b]
            strain[b] = e
            stiff = B[b]
            if lock[b] > 0 and np.sqrt(cx*cx+cy*cy+cz*cz)/(l*l) > lock[b]: stiff = 1e9
            al = l**3 / (stiff + 1e-12) / (dt*dt)
            den = w[a] + 4*w[b] + w[c] + al
            if den <= 0: continue
            ex = -(cx - kk*nxx)/den; ey = -(cy - kk*nyy)/den; ez = -cz/den
            x[a, 0] += w[a]*ex; x[a, 1] += w[a]*ey; x[a, 2] += w[a]*ez
            x[c, 0] += w[c]*ex; x[c, 1] += w[c]*ey; x[c, 2] += w[c]*ez
            x[b, 0] -= 2*w[b]*ex; x[b, 1] -= 2*w[b]*ey; x[b, 2] -= 2*w[b]*ez
        # contacts
        for q in range(m):
            i = out[q, 0]; j = out[q, 1]
            R = r[i] + r[j]
            dx = x[i, 0]-x[j, 0]; dy = x[i, 1]-x[j, 1]; dz = x[i, 2]-x[j, 2]
            d2 = dx*dx + dy*dy + dz*dz
            if d2 >= R*R or d2 == 0: continue
            W = w[i] + w[j]
            if W == 0: continue
            d = np.sqrt(d2); dep = R - d; f = dep / d / W
            x[i, 0] += w[i]*dx*f; x[i, 1] += w[i]*dy*f
            x[j, 0] -= w[j]*dx*f; x[j, 1] -= w[j]*dy*f
            if not planar:
                x[i, 2] += w[i]*dz*f; x[j, 2] -= w[j]*dz*f
            # friction rope on rope
            ux = (x[i, 0]-p[i, 0]) - (x[j, 0]-p[j, 0]); uy = (x[i, 1]-p[i, 1]) - (x[j, 1]-p[j, 1])
            uz = (x[i, 2]-p[i, 2]) - (x[j, 2]-p[j, 2])
            un = (ux*dx + uy*dy + uz*dz) / d
            ux -= un*dx/d; uy -= un*dy/d; uz -= un*dz/d
            u = np.sqrt(ux*ux + uy*uy + uz*uz) + 1e-12
            h = min(1.0, mus * dep / u) / W
            x[i, 0] -= w[i]*h*ux; x[i, 1] -= w[i]*h*uy
            x[j, 0] += w[j]*h*ux; x[j, 1] += w[j]*h*uy
            if not planar:
                x[i, 2] -= w[i]*h*uz; x[j, 2] += w[j]*h*uz
        # length
        for q in range(n):
            i = n - 1 - q if rev else q
            j = nx[i]
            if j < 0: continue
            W = w[i] + w[j]
            if W == 0: continue
            dx = x[j, 0]-x[i, 0]; dy = x[j, 1]-x[i, 1]; dz = x[j, 2]-x[i, 2]
            d = np.sqrt(dx*dx + dy*dy + dz*dz) + 1e-12
            f = (d - l0[i]) / d / W
            x[i, 0] += w[i]*dx*f; x[i, 1] += w[i]*dy*f; x[i, 2] += w[i]*dz*f
            x[j, 0] -= w[j]*dx*f; x[j, 1] -= w[j]*dy*f; x[j, 2] -= w[j]*dz*f
        # pegs: x, y, radius, vx, vy, friction, height
        for h in range(len(pegs)):
            T = (s + 1) * dt
            ax = pegs[h, 0] + pegs[h, 3]*T; ay = pegs[h, 1] + pegs[h, 4]*T
            for i in range(n):
                if w[i] == 0: continue
                R = pegs[h, 2] + r[i]
                dx = x[i, 0]-ax; dy = x[i, 1]-ay
                d2 = dx*dx + dy*dy
                if d2 >= R*R or x[i, 2] > pegs[h, 6]: continue
                d = np.sqrt(d2) + 1e-9; dep = min(R - d, 0.5*r[i])
                x[i, 0] += dx/d*dep; x[i, 1] += dy/d*dep
                ux = x[i, 0]-p[i, 0]-pegs[h, 3]*dt; uy = x[i, 1]-p[i, 1]-pegs[h, 4]*dt
                ut = (-ux*dy + uy*dx)/d
                k = -np.sign(ut)*min(abs(ut), pegs[h, 5]*dep)
                x[i, 0] += -dy/d*k; x[i, 1] += dx/d*k
        # paper
        mx = 0.0
        for i in range(n):
            if w[i] == 0:
                u = 0.0
                for k in range(3):
                    x[i, k] = p[i, k] + v[i, k]*dt; u += (v[i, k]*dt)**2
                if u > mx: mx = u
                continue
            if planar:
                load = g*dt*dt; x[i, 2] = 0.0
            else:
                load = r[i] - x[i, 2]
                if load > 0: x[i, 2] = r[i]
                a = min(max(int(x[i, 1]), 0), mh-1); b = min(max(int(x[i, 0]), 0), mw-1)
                if x[i, 2] > ceil[a, b]: x[i, 2] = max(ceil[a, b], x[i, 2]-.02)
            if load > 0:
                a = min(max(int(x[i, 1]), 0), mh-1); b = min(max(int(x[i, 0]), 0), mw-1)
                lim = mumap[a, b]*grip[i]*load
                qx = 0.0; qy = 0.0
                for h in range(len(plates)):  # paper that moves: disc (omega) or band (velocity)
                    ex = p[i, 0]-plates[h, 1]; ey = p[i, 1]-plates[h, 2]
                    if plates[h, 0] == 0:
                        if ex*ex+ey*ey < plates[h, 3]**2:
                            qx = -ey*plates[h, 4]*dt; qy = ex*plates[h, 4]*dt
                    elif abs(-ex*np.sin(plates[h, 5])+ey*np.cos(plates[h, 5])) < plates[h, 3]:
                        qx = np.cos(plates[h, 5])*plates[h, 4]*dt; qy = np.sin(plates[h, 5])*plates[h, 4]*dt
                ux = x[i, 0]-p[i, 0]-qx; uy = x[i, 1]-p[i, 1]-qy
                u = np.sqrt(ux*ux + uy*uy) + 1e-12
                f = 1 - min(1.0, lim/u)
                x[i, 0] = p[i, 0] + qx + ux*f; x[i, 1] = p[i, 1] + qy + uy*f
                slip[i] += u*f
            u = 0.0
            for k in range(3):
                e = x[i, k]-p[i, k]
                v[i, k] = e/dt; u += e*e
            if u > mx: mx = u
        moved += np.sqrt(mx)*2


STOCK = dict(  # radius, mass, bending, yield curvature (1/mm), creep, lock curvature, grip
    wire=dict(r=.8, m=1., B=6e5, y=.05, creep=.02, lock=0, grip=1.),
    steel=dict(r=.8, m=1., B=6e6, y=9., creep=0, lock=0, grip=.6),
    string=dict(r=.8, m=.6, B=3e2, y=9., creep=0, lock=0, grip=1.6),
    lead=dict(r=1.2, m=4., B=2e6, y=.01, creep=.1, lock=0, grip=1.3),
    chain=dict(r=1.1, m=3., B=0., y=9., creep=0, lock=.35, grip=1.),
)


def lift(p, r, l=.8):
    """give a flat path real overs: at each self crossing the later pass rides up"""
    p = resample(p, l); n = len(p); z = np.full(n, float(r))
    a, b = p[:-1], p[1:]
    for i in range(3, n-1):
        A, B, C, D = a[i], b[i], a[:i-2], b[:i-2]
        o = lambda P, Q, T: (Q[..., 0]-P[..., 0])*(T[..., 1]-P[..., 1])-(Q[..., 1]-P[..., 1])*(T[..., 0]-P[..., 0])
        if ((o(A, B, C)*o(A, B, D) < 0) & (o(C, D, A)*o(C, D, B) <= 0)).any():
            j = np.arange(max(0, i-12), min(n, i+13)); z[j] = np.maximum(z[j], r+2.6*r*np.exp(-((j-i)*l/(2.5*r+1))**2))
    return np.column_stack([p, z])


def smooth(p, it=2, closed=False):
    for _ in range(it):
        a, b = p[:-1], p[1:]
        q = np.empty((2*len(a), p.shape[1])); q[::2] = .75*a+.25*b; q[1::2] = .25*a+.75*b
        p = np.vstack([p[:1], q, p[-1:]])
    return p


def clip(st, size, m=0):
    out = []
    for d in st:
        p = d['p']; ok = (p[:, 0] > m) & (p[:, 0] < size[0]-m) & (p[:, 1] > m) & (p[:, 1] < size[1]-m)
        if ok.all(): out.append(d); continue
        e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
        out += [{**d, 'p': p[a:b]} for a, b in e.reshape(-1, 2) if b-a > 1]
    return out


def resample(p, l):
    p = np.asarray(p, float); d = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
    n = max(3, int(round(d[-1]/l))+1); s = np.linspace(0, d[-1], n)
    return np.column_stack([np.interp(s, d, p[:, k]) for k in range(p.shape[1])])


class World:
    def __init__(s, size=(300, 218), mu=.5, g=4000., damp=4., planar=False, dt=1/3000, mus=.4):
        s.size = size; s.g = g; s.damp = damp; s.planar = planar; s.dt = dt; s.G = np.zeros(3); s.mus = mus
        s.mumap = np.full((int(size[1])+1, int(size[0])+1), float(mu))
        s.ceil = np.full(s.mumap.shape, 1e9); s.rolls = np.zeros((0, 7)); s.plates = np.zeros((0, 7))
        s.x = np.zeros((0, 3)); s.nx = np.zeros(0, np.int64); s.pv = np.zeros(0, np.int64)
        for k in 'w r B yl creep k0 l0 lock grip strain slip rid'.split(): setattr(s, k, np.zeros(0))
        s.v = np.zeros((0, 3)); s.pegs = np.zeros((0, 7)); s.hands = {}; s.ropes = []; s.time = 0.

    def rope(s, pts, stock='string', l=None, closed=False, natural=False, **over):
        st = {**STOCK[stock], **over}; l = l or st['r']*1.25
        p = resample(pts, l); 
        if closed: p = p[:-1]
        if p.shape[1] == 2: p = np.column_stack([p, np.full(len(p), 0. if s.planar else st['r'])])
        n = len(p); o = len(s.x); idx = np.arange(o, o+n)
        s.x = np.vstack([s.x, p]); s.v = np.vstack([s.v, np.zeros((n, 3))])
        nx = idx+1; pv = idx-1; nx[-1] = o if closed else -1; pv[0] = o+n-1 if closed else -1
        s.nx = np.r_[s.nx, nx]; s.pv = np.r_[s.pv, pv]
        seg = np.linalg.norm(np.roll(p, -1, 0)-p, axis=1)
        if not closed: seg[-1] = l
        for k, a in dict(w=1/st['m'], r=st['r'], B=st['B'], yl=st['y'], creep=st['creep'], k0=0, l0=seg,
                         lock=st['lock'], grip=st['grip'], strain=0, slip=0, rid=len(s.ropes)).items():
            setattr(s, k, np.r_[getattr(s, k), np.broadcast_to(np.asarray(a, float), n)])
        if natural:
            a, b, c = p[np.maximum(pv-o, 0)], p, p[nx-o] if closed else np.vstack([p[1:], p[-1:]])
            t = c-a; L = np.hypot(t[:, 0], t[:, 1])+1e-9; e = a+c-2*b
            k = (-t[:, 1]*e[:, 0]+t[:, 0]*e[:, 1])/L/l**2
            if not closed: k[0] = k[-1] = 0
            s.k0[idx] = k
        s.ropes.append(dict(idx=idx, closed=closed, stock=stock)); return idx

    def peg(s, x, y, R, mu=.2, h=1e9):
        s.pegs = np.vstack([s.pegs, [x, y, R, 0, 0, mu, h]]); return len(s.pegs)-1

    def hold(s, i, f=3e5): s.hands[int(i)] = [*s.x[int(i)], 0, 0, 0, f]

    def move(s, i, to, T, f=3e5):
        """aim a hand at bead i, arriving at `to` (x, y[, z]) after T"""
        i = int(i); a = s.x[i].copy(); b = np.r_[to, a[2]] if len(to) == 2 else np.array(to, float)
        s.hands[i] = [*a, *((b-a)/T), f]

    def free(s, *i):
        for k in (i or list(s.hands)): s.hands.pop(int(k), None)

    def fix(s, i, m=None): s.w[i] = 0 if m is None else 1/m

    def go(s, T, damp=None):
        n = max(1, int(T/s.dt))
        H = np.array([[k, *a] for k, a in s.hands.items()]).reshape(-1, 8)
        run(s.x, s.v, s.w, s.r, s.B, s.yl, s.creep, s.k0, s.l0, s.nx, s.pv, s.lock, s.grip, s.mumap, s.mus,
            s.pegs, H, n, s.dt, s.g, damp or s.damp, s.planar, s.G, s.strain, s.slip, s.ceil, s.rolls, s.plates)
        T = n*s.dt
        for a in s.hands.values():
            for k in range(3): a[k] += a[k+3]*T; a[k+3] = 0.
        s.pegs[:, 0] += s.pegs[:, 3]*T; s.pegs[:, 1] += s.pegs[:, 4]*T; s.pegs[:, 3:5] = 0
        s.time += T
        if not np.isfinite(s.x).all(): raise RuntimeError('blew up')

    KEYS = 'x v w r B yl creep k0 l0 lock grip strain slip rid'.split()

    def remove(s, rid):
        """take a rope (or an invisible body) out of the world"""
        keep = s.rid != rid; new = np.cumsum(keep)-1
        s.nx = np.where(s.nx[keep] < 0, -1, new[s.nx[keep]]); s.pv = np.where(s.pv[keep] < 0, -1, new[s.pv[keep]])
        s.hands = {int(new[k]): a for k, a in s.hands.items() if keep[k]}
        for k in s.KEYS: setattr(s, k, getattr(s, k)[keep])

    def of(s, rid, end=None):
        """beads of a rope in order"""
        i = np.where(s.rid == rid)[0]; h = i[s.pv[i] < 0]; c = [int(h[0] if len(h) else i[0])]
        while s.nx[c[-1]] >= 0 and s.nx[c[-1]] != c[0]: c.append(int(s.nx[c[-1]]))
        return np.array(c)

    def body(s, pts, r=1., closed=False):
        """an invisible fixed obstacle of any shape; give it a velocity with push()"""
        i = s.rope(pts, 'wire', r=r, closed=closed); s.w[i] = 0; k = len(s.ropes)-1; s.ropes[k]['ghost'] = True; return k

    def push(s, rid, vx, vy): s.v[s.rid == rid, :2] = vx, vy

    def grow(s, i, f):
        """lengthen segments of beads i by f, inserting beads where they get too far apart"""
        s.l0[i] *= f; big = np.where((s.l0 > 2.2*s.r) & (s.nx >= 0) & (s.w > 0))[0]
        if not len(big): return
        o = len(s.x); j = s.nx[big]; new = np.arange(o, o+len(big)); s.l0[big] /= 2
        for k in s.KEYS:
            a = getattr(s, k); b = a[big].copy()
            if k in ('x', 'v', 'k0'): b = (a[big]+a[j])/2
            setattr(s, k, np.concatenate([a, b]))
        s.nx = np.r_[s.nx, j]; s.pv = np.r_[s.pv, big]; s.nx[big] = new; s.pv[j] = new

    def roller(s, x, y, R, ang, speed, F=2e5):
        s.rolls = np.vstack([s.rolls, [x, y, R, np.cos(ang), np.sin(ang), speed, F]])

    def glass(s, x0, y0, x1, y1, h):
        """a plate lying low over part of the paper: under it nothing can cross"""
        s.ceil[max(0, int(y0)):int(y1)+1, max(0, int(x0)):int(x1)+1] = h

    def turn(s, x, y, R, angle, speed=45):
        """a disc of the paper turns (radians), carrying what lies on it"""
        T = abs(angle)*R/speed; s.plates = np.array([[0, x, y, R, angle/T, 0, 0.]]); s.go(T); s.plates = s.plates[:0]

    def fault(s, x, y, ang, half, dist, speed=40):
        """a band of the paper through (x, y) slides along itself"""
        T = abs(dist)/speed; s.plates = np.array([[1, x, y, half, dist/T, ang, 0.]]); s.go(T); s.plates = s.plates[:0]

    def cut(s, i):
        j = s.nx[i]
        if j >= 0: s.nx[i] = -1; s.pv[j] = -1

    def chains(s):
        """bead index runs, following cuts"""
        done = np.zeros(len(s.x), bool); out = []
        for i in np.r_[np.where(s.pv < 0)[0], np.arange(len(s.x))]:
            if done[i]: continue
            c = [i]; done[i] = True; j = s.nx[i]
            while j >= 0 and not done[j]: c.append(j); done[j] = True; j = s.nx[j]
            if j == i: c.append(i)
            out.append(np.array(c))
        return out

    def lines(s, width=None, gap=.5, colour=None, snap=None, margin=-20):
        """polylines with the under strand broken at each crossing"""
        x = s.x if snap is None else snap
        ps, ws, cs = [], [], []
        for c in s.chains():
            if len(c) < 3 or s.ropes[int(s.rid[c[0]])].get('ghost'): continue
            k = int(s.rid[c[0]]); wd = 1.2*s.r[c]
            ps.append(np.column_stack([smooth(x[c]), np.interp(np.linspace(0, 1, len(smooth(x[c]))), np.linspace(0, 1, len(c)), wd)]))
            ws.append(0); cs.append(colour(k) if colour else INK)
        return clip(weave(ps, ws, cs, gap), s.size, margin)


@njit(cache=True)
def cross(P, S, L, W, gap, planar_eps):
    """crossings of all segments: returns list (path, arclength, halfgap) for the lower"""
    n = len(P); out = []
    cs = 2.0; lo0 = P[:, 0].min(); lo1 = P[:, 1].min()
    Wd = int((P[:, 0].max()-lo0)/cs)+3; H = int((P[:, 1].max()-lo1)/cs)+3
    head = np.full(Wd*H, -1, np.int64); link = np.full(n, -1, np.int64)
    for i in range(n-1):
        if S[i] != S[i+1]: continue
        cx = int((P[i, 0]-lo0)/cs)+1; cy = int((P[i, 1]-lo1)/cs)+1
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                j = head[(cy+b)*Wd+cx+a]
                while j >= 0:
                    if not (S[i] == S[j] and abs(i-j) < 3):
                        r0 = P[i+1, 0]-P[i, 0]; r1 = P[i+1, 1]-P[i, 1]
                        s0 = P[j+1, 0]-P[j, 0]; s1 = P[j+1, 1]-P[j, 1]
                        den = r0*s1-r1*s0
                        if abs(den) > 1e-9:
                            q0 = P[j, 0]-P[i, 0]; q1 = P[j, 1]-P[i, 1]
                            t = (q0*s1-q1*s0)/den; u = (q0*r1-q1*r0)/den
                            if 0 <= t < 1 and 0 <= u < 1:
                                zi = P[i, 2]+t*(P[i+1, 2]-P[i, 2]); zj = P[j, 2]+u*(P[j+1, 2]-P[j, 2])
                                sn = abs(den)/(np.hypot(r0, r1)*np.hypot(s0, s1))
                                if zi < zj: k = i; tt = t; o = j
                                else: k = j; tt = u; o = i
                                hg = min((W[o]/2+gap)/max(sn, .3)+W[k]/2, 6.0)
                                out.append((float(S[k]), L[k]+tt*(L[k+1]-L[k]), hg))
                    j = link[j]
        c = cy*Wd+cx
        link[i] = head[c]; head[c] = i
    return out


def weave(ps, ws, cs, gap=.5):
    """ps: (N,4) x y z width"""
    ps = [resample(p, .5) for p in ps]
    Ls = [np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))] for p in ps]
    P = np.vstack(ps); S = np.repeat(np.arange(len(ps)), [len(p) for p in ps]); L = np.concatenate(Ls)
    cut = {}
    for k, a, h in cross(P, S, L, P[:, 3].copy(), gap, 0.): cut.setdefault(int(k), []).append((a-h, a+h))
    out = []
    for k, p in enumerate(ps):
        d = Ls[k]; a = 0.; wq = np.round(p[:, 3]/.12).astype(int)
        splits = [(d[i], d[i]) for i in np.flatnonzero(np.diff(wq))+1]
        for lo, hi in sorted(cut.get(k, [])+splits)+[(d[-1], d[-1])]:
            if lo-a > .3:
                m = (d > a) & (d < lo)
                e = [np.array([np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])]) for t in (a, lo)]
                out.append(dict(p=np.vstack([e[0], p[m, :2], e[1]]), w=float(np.interp((a+lo)/2, d, p[:, 3])), c=cs[k]))
            a = max(a, hi)
    return out


def go(fns, prefix, seeds=(1,), **kw):
    """render each fn(seed) once, skipping names that exist; two processes"""
    import sys, time
    from multiprocessing import get_context
    pick = sys.argv[1:]; jobs = [(f, prefix, s, len(seeds) > 1) for f in fns for s in seeds if not pick or f.__name__ in pick]
    with get_context('fork').Pool(2) as p: p.map(_one, jobs, chunksize=1)


def _one(a):
    import time
    f, prefix, seed, many = a; name = f'{prefix}-{f.__name__}' + (f'-{seed}' if many else ''); t = time.time()
    if (ROOT/'rope/all'/f'{name}.jpg').exists(): return
    try:
        W = f(seed); st = W.out if hasattr(W, 'out') else W.lines()
        save('rope', name, st, W.size, seed=seed, params=dict(f=f.__name__, doc=f.__doc__)); print(name, len(W.x), round(time.time()-t, 1), flush=True)
    except Exception as e: print(name, 'FAILED', repr(e), flush=True)
