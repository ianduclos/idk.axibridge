"How many passes lie on one spot? Counted on 0.4 mm cells."
from r13_stats_lib import *
for f in sorted((OUT / T / "all").glob("*.json")):
    d = json.loads(f.read_text()); k = 2.5; a = np.zeros((int(d["size"][1] * k) + 2, int(d["size"][0] * k) + 2))
    for s in d["strokes"]:
        q = res(s["p"], .4) * k
        if len(q) > 1: i = q.astype(int); np.add.at(a, (np.clip(i[:, 1], 0, a.shape[0] - 1), np.clip(i[:, 0], 0, a.shape[1] - 1)), 1)
    b = nd.uniform_filter(a, 3); print(f.stem.ljust(34), d["size"], "h", d["params"]["ink"]["hours"], "| passes: 99.9 % of inked cells under", round(float(np.quantile(b[a > 0], .999)), 1), "most", round(float(b.max()), 1), "| mm2 over five", round(float((b > 5).sum() / k / k), 1))
