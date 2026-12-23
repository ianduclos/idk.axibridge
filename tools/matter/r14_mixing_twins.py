"""Which stacks of different pens leave (nearly) the same colour? Search for groups of stacks that share no ink."""
from r14_mixing_lib import *
from skimage.color import rgb2lab
def search(tones=("200", "300", "400"), k=3, top=8, maxd=9):
    ks = [n for n in F if n[1:] in tones]; st = [c for r in (2, 3) for c in combinations(ks, r) if len({x[0] for x in c}) == r]; L = rgb2lab(A([stack(*[F[x] for x in s]) for s in st])[None])[0]; out = []
    ok = (L[:, 0] > 28) & (np.hypot(L[:, 1], L[:, 2]) > 12); from scipy.spatial import cKDTree; idx = np.flatnonzero(ok); t = cKDTree(L[idx])
    for i in idx:
        near = [idx[j] for j in t.query_ball_point(L[i], maxd)]; near.sort(key=lambda j: np.linalg.norm(L[j] - L[i])); g = [i]; hues = {x[0] for x in st[i]}
        for j in near:
            if not hues & {x[0] for x in st[j]}: g.append(j); hues |= {x[0] for x in st[j]}
            if len(g) == k: break
        if len(g) == k: out.append((max(np.linalg.norm(L[a] - L[b]) for a in g for b in g), tuple(sorted(st[a] for a in g)), hexa(stack(*[F[x] for x in st[i]]))))
    seen = set(); 
    for d, g, h in sorted(out):
        if g not in seen: seen.add(g); print(round(d, 1), g, h)
        if len(seen) >= top: break
if __name__ == "__main__": search(); print(); search(k=2, top=25, maxd=4)
