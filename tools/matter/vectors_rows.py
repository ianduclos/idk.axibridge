"""Rows that sense two things at once. A passage that repeats what its own row has
already done takes over the liveliest passage of the row above. A passage that has gone too
far from the row above is pulled back. The two wishes disagree."""
import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import numpy as np
from numba import njit
from ink import save

@njit(cache=True)
def step(th, n, lag, bore, far, steal, back, amp, w):
    """One row to the next. th: heading along the row."""
    m = len(th); same = np.full(m, 9.); lively = np.zeros(m)
    for i in range(m):
        a = th[max(0, i - w):i + w + 1]; lively[i] = np.abs(a - a.mean()).mean()
        for j in range(w, i - lag):
            if i + w >= m or i < w: break
            d = 0.
            for k in range(-w, w + 1, 2): d += abs(th[i + k] - th[j + k])
            same[i] = min(same[i], d / (w + 1))
    return same, lively

def page(th, rows, seed, bore=.12, far=.9, steal=.5, back=.25, amp=1.12, w=10, lag=16, reach=60, shift=0., soft=1.2, cap=2.6):
    from scipy.ndimage import gaussian_filter1d as G
    r = np.random.default_rng(seed); out = [th]; m = len(th)
    for _ in range(rows - 1):
        th = out[-1]; same, live = step(th, m, lag, bore, far, steal, back, amp, w); new = th.copy()
        first = out[0] if len(out) < 4 else out[-4]
        i = w
        while i < m - w:
            if same[i] < bore:                              # bored: look around in the row above for something alive
                a, b = max(w, i - reach), min(m - w, i + reach); j = a + int(np.argmax(live[a:b] - .002 * np.abs(np.arange(a, b) - i)))
                if live[j] > 1.3 * live[i] + .01:
                    k = np.arange(-w, w + 1); env = steal * np.cos(k / (w + 1) * np.pi / 2) ** 2; new[i + k] = (1 - env) * new[i + k] + env * amp * th[j + k]
                i += w
            i += 1
        d = G(np.abs(th - first), w / 2); pull = np.clip((d - far) * 2, 0, 1) * back + 0; new = new * (1 - pull) + G(first, 2) * pull
        new = G(np.clip(new, -cap, cap), soft)
        if shift: new = np.interp(np.arange(m) - shift, np.arange(m), new)
        out.append(new)
    return out

def lay(ths, x0, x1, y0, y1, ds, level=True):
    L = []
    for r, th in enumerate(ths):
        t = th - (th * 1).mean() * .0; p = np.c_[np.cumsum(np.cos(t)), np.cumsum(np.sin(t))] * ds; p -= p[0]
        if level:
            e = p[-1]; a = -np.arctan2(e[1], e[0]); R = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); p = p @ R; p *= min(1.6, (x1 - x0) / max(20, p[-1, 0]))
        L.append(p + [x0, y0 + (y1 - y0) * r / max(1, len(ths) - 1)])
    return L

def hiccup(m, places, seed):
    r = np.random.default_rng(seed); th = np.zeros(m)
    for u, h, wd in places:
        k = np.arange(m); x = (k - u * m) / wd; th += h * np.exp(-x * x) * np.sin(x * 2.2 + r.uniform(0, 3))
    return th
if __name__ == "__main__":
    A = page(hiccup(560, [(.3, 1.2, 9)], 1), 44, 1); save("vectors", "b1-rows-one-hiccup", lay(A, 30, 270, 14, 204, .43), seed=1, pen=.3)
    A = page(hiccup(560, [(.2, 1.5, 7), (.72, -2, 16)], 2), 40, 2, amp=1.3, steal=.8, back=.5); save("vectors", "b2-rows-two-ideas", lay(A, 30, 270, 14, 204, .43), seed=2, pen=.3)
    A = page(hiccup(560, [(.5, 2.4, 22)], 3), 60, 3, amp=1.5, steal=.9, far=2.2, back=.15, cap=4, bore=.3); save("vectors", "b3-rows-no-brakes", lay(A, 22, 196, 20, 280, .3), size=(218, 300), seed=3, pen=.3)
    A = page(hiccup(300, [(.4, 1.8, 14), (.9, 1, 5)], 4), 60, 4, amp=1.35, steal=1, far=1.4, w=14, reach=120, soft=.8, shift=1.5); save("vectors", "b4-rows-long-reach", lay(A, 25, 193, 20, 280, .55), size=(218, 300), seed=4, pen=.3)
