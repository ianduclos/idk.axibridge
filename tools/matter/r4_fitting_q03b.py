"""q03 images: offcuts pushed to the top left of the paper they came from; as bare outline, and as weave only."""
from r4_fitting_lib import *
gen = pickle.load(open(W / "q03.pkl", "rb")); P0, _, F = gen[0]; P1, x, f = gen[1]; S = (round(F[0] + 40), round(F[1] + 40)); M = [20, 20]
def once(L, d=.45):
    """a joint shared by two pieces is one line"""
    out, seen = [], None
    for l in sorted(L, key=len, reverse=True):
        q = [l] if seen is None else clip(l, seen, False); out += [z for z in q if LineString(z).length > 1.5]; b = LineString(l).buffer(d); seen = b if seen is None else seen.union(b)
    return out
save(T, "q03-offcuts-bare", [p + M for p in once([r for q in P1 for r in rings(q)])], S, 5, dict(fill=.683), px=2400)
o = []
for a, b, c in zip(P0, P1, x):       # the weave of the first cloth, carried along
    p = a.centroid
    for l in hatch(a, .0, 1.7): o.append(dict(p=putp(l - [p.x, p.y], *c) + M, w=.32))
save(T, "q03-offcuts-weave", o, S, 5, dict(gap=1.7), px=2400)
