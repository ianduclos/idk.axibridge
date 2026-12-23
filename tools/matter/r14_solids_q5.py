"""q5: every face is a tank. Something was poured in and settled, for each pen from another side: down is a different way in every layer. None fills up."""
from r14_solids_things import *
def tank(reg, act, cw, ah, down, level, wt, lt, seed):
    "rows settled in a region along the direction `down` (degrees), up to `level` 0..1 of its height"
    M = rot2(down - 90); x0, y0, x1, y1 = reg.bbox(); c = A([(x0 + x1) / 2, (y0 + y1) / 2]); g = np.argwhere(reg.d > 0)[:, ::-1] * PX; q = (g - c) @ M; lo, hi = q.min(0), q.max(0); N = 260; X = np.linspace(lo[0], hi[0], N)
    k = ((q[:, 0] - lo[0]) / (hi[0] - lo[0]) * (N - 1)).astype(int); f = np.full(N, -1e3); np.maximum.at(f, k, q[:, 1]); f = np.where(f < -900, hi[1], f); f = gaussian_filter1d(f, 3)
    n = nz(seed, 6, 5.); w = lambda x, y: np.clip(wt + .7 * n(x / 200, y / 200), 0, 1.1); l = lambda x, y: np.clip(lt + .7 * n(y / 200 + 3, x / 200), 0, 1.1)
    rowsn = silt(lo[0], hi[0], hi[1] - (hi[1] - lo[1]) * level, hi[1], act, cw, ah, w, l, floor=lambda x: np.interp(x, X, f)); return reg.grow(-.5).cut([p @ M.T + c for p in rowsn])
RED, BLU, K = "#C8452F", "#4A86C5", "#100F0F"
def q5():
    s = Scene([put(cube(.8), 84, (132, 126), rotm(.55, .9, .7)), put(block_L(), 104, (375, 285), rotm(.5, .8, .3)), put(cone(), 52, (500, 90), rotm(-.6, .9, 0))]); F = s.faces(500); S = []; print(F)
    pl = [("key", 5.5, 4.4, 90, .55, BLU, .7), ("crook", 4, 3.6, 25, .45, RED, .5), ("latch", 6.5, 5., 160, .5, K, .3), ("step", 4.6, 3.6, -70, .35, K, .3)]
    for k, (t, f, a) in enumerate(F):
        for j in range(3 if a > 3000 else 2): n, cw, ah, d, lv, c, w = pl[(k + j) % 4]; S += pen(tank(s.face(t, f), ACTS[n], cw, ah, d + 13 * k, lv + .07 * (k % 3), .35, .3, k * 7 + j), w, c)
    return S + s.lines(.5)
if __name__ == "__main__": S = q5(); look("q5", S); look("q5-c", S, box=(300, 230, 130, 90))
