"""xray: objects. Half are real things rebuilt from memory, half come from nothing. All roughly fit radius 1."""
from xray_core import *
U = lambda r, a, b: float(r.uniform(a, b))
Rx, Rz = lambda a: rotm(0, a), lambda a: rotm(a)

def femur(r):
    s = blend(.35, tube([[0, 0, -.8], [.05, 0, 0], [0, 0, .75]], [.17, .12, .17]), ell(.2, .27, .2).at([.18, .0, -.85]), ell(.2, .25, .2).at([-.17, 0, -.85]),
              ell(.21, .21, .21).at([.36, 0, .92]), ell(.16, .16, .2).at([-.12, 0, .8]))
    return s - tube([[0, 0, -.6], [.05, 0, 0], [0, 0, .6]], [.08, .05, .08])
def vertebra(r):
    b = cyl(.42, .22) - ell(.5, .5, .1).at([0, 0, .3]) - ell(.5, .5, .1).at([0, 0, -.3])
    w = blend(.15, tube([[-.3, .3, 0], [-.3, .62, 0], [0, .82, 0], [.3, .62, 0], [.3, .3, 0]], .1), tube([[-.3, .6, 0], [-.9, .75, .1]], [.12, .06]), tube([[.3, .6, 0], [.9, .75, .1]], [.12, .06]),
              tube([[0, .8, 0], [0, 1.25, -.3]], [.12, .07]))
    return (b | w).at([0, -.3, 0])
def wrench(r):
    V = [[-.16, .55], [-.42, .72], [-.4, 1.05], [-.18, 1.22], [-.18, .86], [.15, .86], [.18, 1.2], [.42, 1.02], [.42, .7], [.16, .5], [.12, -.6], [.3, -.8], [.3, -1.05], [.1, -1.2], [-.1, -1.2], [-.3, -1.05], [-.3, -.8], [-.12, -.6]]
    hexa = poly([[.17 * np.cos(a), .17 * np.sin(a)] for a in np.arange(6) * np.pi / 3], .4).at([0, -.93, 0])
    return poly(V, .09) - hexa - box(.05, .4, .05).at([0, 0, .1])
def gear(r):
    n = int(r.integers(7, 14)); V = []
    for i in range(n):
        for a, q in ((0, .72), (.18, .95), (.42, .95), (.6, .72)): t = (i + a) * 2 * np.pi / n; V.append([q * np.cos(t), q * np.sin(t)])
    g = poly(V, .16) | cyl(.3, .42)
    for i in range(5): g = g - cyl(.12, 1).at([.5 * np.cos(i * 1.2566), .5 * np.sin(i * 1.2566), 0])
    return g - cyl(.14, 1) - box(.05, .1, 1).at([0, .14, 0])
def spring(r, turns=5, R=.42, w=.07, h=.8):
    def f(p):
        a = np.arctan2(p[:, 1], p[:, 0]) / (2 * np.pi); pit = 2 * h / turns; k = np.round((p[:, 2] + h) / pit - a); k = np.clip(k, 0, turns); z = (k + a) * pit - h
        return np.maximum(np.hypot(np.hypot(p[:, 0], p[:, 1]) - R, (p[:, 2] - z) * .93) - w, 0 * z + np.abs(p[:, 2]) - h - w)
    return leaf(f)
def bolt(r):
    def thr(p):
        a = np.arctan2(p[:, 1], p[:, 0]) / (2 * np.pi); z = (p[:, 2] / .13 - a); q = np.abs(z - np.round(z)) * 2
        return (np.hypot(p[:, 0], p[:, 1]) - .2 - .06 * (1 - q)) * .7
    s = faces(thr, lambda p: p[:, 2] - .7, lambda p: -p[:, 2] - .8)
    return s | poly([[.45 * np.cos(a), .45 * np.sin(a)] for a in np.arange(6) * np.pi / 3], .14).at([0, 0, .8])
def elbow(r):
    a = np.linspace(0, np.pi / 2, 9); P = [[0, 0, -.9]] + [[.45 - .45 * np.cos(t), 0, -.1 + .45 * np.sin(t)] for t in a] + [[1.0, 0, .35]]
    return (tube(P, .3) | cyl(.42, .08).at([0, 0, -.75]) | cyl(.42, .08).at([.85, 0, .35], Rz(np.pi / 2) @ Rx(np.pi / 2)) ) - tube([[0, 0, -2]] + P[1:-1] + [[2, 0, .35]], .22) - box(1, 1, .3).at([0, 0, -1.2]) - box(.3, 1, 1).at([1.25, 0, .3])
def plug(r):
    s = rbox(.42, .3, .5, .12) | cyl(.16, .3, .1).at([0, 0, -.7]) | tube([[0, 0, -.8], [0, .05, -1.1], [.3, .1, -1.3]], .07)
    return s | box(.05, .13, .3).at([-.2, 0, .75]) | box(.05, .13, .3).at([.2, 0, .75]) | cyl(.08, .3).at([0, .18, .75])
def blister(r):
    s = box(.95, .6, .03)
    for i in range(4):
        for j in range(2): s = s | (ell(.17, .2, .2).at([-.69 + .46 * i, -.27 + .54 * j, .02]) & box(2, 2, 1).at([0, 0, 1])).shell(.02) | cyl(.1, .04).at([-.69 + .46 * i, -.27 + .54 * j, .08])
    return s
def scissor(r):
    b = lambda q: (poly([[-.05, -.2], [.08 , -.15], [.1, .3], [0, 1.2], [-.09, .2]], .035) | blend(.1, torus(.24, .06).at([.2, -.75, 0]), tube([[0, -.15, 0], [.06, -.5, 0]], .06)))
    return b(0).at([0, 0, .04], Rz(.25)) | b(0).warp(lambda p: p * np.array([-1, 1, 1], np.float32)).at([0, 0, -.04], Rz(-.25)) | cyl(.06, .12)
def bottle(r):
    s = (rbox(.42, .3, .6, .14) | cyl(.3, .12, .16).at([0, 0, .68]) | cyl(.16, .15).at([0, 0, .85])).shell(.05)
    return s - cyl(.09, .5).at([0, 0, .9]) | (cyl(.24, .16) - cyl(.19, .16).at([0, 0, -.05])).at([0, 0, .98]) | tube([[0, 0, .95], [0, 0, .2], [.12, 0, -.45]], .03)
def carton(r):
    s = box(.6, .35, .5).shell(.03) - box(.57, .32, .4).at([0, 0, .5])
    for x, a in ((1, U(r, .3, 1.2)), (-1, U(r, .3, 1.6))): s = s | box(.18, .35, .015).at([.18 * x, 0, 0]).at([x * .6 + 0, 0, .5], np.array([[np.cos(a), 0, -np.sin(a) * x], [0, 1, 0], [np.sin(a) * x, 0, np.cos(a)]]))
    return s
def handle(r):   # drill body or something
    s = rbox(.7, .22, .24, .1).at([.1, 0, .5]) | cyl(.17, .25, .1).at([1.0, 0, .5], rotm(np.pi / 2, np.pi / 2)) | rbox(.18, .16, .6, .09).at([-.3, 0, -.15], np.array([[np.cos(.2), 0, np.sin(.2)], [0, 1, 0], [-np.sin(.2), 0, np.cos(.2)]]))
    return s.shell(.045) | cyl(.14, .3).at([0, 0, .5], rotm(np.pi / 2, np.pi / 2)) | cyl(.05, .7).at([.5, 0, .5], rotm(np.pi / 2, np.pi / 2)) | rbox(.25, .2, .12, .05).at([-.4, 0, -.8]) | rbox(.05, .05, .1, .02).at([-.02, 0, .15])
REAL = dict(femur=femur, vertebra=vertebra, wrench=wrench, gear=gear, spring=spring, bolt=bolt, elbow=elbow, plug=plug, blister=blister, scissor=scissor, bottle=bottle, carton=carton, handle=handle)

def nothing(r, cuts=None):
    """from nothing: one awkward bulk, cut and grown by things that do not know it"""
    def bulk(q):
        k = r.integers(0, 6)
        if k == 0: return box(q * U(r, .4, 1), q * U(r, .2, .7), q * U(r, .1, .5))
        if k == 1: return ell(q * U(r, .6, 1), q * U(r, .3, .8), q * U(r, .25, .7))
        if k == 2: return cyl(q * U(r, .2, .7), q * U(r, .3, .9), q * U(r, .2, .8))
        if k == 3: return torus(q * U(r, .5, .7), q * U(r, .12, .3))
        n = int(r.integers(4, 9)); t = np.sort(r.uniform(0, 6.283, n)) + np.arange(n) * 1e-3; a = q * r.uniform(.3, 1, n); return poly(np.c_[a * np.cos(t), a * np.sin(t)], q * U(r, .08, .5))
    s = bulk(1.0)
    if r.random() < .35: s = s.warp(twist(U(r, -1.2, 1.2)))
    for _ in range(int(r.integers(1, 4)) if cuts is None else cuts):
        o = bulk(U(r, .3, .8)).at(r.normal(size=3) * .4, rrot(r)); s = s - o if r.random() < .6 else s | o
    if r.random() < .3: s = s.shell(U(r, .03, .1))
    return s

def solid(name, seed=0, n=130):
    r = np.random.default_rng(seed); f = REAL.get(name, nothing)(r)
    return Solid(f, 1.55, n)

def place(s, R, k, c):
    """scaled, turned, put on the sheet (mm)"""
    q = s.moved(R); q.v = q.v * k + np.array([c[0], c[1], 0.0]); return q
def curves(s, step=.4):
    """creases and silhouettes for the vertical camera, as dense 3D polylines"""
    return [resample(c, step) for c in s.crz + s.silhouette([0, 0, 1])]
def put(s, R, k, c):
    q = place(s, R, k, c); q.crz = [x @ np.asarray(R).T * k + np.array([c[0], c[1], 0.0]) for x in (s.crz if hasattr(s, "crz") else s.creases())]; return q

import pickle, tempfile
CACHE = Path(os.environ.get("XRAY_CACHE", tempfile.gettempdir() + "/xray-cache"))
_solid = solid
def solid(name, seed=0, n=120):
    """cached; the cached copy has mesh, faces and creases but no field"""
    CACHE.mkdir(exist_ok=True, parents=True); f = CACHE / f"{name}-{seed}-{n}.pkl"
    if f.exists(): return pickle.loads(f.read_bytes())
    s = _solid(name, seed, n); s.crz = s.creases(); s.node = None; f.write_bytes(pickle.dumps(s)); return s
