"""lay consecutive logged seeds on one sheet, unpicked; copy the finals"""
import json, shutil
from xray_core import *
ALL = Path(__file__).resolve().parents[2] / ".local/matter/out/xray"
def run(tag, name, seeds):
    o = []
    for i, s in enumerate(seeds):
        j = json.loads((ALL / f"all/{tag}-{s}.json").read_text()); W, H = j["size"]; k = 92 / max(W, H); c = np.array([4 + 100 * (i % 4) + (92 - W * k) / 2, 4 + 100 * (i // 4) + (92 - H * k) / 2])
        o += [{"p": np.array(q["p"]) * k + c, "w": max(q["w"] * k * 1.25, .08), "c": q["c"]} for q in j["strokes"]]; o.append({"p": np.array([[0, 0], [W, 0], [W, H], [0, H], [0, 0]]) * k + c, "w": .1, "c": "#B7B5AC"})
    return save("xray", name, o, (400, 300), None, {"seeds": list(seeds), "tag": tag}, px=3200)
F = ["genb-3", "cutb-105", "f07", "fills-21", "e05", "f04", "cutb-102", "d04"]
if __name__ == "__main__":
    d = ALL / "final"; d.mkdir(exist_ok=True)
    for i, f in enumerate(F): shutil.copy(ALL / f"all/{f}.jpg", d / f"xray-{i + 1}.jpg")
    shutil.copy(run("genb", "run-slit", range(101, 113)), d / "xray-run.jpg"); shutil.copy(run("cutb", "run-cut", range(101, 113)), d / "xray-run-cut.jpg")
    print(sheet("xray"), len(list((ALL / "all").glob("*.jpg"))))
