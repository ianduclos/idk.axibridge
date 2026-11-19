"""Per-project roll-up of out/compare_report.json (all clip calls summed).

    .venv/bin/python native/spikes/pathops-occlusion/summarize.py
"""
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "out"
r = json.load(open(OUT / "compare_report.json"))
LABELS = ("vectorised", "pathops", "pathops_c64", "baseline")
for name, proj in r.items():
    calls = proj["calls"]
    inp = {k: sum(c["info"][k] for c in calls) for k in ("subject_paths", "subject_points", "closed_subjects", "filled_subjects")}
    mv = max(c["info"]["mask_vertices"] for c in calls)
    holes = max(c["info"]["holes"] for c in calls)
    polys = max(c["info"]["polygons"] for c in calls)
    t = proj["totals"]
    print(f"\n## {name}: {len(calls)} clip calls; in {inp}; largest mask {polys} polys / {holes} holes / {mv} verts")
    print(f"   ms: shapely {t['shapely']*1e3:.1f} | vectorised {t['vectorised']*1e3:.1f} | "
          + " | ".join(f"{l} e2e {t[l+'_e2e']*1e3:.1f} (kernel {t[l+'_kernel']*1e3:.1f})" for l in ("pathops", "pathops_c64", "baseline"))
          + f" | marshal-in {t['marshal_in']*1e3:.1f}")
    for l in LABELS:
        agg = {"ref_pieces": 0, "test_pieces": 0, "ref_len": 0.0, "test_len": 0.0, "paths_count_diff": 0,
               "paths_len_diff_gt_1e-6": 0, "paths_len_diff_gt_1e-3": 0, "filled_diff": 0, "max_hausdorff": 0.0}
        um = {}
        classes = {}
        refused = sum(c.get(f"stats_{l}", {}).get("refused", 0) for c in calls)
        for c in calls:
            e = c[f"eq_{l}"]
            for k in agg:
                agg[k] = max(agg[k], e[k]) if k == "max_hausdorff" else agg[k] + e[k]
            for k, v in e["unmatched_len"].items():
                um[k] = um.get(k, 0.0) + v
            for k, v in e["classes"].items():
                classes[k] = classes.get(k, 0) + v
        rel = abs(agg["ref_len"] - agg["test_len"]) / max(agg["ref_len"], 1e-12)
        print(f"   {l:11s} pieces {agg['ref_pieces']}->{agg['test_pieces']}  len {agg['ref_len']:.3f}->{agg['test_len']:.3f} (rel {rel:.1e})"
              f"  paths: count-diff {agg['paths_count_diff']}, len>1e-6 {agg['paths_len_diff_gt_1e-6']}, len>1e-3 {agg['paths_len_diff_gt_1e-3']},"
              f" filled-diff {agg['filled_diff']}; maxHausdorff {agg['max_hausdorff']:.2e}; unmatched mm {({k: round(v, 4) for k, v in um.items()})}"
              f"; refused {refused}; classes {classes}")
