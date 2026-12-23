"""a, question 7: one restless zigzag, never meant as a solid, read all the same."""
from r15_misread_a6 import *
def zigzag(seed, n=13, box=(45, 40, 549, 380)):
    r = rg(seed); p = [r.uniform(box[:2], box[2:])]
    while len(p) < n:
        q = r.uniform(box[:2], box[2:]); d = q - p[-1]
        if np.hypot(*d) < 170 or min(np.hypot(*(q - x)) for x in p) < 45: continue
        if len(p) > 1:
            e = p[-2] - p[-1]
            if d @ e / np.linalg.norm(d) / np.linalg.norm(e) > .93: continue
        p.append(q)
    return A(p)
if __name__ == "__main__":
    for sd in (3, 8):
        P = zigzag(sd); G = Graph(list(zip(P[:-1], P[1:]))); D, n = G.waltz(); R = (G.read(), *two(G)); print(len(G.E), len(G.R), "empty", sum(not d for d in D.values()), [len(x.split) for x in R]); look(f"a7-{sd}", leaning(G, R)); 
        if sd == 3: R[0].debug("a7-r"); 
    G = broken(); R = (G.read(), *two(G)); look("a6b", stripes(G, R))
