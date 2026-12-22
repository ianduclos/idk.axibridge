"""q01, second half: lift the frame. What falls takes its share of the pressure with it; ask again until nothing moves."""
from r4_fitting_lib import *
d = pickle.load(open(W / "q01.pkl", "rb")); t = things("cloth|plate"); gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(d["ix"], d["ks"])]; F = d["F"]; n = len(gs)
def loads(b, log):
    ld = np.zeros(n)
    for a in (0, 1): m = log[:, a] >= 0; np.add.at(ld, log[m, a].astype(int), log[m, 4])
    return ld
def lift(need):
    b = Bodies(gs, 2.6); b.x = d["x"].copy(); live = np.ones(n, bool); rounds = [np.flatnonzero(d["ld"] / d["m"] < need)]; at = {}
    for k in range(40):
        g = rounds[-1]
        if len(g) == 0: break
        for i in g: at[i] = b.x[i].copy(); live[i] = False; b.x[i] = [9000 + 300 * i, 9000, 0]; b.im[i] = 0; b.iI[i] = 0
        b.v[:] = 0; b.run(60, (0, 0, *F), mu=.4, damp=.5, it=16); b.run(1, (0, 0, *F), mu=.4, damp=.5, it=16, log=True); ld = loads(b, b.log); rounds.append(np.flatnonzero(live & (ld / d["m"] < need)))
    return b, live, rounds, at
for need in (1., 3., 6., 10., 12., 15., 20., 30.):
    b, live, R, at = lift(need); print(need, "left", live.sum(), "rounds", [len(x) for x in R], "area left", round(b.m[live].sum() / b.m.sum(), 2), flush=True); pickle.dump((b.x, live, R, at, b.log), open(W / f"q01b-{need:g}.pkl", "wb"))
