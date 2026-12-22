"Where do these drawings lie on the map of everything earlier? python r13_stats_where.py a|b|c|d or a function name start"
from r13_stats_map import *
import importlib
R = sum([pickle.loads(p.read_bytes()) for p in sorted(WORK.glob("map?.pkl"))], []); F = A([f for _, f in R]); Z = (np.argsort(np.argsort(F, 0), 0) / len(F)); tr = cKDTree(Z); own = tr.query(Z, 2)[0][:, 1]
print(" " * 10, *[n[:6].rjust(6) for n in N], " nearest (median distance between neighbours", round(np.median(own), 2), ", 99th percentile", round(np.quantile(own, .99), 2), ")")
for k in sys.argv[1:]:
    M = importlib.import_module("r13_stats_" + k[0])
    for n, f in vars(M).items():
        if n[:3] == k:
            s, size = f(); q = WORK / "tmp.json"; q.write_text(json.dumps(dict(size=size, strokes=[dict(p=x["p"].tolist()) for x in s]))); v = A(look_at(q)); z = (F < v).mean(0); print(k.ljust(10), *[f"{x:6.2f}" for x in z], " ", round(tr.query(z)[0], 2), R[tr.query(z)[1]][0].split("out/")[1])
