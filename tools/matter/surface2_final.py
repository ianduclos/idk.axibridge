"""lay logged sheets side by side, unpicked; copy the finals"""
import json, shutil, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from ink import save, sheet
D = Path(__file__).resolve().parents[2] / ".local/matter/out/surface2"
def lay(names, out, cols=4, note=None):
    o = []; ch = 72 if cols == 4 else 96
    for i, n in enumerate(names):
        j = json.loads((D / f"all/{n}.json").read_text()); W, H = j["size"]; k = min(92 / W, (ch - 8) / H); c = np.array([4 + 100 * (i % cols) + (92 - W * k) / 2, 4 + ch * (i // cols) + (ch - 8 - H * k) / 2])
        o += [{"p": np.array(q["p"]) * k + c, "w": max(q["w"] * k * 1.1, .06), "c": q["c"]} for q in j["strokes"]]; o.append({"p": np.array([[0, 0], [W, 0], [W, H], [0, H], [0, 0]]) * k + c, "w": .1, "c": "#B7B5AC"})
    return save("surface2", out, o, (100 * cols, ch * -(-len(names) // cols)), None, {"sheets": list(names)}, px=3600)
FINAL = ["o-run-1015", "o-run-1006", "o-all-c", "o-17-c", "o-run-1010", "o-run-1021", "o-run-1008", "o-run-1005", "f-9-reach-a", "f-7-badly-12rows-c"]
if __name__ == "__main__":
    f = D / "final"; f.mkdir(exist_ok=True)
    for i, n in enumerate(FINAL): shutil.copy(D / f"all/{n}.jpg", f / f"surface2-{i + 1:02d}.jpg")
    shutil.copy(lay([f"o-last-{s}" for s in range(1101, 1113)], "o-last-run"), f / "surface2-run.jpg")
    shutil.copy(lay(["f-in-folded-s2003", "f-in-tied-s3005", "o-run-1015"], "o-old-and-new", 3), f / "surface2-old-and-new.jpg")
    print(len(sheet("surface2")), len(list((D / "all").glob("*.jpg"))), sorted(p.name for p in f.iterdir()))
