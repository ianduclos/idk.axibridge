"""Paper versions: the same strokes, cut at the sheet and never more than five passes on one spot (the pen lifts there). python r13_marden_8.py n03 ..."""
import json
from r13_marden_lib import *
if __name__ == "__main__":
    for n in sys.argv[1:]:
        f = next(p for p in sorted((OUT / ME / "all").glob(n + "*.json")) if "for-paper" not in p.stem); d = json.loads(f.read_text()); W, H = [int(v) for v in d["size"]]; s = [dict(p=res(A(q["p"], float), .35), w=q["w"], c=q["c"]) for q in d["strokes"] if len(q["p"]) > 1]
        s = keep(s, lambda p: (p[:, 0] >= 0) & (p[:, 0] <= W) & (p[:, 1] >= 0) & (p[:, 1] <= H), .5); s = limit(s, W, H, 5); print(passes(s, W, H)); out(f.stem + "-for-paper", s, (W, H), d["params"]["why"] + " Cut at the sheet, five passes at most.", True)
