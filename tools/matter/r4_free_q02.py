"""Q2: both banks sold as long lots (parallel strips, all the same width and depth). Who still has land after 29 years?
Beyond the back line the land is nobody's; if the river eats a lot whole, nobody becomes the river's neighbour."""
import sys
sys.path.insert(0, "tools/matter")
from r4_free_q01 import *
def lots(P0, shape, width=260, depth=620):
    H, W = shape; yy, xx = np.mgrid[:H, :W]
    a = P0[-1] - P0[0]; a = a / np.hypot(*a)
    if a[1] < 0: a = -a
    n = np.array([-a[1], a[0]])
    u = xx*a[0] + yy*a[1]; v = xx*n[0] + yy*n[1]
    q = resample(P0, step=.5); qu, qv = q @ a, q @ n
    D = np.full(shape, 1e9)
    iu = np.floor(u).astype(int); order = np.argsort(qu); qs, vs = np.floor(qu[order]).astype(int), qv[order]
    lo, hi = np.searchsorted(qs, np.arange(iu.min(), iu.max()+2)), None
    for c in range(qs.min(), qs.max()+1):
        i = c - iu.min(); w = vs[lo[i]:lo[i+1]]
        if len(w) == 0: continue
        w = np.unique(np.round(w)); m = iu == c if False else None
        COL[c] = w
    flat = iu.ravel(); o = np.argsort(flat, kind="stable"); f = flat[o]; V = v.ravel()[o]; out = np.full(len(f), 1e9)
    for c, w in COL.items():
        i, j = np.searchsorted(f, c), np.searchsorted(f, c+1)
        k = np.clip(np.searchsorted(w, V[i:j]), 1, max(len(w)-1, 1)) if len(w) > 1 else None
        out[i:j] = np.abs(V[i:j]-w[0]) if k is None else np.minimum(np.abs(V[i:j]-w[k-1]), np.abs(V[i:j]-w[k]))
    D.ravel()[o] = out
    s = side(P0, shape); strip = np.floor((u - u.min()) / (width/PX)).astype(int)
    raw = np.where(D < depth/PX, strip*2 + s + 1, 0)
    L = label(raw, connectivity=1, background=0).astype(np.int32)
    cnt = np.bincount(L.ravel()); small = cnt < 60; small[0] = False
    L[small[L]] = 0
    return L
COL = {}
if __name__ == "__main__":
    P, sh = setup(); L0 = lots(P[1992], sh); F = run(P, L0.copy()); H, W = sh; k = 620/H
    a, b = np.bincount(L0.ravel(), minlength=L0.max()+1)[1:], np.bincount(F.ravel(), minlength=L0.max()+1)[1:]
    ok = a > 0; r = b[ok]/a[ok]
    print("owners", ok.sum(), "ruined (<5%)", (r < .05).sum(), "doubled", (r > 2).sum(), "best", r.max().round(1), "unchanged", (abs(r-1) < .02).sum())
    np.save(sys.argv[1], F)
    st = []
    for q in borders(np.where(F > 0, F, -1), 14, 1.0, labels=np.unique(F[F > 0])): st.append(q*k)
    print(len(st)); save("r4-free", "q02-long-lots-after-29-years", st, size=(W*k, H*k), pen=.3, px=3200, params={"width_m": 260, "depth_m": 620})
