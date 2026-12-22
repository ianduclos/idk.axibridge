"Known cases for the instruments."
from r13_stats_lib import *
r = np.random.default_rng(0)
s = r.integers(0, 6, 4000)
for k in (2, 3, 4, 5):
    o = euler_shuffle(s, k, 3); print("euler k", k, "k-counts equal", kcount(s, k) == kcount(s[o], k), "| k+1 equal", kcount(s, k + 1) == kcount(s[o], k + 1), "| a permutation", sorted(o) == list(range(len(s))), "| moved", round((o != np.arange(len(s))).mean(), 2))
m = [np.cumsum(r.normal(size=(60, 2)), 0)]; m[0] = np.round(m[0] - m[0].mean(0)) ; B = np.round(r.uniform(150, 350, (9, 2)))
a, b = same_echo(m, B); b = [q - np.round(2 * B.mean(0)) + 2 * B.mean(0) * 0 + np.round(2 * B.mean(0)) for q in b]
ea, eb = echo(a, 500, 500, 1), echo([np.round(q - (2 * B.mean(0)) + np.round(2 * B.mean(0))) for q in b], 500, 500, 1)
c = [q[:, ::1] * [1, 1] + r.integers(-60, 60, 2) for q in a]; ec = echo(c, 500, 500, 1)
print("echo difference A*B vs A*-B", np.abs(ea - eb).sum() / ea.sum(), "| vs same marks scattered", np.abs(ea - ec).sum() / ea.sum())
