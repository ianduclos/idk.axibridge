"""Whole-project timing: Python vs Rust Exact (1 thread, all threads) vs Fast,
plus the cached case (one effect parameter edited after a resolve).

    .venv/bin/python native/engine/parity/bench_resolve.py [--head BIN] [NAME ...]

Every time is load + resolve, min of 5, cold (fresh session / fresh Resolver
per iteration). `--head BIN` adds a column for an older axengine binary (the
engine before the two modes). Edits: `EDITS` below, one mid-stack layer and
one occluder per project where they exist; the edited resolve reuses the
caches of the resolve before it and is checked byte-identical to an uncached
resolve of the edited project (`edit_identical_to_uncached`).
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import os
import subprocess
import sys

import project as proj_h

#: project -> [(label, "LAYER:STEP:PARAM", [values])]
EDITS = {
    "teste": [("mid-stack", "29a197c1:0:tremor", [4.5, 4.55, 4.7, 4.8, 4.9]),
              ("occluder", "a75637b9:0:width", [5.1, 5.2, 5.3, 5.4, 5.5])],
    "anan": [("mid-stack", "9c87cc60:1:tremor", [2.7, 2.75, 2.8, 2.85, 2.9]),
             ("occluder", "08476c55:1:amplitude", [2.6, 2.65, 2.7, 2.75, 2.8]),
             # a tween's endpoint: the tween memo must miss (rsperf)
             ("tween endpoint", "d8f235c1:0:amplitude", [2.0, 2.05, 2.1, 2.15, 2.2])],
    "stone": [("only layer", "191f5b98:1:amplitude", [2.5, 2.55, 2.6, 2.65, 2.7])],
    "mudra1": [("bottom layer", "224c141d:0:tremor", [1.25, 1.3, 1.35, 1.4, 1.45]),
               ("occluder", "17d2a105:0:width", [3.1, 3.2, 3.3, 3.4, 3.5])],
    "anand": [("mid-stack", "75a4fa4c:0:amplitude", [2.45, 2.5, 2.55, 2.6, 2.65])],
}
NAMES = ["teste", "anan", "stone", "mudra1", "earlobe", "anand"]


def full_id(copy, prefix):
    for l in json.loads((copy / "project.json").read_text())["layers"]:
        if l["id"].startswith(prefix):
            return l["id"]
    raise KeyError(prefix)


def rust(binary, copy, *flags, iters=5):
    out = proj_h.SCR / "bench-out.bin"
    r = subprocess.run([str(binary), "resolve", str(copy), "--out", str(out), "--iters", str(iters), *flags],
                       capture_output=True, text=True)
    if r.returncode:
        return {"err": (r.stderr or r.stdout).strip()[:200]}
    return json.loads(r.stdout.strip().splitlines()[-1])


def main(argv) -> int:
    head = None
    if "--head" in argv:
        head = argv[argv.index("--head") + 1]
        argv = [a for a in argv if a not in ("--head", head)]
    names = [a for a in argv if not a.startswith("-")] or NAMES
    common.load_modules()
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True)
    print(subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip())
    rows = []
    for name in names:
        src = next(f.parent for f in common.project_files() if f.parent.name == name)
        copy = common.copy_project(src)
        py = min(proj_h.py_load_resolve(copy)[2] for _ in range(5))
        row = {"project": name, "python": py}
        if head:
            row["head"] = rust(head, copy).get("total_s")
        row["exact1"] = rust(common.BIN, copy, "--threads", "1").get("total_s")
        row["exact"] = rust(common.BIN, copy).get("total_s")
        row["fast"] = rust(common.BIN, copy, "--fast").get("total_s")
        row["edits"] = []
        for label, spec, values in EDITS.get(name, []):
            layer, step, param = spec.split(":")
            spec = f"{full_id(copy, layer)}:{step}:{param}:{','.join(map(str, values))}"
            for mode in ([], ["--fast"]):
                info = rust(common.BIN, copy, *mode, "--edit", spec, iters=1)
                row["edits"].append({"label": label, "mode": "fast" if mode else "exact", "edit_s": info.get("edit_s"),
                                     "identical": info.get("edit_identical_to_uncached"), "cache": info.get("cache"),
                                     "err": info.get("err")})
        rows.append(row)
        print(json.dumps(row), flush=True)
    print(subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip())
    ms = lambda v: f"{v * 1e3:.1f} ms" if isinstance(v, (int, float)) else "-"  # noqa: E731
    print("\n| project | Python | Rust before | Exact 1 thread | Exact parallel | Fast | edit (Exact / Fast) |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        ed = "; ".join(f"{e['label']} {ms(e['edit_s'])}" for e in r["edits"] if e["mode"] == "exact")
        ef = "; ".join(f"{e['label']} {ms(e['edit_s'])}" for e in r["edits"] if e["mode"] == "fast")
        print(f"| {r['project']} | {ms(r['python'])} | {ms(r.get('head'))} | {ms(r['exact1'])} | {ms(r['exact'])} | "
              f"{ms(r['fast'])} | {ed or '-'} / {ef or '-'} |")
    bad = [e for r in rows for e in r["edits"] if e["identical"] is not True]
    print("edits identical to uncached: " + ("all" if not bad else f"NOT {bad}"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
