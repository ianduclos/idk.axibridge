"""Q1/Q2: the 1884 treaty run on the real Watut river, 1992-2021. Land the river leaves behind
slowly goes to whoever owns the bank it is joined to; where the river jumps, nothing changes hands."""
import sys
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter
from skimage.measure import find_contours, label
from skimage.draw import polygon
sys.path.insert(0, "tools/matter")
from r4_free_lib import *
from ink import save
PX = 5.0  # metres per cell

def intervals(P):
    """per interval: list of (old pts, new pts, sudden?) runs"""
    ys = list(P); out = []
    for a, b in zip(ys, ys[1:]):
        A, B = P[a], P[b]; m = match(A, B)
        # sudden: many old points on few new (a loop dropped)
        w = 40; n = len(m); sud = np.zeros(n, bool)
        for i in range(0, n - w, 4):
            for ln in (40, 70, 110, 170):
                if i + ln >= n: break
                da, db = np.ptp(m[i:i+ln, 0]), np.ptp(m[i:i+ln, 1])
                if da > 3.2 * max(db, 1) and da * STEP > 450: sud[i:i+ln] = True
        out.append((A[m[:, 0]], B[m[:, 1]], sud, (a, b)))
    return out

@njit(cache=True)
def drag(F, ax, ay, bx, by, sud, sub):
    n = len(ax); H, W = F.shape
    for t in range(sub):
        for i in range(n):
            if sud[i]: continue
            dx, dy = bx[i]-ax[i], by[i]-ay[i]; d = (dx*dx+dy*dy)**.5
            if d < 1: continue
            ux, uy = dx/d, dy/d
            x, y = ax[i]+dx*t/sub, ay[i]+dy*t/sub
            sx, sy = int(x-ux*1.6+.5), int(y-uy*1.6+.5)
            if not (2 <= sx < W-2 and 2 <= sy < H-2): continue
            v = F[sy, sx]
            k = 0.
            while k <= d/sub + 1.:
                cx, cy = int(x+ux*k+.5), int(y+uy*k+.5)
                if 0 <= cx < W and 0 <= cy < H: F[cy, cx] = v
                k += .5

STEP = 20.
def setup(name="Watut_River"):
    P = {y: smooth(resample(p, step=STEP), 3) for y, p in river(name).items()}
    al = np.vstack(list(P.values())); o = al.min(0) - 1500
    sz = np.ptp(al, axis=0) + 3000
    P = {y: (p - o) / PX for y, p in P.items()}
    return P, (int(sz[1] / PX), int(sz[0] / PX))

def side(P0, shape):
    """1 on the left of the river as it stands in the first year"""
    H, W = shape; e0, e1 = P0[0], P0[-1]
    a, b = (P0, P0[::-1])
    top = a if a[0][1] < a[-1][1] else b
    poly = np.vstack([[top[0][0], 0], top, [top[-1][0], H], [0, H], [0, 0]])
    F = np.zeros(shape, np.int32); r, c = polygon(poly[:, 1], poly[:, 0], shape); F[r, c] = 1
    return F

def run(P, F, sub=160):
    for A, B, s, yy in intervals(P):
        # densify the matched pairs so no cell is missed
        n = len(A); t = np.linspace(0, n-1, n*6); f = lambda v: np.interp(t, np.arange(n), v)
        S = s[np.round(t).astype(int)]
        print(yy, "moved suddenly:", round(S.mean(), 2), "median metres", round(np.median(np.hypot(*(A-B).T))*PX))
        drag(F, f(A[:, 0]), f(A[:, 1]), f(B[:, 0]), f(B[:, 1]), S, sub)
    return F

def borders(F, minlen=20, sig=1.2, labels=None):
    out = []
    for v in (np.unique(F) if labels is None else labels):
        m = F == v
        ys, xs = np.where(m)
        if not len(ys): continue
        y0, y1, x0, x1 = max(ys.min()-6, 0), ys.max()+7, max(xs.min()-6, 0), xs.max()+7
        g = gaussian_filter(m[y0:y1, x0:x1].astype(np.float32), sig)
        for c in find_contours(g, .5):
            q = c[:, ::-1] + [x0, y0]
            if len(q) > minlen: out.append(q)
    return out

if __name__ == "__main__":
    P, sh = setup(); F = run(P, side(P[1992], sh)); H, W = sh
    k = 400 / H
    st = [q * k for q in borders(F, 30, labels=[1])]
    st = [s for s in st if len(s) > 1]
    print(len(st), "closed or open lines")
    save("r4-free", "q01-the-border-after-29-years", st, size=(W*k, H*k), params={"river": "Watut 1992-2021"}, px=2400)
    # with the river itself, thin, to see how far the two have parted
    save("r4-free", "q01-border-and-river", st + [{"p": smooth(P[2021], 1)*k, "w": 1.6}], size=(W*k, H*k), px=2400)
