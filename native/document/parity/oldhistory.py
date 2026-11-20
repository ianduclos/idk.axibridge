"""Stage 2 phase B (native/DOCUMENT.md K task 9): an old folder's stored undo history
(`history/undo_*.json`) imported into the document, against Python's own load.

For every real project with a `history/` folder (scratch copies only): Python loads the folder
and restores its history as `api.py` does on load (`project_io.load_project` then
`Session.restore_history`); the document imports it (`axdoc replay --with-history`). Both then
walk the same script: undo through every stored entry and one more (refused on both sides),
redo once, undo once. After every step docops' comparison runs: the project JSON (types
included), every layer's source geometry as raw bits, can_undo, can_redo, refusals and rev
deltas. Resolves are not compared here (docops and the round trip cover them).

The undo budget is measured in points on both sides, as docops does (500,000). Python counts a
loaded entry's geometry separately from the current state's, since the files hold copies; the
document shares equal geometry (as Python's own in-session history shares it by reference), so
on a project whose stored history exceeds the budget Python keeps fewer entries. Those
projects are reported as `trimmed differently`, with both counts, not as failures.

    .venv/bin/python native/document/parity/oldhistory.py            # every project with history
    .venv/bin/python native/document/parity/oldhistory.py angels     # some
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path as P

HERE = P(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import docops  # noqa: E402  (imports common first: isolated config dir, scratch copies)
from docops import common  # noqa: E402

AXDOC = docops.AXDOC


def py_session_with_history(folder: P):
    from axibridge import project_io
    from axibridge.assets import asset_store
    from axibridge.session import Session
    project, geometry, svg, assets, staging, history = project_io.load_project(folder)
    s = Session()
    s.project = project
    s.project_dir = None  # never let anything save back
    s.source_geometry = geometry
    s.svg_files = svg
    s.staging_documents = staging
    asset_store.replace_all(assets)
    s.clear_history()
    s.restore_history(history)
    return s, len(history)


def run_python(folder: P, ops: list) -> tuple[list, int]:
    s, n = py_session_with_history(folder)
    docops.pin_python()
    out = [docops.py_step(s, 0, "import", None, False)]
    for i, op in enumerate(ops):
        try:
            docops.py_apply(s, op)
            error = None
        except Exception as e:  # noqa: BLE001
            error = f"{type(e).__name__}: {e}"
        out.append(docops.py_step(s, i + 1, op["op"], error, False))
    return out, n


def run_rust(folder: P, ops: list) -> list:
    script = docops.SCR / "oldhistory-script.json"
    script.write_text(json.dumps(ops))
    args = [str(AXDOC), "replay", str(script), str(folder), "--pin", "--pens", str(docops.pens_file()),
            "--budget-points", "500000", "--with-history"]
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"axdoc failed: {r.stderr.strip()}")
    return [json.loads(line) for line in r.stdout.splitlines() if line.strip()]


def undo_depth(steps: list) -> int:
    """How many undos succeeded before the first refusal."""
    n = 0
    for s in steps[1:]:
        if s["op"] != "undo" or not s["ok"]:
            break
        n += 1
    return n


def main(argv: list[str]) -> int:
    docops.build_axdoc()
    common.load_modules()
    docops.SCR.mkdir(parents=True, exist_ok=True)
    srcs = [f.parent for f in common.project_files() if (f.parent / "history").is_dir() and any((f.parent / "history").glob("undo_*.json"))]
    if argv:
        srcs = [s for s in srcs if s.name in argv]
    passed, trimmed, failed = 0, 0, 0
    for src in srcs:
        folder = common.copy_project(src)
        n = len(list((folder / "history").glob("undo_*.json")))
        ops = [{"op": "undo", "resolve": False} for _ in range(n + 1)] + [{"op": "redo", "resolve": False}, {"op": "undo", "resolve": False}]
        try:
            py, entries = run_python(folder, ops)
            rs = run_rust(folder, ops)
        except Exception as e:  # noqa: BLE001
            print(f"FAIL {src.name:28s} {e}")
            failed += 1
            continue
        problems = docops.compare(py, rs)
        dp, dr = undo_depth(py), undo_depth(rs)
        if not problems:
            print(f"PASS {src.name:28s} {n} stored entries, {dp} undone on both sides")
            passed += 1
        elif dp != dr:
            # Compare the walk Python could make: the first dp undos. At the last of them
            # Python cannot undo further and the document can, by construction: that one
            # can_undo is the budget difference itself, so it is not compared.
            k = 1 + dp
            rs_prefix = [dict(x) for x in rs[:k]]
            rs_prefix[-1]["can_undo"] = py[k - 1]["can_undo"]
            same_prefix = not docops.compare(py[:k], rs_prefix)
            tag = "trimmed differently" if same_prefix else "FAIL"
            print(f"{tag} {src.name:28s} {n} stored entries: Python keeps {dp}, the document {dr}; "
                  f"the {dp} Python keeps are {'identical' if same_prefix else 'DIFFERENT'}")
            if same_prefix:
                trimmed += 1
            else:
                failed += 1
                for p in problems[:3]:
                    print(f"     {p}")
        else:
            print(f"FAIL {src.name:28s} {n} stored entries")
            for p in problems[:5]:
                print(f"     {p}")
            failed += 1
    print(f"{passed} identical, {trimmed} trimmed differently (budget), {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
