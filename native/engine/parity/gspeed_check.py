"""The fast mode stays where Ian approved it: Gesture Studies drawn exact (`AXENGINE_GFAST=0`) and
fast (the default) must not part further than the contact sheets of 2026-11-23 showed
(`parity/sheets-gspeed/`, RESULTS-gspeed.md step 3).

    .venv/bin/python native/engine/parity/gspeed_check.py [--seeds 8] [--only TEXT] [-v]

Builds `target/release/gspeed`, draws the same cases as the sheets (every study that draws in Rust,
8 seeds, or 8 settings for the four studies without a seed control) in both modes, and fails when:

1. a case draws in one mode and raises or is not ported in the other;
2. a case's 95th-percentile point distance passes `CASE_P95` mm (both drawings resampled every
   0.25 mm, each point's distance to the other's nearest ink, both directions pooled);
3. a study's median over its cases of that distance passes `STUDY_P95` mm;
4. a study's median ink length change passes `INK_REL`, or its median stroke count change
   `STROKES_REL`;
5. a study the fast mode leaves exact (`IDENTICAL`: their time is the line engine or the measure
   family) is not bit-identical in every case.

The limits sit just above what the approved sheets measured (largest case p95 0.121 mm, largest
study median 0.114 mm, ink 0.26 %, strokes 3.6 %), so a later change cannot widen the fast mode's
drift without failing here. If a change is meant to widen it, make new sheets
(`gspeed_sheets.py`), have Ian look, and move the limits with the reason.
"""
from __future__ import annotations

import json
import statistics as S
import subprocess
import os
import sys

import common
import gspeed_cases
import gspeed_compare as C
import gspeed_sheets

CASE_P95 = 0.13
STUDY_P95 = 0.12
INK_REL = 0.005
STROKES_REL = 0.08
#: drawn exactly by the fast mode too (no fast variant on their path), bit-identical on every sheet row
IDENTICAL = {"hand_drift", "drawing_and_measure", "numbered_atlas", "dance_atlas", "margin_chart", "specimen_plate",
             "river_taxonomy", "rechain", "dance_triptych", "found_ground", "morphing_belt", "listen", "river_zoom"}


def main(argv) -> int:
    n_seeds = int(argv[argv.index("--seeds") + 1]) if "--seeds" in argv else 8
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    verbose = "-v" in argv
    subprocess.run(["cargo", "build", "--release", "--bin", "gspeed"], cwd=common.ENGINE, check=True,
                   env={**os.environ, "PATH": "/opt/homebrew/opt/rustup/bin:" + os.environ["PATH"]})
    cs = gspeed_cases.cases(n_seeds)
    if only:
        cs = [c for c in cs if only in c["study"]]
    timed = [c for c in cs if not c.get("warm")]
    p_cases = common.SCRATCH / "gspeed-check-cases.json"
    p_ex, p_fa = common.SCRATCH / "gspeed-check-exact.bin", common.SCRATCH / "gspeed-check-fast.bin"
    p_cases.write_text(json.dumps(cs))
    t_ex = gspeed_sheets.run("exact", p_cases, p_ex)
    t_fa = gspeed_sheets.run("fast", p_cases, p_fa)
    ex, fa = C.read_bin(p_ex, len(timed)), C.read_bin(p_fa, len(timed))
    fails = []
    for sid in dict.fromkeys(c["study"] for c in timed):
        idx = [i for i, c in enumerate(timed) if c["study"] == sid]
        p95s, inks, strokes, same = [], [], [], 0
        for i in idx:
            a, b = ex[i], fa[i]
            if (a is None) != (b is None) or t_ex[i]["status"] != t_fa[i]["status"]:
                fails.append(f"{timed[i]['label']}: exact {t_ex[i]['status']}, fast {t_fa[i]['status']}")
                continue
            if a is None:
                continue
            if C.identical(a, b):
                same += 1
                p95s.append(0.0)
                inks.append(0.0)
                strokes.append(0.0)
                continue
            d = C.point_distance(a[0], b[0])
            ma, mb = C.measures(a[0]), C.measures(b[0])
            p95s.append(d["p95"])
            inks.append((mb["ink_mm"] - ma["ink_mm"]) / max(ma["ink_mm"], 1e-9))
            strokes.append((mb["strokes"] - ma["strokes"]) / max(ma["strokes"], 1))
            if d["p95"] > CASE_P95:
                fails.append(f"{timed[i]['label']}: p95 point distance {d['p95']:.3f} mm > {CASE_P95}")
        if not p95s:
            continue
        line = (f"{sid:24s} identical {same}/{len(idx)}  p95 median {S.median(p95s):.3f} mm  "
                f"ink {100 * S.median(inks):+.2f} %  strokes {100 * S.median(strokes):+.1f} %  "
                f"exact {S.median(t_ex[i]['ms'] for i in idx):.0f} ms, fast {S.median(t_fa[i]['ms'] for i in idx):.0f} ms")
        if verbose:
            print(line)
        if S.median(p95s) > STUDY_P95:
            fails.append(f"{sid}: median p95 point distance {S.median(p95s):.3f} mm > {STUDY_P95}")
        if abs(S.median(inks)) > INK_REL:
            fails.append(f"{sid}: median ink change {100 * S.median(inks):+.2f} % beyond {100 * INK_REL} %")
        if abs(S.median(strokes)) > STROKES_REL:
            fails.append(f"{sid}: median stroke count change {100 * S.median(strokes):+.1f} % beyond {100 * STROKES_REL} %")
        if sid in IDENTICAL and same != len(idx):
            fails.append(f"{sid}: the fast mode should leave it exact, {same} of {len(idx)} identical")
    n = len({c['study'] for c in timed})
    if fails:
        print(f"FAST MODE DRIFT: {len(fails)} failure(s) over {n} studies")
        for f in fails:
            print("  FAIL", f)
        return 1
    print(f"fast mode within the approved drift: {n} studies, {len(timed)} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
