"""Q4: colour by leaving out. Three strong inks cover the whole sheet and give a dark; each has its own holes, and a hole shows what the other two make."""
from r14_mixing_lib import *
def omit():
    X, Y = mesh(); S = []; full = np.minimum(np.minimum(X - 24, 570 - X), np.minimum(Y - 24, 396 - Y))
    def bar(x0, y0, x1, y1, r):
        a, d = A([x0, y0]), A([x1 - x0, y1 - y0]); t = np.clip(((X - x0) * d[0] + (Y - y0) * d[1]) / (d @ d), 0, 1); return r - np.hypot(X - x0 - t * d[0], Y - y0 - t * d[1])
    w = [field(scale=60, seed=k) for k in range(3)]; H = [np.maximum(bar(90, 330, 300, 60, 34), bar(420, 90, 520, 110, 26)), np.maximum(bar(150, 60, 460, 340, 30), bar(60, 180, 75, 250, 20)), np.maximum(bar(250, 350, 500, 210, 38), bar(330, 40, 345, 190, 17))]
    for c, a, h, n in zip(("y400", "m400", "c400"), (4, 94, 49), H, w): S += fill(np.minimum(full, -(h + 7 * n)), c, 2., a)
    return S
def lane(P, R, X, Y):
    "Signed field of a path whose half-width runs through R."
    from scipy.spatial import cKDTree
    p = smooth(P, False, 1.5); r = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(R)), R); r = nd.gaussian_filter1d(r, len(p) / 40)
    d, i = cKDTree(p).query(np.c_[X.ravel(), Y.ravel()], k=60, workers=2); return (r[i] - d).max(1).reshape(X.shape)
def windows():
    "Nothing was put down to make these colours. Each of three pens covers the sheet but refuses to go into one path of its own."
    X, Y = mesh(); S = []; full = np.minimum(np.minimum(X - 22, 572 - X), np.minimum(Y - 22, 398 - Y))
    H = [lane([(70, 80), (150, 250), (300, 310), (420, 210), (330, 100), (230, 190), (260, 350)], [6, 30, 12, 46, 9, 28, 5], X, Y),
         lane([(520, 60), (430, 110), (440, 260), (300, 230), (120, 130), (90, 300), (180, 360)], [30, 5, 22, 50, 8, 36, 4], X, Y),
         lane([(200, 60), (300, 70), (370, 180), (330, 290), (470, 350), (540, 260), (500, 170)], [4, 26, 10, 40, 7, 34, 12], X, Y)]
    for c, a, h in zip(("y400", "m400", "c400"), (4, 94, 49), H): S += fill(np.minimum(full, -h), c, 2., a)
    return S
if __name__ == "__main__": keep("a03-windows-by-refusing", windows(), windows.__doc__, boxes=[(260, 140, 140, 100)])
