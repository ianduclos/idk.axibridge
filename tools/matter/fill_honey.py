from fill_core import *
@njit(cache=True)
def coil(V, Rc, ds=.03, th=0.4, y0=0.02):
    """Thread falling on a moving sheet (Brun et al.'s geometric model). Returns the thread as laid, sheet frame."""
    n = len(V); x = .5 * Rc; y = y0; X = 0.; out = np.empty((n, 2)); b = .715
    for i in range(n):
        r = np.sqrt(x * x + y * y) + 1e-6; f = th - np.arctan2(y, x); q = np.cos(f) * r / Rc
        k = np.sqrt(r / Rc) / Rc * (1 + b * b * q) / max(.15, 1 + b * q) * np.sin(f)
        th += k * ds; x += (np.cos(th) + V[i]) * ds; y += np.sin(th) * ds; X += V[i] * ds; out[i, 0] = x - X; out[i, 1] = y
    return out
