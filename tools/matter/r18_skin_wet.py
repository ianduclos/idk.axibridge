"a01 again without its one oversoaked spot: find where more than `lim` passes meet and leave out the shortest marks there until it's dry enough."
import json
import r14_lib as Q
from r18_skin_cut import *
def dry(S, size, lim=9, tries=12):
    for k in range(tries):
        t = sum(Q.RP.passes(S, size, 5., blot=0.).values()); j, i = np.unravel_index(int(t.argmax()), t.shape); p = A([i, j]) / 5; print(k, round(float(t.max()), 1), "at", p)
        if t.max() <= lim: return S
        pt = shapely.Point(p); hit = [n for n, q in enumerate(S) if shapely.LineString(q["p"]).distance(pt) < q["w"] / 2 + .25]; hit.sort(key=lambda n: along(S[n]["p"])[-1]); go_ = set(hit[:max(1, int(t.max() - lim))]); S = [q for n, q in enumerate(S) if n not in go_]
    return S
def kept(): d = json.loads((L8.OUT / "r18-skin" / "all" / "a01-cut-while-it-was-stretched.json").read_text()); return [dict(q, p=A(q["p"])) for q in d["strokes"]], tuple(d["size"])
def a01b(): S, z = kept(); n = len(S); S = dry(S, z); print("left out", n - len(S)); return S, z, []
