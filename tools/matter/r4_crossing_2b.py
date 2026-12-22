"""q02b: same rule, but only the lines that come in at the left between two heights are drawn, all the way to wherever they end."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink, shapely
from shapely.geometry import Point, box
from shapely.affinity import rotate
from shapely.ops import unary_union
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter1d as gf
from r4_crossing_2 import grid, fold, lines

W, H = 700., 420.; ds = .4; X, Y = grid(W, H, ds); g = 2.6
lever = unary_union([Point(250, 235).buffer(52), rotate(box(250, 215, 452, 249), -19, origin=(250, 235)), box(428, 92, 512, 206)])
lever = lever.difference(box(452, 92, 486, 150)).difference(Point(250, 235).buffer(25))
m = shapely.contains_xy(lever, X, Y)
sd = (edt(~m) - edt(m)) * ds
rng = np.random.default_rng(4); x = X[0]
way = gf(np.cumsum(rng.normal(0, 1, len(x))), 60) * .55
A = (Y + way[None, :] * (1 + (Y - 200) / 500) + .00022 * (X - 300) ** 2) / g
B = sd / g + 60
F = fold(A, B, 21)
S = [p if p[0, 0] < p[-1, 0] else p[::-1] for p in lines(F, X, Y, least=30)]
S = [p for p in S if p[0, 0] < -1.5 and 96 < p[0, 1] < 300]
print(len(S), "end at", np.round(sorted(p[-1, 0] for p in S)).astype(int))
print(ink.save("r4-crossing", "q02-only-those-who-came-in", S, size=(W, H), pen=.4, px=3200, params=dict(gap=g, N=21)))
