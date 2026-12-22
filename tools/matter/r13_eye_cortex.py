"""A visual cortex with its gain too high. a(x, y, phi): activity of the cell at (x, y) that likes a line at angle phi.
    da/dt = -a + mu * [w_loc over phi + beta * w_lat along e_phi] s(a) - fatigue + input        (Bressloff, Cowan et al. 2002, eq. 2.1)
Both weights are Mexican hats. s is a sigmoid with slope 1 at rest, so the resting sheet goes unstable at mu_c = 1 / max(eigenvalue).
Everything is done by Fourier transform over (x, y, phi) at once per phi. The output is lines: where cells fire, contours run along phi."""
from r13_eye_lens import *
import scipy.fft as sf
class Cortex:
    def __init__(s, nx, ny, nphi=16, reach=9., loc=(.32, .75), beta=.35, hat=1.7, inh=1., wide=.9, iso=.25):
        """reach: excitatory length of the lateral arms in cells. hat: how much longer the inhibition reaches. inh: how strong it is.
        iso: share of a round, unoriented hat, which sets how far parallel lines keep apart."""
        s.nx, s.ny, s.n = nx, ny, nphi; s.phi = np.arange(nphi) * np.pi / nphi; d = np.minimum(s.phi, np.pi - s.phi)
        w = np.exp(-d ** 2 / 2 / loc[0] ** 2) / loc[0] - np.exp(-d ** 2 / 2 / loc[1] ** 2) / loc[1]; s.wl = sf.fft(w / nphi * np.pi / np.sqrt(2 * np.pi)).real
        fy, fx = 2 * np.pi * sf.fftfreq(ny)[:, None, None], 2 * np.pi * sf.rfftfreq(nx)[None, :, None]; u = fx * np.cos(s.phi) + fy * np.sin(s.phi); v = -fx * np.sin(s.phi) + fy * np.cos(s.phi)
        G = lambda a: np.exp(-(u * a) ** 2 / 2); side = np.exp(-(v * wide) ** 2 / 2); lat = (G(reach) - inh * G(reach * hat)) * side
        q = fx ** 2 + fy ** 2; r = reach * .55; s.wa = beta * (lat + iso * 3 * (np.exp(-q * r * r / 2) - inh * np.exp(-q * (r * hat) ** 2 / 2))); s.top()
    def top(s):
        "Largest eigenvalue, by a few hundred power steps over phi for each wave number, on a coarse set of them."
        W = np.real(sf.ifft(s.wl[None] * np.eye(s.n), axis=1)); C = np.array([[W[0, (i - j) % s.n] for j in range(s.n)] for i in range(s.n)]) if False else np.array([[np.real(sf.ifft(s.wl))[(i - j) % s.n] for j in range(s.n)] for i in range(s.n)])
        wa = s.wa.reshape(-1, s.n); k = np.linalg.eigvalsh(C[None] + wa[::max(1, len(wa) // 6000), :, None] * np.eye(s.n)[None])[:, -1]; s.muc = 1 / k.max(); s.kmax = k.argmax() * max(1, len(wa) // 6000); return s.muc
    def pull(s, f): return sf.irfft2(sf.rfft2(f, axes=(0, 1), workers=2) * s.wa, s=(s.ny, s.nx), axes=(0, 1), workers=2) + sf.ifft(sf.fft(f, axis=2, workers=2) * s.wl, axis=2, workers=2).real
    def run(s, inp=0., gain=1.3, steps=200, dt=.25, seed=0, a=None, tire=0., tau=25., each=None, noise=.02, asym=.35):
        "gain is mu / mu_c, a number or a map (ny, nx). tire: how far a busy cell grows tired; with it the pattern wanders. each(i, a) is called as it goes."
        r = np.random.default_rng(seed); a = r.normal(0, noise, (s.ny, s.nx, s.n)).astype(np.float32) if a is None else a.copy(); z = np.zeros_like(a); mu = s.muc * (gain[..., None] if isinstance(gain, np.ndarray) else gain); s.z = z
        for i in range(steps):
            f = np.tanh(a) + asym * np.tanh(a) ** 2; f = f.astype(np.float32); a = a + dt * (-a + mu * s.pull(f) + inp - z); a = a.astype(np.float32)
            if tire: z += dt / tau * (tire * np.clip(a, 0, None) - z)
            if each: each(i, a)
        s.z = z; return a
def oriented(L, nphi=16, sig=2., ny=None, nx=None):
    "What the eye sends in: energy of thin lines at each angle, 0..1, from a grey picture where 1 is black. Steered second derivatives."
    g = nd.gaussian_filter(L.astype(float), sig); xx = nd.gaussian_filter(L, sig, order=(0, 2)); yy = nd.gaussian_filter(L, sig, order=(2, 0)); xy = nd.gaussian_filter(L, sig, order=(1, 1)); o = []
    for p in np.arange(nphi) * np.pi / nphi: c, t = -np.sin(p), np.cos(p); o.append(np.clip(-(c * c * xx + 2 * c * t * xy + t * t * yy), 0, None))
    o = np.stack(o, -1); return (o / np.percentile(o.max(-1), 99.5)).clip(0, 1)
@nb.njit(cache=True)
def _trace(E, C2, S2, step, gap, lo, least, seeds, maxn, bend):
    ny, nx = E.shape; occ = np.zeros((int(ny * 4), int(nx * 4)), np.int32); out = []; idn = 0; R = int(np.ceil(gap * 4))
    def rd(M, x, y):
        i, j = int(y), int(x); 
        if i < 0 or j < 0 or i >= ny - 1 or j >= nx - 1: return 0.
        u, v = x - j, y - i; return (M[i, j] * (1 - u) + M[i, j + 1] * u) * (1 - v) + (M[i + 1, j] * (1 - u) + M[i + 1, j + 1] * u) * v
    for k in range(len(seeds)):
        x0, y0 = seeds[k, 0], seeds[k, 1]
        if rd(E, x0, y0) < lo or occ[int(y0 * 4), int(x0 * 4)]: continue
        idn += 1; halves = []
        for sg in (1., -1.):
            x, y = x0, y0; q = []; t = .5 * np.arctan2(rd(S2, x, y), rd(C2, x, y)); hx, hy = sg * np.cos(t), sg * np.sin(t)
            while len(q) < maxn:
                e = rd(E, x, y)
                if e < lo * .8: break
                t = .5 * np.arctan2(rd(S2, x, y), rd(C2, x, y)); cx, cy = np.cos(t), np.sin(t)
                if cx * hx + cy * hy < 0: cx, cy = -cx, -cy
                if cx * hx + cy * hy < .3: break
                hx, hy = hx * (1 - bend) + cx * bend, hy * (1 - bend) + cy * bend; m = np.hypot(hx, hy); hx /= m; hy /= m
                # slide up to the ridge of activity
                g = rd(E, x - hy, y + hx) - rd(E, x + hy, y - hx); g = max(-1., min(1., g / (e + 1e-6))) * .25; x += hx * step - hy * g * step; y += hy * step + hx * g * step
                i, j = int(y * 4), int(x * 4)
                if i < 0 or j < 0 or i >= occ.shape[0] or j >= occ.shape[1]: break
                if occ[i, j] != 0 and occ[i, j] != idn: break
                q.append((x, y))
            halves.append(q)
        n = len(halves[0]) + len(halves[1])
        if n * step < least: continue
        p = np.empty((n, 2)); c = 0
        for z in halves[1][::-1]: p[c, 0], p[c, 1] = z; c += 1
        for z in halves[0]: p[c, 0], p[c, 1] = z; c += 1
        for c in range(n):
            i, j = int(p[c, 1] * 4), int(p[c, 0] * 4)
            for di in range(-R, R + 1):
                for dj in range(-R, R + 1):
                    if di * di + dj * dj <= R * R and 0 <= i + di < occ.shape[0] and 0 <= j + dj < occ.shape[1]: occ[i + di, j + dj] = idn
        out.append(p)
    return out
def lines(a, cell=1., step=.35, gap=1.6, lo=.25, least=5., seed=0, maxn=6000, bend=.6, smooth=.6):
    "Contours the cortex would report, in mm (cell = mm per cell). Strongest places first; a line stops where another already runs."
    f = np.clip(a, 0, None); phi = np.arange(a.shape[2]) * np.pi / a.shape[2]; C2, S2 = (f * np.cos(2 * phi)).sum(2), (f * np.sin(2 * phi)).sum(2); E = np.hypot(C2, S2); C2, S2, E = [nd.gaussian_filter(m, smooth) for m in (C2, S2, E)]; E /= np.percentile(E, 99)
    r = np.random.default_rng(seed); i = np.argsort(-E.ravel() + r.uniform(0, .05, E.size)); i = i[E.ravel()[i] > lo][:400000]; sd = np.c_[i % a.shape[1] + r.random(len(i)), i // a.shape[1] + r.random(len(i))].clip(0, [a.shape[1] - 1.01, a.shape[0] - 1.01])
    return [p * cell for p in _trace(E, C2, S2, step, gap, lo, least, sd, maxn, bend)], E
if __name__ == "__main__":
    for kw in (dict(), dict(inh=0.), dict(loc=(3., 4.), iso=1.)):
        c = Cortex(128, 128, **kw); g = []
        for gain in (.9, 1.0, 1.1):
            h = []; 
            c.run(gain=gain, steps=160, noise=1e-4, asym=0., each=lambda i, a: h.append(np.sqrt((a ** 2).mean()))); g.append(round(np.log(h[-1] / h[-40]) / (39 * .25), 4))
        print(kw, "mu_c", round(c.muc, 3), "growth per unit time at .9 1.0 1.1 (theory -.1 0 .1):", g, flush=True)
