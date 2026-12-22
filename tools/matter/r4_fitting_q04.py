"""q04: a sheet that swells where it was just cut. Fill first, outline after, nearest neighbour next. Drawn cold."""
from r4_fitting_lib import *
from scipy.ndimage import map_coordinates
import time
def cutter(paths, size, swell=1., D=6., cool=.004, h=2.5, pad=60, speed=30.):
    """paths in cutting order -> the same paths as they lie in the cold sheet. D diffusion mm2/step; one step = `speed` mm of cut"""
    nx, ny = int((size[0] + 2 * pad) / h), int((size[1] + 2 * pad) / h); kx, ky = np.meshgrid(2 * np.pi * np.fft.rfftfreq(nx, h), 2 * np.pi * np.fft.fftfreq(ny, h)); k2 = kx ** 2 + ky ** 2; k2i = np.where(k2 > 0, 1 / np.maximum(k2, 1e-12), 0); Th = np.zeros((ny, kx.shape[1]), complex); dec = np.exp(-D * k2 - cool); g = np.exp(-k2 * 9)
    out, top = [], 0; mx = 0
    for p in paths:
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; n = max(1, int(np.ceil(d[-1] / speed))); q = np.linspace(0, d[-1], max(2, int(d[-1] / .8) + 1)); q = np.c_[np.interp(q, d, p[:, 0]), np.interp(q, d, p[:, 1])]; new = []
        for part in np.array_split(np.arange(len(q)), n):
            a = q[part]; c = np.c_[(a[:, 0] + pad) / h, (a[:, 1] + pad) / h]; ph = -Th * k2i
            ux = np.fft.irfft2(1j * kx * ph, s=(ny, nx)); uy = np.fft.irfft2(1j * ky * ph, s=(ny, nx)); u = np.c_[map_coordinates(ux, [c[:, 1], c[:, 0]], order=1), map_coordinates(uy, [c[:, 1], c[:, 0]], order=1)] * swell; mx = max(mx, np.abs(u).max()); new.append(a - u)
            S = np.zeros((ny, nx)); np.add.at(S, (c[:, 1].round().astype(int).clip(0, ny - 1), c[:, 0].round().astype(int).clip(0, nx - 1)), 1.); Th = (Th + np.fft.rfft2(S) * g) * dec
        out.append(np.vstack(new))
    return out, mx
if __name__ == "__main__":
    s = time.time(); d = pickle.load(open(W / "q01.pkl", "rb")); t = things("cloth|plate"); K = 1.35; G = [put(t[i]["poly"], *(x * [K, K, 1]), k=k * K) for i, k, x in zip(d["ix"], d["ks"], d["x"])]; F = (d["F"][0] * K, d["F"][1] * K)
    r = np.random.default_rng(4); c = np.array([[g.centroid.x, g.centroid.y] for g in G]); at = np.array([F[0] * .16, F[1] * .3]); left = set(range(len(G))); order = []
    for _ in range(23): i = min(left, key=lambda j: np.linalg.norm(c[j] - at)); left.discard(i); order.append(i); at = c[i]
    P, L = [], []
    for i in order:
        a = (order.index(i) * 2.399) % np.pi if 0 else math.radians(8); H = hatch(G[i], a, 2.0); P += H; L += [0] * len(H); R = rings(G[i]); P += R; L += [1] * len(R)
    q, mx = cutter(P, F, swell=1.); sw = 13 / mx; q, mx = cutter(P, F, swell=sw); print("max shift", mx, "s", round(time.time() - s), len(P))
    M = [35, 35]; save(T, "q04-careless-cutter", [dict(p=a + M, w=.42 if l else .32) for a, l in zip(q, L)], (round(F[0] + 70), round(F[1] + 70)), 4, dict(swell=sw, order=order), px=3200)
