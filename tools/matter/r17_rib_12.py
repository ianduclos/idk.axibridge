"""Rows with two stiff planks pushed in from opposite edges. Every row moves as little as it can, keeps its order and can't be thinner than its pen. The planks are not drawn."""
from r17_rib_kit import *
from shapely import affinity
from scipy.ndimage import maximum_filter1d, minimum_filter1d
import numba as nb
@nb.njit(cache=True)
def iso(y):
    n = len(y); v = np.empty(n); c = np.empty(n); m = 0
    for q in y:
        v[m] = q; c[m] = 1; m += 1
        while m > 1 and v[m - 2] > v[m - 1]: v[m - 2] = (v[m - 2] * c[m - 2] + v[m - 1] * c[m - 1]) / (c[m - 2] + c[m - 1]); c[m - 2] += c[m - 1]; m -= 1
    o = np.empty(n); k = 0
    for i in range(m):
        for _ in range(int(c[i])): o[k] = v[i]; k += 1
    return o
SZ = (420, 594); W = 1.; TH = .98; pitch = 3.3; C = "#7A2030"; x = np.arange(4, 417, 1.); rest = np.arange(-60, 660, pitch); n = len(rest)
planks = [(affinity.rotate(shapely.box(-160, 118, 262, 240), 13, origin=(60, 180)), 180), (affinity.rotate(shapely.box(120, 330, 600, 462), 8, origin=(360, 396)), 396)]
lo = np.full((n, len(x)), -1e9); hi = np.full((n, len(x)), 1e9); I = np.arange(n) * TH; BEND = 26
for g, mid in planks:
    sp = [spans(g, 0, q, -400, 1000) for q in x]; a = A([s[0][0] if s else np.nan for s in sp]); b = A([s[-1][1] if s else np.nan for s in sp]); k = int(np.searchsorted(rest, mid)); on = ~np.isnan(a)
    a = np.where(on, a, 1e4); b = np.where(on, b, -1e4); far = np.interp(x, x[on], ((np.where(on, a, 0) + np.where(on, b, 0)) / 2)[on]); a = np.minimum(a, far); b = np.maximum(b, far)       # beyond its end the plank has no thickness
    a = gaussian_filter1d(minimum_filter1d(a, 2 * BEND + 1, mode="nearest"), BEND * .55, mode="nearest"); b = gaussian_filter1d(maximum_filter1d(b, 2 * BEND + 1, mode="nearest"), BEND * .55, mode="nearest")
    hi[:k] = np.minimum(hi[:k], a - W / 2 - I[k - 1]); lo[k:] = np.maximum(lo[k:], b + W / 2 - I[k])
from scipy.linalg import solveh_banded
def settle(l, h, soft=7., rho=20.):
    "Springs between neighbours, a weaker one back to each row's own place; order and pen width are never broken (ADMM)."
    k = soft ** 2; d = np.full(n, 1 + 2 * k + rho); d[0] = d[-1] = 1 + k + rho; ab = np.vstack([np.r_[0, np.full(n - 1, -k)], d]); r = rest + 0; r[0] -= k * pitch; r[-1] += k * pitch; z = np.clip(iso(rest - I), l, h) + I; u = np.zeros(n)
    for _ in range(160): y = solveh_banded(ab, r + rho * (z - u)); z = np.clip(iso(y + u - I), l, h) + I; u += y - z
    return z
Y = np.array([settle(lo[:, j], hi[:, j]) for j in range(len(x))]).T
print("least distance between rows", round(float(np.diff(Y, axis=0).min()), 2))
Y = gaussian_filter1d(Y, 1.5, axis=1)
S = [line(np.c_[x, q], W, C) for q in Y]
#S += [seg(0, q, 0, 594, 5., "#F2D5A8") for q in np.arange(296, 360, 5.1)]
S = L.crop(S, (10.6, 10.6, 398.8, 572.8))
show(sys.argv[1], S, T, SZ, boxes=[(190, 230, 130, 95), (230, 90, 130, 95)])
