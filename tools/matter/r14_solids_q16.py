"""q16: only the fattest pens. Two things nearly as big as the sheet; every face is woven of warp and weft in its own two directions, with gaps, so that a face is a cloth of four colours made of two inks and paper."""
from r14_solids_things import *
def q16():
    s = Scene([put(stair(), 150, (188, 226), rotm(-.45, .85, .55)), put(cube(.62), 118, (446, 262), rotm(.65, .85, .55))]); P = paper(); S = []
    beat = [(5.6, 5.6, 5.6, 16.), (10.5,), (5.6, 14.), (5.6, 5.6, 22.), (7.5,), (5.6, 9., 18.)]; col = [("#F0B93A", "#5B9BD1"), ("#EE8579", "#5B9BD1"), ("#F0B93A", "#EE8579")]
    for k, (t, f, a) in enumerate(s.faces(120)):
        R = (s.face(t, f) & P).grow(-2.6); M = s.frame(t, f); x0, y0, x1, y1 = R.bbox(); c = A([(x0 + x1) / 2, (y0 + y1) / 2]); D = np.hypot(x1 - x0, y1 - y0)
        for j in (0, 1):
            d = M[:, j] / np.linalg.norm(M[:, j]); e = M[:, 1 - j]; nrm = abs(e[0] * d[1] - e[1] * d[0]); b = beat[(k * 2 + j * 3) % 6]; y = -D; i = 0; ps = []; m = A([d[1], -d[0]])
            while y < D: ps.append(A([c + m * y - d * D, c + m * y + d * D])[::1 if i % 2 else -1]); y += max(5.6, b[i % len(b)] * (.55 + .45 * nrm)); i += 1
            S += pen(R.cut(ps, least=1.), 5., col[(k + t) % 3][j])
    return S
if __name__ == "__main__": S = q16(); look("q16", S); look("q16-c", S, box=(200, 180, 120, 85))
