from r17_free_q04c import *
B = pickle.loads(Path(SC + "q04b.pkl").read_bytes()); rng = np.random.default_rng(5)
S = B.carry(endings(B, printed(300, .98, .4, "#17150F"), rng, -.8, .3, side=lambda p: np.clip((150 - p[:, 0]) / 160, 0, 1.5) * .5, wild=.75), 4.)
S = fitin(S, np.radians(25), 1, (22, 26, 546, 372))
if "save" in sys.argv: save("a01-wrung", S, "one cloth pushed twice, from two sides; ink stays only where it is strained", T)
else: print(show("q04d", S, T, boxes=[(280, 60, 100, 90), (90, 250, 90, 90)]))
