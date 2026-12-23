from r17_free_p3 import *
up = limb([(-60, -170), (40, -50), (170, 60), (290, 142)], ([0, .4, .8, 1], [80, 90, 108, 74])); dn = limb([(520, 640), (488, 480), (452, 350), (372, 236)], ([0, .5, .85, 1], [11, 13, 21, 15]))
print("gap", up.distance(dn)); g = shapely.box(-60, 40, 680, 350); pk = Path(SC + "p4.pkl")
if pk.exists() and "new" not in sys.argv: B = pickle.loads(pk.read_bytes())
else: B = pressed(g, [(up, [(-120, -260), (0, 0)]), (dn, [(120, 260), (20, 60), (0, 0)])], lambda R: (R[:, 0] < -54) | (R[:, 0] > 674), h=4.6, steps=20, la=.6); pk.write_bytes(pickle.dumps(B))
rng = np.random.default_rng(3); v = np.arange(41., 349.4, 1.72); u = (v - 40) / 310; A0 = 30 + 95 * (1 - ease(u * 1.15)) + 26 * np.sin(u * 5.); B0 = 566 - 150 * ease((u - .35) / .65) - 30 * np.sin(u * 4) ** 2
S = [dict(p=A([(a + rng.exponential(17), y), (b - rng.exponential(24), y)]), w=.5, c=["#F3A0B0", "#86C2DD"][i % 2]) for i, (y, a, b) in enumerate(zip(v, A0, B0))]
S = relieve(B.carry(S, 2.5)); P = np.vstack([q["p"] for q in S]); lo, hi = P.min(0), P.max(0); print(lo, hi)
mv = A([0, max(-lo[1] + 14, min(0, 402 - hi[1]))]) + A([max(0, 14 - lo[0]) - max(0, hi[0] - 580), 0]); S = [{**q, "p": q["p"] + mv} for q in S]
if "save" in sys.argv: save("a03-pressed", crop(S, (12, 12, 570, 396)), "two pale pens side by side in something soft; the dark is only where two undrawn weights press the rows onto each other", T)
else: print(show("p4", crop(S, (12, 12, 570, 396)), T, boxes=[(330 + mv[0], 190 + mv[1], 90, 80), (400, 270, 90, 80)]))
