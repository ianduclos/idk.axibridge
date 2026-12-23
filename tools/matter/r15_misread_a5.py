"""a, question 5: who writes where. Red writes on faces it believes lean one way, blue on those that lean the other way, black only where it cannot decide."""
from r15_misread_a4 import *
def leaning(G, R, dirs=((.8, .6), (-.7, .7)), big=1.):
    S = []; N, O, I = R
    z = I.depth(); U = I.under(40)
    for r in U:
        if z[r][:2] @ dirs[0] > .08: S += pen([p for _, p in ruled(U[r], bent(z, r, (.25, 1), .9), 6.2 * big, 5.)], 5., "#F2A590")
    z = O.depth(); U = O.under(30)
    for r in U:
        if z[r][:2] @ dirs[1] > .08: S += pen(written(U[r], bent(z, r, (1, .35), .9), 11 * big, ACTS["key"], 8.5 * big, .8), 1., "#2F6DB0")
    z = N.depth(); U = N.under(24)
    for k in N.split:
        e = G.E[k]; m = G.V[list(e)].mean(0); L_ = np.hypot(*(G.V[e[0]] - G.V[e[1]])); w = lambda x, y: np.clip(1.15 * np.exp(-(np.hypot(x - m[0], y - m[1]) / (L_ * .7 + 12)) ** 2), 0, 1)
        for r in set(G.side[k, e[0]]) - {-1}: S += pen(written(U[r], bent(z, r, (-.4, 1), .9), 7 * big, ACTS["crook"], 5.6 * big, .85, w), .5, K)
    return S
if __name__ == "__main__":
    G = scene().drop(RUB); R = (G.read(), *two(G)); print([[len(x.split)] for x in R]); S = leaning(G, R); look("a5", S); look("a5-c", S, box=(20, 180, 160, 115))
    G = broken(); R = (G.read(), *two(G)); S = leaning(G, R); look("a5b", S); look("a5b-c", S, box=(150, 60, 160, 115))
