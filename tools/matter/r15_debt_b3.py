"""b, Q3: video. A frame is a line; the next line is the line just DRAWN, cut into blocks, each moved up or down as one piece, and only when it has gone wrong by more than `tol`."""
from r15_debt_bits import *
from between_f import weather, old, melt
def b3(tol=3., block=24., pitch=1.8, size=L.A2, box=(34, 40, 526, 340), push=70., w=.5, c="#100F0F", seed=5):
    x = np.arange(box[0], box[0] + box[2] + .01, .4); n = int(box[3] / pitch); W, H = size
    f = lambda p: push * (np.exp(-(((p[:, 0] - 230) / 95) ** 2 + ((p[:, 1] - 190) / 70) ** 2)) - .75 * np.exp(-(((p[:, 0] - 400) / 60) ** 2 + ((p[:, 1] - 260) / 85) ** 2)))
    T_ = [box[1] + j * pitch + f(np.stack([x, np.full(len(x), box[1] + j * pitch)], 1)) for j in range(n)]
    m = int(block / .4); edges = list(range(0, len(x), m)); D = T_[0].copy(); S = []; keys = 0
    for j in range(n):
        want = T_[j]
        for a in edges:
            s = slice(a, min(a + m, len(x))); d = want[s] - (D[s] + pitch if j else D[s]); D[s] = D[s] + (pitch if j else 0)
            if abs(d).max() > tol: D[s] += np.round(d.mean() / tol) * tol
        for a in edges:
            s = slice(a, min(a + m + 1, len(x))) ; q = np.stack([x[a:min(a + m, len(x))], D[a:min(a + m, len(x))]], 1); q = q[(q[:, 1] > 12) & (q[:, 1] < H - 12)]
            if len(q) > 1: S.append(dict(p=q, w=w, c=c))
    out = []  # joined where neighbours still meet
    for s in S:
        if out and abs(out[-1]["p"][-1] - s["p"][0]).max() < .5: out[-1]["p"] = np.vstack([out[-1]["p"], s["p"]])
        else: out.append(dict(s))
    return [dict(s, p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(s["p"]), .01))) for s in out]
if __name__ == "__main__": show("b3", b3(), boxes=[(170, 130, 120, 85), (360, 250, 120, 85)])
