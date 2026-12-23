"""b, question 4: where does the waste go? What the program throws away is laid beside what it keeps, every band pulled straight, in the order it was judged worthless."""
from r15_misread_b3 import *
def waste(src, n, w, gap=0., between=26., stay=30, lean=1, smooth=10, blur=2.5, wall=1.5):
    S = load(src); lo, hi = extent(S); s = Sheet(S, (lo[0] - 1, lo[1] - 1, *(hi - lo + 2)), blur=blur); W = []
    for i in range(n):
        a = s.seam(w, stay=stay, lean=lean, smooth=smooth); m = s.remove(a, w); W += [{**q, "p": np.c_[q["p"][:, 0] - np.interp(q["p"][:, 1], s.y, a) + i * (w + gap), q["p"][:, 1]]} for q in m]
        s.E = s.E + wall * s.E.mean() * np.exp(-((s.x0 + np.arange(s.nx)[None] + .5 - a[:, None]) / 12) ** 2)
    x1 = extent(s.S)[1][0]; S = s.S + shift(W, x1 + between); lo, hi = extent(S); print(lo, hi); return shift(S, *(A([594, 420]) / 2 - (lo + hi) / 2))
if __name__ == "__main__":
    if sys.argv[1] == "a": look("b4a", tidy(waste("r14-built/all/a01-two-ringers-again", 4, 46)))
    if sys.argv[1] == "b": look("b4b", tidy(waste("r14-fields/all/a01-only-the-breaks-move", 4, 46, between=14), least=.05))
    if sys.argv[1] == "c": S, _, s = hidden(n=5, w=66, slope=.55, pitch=4.2, mode="stop", pens=((K, 1.),) * 3 + (("#E9A08F", 3.),), noise=0.05, W0=880); look("b3b", tidy(S))
