"""a, question 3: two readers, the same lines. One sees corners that point out, the other hollows. Where they agree their rulings run side by side; where not, they cross."""
from r15_misread_a2 import *
OUT_, IN_ = {"+": -1.2, "-": 1.2}, {"+": 1.6, "-": -1.2}
def two(G, **k): return [G.read(like=l, **k) for l in (OUT_, IN_)]
if __name__ == "__main__":
    G = broken(); a, b = two(G); a.debug("a3-out"); b.debug("a3-in"); za, zb = a.depth(), b.depth()
    S = cuts(G, zb, (0, 1), .8, 4.2, 2., "#E8705F", 0) + cuts(G, za, (0, 1), .8, 4.2, .7, "#1A4F8C", .5)
    look("a3", S); look("a3-c", S, box=(230, 80, 130, 90))
