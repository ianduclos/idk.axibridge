"""A ground block. The drum has taken the paint off along its arc, the knot kept its own, the burr holds what was pushed out; the shoulder was never touched and still has its fur."""
from r17_rib_grow import *
from r17_rib_ground import ground
from shapely import affinity
SEED, ANG, SZ = 129, 225, (420, 594); G = Field(SZ, seed=2); g, I = ground(SEED, True); ce = A(g.centroid.coords[0]); w = np.radians(ANG); M = A([[np.cos(w), np.sin(w)], [-np.sin(w), np.cos(w)]]); rot = lambda q: (A(q) - ce) @ M
b = rot(shapely.get_coordinates(g.exterior)); k = 1.16 * min(420 / np.ptp(b[:, 0]), 594 / np.ptp(b[:, 1])); mid = (b.min(0) + b.max(0)) / 2; at = lambda q: (rot(q) - mid) * k + [212, 300]
g = shapely.Polygon(at(shapely.get_coordinates(g.exterior))).buffer(0); m, R = at([I["drum"][0]])[0], I["drum"][1] * k; knot, kr = at([I["knot"][0]])[0], I["knot"][1] * k; burr = at(I["burr"]); chat = at(I["chatter"]); q0 = at([I["straight"][0]])[0]; n0 = I["straight"][1] @ M
u_ = A([np.cos(np.arctan2(*(knot - m)[::-1]) - .55), np.sin(np.arctan2(*(knot - m)[::-1]) - .55)]); w_ = A([-u_[1], u_[0]]); g = g.difference(shapely.Point(*knot).buffer(kr + 2)).union(shapely.Polygon([knot + u_ * 30 + w_ * 7, knot - u_ * 15 + w_ * 4.5, knot - u_ * 19 - w_ * 1, knot - u_ * 6 - w_ * 6, knot + u_ * 30 - w_ * 8])).buffer(0); g = max(shapely.get_parts(g), key=lambda q: q.area)
D = G.mask(g); dr = np.hypot(G.x - m[0], G.y - m[1]) - R; ds = -((G.x - q0[0]) * n0[0] + (G.y - q0[1]) * n0[1]); dk = np.hypot(G.x - knot[0], G.y - knot[1]) - kr; tb, ib = cKDTree(burr).query(np.c_[G.x.ravel()[::1], G.y.ravel()], distance_upper_bound=26); tb = tb.reshape(G.n); ib = np.minimum(ib, len(burr) - 1).reshape(G.n); bd = np.arctan2(*np.gradient(burr, axis=0).T[::-1])
v, a, sq = kneaded(G, .5, 5, [(230, 44), (110, 28), (50, 8)])
drag = np.exp(-np.maximum(dr, 0) / 42.); a = turn(a, np.arctan2(G.x - m[0], -(G.y - m[1])), np.clip(1.25 * drag, 0, 1)); a = np.where(tb < 24, turn(a, bd[ib], ease(1.4 - tb / 16)), a)
tc, ic = cKDTree(chat[60:]).query(np.c_[G.x.ravel(), G.y.ravel()], distance_upper_bound=70); tc = np.minimum(tc, 99).reshape(G.n); ic = np.minimum(ic, len(chat) - 61).reshape(G.n); hop = np.clip(1.5 - tc / 26, 0, 1); a = turn(a, np.arctan2(G.y - m[1], G.x - m[0]) + .5, .92 * hop); sc = ic * .5 * k; beat = (np.log1p(np.maximum(0, sc.max() - sc + 12) / 9) * 9.5) % 1       # the tool hops: marks across the arc, quicker towards the knot
th_ = np.arctan2(knot[1] - m[1], knot[0] - m[0]); ku = (G.x - knot[0]) * np.cos(th_ - .55) + (G.y - knot[1]) * np.sin(th_ - .55); kv = -(G.x - knot[0]) * np.sin(th_ - .55) + (G.y - knot[1]) * np.cos(th_ - .55)
kn = np.clip(1.6 - np.maximum(np.abs(ku + 4) / 21, np.abs(kv + .22 * ku) / 7.5) + .12 * G.smooth(6, 71), 0, 1); a = turn(a, th_ - .55, ease(1.5 * kn))                       # a splinter of harder stuff, its grain lies across
f = (v / 7. + .5 * G.smooth(60, 4)) % 1; ring = np.where(f < .8, (f / .8) ** 1.5, 1 - np.clip(f - .8, 0, 1) / .2); ridge = .7 * ring + .3 * (.5 + .4 * G.smooth(1.5, 6))
raw = np.clip(np.minimum(ds, dr) / 70, 0, 1)                                        # 1 on the shoulder nobody ground
edge = D + raw * (3.2 * G.smooth(3.2, 51) + 5. * G.smooth(16, 52)); inside = ease(np.clip((edge + .4) / (.8 + 9 * raw), 0, 1))
wear = np.clip(.34 + .26 * G.smooth(120, 21) + .16 * G.smooth(30, 22) + (1 - hop) * (1.05 * np.exp(-np.maximum(dr, 0) / 34.) * (.85 + .3 * G.smooth(34, 23))), .02, 1.5)
T_ = 1.28 - wear * (.42 + 1.1 * ridge) + .14 * (.5 * G.smooth(7, 23) + .35 * G.smooth(2.6, 24)); T_ = T_ + hop * np.where(beat < .5, .5, -.75); T_ = np.maximum(T_, 1.3 * ease(1.3 * kn)); T_ = np.maximum(T_, 1.05 * ease(1.5 - tb / 11))
def coat(level, soft, seed, amp): return np.clip((T_ - level + amp * G.smooth(130, seed)) / soft, 0, 1) * inside
cold = ease(.46 + .5 * G.smooth(150, 41) + .2 * G.smooth(24, 42))
S  = grow(G, .60 * coat(.02, .12, 31, .08), a + .10, 1.5, "#E2B49A", 1, (10, 70), 3.)
S += grow(G, .58 * coat(.26, .22, 32, .16) * (1 - .8 * cold), a - .20, .7, "#A03E55", 2, (7, 46), 2.6)
S += grow(G, .54 * coat(.38, .26, 33, .2) * (.14 + .86 * cold), a + .28, .7, "#3C7468", 3, (6, 40), 2.6)
S += grow(G, (.20 + .34 * np.clip(kn + .8 * hop + .6 * ease(1.4 - tb / 9) + .7 * ease(.3 + .7 * G.smooth(60, 46)), 0, 1)) * coat(.92, .40, 34, .14), a - .05, .5, "#1D1E30", 4, (5, 34), 2.2)
s_ = along(burr); nb_ = np.gradient(burr, axis=0); nb_ /= np.hypot(*nb_.T)[:, None]; nb_ = np.c_[-nb_[:, 1], nb_[:, 0]]; rr = np.random.default_rng(9)
for c, w_, off, a0, a1 in (("#E2B49A", 1.5, .3, .34, .99), ("#A03E55", .7, -.8, .40, .90), ("#A03E55", .7, .9, .52, 1.), ("#3C7468", .7, .2, .46, .97), ("#1D1E30", .5, -.5, .38, .94), ("#1D1E30", .5, .7, .45, .80)):
    j = (s_ >= a0 * s_[-1]) & (s_ <= a1 * s_[-1]); S.append(line((burr + nb_ * (off * np.linspace(2.2, .3, len(burr)))[:, None])[j], w_, c))          # the thin end of the burr: a few long strokes, one per pen
S = L.crop(S, (9, 9, 402, 576))
if __name__ == "__main__":
    if sys.argv[1] == "save": L.save("t02-ground", S, "A block ground by tools that know nothing of each other.", T, SZ)
    else: show(sys.argv[1], S, T, SZ); close(sys.argv[1], S, [tuple(np.clip(knot - [30, 22], 10, [350, 530])), tuple(np.clip(burr[100] - [30, 22], 10, [350, 530])), (180, 430)], SZ)
