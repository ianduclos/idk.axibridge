"""Working backwards from a blurred eye. Given a drawing, find the lines that make it vanish for somebody without glasses.
A sheet is a map of missing light in three channels. The eye blurs it by a disc (pupil x defocus x distance). What is still too light there is the error.
Pens walk where their own colour is missing most, and every millimetre they draw is subtracted at once, already blurred. So a line stops when the eye is satisfied."""
from r13_eye_lens import *
def cover(strokes, size, px, k=3):
    "Light taken away per channel, 0..1, on a grid of px mm."
    im = draw(strokes, size, int(round(max(size) / px)) * k, ss=1, bg="#FFFFFF"); a = 1 - lin(np.array(im)); h, w = a.shape[0] // k, a.shape[1] // k; return a[:h * k, :w * k].reshape(h, k, w, k, 3).mean((1, 3))
def soft_disc(r_px):
    n = int(r_px + 2); y, x = np.mgrid[-n:n + 1, -n:n + 1]; k = np.clip(r_px + .5 - np.hypot(x, y), 0, 1); return k / k.sum()
@nb.njit(cache=True)
def _walk(E, Rm, rad, ok, pen_a, ks, kn, px, w, starts, step, look0, turn0, stop, least, maxn, inertia, seed, over):
    """E: error (h, w, 3), positive = still too light, in blurred units. Rm: blur radius index per cell (which kernel). ks: kernels padded to one size."""
    np.random.seed(seed); H, W, _ = E.shape; out = []; N = ks.shape[1] // 2; tot = pen_a.sum()
    def want(x, y):
        i, j = int(y), int(x)
        if i < 0 or j < 0 or i >= H or j >= W: return -1.
        if not ok[i, j]: return -1.
        v = 0.
        for z in range(3): e = E[i, j, z]; v += (e if e > 0 else e * over) * pen_a[z]
        return v / tot
    dep = w * step / px / px      # share of a cell inked per step (step, w in mm)
    for q in range(starts):
        bx = by = 0.; b = -9.
        for _ in range(60):
            x, y = np.random.random() * W, np.random.random() * H; v = want(x, y)
            if v > b: b, bx, by = v, x, y
        if b < stop * 1.5: 
            if q > starts * .02 and b < stop: break
            continue
        x, y = bx, by; h = np.random.random() * 6.283; bv = -9.; r0 = rad[int(y), int(x)]; look = max(look0, .5 * r0); jit = np.random.random() * 6.283
        for k in range(16):
            a = k * np.pi / 8 + jit; v = want(x + np.cos(a) * look, y + np.sin(a) * look) + want(x + np.cos(a) * look * 2, y + np.sin(a) * look * 2)
            if v > bv: bv, h = v, a
        L = [(x, y)]; low = 0; ang = 0.
        while len(L) < maxn:
            bv = -9.; bh = h; r0 = rad[int(y), int(x)]; look = max(look0, .5 * r0); turn = min(turn0, 1.6 * step / px / max(1., r0))
            for k in range(-3, 4):
                a = h + k * turn / 3; v = 0.
                for m in (1., 2., 3.): v += want(x + np.cos(a) * look * m, y + np.sin(a) * look * m) * (1.2 - .2 * m)
                v -= inertia * abs(k) / 3 * abs(k) / 3
                if v > bv: bv, bh = v, a
            h = bh; x += np.cos(h) * step / px; y += np.sin(h) * step / px; i, j = int(y), int(x)
            if i < 1 or j < 1 or i >= H - 1 or j >= W - 1: break
            r = Rm[i, j]; n = kn[r]
            for di in range(-n, n + 1):
                for dj in range(-n, n + 1):
                    c = ks[r, di + N, dj + N]; ii, jj = i + di, j + dj
                    if c > 0 and 0 <= ii < H and 0 <= jj < W:
                        for z in range(3): E[ii, jj, z] -= dep * c * pen_a[z]
            L.append((x, y)); low = low + 1 if want(x, y) < stop * .3 else 0
            if low * step > 3 + r0 * px: break
        if len(L) * step >= least:
            p = np.empty((len(L), 2))
            for k in range(len(L)): p[k, 0], p[k, 1] = L[k][0] * px, L[k][1] * px
            out.append(p)
        else:      # too short to be worth a pen lift: take its ink back
            for k in range(1, len(L)):
                i, j = int(L[k][1]), int(L[k][0]); r = Rm[i, j]; n = kn[r]
                for di in range(-n, n + 1):
                    for dj in range(-n, n + 1):
                        c = ks[r, di + N, dj + N]; ii, jj = i + di, j + dj
                        if c > 0 and 0 <= ii < H and 0 <= jj < W:
                            for z in range(3): E[ii, jj, z] += dep * c * pen_a[z]
    return out
def hide(strokes, size, radius, target, pens, px=.6, least=8., look=2.2, turn=.35, stop=.012, inertia=.02, step=.6, seed=0, rounds=10, starts=4000, maxn=4000, mask=None, over=2.5, zones=None):
    """zones: {index of pen: (r0, r1)}, a pen only works where the blur is between r0 and r1 mm."""
    """radius: mm, a number or f(xy) -> mm (blur that changes over the sheet). target: missing light, 3 numbers or a picture (h, w, 3). pens: [(colour, w)].
    Returns new strokes and the error left, as rms before and after."""
    C = cover(strokes, size, px); H, W = C.shape[:2]; Y, X = np.mgrid[:H, :W]; xy = np.c_[(X.ravel() + .5) * px, (Y.ravel() + .5) * px]; R = (radius(xy).reshape(H, W) if callable(radius) else np.full((H, W), float(radius))) / px
    rs = np.unique(np.round(np.geomspace(max(.7, R.min()), R.max() + 1e-6, 10), 2)); kk = [soft_disc(r) for r in rs]; N = max(len(k) for k in kk); ks = np.zeros((len(kk), N, N)); kn = np.array([len(k) // 2 for k in kk])
    for i, k in enumerate(kk): o = (N - len(k)) // 2; ks[i, o:o + len(k), o:o + len(k)] = k
    Rm = np.abs(np.log(R[..., None]) - np.log(rs)).argmin(-1); B = np.zeros_like(C)
    for i, k in enumerate(kk):
        if (Rm == i).any():      # ink is spread by the blur of the place where it lies, which is what the walker does too
            m = (Rm == i)[..., None] * C
            for z in range(3): B[..., z] += __import__("scipy.signal", fromlist=["x"]).fftconvolve(m[..., z], k, mode="same")
    T = np.broadcast_to(np.asarray(target, float), C.shape); one = np.zeros((H, W))
    for i, k in enumerate(kk):
        if (Rm == i).any(): one += __import__('scipy.signal', fromlist=['x']).fftconvolve((Rm == i) * 1., k, mode='same')
    E = T * np.clip(one, .3, 1)[..., None] - B; e0 = E.std((0, 1)); 
    if mask is not None: E = np.where(mask(xy).reshape(H, W, 1), E, -1.)
    E = E.copy(); new = []; E0 = np.clip(E, 0, None); wob = nd.gaussian_filter(np.random.default_rng(seed).normal(size=(H, W)), 30 / px); wob = np.exp(.28 * wob / wob.std())
    for r in range(rounds):
        hold = E0 * (1 - (r + 1) / rounds); E -= hold
        for ip, (c, w) in enumerate(pens):
            z0, z1 = (zones or {}).get(ip, (0, 1e9)); okm = (R * px * wob >= z0) & (R * px * wob < z1)
            q = _walk(E, Rm.astype(np.int64), R, okm, 1 - hexlin(c), ks, kn, px, w, starts, step, look / px, turn, stop, least, maxn, inertia, seed + r * 17 + ip, over); new += [dict(p=np.c_[nd.gaussian_filter1d(p[:, 0], 1.5), nd.gaussian_filter1d(p[:, 1], 1.5)], w=w, c=c) for p in q]
        E += hold
    m = int(R.max() + 2); e1 = E[m:-m, m:-m].std((0, 1)); return new, dict(before=np.round(e0, 3), after=np.round(e1, 3), left=np.round(E[m:-m, m:-m].mean((0, 1)), 3))

def seen_error(strokes, size, radius, px=1.):
    "What is really left: draw the sheet, blur it as the eye does at each place, and return the picture and its unevenness (rms, over a grid away from the edge)."
    C = cover(strokes, size, px); H, W = C.shape[:2]; Y, X = np.mgrid[:H, :W]; xy = np.c_[(X.ravel() + .5) * px, (Y.ravel() + .5) * px]; R = radius(xy).reshape(H, W) / px if callable(radius) else np.full((H, W), radius / px); o = np.zeros_like(C); rs = np.geomspace(max(.7, R.min()), R.max() + 1e-6, 12); m = np.abs(np.log(R[..., None]) - np.log(rs)).argmin(-1)
    for i, r in enumerate(rs):
        k = soft_disc(r)
        for z in range(3): o[..., z] = np.where(m == i, __import__("scipy.signal", fromlist=["x"]).fftconvolve(np.pad(C[..., z], 60, mode="reflect"), k, mode="same")[60:-60, 60:-60], o[..., z])
    return 1 - o, np.round(o[20:-20, 20:-20].std((0, 1)), 3), np.round(o.mean((0, 1)), 3)
