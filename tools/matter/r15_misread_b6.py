"""b, question 6: the two probes on one sheet: the corner that comes out and goes in (a05), opened along the path that matters most to it."""
from r15_misread_b2 import *
def corner(wide=165, dear=True, stay=70):
    S = [q for q in load("r15-misread/all/a05-it-comes-out-it-goes-in") if q["p"][:, 0].max() < 432]; lo, hi = extent(S); s = Sheet(S, (lo[0] - 1, lo[1] - 1, *(hi - lo + 2)), blur=6)
    E = s.E; s.E = E.max() - E if dear else E; a = s.seam(3, lean=1, stay=stay, smooth=6); s.insert(a, wide); lo, hi = extent(s.S); return shift(s.S, *(A([594, 420]) / 2 - (lo + hi) / 2))
if __name__ == "__main__":
    if sys.argv[1] == "a": look("b6a", tidy(corner()))
    else: look("b6b", tidy(corner(dear=False, stay=60)))
