"""q04b: the same stream, but a row has a strength. Where it is drawn out to more than a few times its length it parts, for good."""
import sys, time; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
from scipy.ndimage import map_coordinates
from shapely.geometry import Polygon, Point, box
from shapely.affinity import rotate
from shapely.ops import unary_union
from r4_crossing_4 import stream

W, H = 680., 470.; LIMIT = 3.2
a = unary_union([box(120, 190, 176, 330), box(120, 190, 262, 228)])
b = unary_union([Point(402, 258).buffer(50), rotate(box(395, 200, 409, 316), 20), rotate(box(395, 196, 409, 320), 110)])
c = Polygon([(548, 150), (584, 142), (600, 262), (566, 268)])
psi, lab = stream(W, H, [a, b, c], [0, -420, 0])
vx, vy = -np.gradient(psi, axis=0), np.gradient(psi, axis=1)
def vel(q):
    k = [q[:, 1], q[:, 0]]; return np.c_[map_coordinates(vx, k, order=1, mode="nearest"), map_coordinates(vy, k, order=1, mode="nearest")]
x = np.arange(30, 651, .5); R = 74
p = np.concatenate([np.c_[x, np.full_like(x, 20 - 4.2 * (R - 1 - k) + 40)] for k in range(R)])
row = np.repeat(np.arange(R), len(x)); joined = np.r_[np.diff(row) == 0, False]
for _ in range(int(262 / .4)):
    v = vel(p); m = vel(p + .2 * v); p = p + .4 * m
    d = np.hypot(*np.diff(p, axis=0).T); joined[:-1] &= d < LIMIT * .5
S = [s for s in np.split(p, np.where(~joined)[0] + 1) if len(s) > 3]
S = [s[(s[:, 1] > 14)] for s in S]; S = [s for s in S if len(s) > 3]
print(len(S), ink.save("r4-crossing", "q04-rows-with-a-breaking-strength", S, size=(W, H), pen=.4, px=3200, params=dict(limit=LIMIT, turn=-420)))
