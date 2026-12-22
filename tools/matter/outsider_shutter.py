"""Rolling shutter for wire objects. Every point of the paper is exposed at its own moment phi(x,y) in [0,1];
objects move meanwhile. A moving wire leaves the curve {P(s,t) : phi(P(s,t)) = t}."""
from outsider_lib import *
from skimage.measure import find_contours
from scipy.ndimage import map_coordinates

def rot(axis, th):
    """Rodrigues, th: (nt,) -> (nt,3,3)"""
    a = np.asarray(axis, float); a = a / np.linalg.norm(a)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    th = np.asarray(th)[:, None, None]
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * (K @ K)

def cam(yaw=0., pitch=0.):
    cy, sy, cp, sp = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]); Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    return (Rx @ Ry)[:2]

class Body:
    """pts (N,3) in own frame, chains: lists of point indices. pose(t)->(R (nt,3,3), d (nt,3)); parent optional"""
    def __init__(s, pts, chains, axis=(0, 0, 1), turns=0., phase=0., at=(0, 0, 0), vel=(0, 0, 0), parent=None, theta=None, move=None, w=None):
        s.pts = np.asarray(pts, float); s.chains = chains; s.axis = axis; s.turns = turns; s.phase = phase
        s.at = np.asarray(at, float); s.vel = np.asarray(vel, float); s.parent = parent; s.theta = theta; s.move = move; s.w = w
    def pose(s, t):
        th = s.theta(t) if s.theta else 2 * np.pi * (s.turns * t + s.phase)
        R = rot(s.axis, th); d = s.at + t[:, None] * s.vel
        if s.move is not None: d = d + s.move(t)
        if s.parent is not None:
            Rp, dp = s.parent.pose(t); d = np.einsum("tij,tj->ti", Rp, d) + dp; R = Rp @ R
        return R, d
    def world(s, t):
        R, d = s.pose(t); return np.einsum("tij,nj->tni", R, s.pts) + d[:, None, :]

def slit(W=300.): return lambda x, y: x / W
def radar(cx, cy, turns=1., a0=0.): return lambda x, y: ((np.arctan2(y - cy, x - cx) - a0) / (2 * np.pi) % 1.) / turns
def ripple(cx, cy, R): return lambda x, y: np.hypot(x - cx, y - cy) / R

def expose(bodies, phi, C=None, nt=4000, t0=0., t1=1., box=(3, 3, 297, 215), wrap=False):
    C = cam() if C is None else C
    t = np.linspace(t0, t1, nt); out = []
    for b in bodies:
        P = b.world(t) @ C.T                     # (nt, N, 2)
        for ch in b.chains:
            Q = P[:, ch, :]                       # (nt, n, 2)
            G = phi(Q[..., 0], Q[..., 1]) - t[:, None]
            for c in find_contours(G, 0.):
                if len(c) < 2: continue
                x = map_coordinates(Q[..., 0], c.T, order=1); y = map_coordinates(Q[..., 1], c.T, order=1)
                p = np.c_[x, y]
                # break at wrap-arounds of phi (radar) = long jumps
                jump = np.r_[False, (np.hypot(*np.diff(p, axis=0).T) > 25) & wrap]
                runs = np.split(p, np.where(jump)[0])
                for r in runs:
                    for q in clipbox([r], box) if len(r) > 1 else []:
                        out.append({"p": q, "w": b.w} if b.w else q)
    return out

def still(bodies, t, C=None):
    """the object as it is at one moment, no shutter"""
    C = cam() if C is None else C; out = []
    for b in bodies:
        P = (b.world(np.array([t]))[0]) @ C.T
        out += [P[ch] for ch in b.chains]
    return out

# ---- wire objects (own frame, mm) ----
def box(a, b, c):
    v = np.array([[x, y, z] for x in (-a, a) for y in (-b, b) for z in (-c, c)], float) / 2
    ch = [[0, 1, 3, 2, 0], [4, 5, 7, 6, 4], [0, 4], [1, 5], [2, 6], [3, 7]]
    return v, ch

def wheel(r, spokes=8, n=64, hub=0.):
    a = np.linspace(0, 2 * np.pi, n + 1); pts = [np.c_[r * np.cos(a), r * np.sin(a), 0 * a]]; ch = [list(range(n + 1))]; k = n + 1
    for i in range(spokes):
        b = 2 * np.pi * i / spokes; pts.append([[hub * np.cos(b), hub * np.sin(b), 0], [r * np.cos(b), r * np.sin(b), 0]]); ch.append([k, k + 1]); k += 2
    return np.vstack(pts), ch

def poly(p, z=0.):
    p = np.asarray(p, float); return np.c_[p, np.full(len(p), z)], [list(range(len(p)))]

def join(*parts):
    pts, ch, k = [], [], 0
    for p, c in parts:
        pts.append(p); ch += [[i + k for i in q] for q in c]; k += len(p)
    return np.vstack(pts), ch

def shift(part, d): return part[0] + np.asarray(d, float), part[1]

TAU = 2 * np.pi
def truss(L=270, a=30, n=18):
    xs = np.linspace(-L / 2, L / 2, n + 1); pts = []; ch = []
    for x in xs:
        pts += [[x, -a / 2, -a / 2], [x, a / 2, -a / 2], [x, a / 2, a / 2], [x, -a / 2, a / 2]]
    for j in range(4): ch.append([i * 4 + j for i in range(n + 1)])
    for i in range(n + 1): ch.append([i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3, i * 4])
    for j in range(4): ch.append([i * 4 + (j + (i % 2)) % 4 for i in range(n + 1)])
    return np.array(pts, float), ch
def expo(k): return lambda t: TAU * k * t ** 3
