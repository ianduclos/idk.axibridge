"""Seepage along rows. A porous-medium equation: ink moves fast along a row, hardly across, a dam stops it. One solve per dye."""
from r17_rib_kit import *
import numba as nb
@nb.njit(cache=True)
def seep(u, kx, ky, open_x, open_y, steps, dt, m):
    H, W = u.shape; a = np.zeros(W); b = np.zeros(W); c = np.zeros(W); d = np.zeros(W)
    for _ in range(steps):
        v = u.copy()
        for y in range(H - 1):
            for x in range(W):
                if open_y[y, x]:
                    f = ky * dt * ((u[y, x] + u[y + 1, x]) / 2) ** m * (u[y, x] - u[y + 1, x]); v[y, x] -= f; v[y + 1, x] += f
        for y in range(H):
            for x in range(W): a[x] = 0; c[x] = 0; b[x] = 1; d[x] = v[y, x]
            for x in range(W - 1):
                if open_x[y, x]:
                    k = kx[y, x] * dt * ((v[y, x] + v[y, x + 1]) / 2 + 1e-6) ** m; c[x] = -k; a[x + 1] = -k; b[x] += k; b[x + 1] += k
            for x in range(1, W): w = a[x] / b[x - 1]; b[x] -= w * c[x - 1]; d[x] -= w * d[x - 1]
            u[y, W - 1] = d[W - 1] / b[W - 1]
            for x in range(W - 2, -1, -1): u[y, x] = (d[x] - c[x] * u[y, x + 1]) / b[x]
    return u
def runs(row, on, x0, dx):
    "Intervals (mm) where row > on, ends placed between the samples."
    q = np.r_[False, row > on, False]; e = np.flatnonzero(q[1:] != q[:-1]); out = []
    for i, j in zip(e[::2], e[1::2]):
        l = i - (row[i] - on) / (row[i] - row[i - 1]) if i > 0 else i; r = j - 1 + (row[j - 1] - on) / (row[j - 1] - row[j]) if j < len(row) else j - 1
        out.append((x0 + l * dx, x0 + r * dx))
    return out
def frays(a, z, rng, first=9., k=.72, gap=.9):
    "A stroke whose far end comes apart: solid, then dashes that shorten while the lifts grow."
    out = [(a, z)]; l = first * rng.uniform(.6, 1.3); g = gap
    while l > .5: x = out[-1][1] + g; out.append((x, x + l)); l *= k * rng.uniform(.75, 1.1); g *= 1.45
    return out
if __name__ == "__main__":
    rng = np.random.default_rng(7); pitch = .95; dx = 1.; Y = np.arange(12, 408, pitch); X = np.arange(10, 584, dx)
    P, r, b = limb([(150, -10, 5), (138, 30, 9), (104, 76, 22), (90, 132, 34), (128, 190, 30), (176, 232, 15), (170, 290, 7), (120, 340, 16), (110, 392, 30), (140, 440, 30)])
    gx, gy = np.meshgrid(X, Y); src = shapely.contains_xy(b, gx, gy)
    dam = spline([(330, -4), (352, 40), (430, 90), (452, 150), (392, 196), (360, 236), (410, 290), (500, 318), (520, 360), (478, 426)])[:, :2]
    leak = shapely.Point(376, 214).buffer(9); damg = shapely.LineString(dam).difference(leak)
    lx = shapely.linestrings(np.stack([np.c_[gx.ravel(), gy.ravel()], np.c_[gx.ravel() + dx, gy.ravel()]], 1)); shapely.prepare(damg); ox = ~shapely.intersects(damg, lx).reshape(gx.shape)
    ly = shapely.linestrings(np.stack([np.c_[gx.ravel(), gy.ravel()], np.c_[gx.ravel(), gy.ravel() + pitch]], 1)); oy = ~shapely.intersects(damg, ly).reshape(gx.shape)
    first = src & ~np.roll(src, 1, 1); ox &= ~np.roll(first, -1, 1); oy &= src | (np.cumsum(src, 1) > 0)       # nothing gets out on the left
    thread = np.exp(gaussian_filter1d(rng.normal(size=len(Y)), .7) * .55 + gaussian_filter1d(rng.normal(size=len(Y)), 9) * 1.6)[:, None]
    PENS = [("#EFA58F", 60., .05), ("#D14D41", 14., .10), ("#5E1210", 3.2, .16), ("#100F0F", .55, .24)]; S = []
    for c, k, on in PENS:
        u = seep(np.where(src, 1.8, 0.), k * thread * np.ones_like(gx), k * .004, ox, oy, 260, 1., 1.3)
        for y, row in zip(Y, u):
            for a, z in runs(row, on, X[0], dx):
                hit = np.any(~ox[int(round((y - Y[0]) / pitch)), max(0, int((z - X[0]) / dx) - 1):int((z - X[0]) / dx) + 2])
                for l, q in ([(a, z)] if hit or z - a < 6 else frays(a, z, rng)):
                    if q - l > .3: S.append(seg(1, y, l, q, .7, c))
    S = L.crop(S, (10, 10, 574, 400))
    show(sys.argv[1], S, T, boxes=[(70, 100, 100, 75), (340, 180, 100, 75)])
