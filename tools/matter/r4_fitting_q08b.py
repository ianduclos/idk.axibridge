from r4_fitting_lib import *
d = pickle.load(open(W / "q08-4.pkl", "rb")); own = (d["kind"] == "cloth") & (d["grip"] > .4); P = d["path"]; e = [h for h in d["hist"] if abs(h[0] - .4) < .01][0][-1] - 1; far = np.linalg.norm(P[e][:, :2] - P[0][:, :2], axis=1); print("cloths whose own grip would hold at .4:", own.sum(), "of them moved >20 mm:", (far[own] > 20).sum())
save(T, "q08-list", pickle.load(open(W / "q08-4-o.pkl", "rb")), (768, 488), 4, dict(tilt=.4), px=3200)
