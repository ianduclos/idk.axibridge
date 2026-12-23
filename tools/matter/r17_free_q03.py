from r17_free_soft import *
T = "r17-free"; rng = np.random.default_rng(4)
# the soft thing is a slab whose upper edge crosses the sheet; its own edge is a slow curve
x = np.linspace(-160, 760, 500); y = 95 + 26 * np.sin(x / 190.) + .06 * x
g = shapely.Polygon(np.r_[np.c_[x, y], [(760, 640), (-160, 640)]]); B = Soft(g, 5.); print(len(B.R))
at = A([250., np.interp(250, x, y)]); P = silk(A([at, at + (10, 110), at + (75, 190), at + (165, 175)]), 25)
P = np.vstack([at, P])
hold = (B.R[:, 1] > 625) | (B.R[:, 0] < -150) | (B.R[:, 0] > 750)
B.solve(push(B, at, P, 10., hold), steps=14, it=260, la=14)
S = inside(rows((-150, 40, 900, 560), 1.12, .5, "#17150F", .07), g.buffer(-.3))
S = B.carry(inked(B, S, -1.2, .35, rng, .5))
S = crop(S, (14, 14, 566, 392))
print(show("q03", S, T, boxes=[(270, 150, 90, 80), (90, 60, 80, 70)]))
