"""q9: each thing is filled with the next one. The fill is a crowd of its neighbour, laid in the plane of the face; and once more, huge, in a fat pen, too big to fit."""
from r14_solids_things import *
def glyph(node, R):
    "a thing as a small drawing, about 1 across, centred"
    s = Scene([put(node, 100, (297, 210), R, n=110)]); e = [p for i, p in s.edges()]; q = np.vstack(e); c = (q.min(0) + q.max(0)) / 2; k = (q.max(0) - q.min(0)).max(); return [thin((p - c) / k, .004) for p in e]
def q9():
    T = [(stair(), rotm(.45, .85, .4), 92, (140, 140)), (annulus(1, .5, .22), rotm(-.6, .95, 0), 84, (300, 300)), (comb(), rotm(.7, .85, -.6), 88, (460, 150))]
    s = Scene([put(n, k, at, R) for n, R, k, at in T]); g = [glyph(n, R) for n, R, k, at in T]; col = ["#E9A23B", "#6FA8D6", "#E58B8B"]; S = []
    for t, f, a in s.faces(120):
        R = s.face(t, f); M = s.frame(t, f); small = g[(t + 1) % 3]; big = g[(t + 2) % 3]; x0, y0, x1, y1 = R.bbox(); c = A([(x0 + x1) / 2, (y0 + y1) / 2]); D = np.hypot(x1 - x0, y1 - y0) / 2; pt = 11.5; st_ = A([1., max(1., .62 / np.linalg.norm(M[:, 1]))]); n = int(D / pt * 1.9 / min(1, np.linalg.norm(M[:, 1]) + .3)) + 1; o = []
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                p0 = c + M @ (A([i + .5 * (j % 2), j]) * pt * st_)
                if abs(p0 - c).max() < D + pt: o += [p @ (M * 9.6).T + p0 for p in small]
        S += pen(R.grow(-.7).cut(o), .3, K)
        if a > 1500: S += pen(R.grow(-1.2).cut([p @ (M * D * 2.6).T + c + M @ A([.18 * D, -.1 * D]) for p in big]), 3., col[t])
    return S
if __name__ == "__main__": S = q9(); S = L.crop(S, (9, 9, 576, 402)); look("q9", S); look("q9-c", S, box=(230, 220, 120, 85))
