"""errand: agents doing jobs in a world that is never drawn.
World = signed distance grid at 1 mm. Agents know only what they have touched."""
import sys, math, heapq
from pathlib import Path
import numpy as np
from numba import njit
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter1d as gf1
from skimage.draw import polygon as skpoly
sys.path.insert(0, str(Path(__file__).parent))
import ink

PAD = 60  # world extends past the sheet, bodies may stick out


class World:
    def __init__(s, size, pad=PAD):
        s.size, s.pad = size, pad
        s.W, s.H = int(size[0] + 2 * pad), int(size[1] + 2 * pad)
        s.solid = np.zeros((s.H, s.W), bool)
        s.solid[0], s.solid[-1], s.solid[:, 0], s.solid[:, -1] = True, True, True, True
        s.things = []
        s.known = np.zeros_like(s.solid)
        s.known[s.solid] = True
        s.done()

    def poly(s, pts):
        p = np.asarray(pts, float)
        s.things.append(p)
        rr, cc = skpoly(p[:, 1] + s.pad, p[:, 0] + s.pad, s.solid.shape)
        s.solid[rr, cc] = True

    def wall(s, a, b, t=5):
        a, b = np.array(a, float), np.array(b, float)
        d = (b - a) / np.hypot(*(b - a)); n = np.array([-d[1], d[0]]) * t / 2
        s.poly([a + n, b + n, b - n, a - n])

    def blob(s, c, r, rng, k=7, squash=1):
        a = np.sort(rng.uniform(0, 2 * np.pi, k)); a = a + 0.0
        rr = r * rng.uniform(.6, 1.25, k); th = rng.uniform(0, np.pi)
        q = np.c_[np.cos(a) * rr, np.sin(a) * rr * squash]
        R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
        s.poly(q @ R.T + c)

    def done(s):
        s.sdf = (edt(~s.solid) - edt(s.solid)).astype(np.float32)
        s.belief()

    def belief(s):
        s.bdf = edt(~s.known).astype(np.float32)

    def touch(s, p, r):
        y, x = np.ogrid[:s.H, :s.W]
        m = (x - p[0] - s.pad) ** 2 + (y - p[1] - s.pad) ** 2 < r * r
        s.known |= m & s.solid

    def forget(s, rng, keep=.5):
        """lose patches of what was learnt"""
        for _ in range(12):
            y, x = np.ogrid[:s.H, :s.W]
            c = rng.uniform(0, [s.W, s.H])
            if rng.random() > keep:
                m = (x - c[0]) ** 2 + (y - c[1]) ** 2 < 45 ** 2
                s.known[1:-1, 1:-1] &= ~m[1:-1, 1:-1]
        s.belief()


@njit(cache=True)
def clear(df, body, x, y, t, pad):
    """smallest clearance of a body at a pose, and which body point has it"""
    c, s = math.cos(t), math.sin(t)
    m, k = 1e9, 0
    H, W = df.shape
    for i in range(len(body)):
        px = x + c * body[i, 0] - s * body[i, 1] + pad
        py = y + s * body[i, 0] + c * body[i, 1] + pad
        ix, iy = int(px + .5), int(py + .5)
        if ix < 1 or iy < 1 or ix > W - 2 or iy > H - 2:
            return -1.0, i
        d = df[iy, ix]
        if d < m:
            m, k = d, i
    return m, k


@njit(cache=True)
def astar(df, body, s, g, pad, cell, nth, rad, gap, turn):
    H, W = df.shape
    nx, ny = int(W / cell), int(H / cell)
    N = nx * ny * nth
    G = np.full(N, 1e18, np.float32)
    P = np.full(N, -1, np.int64)
    C = np.zeros(N, np.int8)
    dth = 2 * math.pi / nth
    sx, sy, st = int((s[0] + pad) / cell + .5), int((s[1] + pad) / cell + .5), int(round(s[2] / dth)) % nth
    gx, gy, gt = int((g[0] + pad) / cell + .5), int((g[1] + pad) / cell + .5), int(round(g[2] / dth)) % nth
    h = [(0.0, (sy * nx + sx) * nth + st)]
    G[h[0][1]] = 0
    best, bi = 1e18, h[0][1]
    while h:
        f, i = heapq.heappop(h)
        if C[i] == 2:
            continue
        C[i] = 2
        t = i % nth; r = i // nth; x = r % nx; y = r // nx
        dd = abs(t - gt); dd = min(dd, nth - dd)
        hh = math.hypot(x - gx, y - gy) * cell + dd * dth * rad * turn
        if hh < best:
            best, bi = hh, i
        if abs(x - gx) <= 1 and abs(y - gy) <= 1 and dd <= 1:
            bi = i; best = 0; break
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dt in (-1, 0, 1):
                    if dx == 0 and dy == 0 and dt == 0:
                        continue
                    X, Y, T = x + dx, y + dy, (t + dt) % nth
                    if X < 1 or Y < 1 or X >= nx or Y >= ny:
                        continue
                    j = (Y * nx + X) * nth + T
                    if C[j] == 2 or C[j] == 3:
                        continue
                    if C[j] == 0:
                        m, _ = clear(df, body, X * cell - pad, Y * cell - pad, T * dth, pad)
                        if m < gap:
                            C[j] = 3; continue
                        C[j] = 1
                    n = G[i] + math.hypot(dx, dy) * cell + abs(dt) * dth * rad * turn
                    if n < G[j] - 1e-4:
                        G[j] = n; P[j] = i
                        e = abs(T - gt); e = min(e, nth - e)
                        heapq.heappush(h, (n + math.hypot(X - gx, Y - gy) * cell + e * dth * rad * turn, j))
    out = [bi]
    while P[out[-1]] >= 0:
        out.append(P[out[-1]])
    R = np.zeros((len(out), 3))
    for k in range(len(out)):
        i = out[len(out) - 1 - k]
        R[k] = ((i // nth) % nx * cell - pad, (i // nth) // nx * cell - pad, (i % nth) * dth)
    return R, best


@njit(cache=True)
def seg_ok(df, body, a, b, pad, gap, L):
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]), abs(b[2] - a[2]) * L) / 1.5) + 1
    for i in range(1, n + 1):
        q = a + (b - a) * i / n
        if clear(df, body, q[0], q[1], q[2], pad)[0] < gap:
            return False
    return True


@njit(cache=True)
def shortcut(df, body, R, pad, gap, L):
    """pull the plan taut"""
    keep = [0]; i = 0; n = len(R)
    while i < n - 1:
        j = n - 1
        while j > i + 1 and not seg_ok(df, body, R[i], R[j], pad, gap, L):
            j -= max(1, (j - i) // 12)
        keep.append(j); i = j
    return np.array(keep)


def bodyline(pts, step=2.):
    pts = np.asarray(pts, float); out = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(1, int(np.hypot(*(b - a)) / step))
        out += [a + (b - a) * i / n for i in range(n)]
    return np.array(out + [pts[-1]])


def carry(w, body, start, goal, touch=9, cell=3., nth=72, gap=1., turn=.6, maxtry=60, recoil=5):
    """Get a body from pose to pose, knowing only what it has bumped into.
    Returns poses (N,3) and the list of (index, touched point)."""
    L = np.hypot(*body.T).max()
    pose = np.array(start, float); log = [pose.copy()]; hits = []
    for tr in range(maxtry):
        R, left = astar(w.bdf, body, pose, np.array(goal, float), w.pad, cell, nth, L, gap + .7, turn)
        R[:, 2] = np.unwrap(R[:, 2]); R[:, 2] += round((pose[2] - R[0, 2]) / (2 * np.pi)) * 2 * np.pi
        R[0] = pose
        R = R[shortcut(w.bdf, body, R, w.pad, gap + .2, L)] if len(R) > 2 else R
        hit = None
        for a, b in zip(R[:-1], R[1:]):
            n = int(max(np.abs(b - a)[:2].max(), abs(b[2] - a[2]) * L) / .8) + 1
            for i in range(1, n + 1):
                q = a + (b - a) * i / n
                m, k = clear(w.sdf, body, *q, w.pad)
                if m < gap:
                    c, s = math.cos(q[2]), math.sin(q[2]); bx, by = body[k]
                    hit = np.array([q[0] + c * bx - s * by, q[1] + s * bx + c * by]); break
                log.append(q.copy())
            if hit is not None: break
        if hit is None:
            return np.array(log), hits, left < 1
        w.touch(hit, touch); w.belief(); hits.append((len(log), hit))
        # draw back the way it came until there is some room
        back = min(recoil, len(log) - 1)
        for q in log[-2:-2 - back:-1]: log.append(q)
        while len(log) > 2 and clear(w.bdf, body, *log[-1], w.pad)[0] < gap + .8 and back < 60:
            back += 2; log.append(log[max(0, len(log) - 1 - back)])
        pose = log[-1].copy()
    return np.array(log), hits, False


def at(poses, p):
    """where a point of the body went"""
    c, s = np.cos(poses[:, 2]), np.sin(poses[:, 2])
    return np.c_[poses[:, 0] + c * p[0] - s * p[1], poses[:, 1] + s * p[0] + c * p[1]]


def soft(p, sg=1.5):
    if len(p) < 8: return p
    return np.c_[gf1(p[:, 0], sg, mode="nearest"), gf1(p[:, 1], sg, mode="nearest")]


def cut(p, size, m=6):
    """keep the pieces of a line that are on the sheet"""
    ok = (p[:, 0] > m) & (p[:, 1] > m) & (p[:, 0] < size[0] - m) & (p[:, 1] < size[1] - m)
    out, i = [], 0
    while i < len(p):
        if ok[i]:
            j = i
            while j < len(p) and ok[j]: j += 1
            if j - i > 2: out.append(p[i:j])
            i = j
        else: i += 1
    return out
