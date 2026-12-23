"""Q15: two stacks that share no ink and leave the same brown (found by r14_mixing_twins.py). One body, half of it made one way, half the other. Only the loose ends tell."""
from r14_mixing_lib import *
def twins(seed=11):
    r = np.random.default_rng(seed); S = []; ys = np.arange(30, 393, 5.3); fs = [field(scale=95, seed=60 + k) for k in range(8)]; g = lambda k, y: float(at(fs[k], [[297, y]])[0])
    for y in ys:
        seam = 306 + 34 * g(6, y) + r.normal(0, 9); edge = 14 * g(7, y)
        for k, (c, side) in enumerate((("o300", 0), ("g300", 0), ("m300", 0), ("r300", 1), ("y300", 1), ("p300", 1))):
            reach = 118 + edge + 46 * g(k, y) + r.normal(0, 5) + (r.random() < .13) * r.exponential(45); reach = np.clip(reach * .9, 25, 262); reach -= max(0, reach - 205) * .5
            a, b = (seam - reach, seam - 2.45) if side == 0 else (seam + 2.45, seam + reach); S.append(dict(p=A([[max(a, 16), y], [min(b, 578), y]]), w=5., c=F[c]))
    return S
if __name__ == "__main__": keep("a14-one-brown-two-recipes", twins(), "Orange, green and pink make the left half; red, yellow and violet the right. It is the same brown. The loose ends tell, and the seam only as stitches.", boxes=[(230, 130, 140, 100)])
