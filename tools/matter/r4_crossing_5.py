"""q05: a sheaf whose rows are not alike goes through the same stream. Dye, wire, slack yarn, broken yarn, and some that set out late."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink, shapely, numba as nb
from scipy.ndimage import map_coordinates, distance_transform_edt as edt
from shapely.geometry import Polygon, Point, box
from shapely.affinity import rotate
from shapely.ops import unary_union
from r4_crossing_4 import stream

@nb.njit(cache=True)
def hold(p, lim, it):
    for _ in range(it):
        for a, b in ((0, 1), (1, 0)):
            for j in range(len(p) - 1):
                i = j if a == 0 else len(p) - 2 - j
                dx = p[i + 1, 0] - p[i, 0]; dy = p[i + 1, 1] - p[i, 1]; d = (dx * dx + dy * dy) ** .5
                if d > lim[i]:
                    k = .5 * (d - lim[i]) / d; p[i, 0] += k * dx; p[i, 1] += k * dy; p[i + 1, 0] -= k * dx; p[i + 1, 1] -= k * dy

class Stream:
    def __init__(s, W, H, parts, turn):
        s.psi, s.lab = stream(W, H, parts, turn); s.vx = -np.gradient(s.psi, axis=0); s.vy = np.gradient(s.psi, axis=1)
        s.sd = edt(s.lab == 0) - edt(s.lab > 0); s.gy, s.gx = np.gradient(s.sd)
    def at(s, f, p): return map_coordinates(f, [p[:, 1], p[:, 0]], order=1, mode="nearest")
    def vel(s, p): return np.c_[s.at(s.vx, p), s.at(s.vy, p)]
    def step(s, p, dt):
        return p + dt * s.vel(p + dt / 2 * s.vel(p))
    def out(s, p, gap=1.2):
        d = s.at(s.sd, p); m = d < gap
        if m.any():
            g = np.c_[s.at(s.gx, p[m]), s.at(s.gy, p[m])]; g /= np.maximum(np.hypot(*g.T), 1e-6)[:, None]; p[m] += g * (gap - d[m])[:, None]
        return p
    def dye(s, p, T, dt=.5, most=1.2, limit=70.):
        """returns pieces; a piece parts only where it is stretched beyond anything a pen could follow"""
        w = np.full(len(p) - 1, 1.)                                     # stretch per link
        ok = np.ones(len(p) - 1, bool); l0 = np.hypot(*np.diff(p, axis=0).T)
        for _ in range(int(T / dt)):
            p = s.out(s.step(p, dt), .25); d = np.hypot(*np.diff(p, axis=0).T); ok &= d / l0 < limit
            k = np.where((d > most) & ok)[0]
            if len(k):
                p = np.insert(p, k + 1, (p[k] + p[k + 1]) / 2, axis=0)
                l0[k] /= 2; l0 = np.insert(l0, k + 1, l0[k]); ok = np.insert(ok, k + 1, True)
        return [q for q in np.split(p, np.where(~ok)[0] + 1) if len(q) > 3]
    def yarn(s, p, T, dt=.5, give=1.0, it=14):
        lim = np.hypot(*np.diff(p, axis=0).T) * give
        for _ in range(int(T / dt)):
            p = s.step(p, dt); hold(p, lim, it); p = s.out(p)
        return [p]

if __name__ == "__main__":
    W, H = 640., 800.; t0 = time.time()
    a = unary_union([Point(214, 330).buffer(46), rotate(box(214, 312, 330, 344), 22, origin=(214, 330)), box(150, 340, 186, 418)]).difference(box(196, 262, 230, 316))
    b = Polygon([(424, 300), (482, 270), (500, 404), (462, 432), (446, 366), (408, 360)])
    F = Stream(W, H, [a, b], [60, 150])
    nat = {4: "wire", 12: "wire", 13: "wire", 22: "wire", 7: "slack", 16: "slack", 17: "slack", 26: "slack", 2: "broken", 9: "broken", 20: "broken", 14: "late", 24: "late"}
    rng = np.random.default_rng(5); S = []; T = 470
    for k in range(29):
        y = 56 + 3.9 * k; n = nat.get(k, "dye"); x = np.arange(60, 581, 1.4); p = np.c_[x, np.full_like(x, y)]
        if n == "late": p[:, 1] -= 0; t = T * .55
        else: t = T
        if n == "slack":
            u = np.linspace(0, 1, 1400); p = np.c_[60 + 520 * u + 2.2 * np.sin(u * 190), y + 3.4 * np.sin(u * 95 + k) * np.sin(np.pi * u) ** .3]
        gone = [p]
        if n == "broken":
            c = np.sort(rng.uniform(100, 540, 3)); gone = [p[(p[:, 0] > lo + 5) & (p[:, 0] < hi - 5)] for lo, hi in zip(np.r_[50, c], np.r_[c, 600])]
        if n != "late": S += gone
        for q in gone:
            r = F.dye(q, t) if n in ("dye", "late") else F.yarn(q, t, give=1.04 if n == "wire" else 1.0)
            wid = {"wire": .7}.get(n, .35)
            S += [dict(p=z, w=wid) for z in r]
        if n == "wire": S[-1 - len(r)] = dict(p=p, w=.7)
    print(time.time() - t0, len(S), ink.save("r4-crossing", "q05-rows-of-unlike-nature", S, size=(W, H), pen=.35, px=3200, params=dict(natures=nat, T=T)))
