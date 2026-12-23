"""Every note Ian wrote on the round pages, in one file, joined to its image and to what the drawing asks of a pen.
usage: collect_notes.py <folder with one db_list text file per round, in round order>   ->  results/all-notes.json"""
import json, re, sys, glob
from pathlib import Path
R = Path(__file__).resolve().parents[2]; OUT = R / ".local/matter/out"
def facts(j):
    try: d = json.loads(j.read_text())
    except Exception: return {}
    S = d.get("strokes") or []; S = [s for s in S if isinstance(s, dict)]
    if not S: return dict(keys=[k for k in d][:12])
    v = sum("v" in s for s in S); w = sorted({round(float(s["w"]), 2) for s in S if s.get("w") is not None}); c = sorted({str(s.get("c")) for s in S}); P = d.get("params") or {}
    return dict(size_mm=d.get("size"), strokes=len(S), lines_with_varying_width=v, widths_mm=w[:12], n_widths=len(w), colours=c[:12], n_colours=len(c), drawn_as=P.get("picture") if isinstance(P, dict) else None)
IDX = {}
for p in OUT.rglob('*'):
    if p.suffix in ('.jpg', '.png', '.webp'): IDX.setdefault(p.stem, []).append(p)
rows = []; miss = 0
for n, f in enumerate(sorted(glob.glob(sys.argv[1] + "/*.txt")), 1):
    for l in open(f):
        m = re.search(r'\{.*\}', l)
        if not m: continue
        try: o = json.loads(l)
        except Exception: o = json.loads(m[0])
        k, d = o["id"], o["data"]; a, _, b = k.partition("__"); row = dict(round=n, key=k, mark=d.get("mark", ""), text=d.get("text", ""), spots=[s for s in d.get("spots", []) if s.get("text")])
        if b:
            hits = [p for p in IDX.get(b, []) if a in p.relative_to(OUT).parts] or IDX.get(b, [])
            if hits: h = sorted(hits, key=lambda p: ("all" not in p.parts, len(str(p))))[0]; row["image"] = str(h.relative_to(R)); row["pen"] = h.with_suffix(".json")
            else: miss += 1; row["image"] = None
        rows.append(row)
from multiprocessing import get_context
with get_context("fork").Pool(5) as P:
    q = [r for r in rows if r.get("pen")]
    for r, f in zip(q, P.map(facts, [r["pen"] for r in q], chunksize=4)): r["pen"] = f
(R / "tools/matter/results/all-notes.json").write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n")
from collections import Counter
print(len(rows), "notes; without an image file:", miss)
for n in range(1, 14): q = [r for r in rows if r["round"] == n]; print(n, len(q), dict(Counter(r["mark"] for r in q)), "no image", sum(r.get("image", 1) is None for r in q), "no pen facts", sum("size_mm" not in r.get("pen", {}) for r in q if r.get("image")))
