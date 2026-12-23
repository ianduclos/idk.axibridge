from r17_free_soft import *
import time
T = "r17-free"
ax = silk(A([(95, 330), (150, 210), (270, 235), (380, 235), (440, 120), (500, 70)], float), 38)
s = along(ax) / along(ax)[-1]
r = np.interp(s, [0, .08, .25, .5, .7, .88, 1], [22, 40, 62, 66, 58, 44, 24]); r = gaussian_filter1d(r, 40)
g = body(ax, r); g = max(shapely.get_parts(g), key=lambda q: q.area) if g.geom_type != "Polygon" else g; g = shapely.Polygon(g.exterior).simplify(.2)
t0 = time.time(); B = Soft(g, 3.); print(len(B.R), len(B.T))
n = np.c_[-np.gradient(ax[:, 1]), np.gradient(ax[:, 0])]; n /= np.hypot(*n.T)[:, None]
def at(u, side, k=1.): i = int(u * (len(ax) - 1)); return B.nearest(ax[i] + n[i] * r[i] * side)
P = [(at(.30, 1), at(.20, -1), 34.), (at(.44, 1), at(.47, -1), 12.), (at(.80, 1), at(.73, -1), 40.)]
B.solve(cinch(P), steps=6, it=300); print("t", time.time() - t0)
# lines printed along the body
S = []
for k in np.arange(-70, 70, 1.15): S.append(dict(p=ax + n * k, w=.3, c="#1A1A1A"))
S = inside(S, g.buffer(-.5)); S = B.carry(S)
for a, b, l in P: S.append(dict(p=A([B.X[a], B.X[b]]), w=1., c="#D0301E"))
print(show("q01", S, T, boxes=[(230, 170, 70, 60), (90, 210, 70, 60)]))
