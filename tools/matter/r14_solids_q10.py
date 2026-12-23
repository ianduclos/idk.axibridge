"""q10: the fill doesn't hold. The marks were set in neat rows on every face; then the lower edges gave way. Marks near an open edge fell, and lie in heaps on the bottom of the sheet, under where they came from.
Two pens: the red marks are heavier and go first; what blue stays keeps its row."""
from r14_solids_things import *
def heap(marks, floor_y, X, r, pitch):
    "marks = [(polyline centred on 0, x, size)], dropped one after another on a height line; they turn as they land and slide to the lower side"
    h = np.full(len(X), floor_y); o = []
    for p, x, sz in marks:
        x += r.normal() * 7
        for _ in range(40):
            i = int(np.clip((x - X[0]) / (X[1] - X[0]), 6, len(X) - 7)); a, b = h[i - 5], h[i + 5]
            if a > h[i] + pitch * .35 and a >= b: x -= 1.5
            elif b > h[i] + pitch * .35: x += 1.5
            else: break
        k = (X > x - sz * .55) & (X < x + sz * .55); y = h[k].min(); s = (h[min(i + 6, len(h) - 1)] - h[max(0, i - 6)]) / (12 * (X[1] - X[0])); q = p @ rot2(np.degrees(np.arctan(s)) + r.normal() * 28 + r.choice([0, 180, 90])).T; q = q - [0, q[:, 1].max()]
        o.append(q + [x, y - .3]); h[k] = np.minimum(h[k], np.maximum(h[k] - pitch, y - pitch * 1.0))
    return o
def q10():
    s = Scene([put(stair(), 82, (140, 138), rotm(-.35, .85, .5)), put(slab_hole(), 84, (330, 108), rotm(.55, .8, -.2)), put(annulus(1, .5, .3), 56, (497, 180), rotm(-.5, .9, 0))]); r = rg(5); S = []; X = np.linspace(10, 584, 1150); fallen = []
    for (name, cw, ah, gx, gy, w, c, lim, off) in (("chair", 5.4, 4.6, 9.5, 8.5, .7, "#C9402B", .62, 0), ("crook", 4.6, 4.2, 6.4, 6.2, .4, "#285F96", .36, 1.7)):
        g = ACTS[name] * [cw, ah]; g = g - (g.min(0) + g.max(0)) / 2; g = np.asarray(resample(g, .4)); g = np.c_[gaussian_filter1d(g[:, 0], .8), gaussian_filter1d(g[:, 1], .8)]
        for t, f, a in s.faces(250):
            R = s.face(t, f); M = s.frame(t, f); M = M / np.maximum(np.linalg.norm(M, axis=0), .62); x0, y0, x1, y1 = R.bbox(); c0 = A([(x0 + x1) / 2, (y0 + y1) / 2]); n = int(np.hypot(x1 - x0, y1 - y0) / 5) + 2; nn = nz(t * 7 + f, 4, 5.)
            P = A([c0 + M @ A([i * gx + off, j * gy + off]) for j in range(-n, n + 1) for i in range(-n, n + 1)]); P = P[R(P) > 2.4]
            if not len(P): continue
            u = (P[:, 1] - y0) / (y1 - y0) + .16 * nn(P[:, 0] / 90, P[:, 1] / 90); gone = u > 1 - lim
            S += pen([g @ M.T + p for p in P[~gone]], w, c)
            for p, v in zip(P[gone], u[gone]):
                if v < 1.02 - lim * .72: q = g @ M.T @ rot2(r.normal() * 50).T + p + [r.normal() * 2, r.uniform(2, 14)]; S += pen([q], w, c)     # caught while slipping
                else: fallen.append((p[1] + r.normal() * 25, g, p[0], cw, w, c))
    fallen.sort(key=lambda q: -q[0]); H_ = heap([(g, x, sz) for _, g, x, sz, w, c in fallen], 402., X, r, 2.6)
    for q, (_, _, _, _, w, c) in zip(H_, fallen): S += pen([q], w, c)
    print("fallen", len(fallen)); return S + s.lines(.4, reach=.6)
if __name__ == "__main__": S = L.crop(q10(), (9, 9, 576, 402)); look("q10", S); look("q10-c", S, box=(120, 320, 120, 85))
