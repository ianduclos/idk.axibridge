"""Q2, second image: only the owners whose land ended in the most pieces. Same sheet, everybody else gone."""
import sys; sys.path.insert(0, "tools/matter")
from r4_free_q01 import *
from skimage.measure import regionprops
F = np.load(sys.argv[1]); H, W = F.shape; k = 620/H
R = []
for r in regionprops(F):
    l = label(r.image, connectivity=1); a = np.bincount(l.ravel())[1:]
    R.append(((a > 25).sum(), r.label, r.area*25/1e4, np.ptp(np.where(r.image)[0])*5))
R.sort(reverse=True); print(R[:12])
keep = [r[1] for r in R[:int(sys.argv[2])]]
st = [q*k for q in borders(F, 14, 1.0, labels=keep)]
save("r4-free", sys.argv[3], st, size=(W*k, H*k), pen=.45, px=2400, params={"owners": keep})
