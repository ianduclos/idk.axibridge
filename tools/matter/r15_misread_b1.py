"""b, question 1: the real algorithm on a drawing that is all important: how does it choose, and what does a closed seam look like in lines?"""
from r15_misread_seams import *
if __name__ == "__main__":
    S = load("r14-built/all/a01-two-ringers-again"); lo, hi = extent(S); s = Sheet(S, (lo[0] - 2, lo[1] - 2, *(hi - lo + 4)))
    for w in (22, 22, 22, 22, 22, 22): a = s.seam(w, smooth=6); print(w, round(s.price, 1), a[::60].round()); s.remove(a, w)
    look("b1", tidy(s.S))
    s = Sheet(S, (lo[0] - 2, lo[1] - 2, *(hi - lo + 4))); a = s.seam(6, smooth=4, stay=60); print(a[::50].round(), lo, hi); s.insert(a, 594 - 40 - (hi - lo)[0]); look("b2", tidy(shift(s.S, 20 - lo[0])))
