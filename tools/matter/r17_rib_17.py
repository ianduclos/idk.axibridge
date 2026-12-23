"""The drum is still there. It has worn the block, it turns, and it carries the block's colour round its rim until it is clean again."""
from r17_rib_grow import *
from r17_rib_ground import ground
from shapely import affinity
SEED, ANG, SZ, ZOOM, PUT = 117, 225, (420, 594), 1.02, (150, 292)
def place(plain=False):
    g, I = ground(SEED, True); ce = A(g.centroid.coords[0]); w = np.radians(ANG); M = A([[np.cos(w), np.sin(w)], [-np.sin(w), np.cos(w)]]); rot = lambda q: (A(q) - ce) @ M
    b = rot(shapely.get_coordinates(g.exterior)); k = ZOOM * 594 / np.ptp(b[:, 1]); mid = (b.min(0) + b.max(0)) / 2; at = lambda q: (rot(q) - mid) * k + PUT
    return shapely.Polygon(at(shapely.get_coordinates(g.exterior))).buffer(0), at([I["drum"][0]])[0], I["drum"][1] * k, at([I["knot"][0]])[0], at(I["burr"]), at(I["chatter"]), at([I["straight"][0]])[0], I["straight"][1] @ M, k
if __name__ == "__main__" and sys.argv[1] == "plain":
    from PIL import Image, ImageDraw
    Z = Image.new("RGB", (6 * 220, 2 * 307), "#888")
    for i, (SEED, ANG, ZOOM, PUT) in enumerate([(117, 225, 1.02, (150, 292)), (117, 200, 1.15, (120, 250)), (101, 180, 1.2, (150, 300)), (125, 60, 1.1, (150, 300)), (124, 270, 1.05, (150, 300)), (105, 250, 1.1, (150, 280)), (122, 200, 1.1, (170, 330)), (113, 230, 1.1, (150, 300)), (106, 60, 1.1, (150, 280)), (127, 0, 1.1, (150, 300)), (108, 90, 1.2, (140, 300)), (112, 180, 1.2, (150, 280))]):
        g, m, R, *_ = place(); im = Image.new("RGB", (210, 297), "#FFFCF0"); D = ImageDraw.Draw(im); D.ellipse([*((m - R) / 2), *((m + R) / 2)], fill="#A9BEC6"); D.polygon([tuple(q / 2) for q in shapely.get_coordinates(g.exterior)], fill="#6B2A22"); D.text((4, 4), f"{SEED} {ANG}", fill="#000"); Z.paste(im, (i % 6 * 220 + 5, i // 6 * 307 + 5))
    Z.save(L.OUT / T / "work/drum-plain.png")
if __name__ == "__main__" and sys.argv[1] != "plain":
    SEED, ANG, ZOOM, PUT = 113, 230, 1.1, (150, 300); g, m, R, knot, burr, chat, q0, n0, k = place(); G = Field(SZ, seed=2); e_ = (m - knot) / np.hypot(*(m - knot)); f_ = A([-e_[1], e_[0]]); g = g.difference(shapely.Point(*knot).buffer(15)).union(shapely.Polygon([knot - e_ * 34 + f_ * 15, knot + e_ * 9 + f_ * 12, knot + e_ * 15 + f_ * 1, knot + e_ * 8 - f_ * 7, knot - e_ * 34 - f_ * 17])).buffer(0); g = max(shapely.get_parts(g), key=lambda q: q.area); D = G.mask(g); rad = np.hypot(G.x - m[0], G.y - m[1]); dr = rad - R; ang = np.arctan2(G.y - m[1], G.x - m[0]); round_ = np.arctan2(G.x - m[0], -(G.y - m[1]))
    ds = -((G.x - q0[0]) * n0[0] + (G.y - q0[1]) * n0[1]); tree = cKDTree(burr); tb, ib = tree.query(np.c_[G.x.ravel(), G.y.ravel()], distance_upper_bound=26); tb = np.minimum(tb, 99).reshape(G.n); ib = np.minimum(ib, len(burr) - 1).reshape(G.n); bd = np.arctan2(*np.gradient(burr, axis=0).T[::-1])
    v, a, sq = kneaded(G, 1.2, 15, [(230, 44), (110, 28), (50, 8)]); a = turn(a, round_, np.clip(1.2 * np.exp(-np.maximum(dr, 0) / 30.), 0, 1)); a = np.where(tb < 24, turn(a, bd[ib], ease(1.4 - tb / 16)), a)
    ridge = .7 * (lambda f: np.where(f < .8, (f / .8) ** 1.5, 1 - np.clip(f - .8, 0, 1) / .2))((v / 7. + .5 * G.smooth(60, 4)) % 1) + .3 * (.5 + .4 * G.smooth(1.5, 6))
    raw = np.clip(np.minimum(ds, dr) / 70, 0, 1); edge = D + raw * (3.2 * G.smooth(3.2, 51) + 5. * G.smooth(16, 52)); block = ease(np.clip((edge + .4) / (.8 + 9 * raw), 0, 1)); rim = np.exp(-np.maximum(dr, 0) / 30.)
    wear = np.clip(.40 + .26 * G.smooth(130, 21) + .16 * G.smooth(30, 22) + .7 * rim * (.8 + .5 * G.smooth(34, 23)), .02, 1.4); hk = (G.x - knot[0]) * e_[0] + (G.y - knot[1]) * e_[1]; hf = (G.x - knot[0]) * f_[0] + (G.y - knot[1]) * f_[1]; hard = np.clip(1.5 - np.maximum(np.abs(hk + 5) / 20, np.abs(hf - 1) / 10) + .25 * G.smooth(6, 71), 0, 1)
    T_ = 1.28 - wear * (.42 + 1.1 * ridge) + .14 * (.5 * G.smooth(7, 23) + .35 * G.smooth(2.6, 24)); T_ = np.maximum(T_, np.maximum(1.25 * ease(1.4 * hard), 1.05 * ease(1.5 - tb / 11)))
    a = turn(a, np.arctan2(e_[1], e_[0]) + .25, ease(1.4 * hard))
    coat = lambda level, soft, seed, amp: np.clip((T_ - level + amp * G.smooth(130, seed)) / soft, 0, 1) * block
    cold = ease(.42 + .55 * G.smooth(150, 41) + .2 * G.smooth(24, 42))
    # the drum: it turns from the bites to the burr. What it takes on grows along the contact and wears off after it
    t0, t1 = (np.arctan2(*(p - m)[::-1]) for p in (chat[0], burr[0])); turnd = np.sign((t1 - t0 + np.pi) % (2 * np.pi) - np.pi); on = np.abs((t1 - t0 + np.pi) % (2 * np.pi) - np.pi) + .35; th = ((ang - t0) * turnd + .35) % (2 * np.pi)
    load = np.where(th < on, (th / on) ** .8, np.exp(-(th - on) / 1.5)); r_ = np.random.default_rng(3); u = np.arange(0, 700, .3); streak = gaussian_filter1d(r_.normal(size=len(u)), 3); streak = streak / streak.std() * .6 + gaussian_filter1d(r_.normal(size=len(u)), 22) * 6; st = np.interp(rad, u, streak)
    disc = (dr < -.6) & (D < -.4); depth = -dr; clean = np.where(disc, 1., 0.) * np.clip(1.15 - depth / 210 + .12 * G.smooth(60, 81), 0, 1)
    groove = np.abs(rad - np.hypot(*(knot - m)) - .5) < 2.2 + .8 * G.smooth(30, 83); clean = np.where(groove, clean * .06, clean)
    dirt = lambda reach, seed: np.clip(load * np.exp(-np.maximum(depth, 0) / (reach * np.clip(.8 + .25 * G.smooth(40, seed), .3, 2))) * (1.15 + .75 * st) - .10, 0, 1) * (clean > .1) * (disc)
    wob = round_ + .03 * G.smooth(20, 85)
    S  = grow(G, .56 * coat(.02, .12, 31, .08), a + .10, 1.5, "#DDA94F", 1, (10, 70), 3.) + grow(G, .50 * dirt(105, 91), wob, 1.5, "#DDA94F", 11, (20, 110), 5.)
    S += grow(G, .56 * coat(.26, .22, 32, .16) * (1 - .8 * cold), a - .20, .7, "#B04A35", 2, (7, 46), 2.6) + grow(G, .62 * dirt(66, 92), wob + .05, .7, "#B04A35", 12, (14, 90), 4.)
    S += grow(G, .50 * coat(.38, .26, 33, .2) * (.14 + .86 * cold), a + .28, .7, "#5A4A7A", 3, (6, 40), 2.6) + grow(G, .58 * dirt(40, 93), wob - .05, .7, "#5A4A7A", 13, (12, 80), 3.5)
    S += grow(G, .36 * coat(.92, .40, 34, .14), a - .05, .5, "#1D1E30", 4, (5, 34), 2.2)
    S += grow(G, .50 * clean * (.62 + .3 * G.smooth(90, 86) + .12 * st), wob, 1.5, "#A9C2CC", 5, (30, 160), 8.) + grow(G, .30 * clean * np.clip(.55 + .8 * st + .4 * G.smooth(70, 87), 0, 1), wob, .5, "#4F7387", 6, (16, 120), 5.)
    S = L.crop(S, (9, 9, 402, 576))
    if sys.argv[1] == "save": L.save("t03-what-the-drum-took", S, "The drum that wore the block is on the sheet too; it turns and carries the block's colour round its rim until it is clean.", T, SZ)
    else: show(sys.argv[1], S, T, SZ); close(sys.argv[1], S, [tuple(np.clip(q - [30, 22], 10, [350, 530])) for q in (chat[60], knot, burr[10])], SZ)
