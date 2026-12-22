"""Try to break the findings: finals, tracer noise, amount of ink, noted-but-not-kept."""
from vectors_ask import *
from vectors_marks import FINALS
N = list(NAMES); fin = np.array([k.split("/")[1] in FINALS[k.split("/")[0]] for k in K]); use = ["surprise_1", "surprise_4", "surprise_16", "kinds", "calm_and_fuss", "corners", "tremor", "stiff", "loose_ends", "heaviest", "echo", "change_inside", "ink"]
def cmp(a, b, R=Ra, label=""):
    print(f"{label:46} {a.sum():3} v {b.sum():3}  ", "  ".join(f"{n} {R[a, N.index(n)].mean() - R[b, N.index(n)].mean():+.2f}" for n in use))
cmp(M == 3, M == -1, Rw, "keeps v unmarked, inside thread")
sol = np.array(["solids" in k for k in K]); cmp((M == 3) & ~sol, (M == -1) & ~sol, Rw, " without the solids")
cmp((M == 3) & ~fin, (M == -1) & ~fin, Rw, " finals left out on both sides")
cmp(fin, ~fin & (M == -1), Rw, "finals v unmarked (what the makers chose)")
cmp(fin & (M == 3), fin & (M < 3), Rw, " among finals: keep v other")
nw = T != "wild"; cmp((M == 3) & nw, (M >= 0) & (M < 3) & nw, Rw, "noted, no wild: keep v rest")
cmp((M == 3) & nw, (M >= 0) & (M < 3) & nw, Ra, " same, whole-pile ranks")
# hold ink constant: residual of rank on ink rank
r = Rw.copy(); q = r[:, N.index("ink")] - .5
for i in range(r.shape[1]): r[:, i] -= np.dot(q, r[:, i] - .5) / np.dot(q, q) * q
print("holding ink still, z:", {n: round(float(test(r, M == 3)[1][N.index(n)]), 1) for n in use})
for t in ["almost", "edge", "errand", "rope", "tool"]:
    a = (T == t); print(t, "keeps surprise_1 rank inside thread", sorted(np.round(Rw[a & (M == 3), 0], 2)), "low", np.round(Rw[a & ((M == 0) | (M == 1)), 0], 2))
c = np.corrcoef(Rw.T); i = N.index("surprise_1"); print("surprise_1 travels with", [(N[j], round(c[i, j], 2)) for j in np.argsort(-np.abs(c[i]))[1:8]])
out = [K[j] for j in np.argsort(-Rw[:, 0]) if M[j] == -1][:1]; print()
print("very surprising, unmarked:", [K[j] for j in np.argsort(-Ra[:, 0]) if M[j] == -1][:20]); print("kept, unsurprising:", [(K[j], round(Ra[j, 0], 2)) for j in np.argsort(Ra[:, 0]) if M[j] == 3][:9])
