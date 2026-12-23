"""a, question 8, pushed until it fails: a scribble of 30 strokes, read with full conviction and ruled in one pen."""
from r15_misread_a7 import *
def scribble(n=26, seed=5, time=25):
    P = zigzag(seed, n, (30, 28, 564, 392)); G = Graph(list(zip(P[:-1], P[1:])), snap=1.); r = G.read(sheet=.8, time=time); return G, r
if __name__ == "__main__":
    G, r = scribble(); print(len(G.E), len(G.R), "split", len(r.split)); z = r.depth(step=14, bend=.9); print("misfit", r.misfit.sum(), "steep", (np.abs(z[:, :2]).max(1) > .89).mean())
    S = cuts(G, z, (.3, 1), 1.0, 2.2, .4, K, paper=False); look("a8", S); look("a8-c", S, box=(230, 150, 130, 91))
    G = broken(); R = (G.read(), *two(G)); C = {"#EDC04A": "#D8CBB4", "#3C7FBF": "#B5382C"}; look("a6c", [dict(s, c=C.get(s["c"], s["c"])) for s in stripes(G, R, pitch=11)])
