"""Q7: quantity outranks everything. The side nobody measured is one arc, bent until the sworn acres are true.
A measured course is laid down chain by chain (4 poles), pen lifted at each pin, so its length can be counted."""
import sys, json; sys.path.insert(0, "tools/matter")
import numpy as np
from scipy.optimize import brentq
from ink import save
D = json.load(open(".local/matter/out/r4-free/work/deeds.json")); D[16]["acres"] = 73.; D[17]["acres"] = 114.75
def walk(i): return np.vstack([[0, 0], np.cumsum(np.array(D[i]["calls"]), 0)])
def sarea(p): q = np.roll(p, -1, 0); return np.sum(p[:, 0]*q[:, 1]-q[:, 0]*p[:, 1])/2
def arc(a, b, th, n=400):
    """from a to b, turning through th (signed; |th| < 2 pi)"""
    c = b-a; L = np.hypot(*c)
    if abs(th) < 1e-6: return np.linspace(a, b, n)
    r = L/2/np.sin(th/2); m = (a+b)/2; nrm = np.array([-c[1], c[0]])/L; o = m+nrm*r*np.cos(th/2)
    t = np.linspace(0, th, n); d = a-o
    return o+np.c_[d[0]*np.cos(t)-d[1]*np.sin(t), d[0]*np.sin(t)+d[1]*np.cos(t)]
def closing(i):
    w = walk(i); s = np.sign(sarea(w)); need = D[i]["acres"]*160
    f = lambda th: s*sarea(np.vstack([w, arc(w[-1], w[0], th, 200)[1:-1]]))-need
    return w, arc(w[-1], w[0], brentq(f, -6.27, 6.27), 900)
def chained(w, k, gap=.9, chain=4.):
    """pen down for each whole chain, up at the pin; the odd length left over at the end of a course is short"""
    out = []
    for a, b in zip(w[:-1], w[1:]):
        L = np.hypot(*(b-a)); u = (b-a)/L; t = np.r_[np.arange(0, L-1e-6, chain), L]
        for s, e in zip(t[:-1], t[1:]):
            g = min(gap/k/2, (e-s)*.3); out.append(np.array([a+u*(s+g), a+u*(e-g)]))
    return out
if __name__ == "__main__":
    k = 2.5; st = []
    for i, off in ((12, (0, 0)), (26, (330, 120))):
        w, c = closing(i); off = np.array(off); print(i, "arc length poles", np.hypot(*np.diff(c, axis=0).T).sum().round(), "acres", abs(sarea(np.vstack([w, c])))/160)
        st += [(q+off)*k for q in chained(w, k)]+[(c+off)*k]
    al = np.vstack(st); lo = al.min(0)-[70, 60]; sz = np.ptp(al, axis=0)+[150, 130]
    save("r4-free", "q07-quantity-outranks-the-words", [s-lo for s in st], size=tuple(sz), px=3200, pen=.5, params={"deeds": [12, 26], "mm_per_pole": k})
