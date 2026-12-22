"Film frames as permission: sheets e.."
from r13_stats_lib import *
T7 = [-1.1, -.55, -.22, 0, .22, .55, 1.1]
def frame(n, W, H, blur=3., crop=.05):
    a = np.array(Image.open(ROOT / f".local/matter/film/{n}.png").convert("L"), float); h, w = a.shape; a = a[int(h * crop):int(h * (1 - crop)), int(w * crop):int(w * (1 - crop))]; g = Grid(a, W, H, blur); return g, np.median(g.a)
def e01_leave_to_repeat():
    "Level rows over a film frame of water. Where the water was dark the pen may repeat itself as it likes. Where it was light no five turns may come twice. Nothing is shaded; the water shows only once the pen has run out."
    W, H = 720, 540; g, m = frame("h2o-0459s", W, H); u = np.zeros(7 ** 5, np.int32); S = []
    for i, y in enumerate(np.arange(14, H - 12, 3.4)):
        q = A([[14, y], [W - 14, y]]); S += pen(never_twice(q[::-1] if i % 2 else q, T7, 2.2, 5, used=u, free=lambda p: g.at(p) < m)[0], INK, .4)
    print("stock", (u > 0).mean()); return S, (W, H)
def e02_two_waters():
    "Two frames of the same water, two pens, one stock of movements. Four fifths of the stock is never touched: every way from a level line into the light goes through the same seven doors, and those are used up early."
    W, H = 720, 540; S = []; u = np.zeros(7 ** 5, np.int32); a, b = frame("h2o-0431s", W, H), frame("h2o-0233s", W, H); Y = np.arange(14, H - 12, 5.); X = np.arange(14, W - 12, 5.)
    for i in range(max(len(X), len(Y))):
        if i < len(Y): S += pen(never_twice(A([[14, Y[i]], [W - 14, Y[i]]]), T7, 2.2, 5, used=u, free=lambda p: a[0].at(p) < a[1])[0], INK, .4)
        if i < len(X): S += pen(never_twice(A([[X[i], H - 14], [X[i], 14]]), T7, 2.2, 5, used=u, free=lambda p: b[0].at(p) < b[1])[0], BLUE, .4)
    print("stock", (u > 0).mean()); return S, (W, H)
if __name__ == "__main__": run(globals())
