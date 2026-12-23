"""Q14: what does a black pen do to this? It never touches the colour: black writes only on bare paper, colour stacks on colour, and the two divide the sheet."""
from r14_mixing_lib import *
def divided():
    X, Y = mesh(); full = np.minimum(np.minimum(X - 20, 574 - X), np.minimum(Y - 20, 400 - Y)); S = []; allc = np.full(X.shape, -99.)
    r = np.random.default_rng(8)
    # colour: broad bands of a few passes, thrown across each other
    for (a, b, bow, n, c) in (((60, 300), (400, 70), 40, 13, "o200"), ((150, 60), (470, 330), -55, 11, "c300"), ((250, 380), (330, 40), 30, 9, "m300"), ((90, 160), (540, 215), 50, 7, "y300"), ((420, 45), (520, 370), -30, 8, "b300")):
        a, b = A(a, float), A(b, float); t = np.linspace(0, 1, 500)[:, None]; d = b - a; N = A([-d[1], d[0]]) / np.hypot(*d); mid = a + d * t + N * bow * np.sin(np.pi * t)
        for i in range(n):
            q = mid + N * (i - (n - 1) / 2) * 5.25 + N * nd.gaussian_filter1d(r.normal(0, 1, 500), 60)[:, None] * 6; e0, e1 = int(r.exponential(16)), int(r.exponential(22)); q = q[e0:500 - e1]; S += pen(cut([q], lambda z: at(full, z) - 2, edge=9), c, 5.)
    n = sum(RP.passes(S, A2, 2., blot=0.).values()); free = sdf(nd.zoom(n, (len(X) / n.shape[0], X.shape[1] / n.shape[1]), order=0) < .5, 1.2); bend = field(scale=140, seed=4) * 9
    return S + pen(cut(rows(3.1, 0, lambda q: at(bend, q)), lambda q: np.minimum(at(free, q) - 2.2, at(full, q))), "#100F0F", 2.)
if __name__ == "__main__": keep("a12-black-keeps-off", divided(), "Black never touches the colour: it fills the bare paper and stops short of every stroke, down to the gaps between bristles.", boxes=[(230, 130, 140, 100)])
