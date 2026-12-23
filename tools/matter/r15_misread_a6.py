"""a, questions 6 and 7. 6: one regular striping lies on the whole sheet; each of its three pens believes another reader. 7: lines that were never a solid: a few long strokes thrown across the sheet."""
from r15_misread_a5 import *
def stripes(G, R, u=(1, .0), kap=1.1, pitch=11.):
    N, O, I = R
    return cuts(G, I.depth(), u, kap, pitch, 5., "#EDC04A", 0, m=20) + cuts(G, O.depth(), u, kap, pitch, 1.5, "#3C7FBF", .5, m=20) + cuts(G, N.depth(), u, kap, pitch, .7, K, .62, m=20) + cuts(G, N.depth(), u, kap, pitch, .7, K, .38, m=20)
def thrown(seed, n=9):
    r = rg(seed); s = []
    for _ in range(n): a = r.uniform(0, np.pi); c = r.uniform([160, 120], [430, 300]); l = r.uniform(110, 260); d = A([np.cos(a), np.sin(a) * .8]) * l / 2; s.append((np.clip(c - d, [40, 30], [554, 390]), np.clip(c + d, [40, 30], [554, 390])))
    return Graph(s)
if __name__ == "__main__":
    G = scene().drop(RUB); R = (G.read(), *two(G)); look("a6", stripes(G, R))
    G = thrown(4); print(len(G.E), len(G.R)); D, n = G.waltz(); print("waltz empty", sum(not d for d in D.values()), "of", len(D)); R = (G.read(), *two(G)); print([len(x.split) for x in R]); R[0].debug("a7-r"); look("a7", leaning(G, R)); look("a7s", stripes(G, R))
