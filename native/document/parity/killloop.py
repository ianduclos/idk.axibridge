"""Stage 2 phase A (native/DOCUMENT.md K task 5, D5, risk H8): the kill loop.

Two versions of one document are prepared from a scratch copy of a real project: A (as
imported) and B (A plus a new layer and every layer moved, so B's write has new source and
resolved pieces, new manifests, a new versions index and a new description). Then, a few
hundred times: a child process saves the other version over the package (`axdoc save OTHER
PKG --keep-resolved --announce`) and is sent SIGKILL at a random moment after it announced
the write, from 0 to 1.3 times an undisturbed write's duration. After each kill the package
must pass `axdoc verify` (leftover temporary files are counted, not errors) and its
`axdoc export-state` must equal the version it held before or the one being written, exactly.
Half the iterations start over from a fresh copy of A (so new pieces are written and killed
mid-way); the rest save over whatever the last kill left (pieces and temporary files of
killed writes in place).

    .venv/bin/python native/document/parity/killloop.py                  # 300 kills in the scratch dir
    .venv/bin/python native/document/parity/killloop.py --n 100 --home   # 100 in a new temporary folder
                                                                         # in $HOME (the projects' volume)
    .venv/bin/python native/document/parity/killloop.py --project teste
    .venv/bin/python native/document/parity/killloop.py --gc             # stage 3: the child also
                                                                         # collects garbage after its commit

With `--gc` (DOCUMENT.md L task 5) the child runs `axdoc save ... --gc`, which deletes the
pieces the other version alone reached once its own description is committed, and the kill
window covers the write and the sweep. The rule is the same: the package reads as A or B and
passes `verify` (extra pieces allowed, a missing one never). Kills that landed after the
commit, during or after the sweep, are counted (the child says `collecting` first).
"""
from __future__ import annotations

import json
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path as P

HERE = P(__file__).resolve().parent
DOCUMENT = HERE.parent
REPO = DOCUMENT.parents[1]
sys.path.insert(0, str(REPO / "native" / "engine" / "parity"))
import common  # noqa: E402  (isolated config dir; scratch copies only)

AXDOC = DOCUMENT / "target" / "release" / "axdoc"
MOVE = {"a": 1, "b": 0, "c": 0, "d": 1, "e": 4.5, "f": -1.25}


def axdoc(*args, check=True):
    r = subprocess.run([str(AXDOC), *map(str, args)], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"axdoc {' '.join(map(str, args))}: exit {r.returncode}: {r.stderr.strip()}")
    return r


def export(pkg: P):
    return json.loads(axdoc("export-state", pkg).stdout)


def write_time(src: P, over: P, work: P, gc: bool) -> float:
    """An undisturbed save of `src` over a fresh copy of `over` (and its sweep, with `gc`), in
    seconds (best of 3)."""
    best = 1e9
    for _ in range(3):
        tmp = work / "timing.axibridge"
        if tmp.exists():
            shutil.rmtree(tmp)
        shutil.copytree(over, tmp)
        out = json.loads(axdoc("save", src, tmp, "--keep-resolved", *(["--gc"] if gc else [])).stdout)
        best = min(best, out["write"]["total_s"] + ((out.get("gc") or {}).get("seconds") or 0.0))
        shutil.rmtree(tmp)
    return best


def main(argv: list[str]) -> int:
    n = 300
    project = "angels"
    home = "--home" in argv
    gc = "--gc" in argv
    if "--n" in argv:
        n = int(argv[argv.index("--n") + 1])
    if "--project" in argv:
        project = argv[argv.index("--project") + 1]
    seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv else 20261120
    rng = random.Random(seed)

    src = common.copy_project(common.PROJECTS_SRC / project)
    base = common.SCRATCH / "stage2" / "kill"
    base.mkdir(parents=True, exist_ok=True)
    a, b = base / f"{project}-A.axibridge", base / f"{project}-B.axibridge"
    for p in (a, b):
        if p.exists():
            shutil.rmtree(p)
    axdoc("save", src, a)
    n_layers = len(export(a)["current"]["project"]["layers"])
    script = base / "B-script.json"
    targets = [{"kind": "layer", "id": f"@{i}"} for i in range(n_layers + 1)]
    script.write_text(json.dumps([
        {"op": "add_generator_layer", "module": "lissajous", "params": {}},
        {"op": "transform_targets", "targets": targets, "delta": MOVE},
    ]))
    out = json.loads(axdoc("save", src, b, "--script", script).stdout)
    if not all(s["ok"] for s in out["script"]):
        raise RuntimeError(f"B's script was refused: {out['script']}")
    want = {"A": export(a), "B": export(b)}
    if want["A"] == want["B"]:
        raise RuntimeError("A and B are the same state")

    work = P(tempfile.mkdtemp(prefix=".axdoc-killloop-", dir=P.home())) if home else base / "work"
    if work.exists() and not home:
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    try:
        t_write = max(write_time(b, a, work, gc), write_time(a, b, work, gc))
        pkg = work / "doc.axibridge"
        current = None
        counts = {"kept A": 0, "kept B": 0, "became A": 0, "became B": 0, "finished before the kill": 0,
                  "killed after the commit (sweeping)": 0}
        unreferenced_seen = 0
        failures = []
        for i in range(n):
            if current is None or rng.random() < 0.5:
                if pkg.exists():
                    shutil.rmtree(pkg)
                shutil.copytree(a, pkg)
                current = "A"
            target = "B" if current == "A" else "A"
            child = subprocess.Popen([str(AXDOC), "save", str(b if target == "B" else a), str(pkg), "--keep-resolved", "--announce",
                                      *(["--gc"] if gc else [])],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            line = child.stdout.readline().strip()
            if line != "writing":
                child.wait()
                failures.append(f"{i}: the child did not announce its write: {line!r} {child.stderr.read()[:300]}")
                break
            time.sleep(rng.uniform(0, 1.3 * t_write))
            if child.poll() is None:
                os.kill(child.pid, signal.SIGKILL)
            child.wait()
            rest = child.stdout.read()
            if child.returncode == 0:
                counts["finished before the kill"] += 1
            elif child.returncode != -signal.SIGKILL:
                failures.append(f"{i}: the child failed by itself (exit {child.returncode}): {child.stderr.read()[:300]}")
            elif "collecting" in rest:
                counts["killed after the commit (sweeping)"] += 1
            child.stdout.close()
            child.stderr.close()
            v = axdoc("verify", pkg, check=False)
            ver = json.loads(v.stdout) if v.stdout.strip() else {"ok": False, "problems": [v.stderr.strip()]}
            if not ver["ok"]:
                failures.append(f"{i}: verify: {ver['problems'][:3]}")
                current = None
                continue
            unreferenced_seen += ver.get("unreferenced", 0) > 0
            got = export(pkg)
            if got == want[current]:
                counts[f"kept {current}"] += 1
            elif got == want[target]:
                counts[f"became {target}"] += 1
                current = target
            else:
                failures.append(f"{i}: the package is neither A nor B")
                current = None
        stray = sum(1 for _ in (pkg / "pieces").glob("tmp-*")) if pkg.exists() else 0
        result = {"project": project, "where": str(work), "kills": n, "gc": gc, "write_s": t_write, "counts": counts,
                  "packages_left_with_extra_pieces": unreferenced_seen, "stray_tmp_in_last_package": stray, "failures": failures}
        print(json.dumps(result, indent=1))
        return 1 if failures else 0
    finally:
        if home:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
