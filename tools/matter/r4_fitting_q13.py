"""q13: only the cracks. A thing splits along the line between its hardest press and whatever presses back; it goes when that load, over the length it has to split, passes the strength of the glass."""
from r4_fitting_lib import *
d = pickle.load(open(W / "q01d-5.pkl", "rb")); t = things("cloth|plate"); gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(d["ix"], d["ks"])]; F = d["F"]; x = d["x"]; r = np.random.default_rng(13); C = []; b_ = Soft(gs, 3.); b_.x = x.copy(); b_.relax(1, (0, 0, *F)); LOG = b_.log.copy(); print("presses", len(LOG))
for i, g in enumerate(gs):
    f = []
    for a in LOG:
        if a[0] == i: f.append((a[2], a[3], a[4] * a[5], a[4] * a[6]))
        elif a[1] == i: f.append((a[2], a[3], -a[4] * a[5], -a[4] * a[6]))
    f = np.array(f)
    if len(f) < 2: continue
    G = put(g, *x[i]); best = (0,)
    for a in range(len(f)):      # neighbouring samples of one touch are one press
        A = np.linalg.norm(f[:, :2] - f[a, :2], axis=1) < 6; pa, fa = f[a, :2], f[A, 2:].sum(0)
        for b in range(a):
            u = f[b, :2] - pa; L = np.linalg.norm(u)
            if L < 12: continue
            u = u / L; B = np.linalg.norm(f[:, :2] - f[b, :2], axis=1) < 6; v = min(fa @ u, -(f[B, 2:].sum(0) @ u))
            if v / L > best[0]: best = (v / L, pa, f[b, :2], L)
    if best[0] > 0: C.append((*best, i, G))
C.sort(key=lambda c: -c[0]); area = np.array([c[5].area for c in C]); print(len(C), "of", len(gs), "have a pair of presses facing; order of cracking vs size corr", np.corrcoef(np.arange(len(C)), np.argsort(np.argsort(-area)))[0, 1].round(2), "| size rank of first eight:", np.argsort(np.argsort(-area))[:8], "| stress", np.round([c[0] for c in C], 3)[:12])
keep = C[:int(len(C) * .7)]; top = keep[0][0]; o = []; M = [25, 25]; ends = []
gone = {c[4] for c in keep}
for s, a, b, L, i, G in keep:      # one crack each, wandering a little
    u = (b - a) / L; v = np.linspace(0, 1, max(int(L / 1.2), 8)); ends += [a, b]; w = np.cumsum(r.normal(size=len(v))) * .22; w -= v * w[-1]; o += [dict(p=z + M, w=.5) for z in clip(a + np.outer(v, b - a) + np.outer(w, [-u[1], u[0]]), G) if LineString(z).length > 1]
for i in range(len(gs)):      # what held is drawn whole
    if i not in gone: o += [{**q, "p": q["p"] + M, "w": .35} for q in drawn(t[d["ix"][i]], *x[i], k=d["ks"][i])]
E_ = np.array(ends); D = np.linalg.norm(E_[:, None] - E_[None], axis=2); D[np.arange(len(E_)), np.arange(len(E_))] = 1e9
for k in range(0, len(E_), 2): D[k, k + 1] = D[k + 1, k] = 1e9
print("crack ends that meet another thing's crack within 4 mm:", (D.min(1) < 4).mean().round(2))
if len(sys.argv) > 1: save(T, "q13-only-the-cracks", o, (round(F[0] + 50), round(F[1] + 50)), 13, dict(cracked=len(keep)), px=2800)
else: draw(o, (round(F[0] + 50), round(F[1] + 50)), 1500).save(W / "q13.jpg")
