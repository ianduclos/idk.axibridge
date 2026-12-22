"""Matter round 3, surface: shared pieces. A surface here is one act repeated edge to edge, and a cause that bends it."""
import sys, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from numba import njit
from PIL import Image, ImageDraw
from ink import save, INK
from tool_core import clean
from fill_core import nz, ACTS
from fill_kit import invent, scatter, thing, mask, finish
from fill_silt_gen import moods

T = "surface"; A = np.array; rg = np.random.default_rng
RED, BLUE, OLIVE, ORANGE, PURPLE, CYAN = "#AF3029", "#205EA6", "#66800B", "#BC5215", "#5E409D", "#24837B"


def res(p, d):
    """Resample a polyline at step d, keeping its corners."""
    p = np.asarray(p, float); l = np.hypot(*np.diff(p, axis=0).T); n = np.maximum(1, np.ceil(l / d).astype(int))
    out = [p[i] + (p[i + 1] - p[i]) * np.linspace(0, 1, n[i], endpoint=False)[:, None] for i in range(len(p) - 1)]
    return np.vstack(out + [p[-1:]])


def go(f, name, seed=1, **k):
    """Run a probe f(seed) -> strokes, (W, H) and keep the picture."""
    try:
        s, size = f(seed, **k); s = [d if isinstance(d, dict) else dict(p=d) for d in s]
        s = finish([{**d, 'p': res(d['p'], 2.) if len(d['p']) < 5 else d['p']} for d in s], *size); save(T, name, s, size=size, seed=seed, params=dict(probe=f.__name__, **k), pen=.32)
        print(name, len(s), round(sum(np.hypot(*np.diff(d["p"], axis=0).T).sum() for d in s) / 1000, 1), "m", flush=True)
    except FileExistsError: print("exists", name)
    except Exception: print("FAIL", name); traceback.print_exc()


def pieces(p, key):
    """Split a dense polyline where key changes; yields (key, piece)."""
    k = np.flatnonzero(np.diff(key)) + 1
    for q, a in zip(np.split(p, k), np.split(key, k)):
        if len(q) > 1: yield a[0], q


class Cover:
    """Things laid one on another, painted from the last back to the first: what is seen of each."""
    def __init__(self, W, H, k=8): self.k, self.W, self.H = k, W, H; self.im = Image.new("L", (int(W * k) + 1, int(H * k) + 1), 0); self.d = ImageDraw.Draw(self.im); self.a = None
    def seen(self, p, d=.12):
        p = res(p, d); a = np.asarray(self.im.crop(self._bb(p))); x0, y0 = self._bb(p)[:2]
        x = np.clip((p[:, 0] * self.k).astype(int) - x0, 0, a.shape[1] - 1); y = np.clip((p[:, 1] * self.k).astype(int) - y0, 0, a.shape[0] - 1)
        return [q for on, q in pieces(p, a[y, x] > 0) if not on]
    def _bb(self, p):
        w, h = self.im.size; a, b = np.clip((p.min(0) * self.k).astype(int) - 1, 0, [w - 2, h - 2]); c, e = np.clip((p.max(0) * self.k).astype(int) + 2, 1, [w, h]); return (int(a), int(b), int(max(c, a + 1)), int(max(e, b + 1)))
    def lay(self, poly): self.d.polygon([(x * self.k, y * self.k) for x, y in poly], fill=255)


# ---- a sheet folded flat, written on, and opened again
def clip(poly, n, c):
    """The part of a convex polygon where n.x >= c."""
    out = []; m = len(poly)
    for i in range(m):
        a, b = poly[i], poly[(i + 1) % m]; da, db = a @ n - c, b @ n - c
        if da >= 0: out.append(a)
        if da * db < 0: out.append(a + (b - a) * da / (da - db))
    return A(out) if len(out) > 2 else None


def fold(stack, n, c):
    """Fold the side n.x < c over the top. A leaf is (polygon where it lies now, M, t, face) with original = M @ now + t."""
    stay, over = [], []; R = np.eye(2) - 2 * np.outer(n, n); s = 2 * c * n
    for P, M, t, up in stack:
        q = clip(P, n, c)
        if q is not None: stay.append((q, M, t, up))
        q = clip(P, -n, -c)
        if q is not None: over.append((q @ R.T + s, M @ R, t + M @ s, not up))
    return stay + over[::-1]


def leaves(W, H): return [(A([[0, 0], [W, 0], [W, H], [0, H]], float), np.eye(2), np.zeros(2), True)]


def written(stack, strokes, k=8):
    """Write on the folded packet; give back (stroke index, piece on the open sheet, face up?)."""
    V = np.vstack([q[0] for q in stack]); lo = V.min(0) - 1; hi = V.max(0) + 1; im = Image.new("I", tuple(int(v) for v in (hi - lo) * k + 2), -1); d = ImageDraw.Draw(im)
    for i, (P, *_) in enumerate(stack): d.polygon([tuple(v) for v in (P - lo) * k], fill=i)
    a = np.asarray(im); out = []
    for j, p in enumerate(strokes):
        p = res(p, .15); g = ((p - lo) * k).astype(int); ok = (g[:, 0] >= 0) & (g[:, 1] >= 0) & (g[:, 0] < a.shape[1]) & (g[:, 1] < a.shape[0])
        key = np.where(ok, a[np.clip(g[:, 1], 0, a.shape[0] - 1), np.clip(g[:, 0], 0, a.shape[1] - 1)], -1)
        for i, q in pieces(p, key):
            if i >= 0: P, M, t, up = stack[i]; out.append((j, q @ M.T + t, up))
    return out, lo, hi


def rows(act, W, H, w, h, gap, x0=0., y0=0.):
    """Ruled rows of an act, w wide and h tall."""
    return [np.vstack([act * [w, h] + [x, y] for x in np.arange(x0, W, w)]) for y in np.arange(y0 + h, H + h, gap)]


def pleat(stack, n, c, k):
    """A crimp k wide: the far side goes over the top, then comes back over itself, so the sheet lies face up again."""
    f = fold(stack, n, c); m = sum(clip(q[0], n, c) is not None for q in stack); return f[:m] + fold(f[m:], -n, -(c + k))
