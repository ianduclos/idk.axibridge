"""b, Q2: what is ordinary is kept as it was, one unbroken line; only what is exceptional is replaced by the most ordinary stretch of the same sheet."""
from r15_debt_bits import *
def b2(f, ln=60., tol=3., k=1, keep_turns=False):
    S, z = load(f); Q = pieces(S, ln, 61); code = book(Q["z"], k); R, i, e = rebuild(Q, code, S); odd = e > tol; print("pieces", len(R), "replaced", odd.mean().round(3)); out = [r for r, o in zip(R, odd) if o]
    x, who = Q["x"], Q["who"]; m = 0
    while m < len(x):
        if odd[m]: m += 1; continue
        n = m
        while n + 1 < len(x) and not odd[n + 1] and who[n + 1] == who[m]: n += 1
        q = np.vstack([x[m][:1]] + [x[a][1:] for a in range(m, n + 1)]); out.append(dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(q), .01)), w=S[who[m]]["w"], c=S[who[m]]["c"])); m = n + 1
    return L.crop(out, (8, 8, z[0] - 16, z[1] - 16)), z
if __name__ == "__main__":
    f, ln, tol, tag = sys.argv[1:5]; R, z = b2(f, float(ln), float(tol)); show("b2-" + tag, R, z, [(140, 190, 120, 85), (330, 220, 120, 85)])
