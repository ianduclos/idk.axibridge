"""Q12: how rich are only TWO pens? Each lies in terraces, nought to three deep, each on its own hills: up to twelve colours from two."""
from r14_mixing_lib import *
def terraces():
    X, Y = mesh(); full = np.minimum(np.minimum(X - 20, 574 - X), np.minimum(Y - 20, 400 - Y)); S = []
    f = field(scale=210, seed=12) * .9 + (X - 297) / 300; g = field(scale=190, seed=27) * .9 + (210 - Y) / 210
    lev = lambda h: sum((h > t).astype(int) for t in (-.75, .15, .95)); r = lev(f); c = np.minimum(lev(g), 4 - r)      # four passes and no more: the second pen gives way
    for ink, n, A0 in (("r200", r, (20, 80, 140)), ("c200", c, (110, 170, 50))):
        for k, a in enumerate(A0): S += fill(np.minimum(full, sdf(n > k, 2)), ink, 3., a)
    return S
if __name__ == "__main__": keep("a09-two-pens-in-terraces", terraces(), "Two pale pens, each in terraces nought to three deep. Four passes is all the paper gets, so where both want more the green gives way.", boxes=[(120, 280, 140, 100)])
