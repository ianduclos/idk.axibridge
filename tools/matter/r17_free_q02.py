from r17_free_soft import *
T = "r17-free"; rng = np.random.default_rng(4)
t = np.linspace(0, 2 * np.pi, 400, endpoint=False); c, s_ = np.cos(t), np.sin(t)
g = shapely.Polygon(np.c_[300 + 330 * np.sign(c) * abs(c) ** .9, 210 + 165 * np.sign(s_) * abs(s_) ** .8 + 26 * c]).buffer(0)
B = Soft(g, 4.); R = A(g.exterior.coords); near = lambda x, y: R[np.argmin(np.hypot(*(R - A([x, y])).T))]
f = noose(B, [(near(430, 0), near(350, 420), 26.)], wide=8); B.solve(f, steps=8, it=350, la=20); a, b = f.ends(B.X)[0]; print(a, b)
e = np.log10(strain(B) + 1e-4); print(np.percentile(e, [5, 25, 50, 75, 95]))
from scipy.spatial import cKDTree
from scipy.interpolate import LinearNDInterpolator
fe = LinearTriInterpolator(Triangulation(*B.R.T, B.T), e)
S = []; ang = .16
for q in inside(rows((-60, -60, 720, 540), 1.12, .5, "#17150F", ang), g.buffer(-.3)):
    p = res(q["p"], 1.); v = np.ma.filled(fe(*p.T), -4); o = rng.normal(0, .22)
    k = gaussian_filter1d(np.clip((v + 1.05 + o) / 1.5, 0, 1), 6); 
    for z in thin(p, k, rng, .5): S.append({**q, "p": z})
S = B.carry([z for z in S if along(z["p"])[-1] > .1])
mv = A([345, 200]) - (a + b) / 2
for q in S: q["p"] = q["p"] + mv
a, b = a + mv, b + mv
S = crop(S, (14, 14, 566, 392))
print(show("q02", S, T, boxes=[(a[0] - 40, a[1] - 40, 80, 70), (90, 120, 80, 70)]))
