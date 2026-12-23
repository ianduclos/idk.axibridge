"Corrected twins of two saved sheets: d03b (the spot with too many passes thinned), d05b (the same marks upside down)."
from r21_skin_bath import *
import json, real_pen as RP
def load(n): d = json.loads((L8.OUT / T21 / "all" / f"{n}.json").read_text()); return [dict(p=A(s["p"], float), w=s["w"], c=s["c"]) for s in d["strokes"]], tuple(d["size"])
def thin(S, size, most=8):
    "By the report's own count (which sees a mark crossing itself): the shortest mark on the worst spot goes, until no spot has more than `most`."
    S = list(S); gone = 0
    while True:
        tot = sum(RP.passes(S, size, 5., blot=0.).values()); j, i = np.unravel_index(int(np.argmax(tot)), tot.shape)
        if tot.max() <= most or gone > 60: print("marks taken out", gone, "most", tot.max()); return S
        c = shapely.Point((i + .5) / 5., (j + .5) / 5.); near = [k for k, q in enumerate(S) if shapely.LineString(q["p"]).distance(c) <= q["w"] / 2 + .15]; print("spot", round(c.x, 1), round(c.y, 1), "passes", tot.max(), "marks", len(near)); S.pop(min(near, key=lambda k: along(S[k]["p"])[-1])); gone += 1
def d3b(): S, z = load("d03-most-of-it-bare"); return thin(S, z), z, ((130, 60), (250, 140))
def d5b(): S, z = load("d05-a-lobe-cut-straight"); return [{**s, "p": A(z) - s["p"]} for s in S], z, ((120, 130), (230, 230))
if __name__ == "__main__":
    for n in sys.argv[2:]:
        S, z, b = globals()[n](); L8.check(S, z)
        if sys.argv[1] == "save": L8.save(dict(d3b="d03b-most-of-it-bare", d5b="d05b-a-lobe-cut-straight")[n], S, dict(d3b="d03 with a few short marks less where too many passes met.", d5b="d05 upside down; upright it could be read as a figure.")[n], T21, z, dict(made_by=f"r21_skin_twin.py {n}"))
        else: show(n, S, T21, z, [(x, y, 60, 45) for x, y in b])
