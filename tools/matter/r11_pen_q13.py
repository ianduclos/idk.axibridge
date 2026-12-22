"""The air of a drawing: only the pen-up journeys, colour by colour, in the order the machine would make them. The back of the embroidery."""
from r11_pen_lib import *
def air(strokes, least=0., only=None):
    "For each pen: straight lines from where it lifts to where it lands again."
    out = []
    for c in dict.fromkeys(s["c"] for s in strokes):
        if only and c not in only: continue
        q = [s["p"] for s in strokes if s["c"] == c]; out += [dict(p=A([a[-1], b[0]]), w=.5, c=c) for a, b in zip(q[:-1], q[1:]) if np.hypot(*(a[-1] - b[0])) > least]
    return out
if __name__ == "__main__":
    d = json.loads((OUT / T / "all" / f"{sys.argv[2]}.json").read_text()); S = [dict(p=A(s["p"], float), w=s["w"], c=s["c"]) for s in d["strokes"]]; W, H = d["size"]; s = air(S, float(sys.argv[3])); print(ink_time(s))
    for k in s: k["p"] = res(k["p"], 2.)
    draw(s, (W, H), 1500).save(WORK / "try-q13.jpg")
    if sys.argv[1] == "save": put("q13-the-air", s, (W, H), "only what the machine does in the air while it draws q07: every line runs from where a pen lifts to where it lands again")
