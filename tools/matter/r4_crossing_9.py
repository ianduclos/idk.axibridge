"""q09: a written sheet is torn. Two tears run toward each other and let a tongue go. Folded back it shows its blank side; torn off it lies elsewhere. A few rows are thread and do not tear."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
from shapely.geometry import Polygon, LineString, box
from shapely.affinity import affine_transform
from shapely.ops import unary_union
from scipy.ndimage import gaussian_filter1d as gf

W, H = 780., 600.; rng = np.random.default_rng(12)
X0, X1, Y0, Y1 = 46., 520., 50., 470.
def rough(n, s, a): v = gf(rng.normal(0, 1, n + 200), s)[100:-100]; return a * v / v.std()
def tongue(start, end, width, cut=1.):
    """tears from the two sides of start; they meet at end. cut<1: stopped on the way, still hanging on. returns polygon, hinge"""
    a, b = np.array(start, float), np.array(end, float); L = np.hypot(*(b - a)); t = (b - a) / L; n = np.array([-t[1], t[0]])
    s = np.linspace(0, cut, 260); mid = rough(260, 40, 3.) * s; w = width / 2 * (1 - s) ** .7
    l = a + np.outer(s * L, t) + np.outer(mid + w + rough(260, 2.5, .5), n); r = a + np.outer(s * L, t) + np.outer(mid - w + rough(260, 2.5, .5), n)
    pre = -14 * t
    return Polygon(np.r_[[l[0] + pre], l, r[::-1], [r[0] + pre]]).buffer(0), (l[-1], r[-1])
def mirror(h):
    p, q = map(np.array, h); d = (q - p) / np.hypot(*(q - p)); a, b = d[0] ** 2 - d[1] ** 2, 2 * d[0] * d[1]
    return [a, b, b, -a, p[0] - a * p[0] - b * p[1], p[1] - b * p[0] + a * p[1]]
def move(c, to, deg):
    a = np.radians(deg); co, si = np.cos(a), np.sin(a); return [co, -si, si, co, to[0] - co * c[0] + si * c[1], to[1] - si * c[0] - co * c[1]]

rows = []; y = Y0 + 7; x = np.linspace(X0, X1, 480); k = 0; way = np.zeros(480); thread = {13, 41, 42, 70, 97}
while y < Y1 - 5:
    way = way * .97 + rough(480, 50, .12); rows.append((k in thread, np.c_[x, y + way])); y += 3.9; k += 1
sheet = box(X0, Y0, X1, Y1)
folded = [tongue((178, Y0), (150, 330), 92, .52), tongue((X1, 332), (250, 300), 74, .45), tongue((330, Y1), (352, 250), 58, .4)]
off = [(tongue((372, Y0), (330, 262), 84)[0], move((352, 150), (650, 170), 104)), (tongue((X0, 402), (300, 380), 60)[0], move((150, 392), (640, 400), -38)),
       (tongue((474, Y1), (440, 372), 40)[0], move((456, 420), (590, 520), 63))]
hole = unary_union([t for t, _ in folded] + [t for t, _ in off]); back = [affine_transform(t, mirror(h)) for t, h in folded]
left = sheet.difference(hole); cover = unary_union(back).buffer(0); S = []
def geoms(g): return [np.array(l.coords) for l in getattr(g, "geoms", [g]) if l.geom_type == "LineString" and l.length > .6]
for th, r in rows:
    l = LineString(r)
    if th:                                              # thread: whole, across holes and over the folded paper; hangs a little where nothing carries it
        q = r.copy(); inside = np.array([hole.contains(LineString([p, p + 1e-3])) for p in r]); j = np.where(np.diff(np.r_[0, inside.astype(int), 0]))[0]
        for a, b in zip(j[::2], j[1::2]): u = np.linspace(0, 1, b - a); q[a:b, 1] += .22 * (b - a) * u * (1 - u) * 1.6
        S.append(dict(p=q, w=.6)); continue
    S += [dict(p=p) for p in geoms(l.intersection(left).difference(cover))]
    for t, m in off: S += [dict(p=np.array(affine_transform(LineString(p), m).coords)) for p in geoms(l.intersection(t.intersection(sheet)))]
print(len(S), ink.save("r4-crossing", "q09-torn-turned-and-laid-elsewhere", S, size=(W, H), pen=.4, px=3200))
