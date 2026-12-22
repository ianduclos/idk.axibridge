"""Measure every round 1 sheet -> .local/matter/out/vectors/round1.json"""
import json, sys, time
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from vectors import describe
from ink import ROOT
out = {}; t0 = time.time()
for t in ["almost", "edge", "errand", "fold", "rope", "tool", "wild"]:
    for f in sorted((ROOT / t / "all").glob("*.json")):
        d = json.loads(f.read_text()); a = time.time(); out[f"{t}/{f.stem}"] = describe(d["strokes"], d["size"])
        if time.time() - a > 1.5: print("slow", t, f.stem, round(time.time() - a, 1))
(ROOT / "vectors").mkdir(exist_ok=True); (ROOT / "vectors/round1.json").write_text(json.dumps(out)); print(len(out), round(time.time() - t0, 1), "s")
