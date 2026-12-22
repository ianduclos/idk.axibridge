"""The run: a seed picks a dancer, a moment, two parts of the body, a supply of steps. The dance is drawn with those steps,
sheds a loop at every crossing, the loops are pulled apart, and each is sorted towards its egg as it recedes."""
from loose_9 import egg_loft; from loose_ops import *; from loose_8 import parts, unit, S, n
import sys
def run(seed):
    r = np.random.default_rng(seed); who = r.choice(["Anna", "Amber", "Marija", "Cristel", "Madeline"]); a = int(r.integers(3000, 9000)); b = a + int(r.integers(600, 1500))
    J = ["Head", "RightHand", "LeftHand", "RightFoot", "LeftFoot", "Hips", "RightForeArm", "LeftLeg"]; pen, paper = r.choice(J, 2, replace=False)
    ax = [(0, 1), (1, 2), (0, 2)][r.integers(3)]; sup = r.choice(["suitcase", "page", "solid", "suitcase to page"]); w = int(r.choice([1100, 1600, 2400]))
    T = lambda: unit(one("tool", "r1-seed01"), n)
    D = S if sup == "suitcase" else T() if sup == "page" else unit(chain(logged("edge", "a-solids-3")[0]), n) if sup == "solid" else lay(np.where((r.random(n) < np.clip(np.linspace(-.3, 1.3, n), 0, 1))[:, None], steps(T()), steps(S)), S[0])
    q = borrow(unit(clip3(who, a, b, pen, paper)[:, list(ax)], n), D, w); s = rs(fit([rs(thin(q), .35)], (0, 0, 210, 210))[0], .3)
    sp = r.uniform(.2, 1.8, 2); sp[r.integers(2)] *= r.choice([0, 1]); dep = r.uniform(.5, 1.5, 2) * r.choice([-1, 0, 1], 2); dep = dep if np.abs(dep).max() else np.array([0, 1.]); o = []; W_ = []
    for p in parts(s, 1., seed):
        if len(p) < 5: continue
        L = np.hypot(*steps(p).T).sum(); K = int(np.clip(L / 10, 3, 30)); z = egg_loft(p + (p.mean(0) - s.mean(0)) * sp, K, dep, .7); o += z; W_ += [.45] + [.18] * K
    A = np.ptp(np.vstack(o), axis=0); size = Q if .75 < A[0] / A[1] < 1.33 else H if A[0] > A[1] else V
    out(f"run-{seed:02d}", o, size, w=W_, seed=seed, params=dict(who=who, frames=[a, b], pen=pen, paper=paper, axes=ax, supply=sup, stretch=w, spread=sp.tolist(), depth=dep.tolist()))
if __name__ == "__main__":
    for k in sys.argv[1:]: run(int(k))
