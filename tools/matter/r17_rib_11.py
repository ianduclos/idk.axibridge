"""A pale field of 5 mm bars, each laid against the last by eye. Only the seams speak. Two causes: the ruler turns a little, and the damp paper is still buckled when the first bars are laid."""
from r17_rib_kit import *
rng = np.random.default_rng(int(sys.argv[3]) if len(sys.argv) > 3 else 9); W = 5.; TRUE = 5.26; C = sys.argv[2] if len(sys.argv) > 2 else "#CBD4DA"; x = np.arange(12, 583, 1.)
# the paper: a few damp places, dried one after the other while the bars go down; a bar is laid flat over the hill and moves when the hill has gone
hills = [(190, 120, 170, 90, 2.4), (468, 306, 30, 21, 15.), (505, 322, 90, 60, 5.)]     # x, y, how wide, how high, how far it pushes
def hill(x, y): return sum(k * np.exp(-((x - a) / w) ** 2 - ((y - b) / h) ** 2) for a, b, w, h, k in hills)
Y = []; y = np.full(len(x), 14.); turn = 0.; aim = 0.
while y.min() < 420:
    Y.append(y.copy()); turn += rng.normal(0, .00010)
    err = (Y[-1][-1] - Y[-1][0]) / 571
    if abs(err) > .0028: turn = -err * .28                                                  # it shows: the next few are turned back
    y = y + TRUE + rng.normal(0, .035) + turn * (x - 297)
Y = np.array(Y); Z = Y + np.array([hill(x, q) for q in Y]); S = [line(np.c_[x, q], W, C) for q in Z]
gap = np.diff(Z, axis=0) - TRUE; print("seams, mm:", np.quantile(gap, [0, .05, .5, .95, 1]).round(2))
S = L.crop(S, (10.6, 10.6, 572.8, 398.8))
if sys.argv[1] == 'save': L.save('b02-something-was-lying-there', S, 'Pale bars laid edge to edge by eye. Nothing is drawn but the seams: a white hair where two bars miss, a dark one where they overlap. Something small was under the paper while they were laid.', T)
else: show(sys.argv[1], S, T, boxes=[(400, 250, 140, 100), (60, 100, 140, 100)])
