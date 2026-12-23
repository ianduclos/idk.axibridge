"""a, question 2: rub lines out, let it read, draw no contour: one ruling cut through everything at the depth where the reader puts it."""
from r15_misread_lines import *
from r15_misread_a1 import bars
def broken(): return bars().drop([(315, 220), (235, 60), (415, 170), (210, 285), (175, 90)])
def cuts(G, z, u, kap, pitch, w, c, phase=0., paper=True, m=22):
    S = []; sheet = shapely.box(m, m, 594 - m, 420 - m)
    for r, q in enumerate(G.R): a, b, e = z[r]; S += pen([p for _, p in ruled(q, (u[0] + kap * a, u[1] + kap * b, kap * e), pitch, 0, phase)], w, c)
    if paper: S += pen([p for _, p in ruled(sheet.difference(unary_union(G.R).buffer(0)), (u[0], u[1], 0), pitch, 0, phase)], w, c)
    return S
if __name__ == "__main__":
    G = broken(); r = G.read(); print("split", r.split, [r.lab[k] for k in r.split]); r.debug("a2-read"); z = r.depth(); print(z.round(2), r.misfit.sum())
    S = cuts(G, z, (0, 1), .9, 2.6, .5, K); look("a2", S)
