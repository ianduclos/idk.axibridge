from r17_free_soft import *
T = "r17-free"
ax = silk(A([(70, 300), (140, 215), (260, 200), (390, 215), (480, 190), (530, 120)], float), 40); s = along(ax) / along(ax)[-1]
r = np.interp(s, [0, .06, .2, .45, .62, .8, .95, 1], [40, 70, 118, 112, 92, 84, 60, 40]); r = gaussian_filter1d(r, 50)
g = body(ax, r); g = shapely.Polygon(max(shapely.get_parts(g), key=lambda q: q.area).exterior).simplify(.2); print(g.bounds)
B = Soft(g, 3.5)
# one thread, not square to the body
pa, pb = A([395., 60.]), A([330., 340.]); R = A(g.exterior.coords); pa, pb = R[np.argmin(np.hypot(*(R - pa).T))], R[np.argmin(np.hypot(*(R - pb).T))]
f = noose(B, [(pa, pb, 22.)], wide=7); B.solve(f, steps=8, it=350, la=20)
a, b = f.ends(B.X)[0]; print(a, b, B.outline().bounds)
np.savez("/private/tmp/claude-501/s/843255232581/scratchpad/q01b.npz", X=B.X, a=a, b=b)
S = inside(rows((0, 0, 594, 420), 1.25, .5, "#17150F", .22), g.buffer(-.3)); S = B.carry(S)
o = B.outline(); c = shapely.centroid(o); mv = A([297 - (o.bounds[0] + o.bounds[2]) / 2, 210 - (o.bounds[1] + o.bounds[3]) / 2]); 
for q in S: q["p"] = q["p"] + mv
a, b = a + mv, b + mv; d = (a - b) / np.hypot(*(a - b))
S.append(line(A([a + d * 40, b - d * 40]), 1.5, "#C8321E"))
S = crop(S, (11, 11, 572, 398))
print(show("q01b", S, T, boxes=[(a[0] - 35, a[1] - 20, 70, 60)]))
