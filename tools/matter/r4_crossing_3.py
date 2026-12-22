"""q03: a wire under tension laid round some stones and pulled. In air it goes straight at once, in stone it cuts, faster where it bends more."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink, shapely
from shapely.geometry import Polygon, LineString, box, Point
from shapely.affinity import rotate, translate
from scipy.linalg import solve_banded

def resample(p, h):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    n = max(int(d[-1] / h), 8); s = np.linspace(0, d[-1], n + 1)
    return np.c_[np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])]

def pull(p, stones, soft, T, dt, a=None, b=None, h=1.2, air=400., keep=1):
    """stones: polygons; soft: how fast each is cut. a(t), b(t): where the ends are held. Returns the wire at every kept moment."""
    out = [p.copy()]; n = int(T / dt)
    for i in range(n):
        p = resample(p, h); m = np.full(len(p), air)
        for g, s in zip(stones, soft): m[shapely.contains_xy(g, p[:, 0], p[:, 1])] = s
        hh = np.hypot(*np.diff(p, axis=0).T).mean(); k = dt * m / hh ** 2; k[0] = k[-1] = 0
        if a: p[0] = a(i / n)
        if b: p[-1] = b(i / n)
        ab = np.zeros((3, len(p))); ab[1] = 1 + 2 * k; ab[0, 1:] = -k[:-1]; ab[2, :-1] = -k[1:]
        p = solve_banded((1, 1), ab, p)
        if (i + 1) % keep == 0: out.append(p.copy())
    return out

def inside(paths, g, least=.8):
    S = []
    for p in paths:
        q = LineString(p).intersection(g)
        for l in getattr(q, "geoms", [q]):
            if l.geom_type == "LineString" and l.length > least: S.append(np.array(l.coords))
    return S

if __name__ == "__main__":
    W, H = 640., 430.
    rng = np.random.default_rng(2)
    st = [rotate(box(70, 95, 168, 300), 9), Polygon([(232, 60), (330, 44), (352, 150), (300, 212), (246, 190)]),
          rotate(box(392, 120, 455, 372), -14), Polygon([(500, 78), (590, 96), (584, 178), (528, 190)])]
    p0 = np.array([(20, 330.), (40, 60), (180, 40), (225, 30), (340, 20), (380, 90), (440, 95), (490, 55), (600, 60), (622, 130), (626, 352)])
    P = pull(resample(p0, 1.2), st, [1.3, 3.2, .8, 6.], 2600, 1., keep=26)
    S = []
    for g in st: S += inside(P[1:], g) + [np.array(g.exterior.coords)]
    S.append(P[-1])
    print(len(S), ink.save("r4-crossing", "q03-wire-through-stones", S, size=(W, H), pen=.35, px=3200, params=dict(T=2600)))
