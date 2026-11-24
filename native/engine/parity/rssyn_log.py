"""The played log, Python vs Rust: per (kind, outcome), the first event whose keys or values differ.

    .venv/bin/python native/engine/parity/rssyn_log.py GROUP [LABEL-TEXT]

The process devices read the log's `at` / `s` (the extra shows only outcome counts), so this is how a missing
or unrounded event field is found. Rust writes its log into the extra only under AXENGINE_SYNLOG=1. Fields no
device reads (notes, `why`, some scalar extras) are listed in RESULTS-rssyn.md "Not done" 2a.
"""
import sys, json, os, subprocess, collections
import common  # noqa: F401  (before any axibridge import)
import rssyn as RS
from axibridge.sources._synthesis import frozen_library as FL
from axibridge.sources._synthesis.kit import _synth, library as KL
LIB = FL.FrozenLibrary(); KL._DEFAULT, KL.ROOT = LIB, LIB.root
here = str(common.SCRATCH)
grp, only = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
cases = [c for c in RS.GROUPS[grp](False) if only in c[0]]
json.dump([p for _, p in cases], open(f"{here}/lg.json", "w"))
out = subprocess.run([str(RS.BIN), f"{here}/lg.json", f"{here}/lg.bin"], capture_output=True, text=True,
                     env={**os.environ, "AXENGINE_GFAST": "0", "AXENGINE_SYNLOG": "1"}).stdout.splitlines()
bad = collections.Counter()
for (lb, p), line in zip(cases, out):
    info = json.loads(line)
    if info["status"] != "drawn": continue
    rl = info["extra"]["_log"]
    pl = json.loads(json.dumps(_synth.run({**p["score"], "devices": []}, library=LIB).meta["notes"]["score"]["log"], default=float))
    if len(rl) != len(pl): print(lb, "log length", len(pl), len(rl)); continue
    for a, b in zip(pl, rl):
        if a != b:
            ka, kb = set(a), set(b)
            what = f"{a['kind']}/{a['outcome']}: only py {sorted(ka-kb)} only rs {sorted(kb-ka)} " + \
                   " ".join(f"{k}:{a[k]}!={b[k]}" for k in sorted(ka & kb) if a[k] != b[k])[:200]
            key = (a["kind"], a["outcome"], tuple(sorted(ka-kb)), tuple(sorted(kb-ka)))
            if bad[key] == 0: print(lb, what)
            bad[key] += 1
print(dict(bad))
