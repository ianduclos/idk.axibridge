"""context, Opus, third turn: the hidden body doesn't mask, it infects. Rows are copied from the row above; over the body the copy goes wrong,
and what went wrong is handed on. So the change stands where nothing is."""
from context_o_3 import *
from context_o_3 import SILT, DR, FILL, B, lines_of, rows_take, quote, full, body, run, W, H
from scipy.ndimage import shift as nshift, rotate as nrot

def wake(D, N, m=14, rate=.12, heal=.02, spread=1.2, lean=0., step=.5):
    """Per row, how far gone each x is (0..1). rate: how fast a copy goes wrong over the body; heal: how fast it recovers; lean: mm sideways per row."""
    X = np.arange(0, W, step); v = np.zeros(len(X)); out = []
    for k in range(N):
        y = m + k * (H - 2 * m) / (N - 1); on = look(D, np.c_[X, np.full(len(X), y)], .5) < 0
        v = gf(np.interp(X - lean, X, v), spread / step, mode="nearest"); v = v + on * rate * (1.15 - v) - heal * v * ~on; v = np.clip(v, 0, 1); out.append(v.copy())
    return X, A(out)

def rows_by(a, b, V, ya=1., yb=1.3, m=14, align="place", nx=12000, cont=True):
    """One unbroken line per row, of a where V is 0 and of b where V is 1. align 'place': met at the same x; 'share': met at the same share of their length."""
    X0, M = V; N = len(M); out = []; n = nx; idx = np.arange(n)
    s = lambda z: np.c_[np.interp(np.linspace(0, len(z) - 1, n), np.arange(len(z)), z[:, 0]), np.interp(np.linspace(0, len(z) - 1, n), np.arange(len(z)), z[:, 1])]
    lr = lambda z: z if z[0, 0] < z[-1, 0] else z[::-1]
    for k in range(N):
        y = m + k * (H - 2 * m) / (N - 1); p, q = s(lr(a[k * len(a) // N])), s(lr(b[k * len(b) // N])); X = np.linspace(9, 291, n)
        if align == "place": ip, iq = (np.interp(X, np.maximum.accumulate(gf(z[:, 0], 60)) + idx * 1e-7, idx) for z in (p, q))
        else: ip = iq = idx.astype(float)
        g = np.interp(np.interp(ip, idx, gf(p[:, 0], 60)), X0, M[k]); g = (g * g * (3 - 2 * g))[:, None]; at = lambda z, i: np.c_[np.interp(i, idx, z[:, 0]), np.interp(i, idx, z[:, 1])]
        P, Q = at(p, ip), at(q, iq); out.append(np.c_[P[:, 0], (P[:, 1] - p[:, 1].mean()) * ya] * (1 - g) + np.c_[Q[:, 0], (Q[:, 1] - q[:, 1].mean()) * yb] * g + [0, y])
    return out

def o30a(): a, b = ROWS(); return rows_by(a, b, wake(body(B("contraption_gen", 9001, (20, 8, 280, 120)), 3), 44, rate=.1, heal=.03))
def o30b(): a, b = ROWS(); return rows_by(a, b, wake(body(B("contraption_gen", 9001, (20, 8, 280, 120)), 3), 44, rate=.1, heal=.03), align="share")
def o30c(): return rows_by(DR(9007), SILT(4), wake(body(B("xray_gen", 9001, (60, 8, 240, 90)), 2), 40, rate=.07, heal=.0, spread=2.5, lean=1.2), yb=1.2)
def o30d(): return rows_by(SILT(9, size=8), DR(9002), wake(body(B("volume_gen", 9002, (20, 8, 280, 200)), 2), 34, rate=.09, heal=.05, spread=.6, lean=-2.5), yb=1.4)
def o30e(): return rows_by(DR(9010), DR(9011), wake(body(B("contraption_signs_gen", 9005, (20, 5, 280, 110)), 1), 60, rate=.08, heal=.015), ya=1.2, yb=1.2)
def o30f(): return rows_by(FILL(5, across=26), DR(9003), wake(body(B("vectors_gen", 9002, (20, 5, 280, 160)), 2), 30, rate=.15, heal=.01, spread=.4), ya=1.5)
def o30g(): return rows_by(SILT(21, size=5), SILT(13, size=9), wake(body(B("contraption_gen", 9012, (10, 5, 290, 150)), 1), 34, rate=.14, heal=.03, spread=.8), align="share")
def o30h(): a, b = ROWS(); return rows_by(b, a, wake(body(B("volume_gen", 9012, (30, 5, 280, 90)), 4), 11, rate=.35, heal=.05), ya=3.4, yb=2.6, m=28)
if __name__ == "__main__": run(sys.argv[1:], globals())
