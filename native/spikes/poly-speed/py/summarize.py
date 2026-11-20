"""Summarise OUT/results.json: where GEOS time goes, the alternatives, and the
caching estimate.   .venv/bin/python native/spikes/poly-speed/py/summarize.py OUT_DIR
"""
import json
import sys
from collections import defaultdict
from pathlib import Path


def main(out):
    rows = json.loads((Path(out) / "results.json").read_text())
    print("## Where GEOS time goes (baseline, single thread)")
    for r in rows:
        if "ops" not in r:
            continue
        name = r.get("compose") or r.get("profile")
        tot = sum(o["ms"] for o in r["ops"])
        if tot < 5:
            continue
        print(f"\n{name}: resolve/effect {r['base_ms']:.1f} ms, GEOS {tot:.1f} ms")
        for o in r["ops"][:6]:
            print(f"   {o['stage']:14} {o['op']:22} {o['calls']:7d} calls {o['ms']:9.1f} ms")

    print("\n## Alternatives (best thread count, and single thread)")
    groups = defaultdict(list)
    for r in rows:
        if "handle" in r:
            groups[(r["workload"], r["handle"])].append(r)
    for (wl, h), rs in groups.items():
        one = next((x for x in rs if x["threads"] == 1), rs[0])
        best = min(rs, key=lambda x: x["ms"])
        c = best["cmp"]
        c1 = one["cmp"]
        print(f"{h:3} {wl[:34]:34} {best['approach'][:46]:46} t1 {one['ms']:8.1f} ms x{one['speedup']:5.2f} | "
              f"best t{best['threads']:<2} {best['ms']:8.1f} ms x{best['speedup']:6.2f} | d {max(c['max_d_mm'], c1['max_d_mm']):.1e} "
              f"struct {c['unmatched_a'] + c['unmatched_b']} | {c1['verdict'] if c1['verdict'] == 'exceeds' else c['verdict']}")

    print("\n## Caching estimate: share of polygon work an edit to ONE layer's effect redoes")
    for r in rows:
        if "compose" not in r or "effects" not in r:
            continue
        eff = defaultdict(float)
        order = []
        for lid, ms in r["effects"]:
            eff[lid] += ms
            if lid not in order:
                order.append(lid)
        clip = defaultdict(float)
        for k, ms in r["clips"]:
            clip[k.split("|", 1)[1]] += ms
        mask = defaultdict(float)
        for k, ms in r["masks"]:
            mask[k.split("|", 1)[1]] += ms
        merge = sum(o["ms"] for o in r["ops"] if o["stage"] == "occ.merge")
        total = sum(eff.values()) + sum(clip.values()) + sum(mask.values()) + merge
        if total < 5:
            continue
        fr = []
        for i, lid in enumerate(order):
            redo = eff[lid] + clip[lid]
            if lid in mask:
                redo += mask[lid] + merge + sum(clip[k] for k in order[:i])
            fr.append((redo / total, lid))
        fr.sort()
        mean = sum(f for f, _ in fr) / len(fr)
        print(f"{r['compose']:20} polygon+effect work {total:8.1f} ms over {len(order)} layers: "
              f"edit redoes mean {mean*100:5.1f}%, min {fr[0][0]*100:5.1f}%, max {fr[-1][0]*100:5.1f}% (layer {fr[-1][1][:8]})")


if __name__ == "__main__":
    main(sys.argv[1])
