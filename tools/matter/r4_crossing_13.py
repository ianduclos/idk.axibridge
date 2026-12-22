"""q13: sheaf after sheaf goes by in the stream, and the stream wears the part away where it runs fastest. Each sheaf remembers the part it met."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink, shapely
from shapely.geometry import Polygon, box, Point
from shapely.affinity import rotate
from shapely.ops import unary_union
from scipy.ndimage import distance_transform_edt as edt, map_coordinates, gaussian_filter
from skimage.measure import find_contours
from r4_crossing_5 import Stream

W, H = 640., 960.; t0 = time.time()
a = unary_union([box(150, 250, 214, 420), box(150, 250, 330, 300)]); b = unary_union([Point(452, 330).buffer(46), rotate(box(440, 270, 464, 440), -24, origin=(452, 330))])
h = .5; X, Y = np.meshgrid(np.arange(0, W + h, h), np.arange(0, H + h, h)); m = shapely.contains_xy(unary_union([a, b]), X, Y); phi = gaussian_filter((edt(~m) - edt(m)) * h, .8)
def polys(phi):
    out = []
    for c in find_contours(phi, 0.):
        if len(c) > 12:
            q = Polygon(c[:, ::-1] * h).buffer(0)
            if q.geom_type == "Polygon" and q.area > 30: out.append(q)
    return out
EP, TE = 30, 24.; skins = []; rows = []                           # each row: list of (points, unstretched link)
for e in range(EP):
    P = polys(phi)
    if e % 2 == 0: skins += [np.array(q.exterior.coords) for q in P]
    F = Stream(W, H, P, [0] * len(P))
    if e % 5 == 0 and e < 25:
        x = np.arange(44, 597, 1.); rows += [[(np.c_[x, np.full_like(x, 60 + 4.2 * k)], np.ones(len(x) - 1))] for k in range(9)]
    new = []
    for r in rows:
        pcs = []
        for p, l0 in r:                                            # dye(), but remembering how far each link has been stretched already
            ok = np.ones(len(p) - 1, bool)
            for _ in range(int(TE / .5)):
                p = F.out(F.step(p, .5), .25); d = np.hypot(*np.diff(p, axis=0).T); ok &= d / l0 < 60; k = np.where((d > 1.3) & ok)[0]
                if len(k): p = np.insert(p, k + 1, (p[k] + p[k + 1]) / 2, axis=0); l0[k] /= 2; l0 = np.insert(l0, k + 1, l0[k]); ok = np.insert(ok, k + 1, True)
            c = np.r_[0, np.where(~ok)[0] + 1, len(p)]
            pcs += [(p[i:j], l0[i:j - 1].copy()) for i, j in zip(c[:-1], c[1:]) if j - i > 5]
        new.append(pcs)
    rows = new
    sp = np.hypot(F.vx, F.vy); out = F.sd > 1.5; ii = edt(~out, return_distances=False, return_indices=True); near = sp[ii[0], ii[1]]
    v = gaussian_filter(map_coordinates(near, [Y, X], order=1, mode="nearest"), 5); phi = phi + 1.15 * v ** 1.3
    m = phi < 0; phi = np.where(np.abs(phi) < 3, phi, (edt(~m) - edt(m)) * h); print(e, len(P), round(sum(q.area for q in P)), round(time.time() - t0), end=" | ", flush=True)
S = [dict(p=q, w=.35) for q in skins] + [dict(p=p, w=.35) for r in rows for p, _ in r]
S = [s for s in S if s["p"][:, 1].min() < H - 14]
print(ink.save("r4-crossing", "q13-each-met-a-smaller-part", S, size=(W, H), pen=.35, px=3200))
