"""Q5's settled lands in metres, as closed polygons."""
import json
import numpy as np
from shapely.geometry import Polygon, LineString
from r4_free_lib import river, resample, smooth
def lands(path):
    D = [np.array(d["calls"])*5.0292 for d in json.load(open(path))]
    name, year = "Watut_River", 1992
    R = smooth(resample(river(name)[year], step=20.), 3); RL = LineString(R); n = len(R)
    taken, out, lost, noneed = [], [], [], []
    tree = None
    for i, c in enumerate(D):
        w = np.vstack([[0, 0], np.cumsum(c, 0)]); g = w[0]-w[-1]; G = np.hypot(*g)
        if G < 200: noneed.append(i); continue
        dx = R[None, :, 0]-R[:, None, 0]-g[0]; dy = R[None, :, 1]-R[:, None, 1]-g[1]
        E = np.hypot(dx, dy); a, b = np.where(E < .10*G); o = np.argsort(E[a, b]); got = None; seen = []; L = np.hypot(*c.T); why = {"river in the way": 0, "taken": 0}
        for q in o:
            s, t = a[q], b[q]
            if any(abs(s-x)+abs(t-y) < 8 for x, y in seen): continue
            seen.append((s, t))
            # compass rule: the misfit is shared out over the courses by length
            f = np.r_[0, np.cumsum(L)]/L.sum(); p = w+R[t]-w[0]+np.outer(f, (R[s]-(w[-1]+R[t]-w[0])))
            line = LineString(p[:]); inner = line.interpolate(np.linspace(.02, .98, 60), normalized=True)
            x = line.intersection(RL); cnt = 0 if x.is_empty else len(getattr(x, "geoms", [x]))
            if cnt > 2: why["river in the way"] += 1; continue
            piece = R[min(s, t):max(s, t)+1]; piece = piece if s < t else piece[::-1]
            P = Polygon(np.vstack([p, piece])).buffer(0)
            if any(P.intersection(T).area > .03*min(P.area, T.area) for T in taken): why["taken"] += 1; continue
            got = (p, piece, P, E[s, t]); break
        if got: taken.append(got[2]); out.append((i, got))
        else: lost.append((i, len(seen), why))
    0 and print(name, "settled", len(out), "closed on their own words", len(noneed), "no place", lost)
    return [np.vstack([p, w]) for _, (p, w, P, e) in out]
