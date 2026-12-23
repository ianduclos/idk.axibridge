"""Q7: all sixteen stacks of four inks on one sheet, and never two neighbours that differ by more than one ink. Four sets of broad bars, each pair a quarter of a period apart: a cloth."""
from r14_mixing_lib import *
def cloth():
    X, Y = mesh(); full = np.minimum(np.minimum(X - 20, 574 - X), np.minimum(Y - 20, 400 - Y))
    U = X + 26 * field(scale=190, seed=1) + .22 * (Y - 210); V = Y + 24 * field(scale=170, seed=2) - .15 * (X - 297); S = []
    pu, pv = 190., 150.
    # stretch: bars narrow towards one side
    U = 594 * (np.clip(U, -60, 700) / 594 + .10 * np.sin(np.clip(U, -60, 700) / 594 * 2 * np.pi)); 
    for c, a, G, p, ph, ang in (("y300", 1, U, pu, 0., 92), ("m200", 1, U, pu, .25, 78), ("b300", 1, V, pv, .1, 3), ("g300", 1, V, pv, .35, -12)):
        t = (G / p + ph) % 1.; f = (.25 - np.abs(t - .5)); g = np.hypot(*np.gradient(np.where(np.abs(f) < .25, G, G), GR)) / p; f = f / np.maximum(g, 1e-6); S += fill(np.minimum(full, np.clip(f, -50, 50)), c, 3., ang)
    return S
if __name__ == "__main__": keep("a05-cloth-of-sixteen", cloth(), "Four inks, all sixteen stacks, neighbours always one ink apart. The slope between pen direction and bar cuts the edges into steps.", boxes=[(400, 170, 140, 100)])
