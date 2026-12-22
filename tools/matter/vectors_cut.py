"""Take a drawing Ian knows and remove what its line could have predicted (or the reverse).
Where the line was only keeping a habit, it goes straight to the next surprise."""
import json, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import numpy as np
from vectors import felt
from ink import ROOT, save
def cut(src, name, q=.6, flip=False, k=2, smooth=9, gap=False, pen=.35, w=None):
    t, n = src.split("/"); g = json.loads((ROOT / t / "all" / f"{n}.json").read_text()); F = felt(g["strokes"], g["size"], k=k, smooth=smooth); lim = np.quantile(np.concatenate([b for *_, b in F]), q); out = []
    for p, wd, b in F:
        keep = (b < lim) if flip else (b >= lim); W = min(.9, wd) if w is None else w
        if gap:
            e = np.flatnonzero(np.diff(np.r_[0, keep.astype(int), 0])); out += [dict(p=p[a:c], w=W) for a, c in zip(e[::2], e[1::2]) if c - a > 3]
        else:
            keep[[0, -1]] = 1; out.append(dict(p=p[keep], w=W))
    return save("vectors", name, out, size=g["size"], params=dict(src=src, q=q, flip=flip, gap=gap))
if __name__ == "__main__":
    cut("rope/final-f-past-7", "c1-cut-rope", .62); cut("tool/s3-inherit_b", "c2-cut-inherit", .8, smooth=15); cut("rope/run-past-27", "c3-cut-fuss-instead", .55, flip=True)
    cut("errand/p06-tidy-2", "c4-cut-tidy", .85, smooth=21); cut("rope/final-g-wound-1", "c5-only-surprise", .72, gap=True, smooth=25)
