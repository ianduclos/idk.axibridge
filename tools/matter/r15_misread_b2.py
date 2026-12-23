"""b, question 2: what matters most is what gets pulled long. First a few cheap bands go, for room; then the dearest path of all is opened, as if it were the dullest."""
from r15_misread_b1 import *
def pulled(src="r14-built/all/a01-two-ringers-again", out=((22, 40),) * 4, wide=150, k=1, stay=110, lean=1, smooth=5):
    S = load(src); lo, hi = extent(S); s = Sheet(S, (lo[0] - 2, lo[1] - 2, *(hi - lo + 4)))
    for w, m in out: a = s.seam(w, stay=m, smooth=8); s.remove(a, w); print("out", a[::70].round())
    for i in range(k):
        E = s.E; s.E = E.max() - E; a = s.seam(3, lean=lean, stay=stay, smooth=smooth); s.E = E; print("open", a[::50].round()); s.insert(a, wide / k)
    lo, hi = extent(s.S); print(lo, hi); return shift(s.S, *(A([594, 420]) / 2 - (lo + hi) / 2))
if __name__ == "__main__":
    look("b2a", tidy(pulled(out=(), wide=74, stay=150)))
    look("b2b", tidy(pulled(out=((30, 60),) * 4, wide=190)))
    look("b2c", tidy(pulled(src="r14-built/all/a02-one-line", out=((30, 60),) * 3, wide=190, lean=2)))
