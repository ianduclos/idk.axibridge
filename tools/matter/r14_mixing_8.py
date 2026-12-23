"""Q8: how dark can it get and still be colour? One large body, four times, each time remembered a little differently. Inside: near-black. Colour only where the four disagree."""
from r14_mixing_lib import *
def body():
    X, Y = mesh(); S = []; base = [(95, 235), (80, 120), (185, 70), (290, 125), (395, 55), (500, 95), (520, 215), (455, 265), (470, 345), (355, 360), (300, 290), (215, 340), (120, 330)]
    for i, (c, a) in enumerate((("y400", 12), ("o400", 100), ("b400", 57), ("p400", 147))):
        r = np.random.default_rng(40 + i); P = A(base) + r.normal(0, 11, (len(base), 2)); m = winding(smooth(P)) != 0
        P2 = A([(330, 165), (400, 170), (405, 225), (345, 250), (300, 205)]) + r.normal(0, 9, (5, 2)); m &= winding(smooth(P2)) == 0
        S += fill(np.minimum(sdf(m), np.minimum(np.minimum(X, 594 - X), np.minimum(Y, 420 - Y)) - 16), c, 1.5, a)
    return S
if __name__ == "__main__": keep("a08-one-body-remembered-four-times", body(), "One body, four inks, four memories of its outline. Dark where they agree; every colour on the sheet is a disagreement.", boxes=[(370, 210, 140, 100)])
