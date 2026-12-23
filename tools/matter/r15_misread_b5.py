"""b, question 5: opened both ways. One path from top to bottom and one from left to right are pulled long; where they cross, a single point becomes a room."""
from r15_misread_b2 import *
def both(src, win, wx, wy, dear=True, stay=60, lean=1):
    S = L.crop(load(src), win); lo, hi = extent(S)
    for k, w in ((0, wx), (1, wy)):
        s = Sheet(S if not k else turned(S), (*(extent(S)[0][::1 if not k else -1] - 1), *((extent(S)[1] - extent(S)[0])[::1 if not k else -1] + 2)), blur=3)
        # both paths are chosen before anything is opened
        E = s.E; s.E = E.max() - E if dear else E; a = s.seam(3, lean=lean, stay=stay, smooth=5)
        if not k: P1 = (s.y.copy(), a.copy())
        else: s.insert(a, w); S = turned(s.S); y1 = P1[0]; ax = np.interp(P1[1], s.y, a); y2 = np.where(y1 < ax, y1, y1 + w)
    s = Sheet(S, (*(extent(S)[0] - 1), *(extent(S)[1] - extent(S)[0] + 2)), energy=lambda X, Y: X * 0 + 1.); s.insert(np.interp(s.y, y2, P1[1]), wx); S = s.S
    lo, hi = extent(S); print(lo, hi); return shift(S, *(A([594, 420]) / 2 - (lo + hi) / 2))
if __name__ == "__main__":
    if sys.argv[1] == "a": look("b5a", tidy(both("r14-built/all/a15-one-peg-far-too-big", (20, 30, 330, 262), 225, 120)))
    if sys.argv[1] == "b": look("b5b", tidy(both("r14-built/all/a03-four-rings", (100, 40, 330, 262), 215, 120)))
    if sys.argv[1] == "c": look("b5c", tidy(both("r14-solids/all/a04-out-of-one-block", (10, 10, 574, 400), 20, 10, stay=100)))
