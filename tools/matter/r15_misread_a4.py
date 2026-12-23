"""a, question 4: no ruling on the paper, no contour. Three readers write on what they believe in, and write on behind what they believe is in front."""
from r15_misread_a3 import *
def scene():
    it = [((205, 255), (165, 24, 60), rot(.5, .75, -.45)), ((335, 165), (185, 26, 34), rot(-.45, .7, .42)), ((230, 175), (57, 66, 48), rot(.62, .6, .1)), ((500, 325), (42, 26, 30), rot(.5, .7, .8))]
    return Graph(boxes(it))
RUB = [(302, 186), (196, 248), (60, 285), (507, 337)]
def pages(G, reach=(34, 22, 0)):
    S = []; N, O, I = G.read(), *two(G); wn = nz(5, 6, 5.)
    z = I.depth(); U = I.under(reach[0])
    for r in U: S += pen([p for _, p in ruled(U[r], bent(z, r, (.25, 1), .8), 3.4, 3.)], 3., "#F0A89A")
    z = O.depth(); U = O.under(reach[1])
    for r in U: S += pen(written(U[r], bent(z, r, (1, .35), .8), 6.4, ACTS["key"], 5., .75), .7, "#2F6DB0")
    z = N.depth(); U = N.under(reach[2]); hot = A([G.V[list(G.E[k])].mean(0) for k in N.split] or [[0, 0]])
    w = lambda x, y: np.clip(1.25 * np.exp(-(np.hypot(x[:, None] - hot[:, 0], y[:, None] - hot[:, 1]).min(1) / 45) ** 2), 0, 1)
    for r in U: S += pen(written(U[r], bent(z, r, (-.4, 1), .8), 4.6, ACTS["crook"], 3.6, .85, w), .4, K)
    return S, (N, O, I)
if __name__ == "__main__":
    G = scene().drop(RUB); S, R = pages(G); [x.debug(f"a4-r{i}") for i, x in enumerate(R)]; look("a4", S); look("a4-c", S, box=(150, 130, 160, 115))
