"""q02: two systems of rows, and the only borders at which one can pass into the other with no line cut and no line added."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, ink
from skimage.measure import find_contours

def grid(W, H, ds=.4):
    return np.meshgrid(np.arange(-2, W + 2, ds), np.arange(-2, H + 2, ds))

def fold(A, B, N):
    """A and B agree where A-B is a multiple of N. Change system at every such place; the count runs on."""
    D = A - B; k = np.floor(D / N).astype(int); j = k // 2
    return np.where(k % 2 == 0, A - j * N, B + (j + 1) * N)

def lines(F, X, Y, step=1., off=.5, least=3.):
    S = []; ds = X[0, 1] - X[0, 0]
    for lv in np.arange(np.floor(F.min()) + off, F.max(), step):
        for q in find_contours(F, lv):
            p = np.c_[X[0, 0] + q[:, 1] * ds, Y[0, 0] + q[:, 0] * ds]
            if np.hypot(*np.diff(p, axis=0).T).sum() > least: S.append(p)
    return S

if __name__ == "__main__":
    W, H = 520., 380.; X, Y = grid(W, H); g = 3.3
    A = (Y + .10 * X) / g
    B = np.hypot(X - 165, Y - 262) / g
    C = np.hypot(X - 418, Y - 84) / g
    F = fold(A, B, 17)
    F = np.minimum(F, C + 24)
    F = np.maximum(F, 31)                    # a regime with no slope: paper
    S = lines(F, X, Y)
    print(len(S), ink.save("r4-crossing", "q02-where-two-counts-agree", S, size=(W, H), pen=.4, px=3200, params=dict(gap=g, N=17)))
