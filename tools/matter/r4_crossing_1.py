"""q01: one line on a drum, carrying a clock. It passes a place where the clock runs differently. Nothing of the place is drawn."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from shapely.geometry import Polygon, Point, box
from shapely.affinity import rotate, translate
from shapely.ops import unary_union
import shapely, ink

W, H = 460., 330.
# the place: a cut part, a lever with a bored head and a toothed foot
part = unary_union([Point(175, 105).buffer(47), rotate(box(165, 95, 330, 132), 24, origin=(175, 105)), box(275, 150, 345, 222)])
part = part.difference(Point(175, 105).buffer(20))
for i in range(4): part = part.difference(box(284 + i * 16, 204, 292 + i * 16, 230))

L0, WID = 30., 400.                      # left edge, one turn of the drum
PER = 57.0                               # one code period, mm of clock
code = np.array([1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 2, 2, 0, 2, 2, 2, 2, 0, 0, 0])   # tick heights
TK = PER / len(code)
EPS = .13

def run(gears, part, eps):
    ds = .1; out = []; clock = 0.; y = 26.; events = []
    for pitch, turns in gears:
        n = int(turns * WID / ds); s = np.arange(n) * ds
        x = L0 + (s % WID); yy = y + s / WID * pitch
        slow = shapely.contains_xy(part, x, yy) if part is not None else np.zeros(n, bool)
        c = clock + np.cumsum(ds * (1 + eps * slow)); k = np.floor(c / TK).astype(int)
        hit = np.r_[False, np.diff(k) > 0]; h = np.zeros(n)
        hh = np.array([1.1, 2.6, 5.6])[code[k % len(code)]]
        for i in np.where(hit)[0]:
            m = min(n - i, 6); h[i:i + m] = np.maximum(h[i:i + m], hh[i] * np.array([1, .62, .36, .2, .1, .04])[:m])
        turn = (s // WID).astype(int)
        for t in range(int(np.ceil(turns))):
            j = turn == t
            if j.sum() > 5: out.append(np.c_[x[j], yy[j] - h[j]])
        clock = c[-1]; y = yy[-1]
    return out

if __name__ == "__main__":
    S = run([(3.5, 63.62), (15., 4.3)], part, EPS)
    print(ink.save("r4-crossing", "q01-clock-through-a-place", S, size=(W, H), pen=.3, px=2400, params=dict(eps=EPS, per=PER)))
