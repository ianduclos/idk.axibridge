"""Surface, seventh probes (f1): only the print; a sheet cut and slipped; everything on the back."""
from surface_f import *


def printed(seed, n_folds=2, wet=.9, mark=3., gap=3.3, size=(218, 300)):
    """The crowd was written edge to edge and the sheet folded while wet. Only what printed across the folds is shown; the writing is not."""
    r = rg(seed); W, H = size; L, _ = crowded(seed, n=int((W - 12) / mark), gap=gap, size=size); base = [res(p, .2) for p in L]; out = []
    for z in range(n_folds):
        a = r.uniform(0, np.pi); n = A([np.cos(a), np.sin(a)]); c = A([W, H]) / 2 @ n + r.uniform(-.2, .2) * min(W, H); un = nz(seed + 11 * z, 4, 3.)
        for p in base:
            q = p - 2 * ((p @ n) - c)[:, None] * n; ok = (q[:, 0] > 6) & (q[:, 0] < W - 6) & (q[:, 1] > 9) & (q[:, 1] < H - 6); pr = np.clip(wet * (-.15 + 2. * un(q[:, 0] / W, q[:, 1] / H)), 0, 1.01) * ok
            out += [dict(p=d, w=.28) for d in dashes(q, pr, r, 2.4, .2) if len(d) > 6]
    return out, (W, H)


def faulted(seed, cuts=3, slip=14., mark=3., gap=3.3, size=(218, 300)):
    """The crowd, edge to edge. Then the sheet is cut straight across a few times and each side slid along the cut."""
    r = rg(seed); W, H = size; L, _ = crowded(seed, n=int((W + 80) / mark), gap=gap, size=(W + 92, H + 80)); P = [res(p, .25) - [46, 40] for p in L]
    for z in range(cuts):
        a = r.uniform(0, np.pi); n = A([np.cos(a), np.sin(a)]); t = A([-n[1], n[0]]); c = A([W, H]) / 2 @ n + r.uniform(-.3, .3) * min(W, H); s = r.normal(0, slip); new = []
        for p in P:
            side = (p @ n) > c
            for on, q in pieces(p, side): new.append(q + t * s * (.5 if on else -.5))
        P = new
    out = []
    for p in P:
        ok = (p[:, 0] > 6) & (p[:, 0] < W - 6) & (p[:, 1] > 8) & (p[:, 1] < H - 6); out += [q for on, q in pieces(p, ok) if on and len(q) > 2]
    return out, (W, H)


if __name__ == "__main__":
    import sys
    from surface_gen import generate
    P = dict(i01_printed=(printed, 1, {}), i02_printed_once=(printed, 2, dict(n_folds=1)), i03_printed_four=(printed, 3, dict(n_folds=4, wet=.7)),
             i04_faulted=(faulted, 1, {}), i05_faulted_many=(faulted, 2, dict(cuts=9, slip=7.)), i06_faulted_one=(faulted, 3, dict(cuts=1, slip=40.)),
             i07_back_only=(generate, 8, dict(side="back", white=.5)), i08_back_only=(generate, 15, dict(side="back", white=.2, folds=2)), i09_back_only_one_fold=(generate, 5, dict(side="back", folds=0, foldings=1, white=0.)))
    for n, (f, s, k) in P.items():
        if len(sys.argv) < 2 or n[:3] in sys.argv[1:]: gof(f, n, s, **k)
