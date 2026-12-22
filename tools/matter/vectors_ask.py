"""What do the marks share? Within-thread comparison, with a shuffled-label check."""
import json, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from vectors import NAMES
import numpy as np
from ink import ROOT
from vectors_marks import MARK, TWINS
D = json.loads((ROOT / "vectors/round1.json").read_text())
SKIP = TWINS | {"edge/a-solids-2", "edge/a-solids-3"}
K = [k for k in D if k not in SKIP]; T = np.array([k.split("/")[0] for k in K]); M = np.array([MARK.get(k, -1) for k in K]); X = np.array([[D[k][n] for n in NAMES] for k in K])
def rank(X, T):
    R = np.zeros_like(X)
    for t in set(T):
        m = T == t; Y = X[m]; R[m] = ((Y[:, None] > Y[None]).sum(1) + .5 * (Y[:, None] == Y[None]).sum(1)) / m.sum()
    return R
Rw, Ra = rank(X, T), rank(X, np.zeros(len(K)))
rng = np.random.default_rng(0)
def test(R, a, n=4000):      # shuffle marks inside each thread
    ob = R[a].mean(0); c = np.zeros((n, R.shape[1])); tot = a.sum()
    for t in set(T):
        m = np.flatnonzero(T == t); q = a[m].sum()
        if q: c += R[m][np.argsort(rng.random((n, len(m))), 1)[:, :q]].sum(1)
    c /= tot; z = (ob - c.mean(0)) / c.std(0); mx = np.abs((c - c.mean(0)) / c.std(0)).max(1); return ob, z, np.array([(mx >= abs(v)).mean() for v in z])
if __name__ == "__main__":
    keep, liked, low = M == 3, M >= 2, (M == 0) | (M == 1); names = list(NAMES)
    ob, z, p = test(Rw, keep); ob2, z2, p2 = test(Rw, liked); nt, zn, pn = test(Rw, M >= 0)
    print("counts", keep.sum(), liked.sum(), low.sum(), len(K))
    print(f"{'':14}| in-thread keep  z  p(any) | liked z p | any note z | overall: keep low wildlow(raw med) keep(raw med) all | threads agree")
    for i in np.argsort(-np.abs(z)):
        ag = "".join("+" if (d := Rw[keep & (T == t), i].mean() - .5) > .08 else "-" if d < -.08 else "." for t in ["almost", "edge", "errand", "rope", "tool"])
        print(f"{names[i]:14}| {ob[i]:.2f} {z[i]:+.1f} {p[i]:.2f} | {z2[i]:+.1f} {p2[i]:.2f} | {zn[i]:+.1f} | {Ra[keep, i].mean():.2f} {Ra[low, i].mean():.2f} | {np.median(X[(T == 'wild') & (M == 0), i]):.2f} {np.median(X[keep, i]):.2f} {np.median(X[:, i]):.2f} | {ag}")
    print("\nnear twins, as percentile of all sheets")
    P = [("tool/s3-inherit_b", "fold/55-rows-from-memory-2"), ("tool/s3-inherit_b", "fold/60-page-dense"), ("tool/s3-inherit_b", "tool/s2-inherit"), ("fold/34-copy-of-frame", "fold/52-restrained"),
         ("tool/p4-page", "tool/r1-seed12"), ("rope/final-run-past-25", "rope/final-e-mill"), ("rope/final-run-past-25", "wild/r109-run"), ("tool/r1-seed05", "tool/r1-seed04"), ("rope/run-past-27", "rope/run-past-23")]
    for a, b in P:
        i, j = K.index(a), K.index(b); d = Ra[i] - Ra[j]; o = np.argsort(-np.abs(d))[:8]
        print(a, "vs", b, "\n   ", ", ".join(f"{names[k]} {Ra[i, k]:.2f}/{Ra[j, k]:.2f}" for k in o))
    print("\nthread medians"); print(" " * 14, *[f"{t:>7}" for t in sorted(set(T))])
    for i, n in enumerate(names): print(f"{n:14}", *[f"{np.median(Ra[T == t, i]):7.2f}" for t in sorted(set(T))])
