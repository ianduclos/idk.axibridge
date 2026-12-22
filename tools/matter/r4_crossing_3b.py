"""q03b: stones broken along one wire's cut, pushed out of place, sawn a second time as they lie, then put back where they were."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
from shapely.geometry import Polygon, LineString, Point, box
from shapely.affinity import translate, rotate
from shapely.ops import split
from r4_crossing_3 import pull, resample, inside

W, H = 680., 460.
st = [Polygon([(60, 130), (196, 82), (262, 214), (214, 392), (96, 372)]), rotate(box(300, 60, 392, 330), -7),
      Polygon([(446, 196), (610, 150), (632, 330), (540, 408), (452, 352)])]
soft = [4.5, 2.4, 7.]
first = pull(resample(np.array([(20, 320.), (50, 100), (200, 60), (290, 40), (400, 40), (440, 170), (620, 125), (655, 300)]), 1.2), st, soft, 1500, 1.)[-1]
base, moved, sf = [], [], []
push = [((26, -9), (-8, 5)), ((-6, -4), (17, 9)), ((-34, 6), (6, 2))]
for g, s, d in zip(st, soft, push):
    ps = sorted(split(g, LineString(first)).geoms, key=lambda q: q.centroid.y)
    print(len(ps), [round(q.area) for q in ps])
    for i, q in enumerate(ps):
        v = d[min(i, 1)]; base.append(q); moved.append((translate(q, *v), v)); sf.append(s)
p0 = np.array([(300, 446.), (30, 420), (30, 100), (190, 50), (280, 30), (420, 30), (450, 120), (640, 110), (664, 340), (560, 446)])
P = pull(resample(p0, 1.2), [m for m, _ in moved], sf, 2300, 1., keep=48)
S = []
for q, (m, v) in zip(base, moved):
    S += [p - v for p in inside(P[1:], m)] + [np.array(q.exterior.coords)]
print(len(S), ink.save("r4-crossing", "q03-sawn-out-of-place-put-back", S, size=(W, H), pen=.35, px=3200))
