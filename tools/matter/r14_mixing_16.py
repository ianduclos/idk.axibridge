"""Q16: every dash of a brickwork tosses a coin for each ink. Register is perfect; only chance decides how deep a spot is, and the coins are loaded differently from place to place."""
from r14_mixing_lib import *
def coins(seed=5, w=3., dash=8.2, row=3.35):
    r = np.random.default_rng(seed); X, Y = mesh(); S = []
    P = []
    for i, y in enumerate(np.arange(24, 397, row)):
        for x in np.arange(22 + (i % 2) * dash / 2, 566, dash): P.append((x, y))
    P = A(P); ctr = [(170, 140, 150), (330, 270, 165), (440, 130, 140)]
    for c, (cx, cy, R) in zip(("y300", "m300", "c400"), ctr):
        d = np.hypot(P[:, 0] - cx, P[:, 1] - cy) / R; pr = np.clip(1.25 - d, 0, 1) ** 1.2; pr = np.where(d < .35, 1., pr); on = r.random(len(P)) < pr
        S += [dict(p=A([q, q + [dash - w - .35, 0]]), w=w, c=F[c]) for q in P[on]]
    return S
def tapestry(seed=5, w=3., dash=9.4, row=3.35):
    "Four inks, one brickwork, perfect register. Each ink's coin is loaded by its own slow field: certain here, impossible there, and a toss in between."
    r = np.random.default_rng(seed); P = A([(x, y) for i, y in enumerate(np.arange(24, 397, row)) for x in np.arange(22 + (i % 2) * dash / 2, 566, dash)]); S = []
    for k, c in enumerate(("y200", "m300", "c300", "p300")):
        f = field(scale=175, seed=70 + k); pr = np.clip(.46 + .62 * at(f, P), 0, 1); S += [dict(p=A([q, q + [dash - w - .35, 0]]), w=w, c=F[c]) for q in P[r.random(len(P)) < pr]]
    return S
if __name__ == "__main__": keep("a15-every-dash-tosses-four-coins", tapestry(), tapestry.__doc__, boxes=[(230, 130, 140, 100)])
