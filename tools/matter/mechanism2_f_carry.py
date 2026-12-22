"""mechanism2 (f): the ONE thing carried from the surface pair, copied here (surface_core.py / surface_f.py are frozen).
What it does: it folds a flat sheet into a stack of leaves and keeps, for every leaf, the way back to its place on the open sheet."""
import numpy as np
A = np.asarray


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


def pleat(stack, n, c, k):
    """A crimp k wide: the far side goes over the top, then comes back over itself, so the sheet lies face up again."""
    f = fold(stack, n, c); m = sum(clip(q[0], n, c) is not None for q in stack); return f[:m] + fold(f[m:], -n, -(c + k))


def folds(r, W, H, pleats=3, wide=(10, 40), halves=1, lean=None, spread=np.pi):
    """A packet. lean/spread: the direction the folds share and how far they stray from it (spread pi = any direction)."""
    S = leaves(W, H); lean = r.uniform(0, np.pi) if lean is None else lean
    for z in range(halves + pleats):
        V = np.vstack([q[0] for q in S]); a = lean + r.uniform(-spread, spread) / 2 + np.pi * r.integers(2); n = A([np.cos(a), np.sin(a)]); u = V @ n; c = u.min() + np.ptp(u) * r.uniform(.22, .78)
        S = fold(S, n, u.min() + np.ptp(u) * r.uniform(.2, .45)) if z < halves else pleat(S, n, c, r.uniform(*wide))
    return S
