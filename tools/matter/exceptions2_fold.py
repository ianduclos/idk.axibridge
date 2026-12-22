"""Matter round 3, exceptions2: the piece matter-o1 carried in. A sheet folded flat, and the way between the packet and the open sheet.

    f = Folded(300, 218, [(angle, where), ...])   angle in radians; where = 0..1, how far across the packet the crease falls
    f.under(p)      open-sheet point -> every open-sheet point lying at the same place in the packet, p itself first
    f.packet(p)     open-sheet point -> its place in the packet
    f.open(stroke)  a line drawn on the packet, through all layers -> [(leaf, its piece on the open sheet, face up?), ...]
"""
import numpy as np


def _clip(poly, n, c):
    out = []; m = len(poly)
    for i in range(m):
        a, b = poly[i], poly[(i + 1) % m]; da, db = a @ n - c, b @ n - c
        if da >= 0: out.append(a)
        if da * db < 0: out.append(a + (b - a) * da / (da - db))
    return np.array(out) if len(out) > 2 else None


def _fold(stack, n, c):
    """The side n.x < c goes over the top. A leaf is (polygon in the packet, M, t, face up) with open = M @ packet + t."""
    stay, over = [], []; R = np.eye(2) - 2 * np.outer(n, n); s = 2 * c * n
    for P, M, t, up in stack:
        q = _clip(P, n, c)
        if q is not None: stay.append((q, M, t, up))
        q = _clip(P, -n, -c)
        if q is not None: over.append((q @ R.T + s, M @ R, t + M @ s, not up))
    return stay + over[::-1]


def _inside(P, q, eps=1e-6):
    d = np.roll(P, -1, 0) - P; e = q - P; z = d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0]
    return bool((z >= -eps).all() or (z <= eps).all())


class Folded:
    def __init__(self, W, H, creases=()):
        self.S = [(np.array([[0, 0], [W, 0], [W, H], [0, H]], float), np.eye(2), np.zeros(2), True)]
        for a, w in creases:
            n = np.array([np.cos(a), np.sin(a)]); u = np.vstack([q[0] for q in self.S]) @ n
            self.S = _fold(self.S, n, u.min() + np.ptp(u) * w)

    def _leaf(self, p):
        for i, (P, M, t, _) in enumerate(self.S):
            q = M.T @ (np.asarray(p, float) - t)
            if _inside(P, q): return i, q
        return -1, None

    def packet(self, p): return self._leaf(p)[1]

    def under(self, p):
        i, q = self._leaf(p)
        if i < 0: return np.empty((0, 2))
        rest = [M @ q + t for j, (P, M, t, _) in enumerate(self.S) if j != i and _inside(P, q)]
        return np.array([np.asarray(p, float)] + rest)

    def open(self, stroke, step=.25):
        p = np.asarray(stroke, float); s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; u = np.linspace(0, s[-1], max(2, int(s[-1] / step) + 1))
        q = np.c_[np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])]; out = []
        for i, (P, M, t, up) in enumerate(self.S):
            on = np.array([_inside(P, z) for z in q])
            for k in np.split(np.arange(len(q)), np.flatnonzero(np.diff(on.astype(int))) + 1):
                if on[k[0]] and len(k) > 1: out.append((i, q[k] @ M.T + t, up))
        return out


if __name__ == "__main__":
    r = np.random.default_rng(1)
    for n in range(4):
        f = Folded(300, 218, [(r.uniform(0, np.pi), r.uniform(.25, .45)) for _ in range(n)]); worst = 0; most = 0
        for _ in range(500):
            p = r.uniform([0, 0], [300, 218]); U = f.under(p); most = max(most, len(U)); assert len(U)
            worst = max(worst, max(np.abs(f.packet(x) - f.packet(p)).max() for x in U))
        print(n, "creases,", len(f.S), "leaves, at most", most, "deep, error", worst)
