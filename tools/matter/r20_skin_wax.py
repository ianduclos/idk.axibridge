"c01: r18 a03 exactly as it was, minus the cracks. Every other mark is the same mark."
import json
import r18_skin_wax as W
from r19_skin_base import *
T20 = "r20-skin"
def c1():
    old = W.shatter; W.shatter = lambda *a, **k: []
    try: return W.w5()
    finally: W.shatter = old
if __name__ == "__main__":
    S, z, b = c1(); a = json.loads((L8.OUT / "r18-skin/all/a03-waxed-and-bent-once.json").read_text()); key = lambda s: (s["c"].upper(), float(s["w"]), tuple(np.round(np.asarray(s["p"]), 2).ravel().tolist())); A3 = [key(s) for s in a["strokes"]]; mine = {key(s) for s in L8.check(S, z)[0]}; print("a03", len(A3), "c01", len(mine), "marks not in a03", len(mine - set(A3)), "| a03 hours", a["report"]["hours"], a["report"]["lifts"])
    if len(sys.argv) > 1 and sys.argv[1] == "save": L8.save("c01-waxed-never-bent", S, "a03 as it was, clean edges and colours, without the cracks.", T20, z, dict(made_by="r20_skin_wax.py c1"))
    else: print(show("c1", S, T20, z, [(x, y, 60, 45) for x, y in b]))
