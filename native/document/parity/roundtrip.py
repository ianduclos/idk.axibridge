"""Stage 2 phase A (native/DOCUMENT.md K task 5): the package round trip, and the size and time
table, on scratch copies of every real project.

For each project: import a scratch copy (`common.copy_project`; ~/AxidrawProjects is never
opened for write), apply a short edit script so both stacks are non-empty, resolve exactly,
write a package (`axdoc save ... --export-before`), `axdoc verify` it, read it back
(`axdoc export-state`) and compare with what was in memory before the write: every field of
the current state and of every state of both stacks (Python-shaped project JSON, text-equal,
so 3 is not 3.0), every block's coordinates as raw bits with its `made_with`, uploads, the
asset table and the resolved drawing. Then it is saved again from itself (pieces already
there) and opened with timings. Since stage 3 the stacks written are what the size cap keeps
(the newest part of each); the comparison is with that part, and the row says how many states
the cap left out.

    .venv/bin/python native/document/parity/roundtrip.py              # every project
    .venv/bin/python native/document/parity/roundtrip.py angels teste # some
    .venv/bin/python native/document/parity/roundtrip.py --table FILE # also write the table (markdown)
    .venv/bin/python native/document/parity/roundtrip.py --with-history # with the stored history

Packages go to <scratch>/stage2/packages; they are rewritten from scratch on every run.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path as P

HERE = P(__file__).resolve().parent
DOCUMENT = HERE.parent
REPO = DOCUMENT.parents[1]
sys.path.insert(0, str(REPO / "native" / "engine" / "parity"))
import common  # noqa: E402  (isolated config dir; scratch copies only)

AXDOC = DOCUMENT / "target" / "release" / "axdoc"
OUT = common.SCRATCH / "stage2"
PACKAGES = OUT / "packages"
#: `--with-history`: the folder's stored `history/undo_*.json` goes below the undo stack
#: first (phase B, task 9), so the round trip carries real Python history too.
WITH_HISTORY = "--with-history" in sys.argv
if WITH_HISTORY:
    PACKAGES = OUT / "packages-history"

#: Both stacks non-empty after it: undo holds the import and the added layer, redo the rename
#: (with `--with-history`, the stored entries sit below them).
SCRIPT = [
    {"op": "add_generator_layer", "module": "lissajous", "params": {}},
    {"op": "patch_layer", "id": "@-1", "patch": {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 12.5, "f": 3}}},
    {"op": "patch_layer", "id": "@0", "patch": {"name": "round trip"}},
    {"op": "undo"},
]


def run(*args, check=True):
    r = subprocess.run([str(AXDOC), *map(str, args)], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"axdoc {' '.join(map(str, args))}: exit {r.returncode}: {r.stderr.strip()}")
    return r


def du(path: P, skip_history=False) -> int:
    total = 0
    for f in path.rglob("*"):
        if skip_history and "history" in f.relative_to(path).parts[:1]:
            continue
        if f.is_file():
            total += f.stat().st_size
    return total


def diff(a, b, where="") -> str | None:
    """The first place two exported states differ, or None."""
    if type(a) is not type(b):
        return f"{where}: {type(a).__name__} vs {type(b).__name__}"
    if isinstance(a, dict):
        if list(a) != list(b):
            return f"{where}: keys {list(a)[:8]} vs {list(b)[:8]}"
        for k in a:
            d = diff(a[k], b[k], f"{where}.{k}")
            if d:
                return d
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{where}: length {len(a)} vs {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = diff(x, y, f"{where}[{i}]")
            if d:
                return d
        return None
    if isinstance(a, float) and json.dumps(a) != json.dumps(b):
        return f"{where}: {a!r} vs {b!r}"
    if a != b:
        return f"{where}: {a!r} vs {b!r}"
    return None


def one(src: P) -> dict:
    name = src.name
    copy = common.copy_project(src)
    pkg = PACKAGES / f"{name}.axibridge"
    if pkg.exists():
        shutil.rmtree(pkg)
    PACKAGES.mkdir(parents=True, exist_ok=True)
    script = OUT / "roundtrip-script.json"
    script.write_text(json.dumps(SCRIPT))
    before_f = OUT / f"before-{name}.json"
    row = {"project": name, "old": du(copy) - (copy / common._MANIFEST).stat().st_size,
           "old_no_history": du(copy, skip_history=True) - (copy / common._MANIFEST).stat().st_size}
    t = time.perf_counter()
    extra = ["--with-history"] if WITH_HISTORY else []
    saved = json.loads(run("save", copy, pkg, "--script", script, "--export-before", before_f, *extra).stdout)
    row["history_s"] = saved.get("history_s", 0.0)
    row["save_wall_s"] = time.perf_counter() - t
    row["import_s"] = saved["load_s"]
    row["resolve_s"] = saved["resolve_s"]
    row["save_s"] = saved["write"]["total_s"]
    row["hash_s"] = saved["write"]["hash_s"]
    row["resolved"] = saved["resolved"]
    row["script_errors"] = [s["error"] for s in saved["script"] if not s["ok"]]
    row["package"] = du(pkg)
    v = run("verify", pkg, check=False)
    ver = json.loads(v.stdout) if v.stdout.strip() else {"ok": False, "problems": [v.stderr.strip()]}
    row["verify"] = ver["ok"]
    row["verify_problems"] = ver["problems"][:3]
    before = json.loads(before_f.read_text())
    # Stage 3: the size cap (D5 (a)) may leave the oldest undo states and the furthest redo
    # states out of what is written; the round trip compares what was kept, exactly.
    cap = saved["write"].get("cap") or {}
    row["cap_left_out"] = [cap.get("undo_left_out", 0), cap.get("redo_left_out", 0)]
    before["undo"] = before["undo"][cap.get("undo_left_out", 0):]
    before["redo"] = before["redo"][cap.get("redo_left_out", 0):]
    after = json.loads(run("export-state", pkg).stdout)
    row["equal"] = before == after
    row["first_difference"] = None if row["equal"] else diff(before, after)
    row["undo"] = len(after["undo"])
    row["redo"] = len(after["redo"])
    # Saved again from itself: every piece is already there.
    resaved = json.loads(run("save", pkg, pkg, "--keep-resolved").stdout)
    row["resave_s"] = resaved["write"]["total_s"]
    row["resave_written"] = resaved["write"]["written"]
    again = json.loads(run("export-state", pkg).stdout)
    row["equal_after_resave"] = again == before
    opened = json.loads(run("open", pkg).stdout)
    row["open_drawing_s"] = opened["drawing_s"]
    row["open_state_s"] = opened["state_s"]
    row["open_all_s"] = opened["total_s"]
    before_f.unlink()
    return row


def mb(n: int) -> str:
    return f"{n / 1e6:.1f}"


def table(rows: list[dict]) -> str:
    head = ("| # | Project | Old folder MB | Old w/o history MB | Package MB | Import s | History s | Undo | Resolve s | Save s | "
            "Resave s | Open: drawing s | Open: state s | Open: all s | Round trip |")
    lines = [head, "|" + "---|" * 15]
    for i, r in enumerate(rows, 1):
        if "error" in r:
            lines.append(f"| {i} | {r['project']} | | | | | | | | | | | | | error: {r['error'][:80]} |")
            continue
        ok = "equal" if r["equal"] and r["equal_after_resave"] and r["verify"] else "DIFFERS"
        if not r["resolved"]:
            ok += ", no drawing (not resolvable in Rust)"
        lines.append(
            f"| {i} | {r['project']} | {mb(r['old'])} | {mb(r['old_no_history'])} | {mb(r['package'])} | "
            f"{r['import_s']:.2f} | {r['history_s']:.2f} | {r['undo']}/{r['redo']} | {r['resolve_s']:.2f} | {r['save_s']:.3f} | {r['resave_s']:.3f} | "
            f"{r['open_drawing_s']:.3f} | {r['open_state_s']:.3f} | {r['open_all_s']:.3f} | {ok} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    argv = [a for a in argv if a != "--with-history"]
    table_file = None
    if "--table" in argv:
        i = argv.index("--table")
        table_file = P(argv[i + 1])
        del argv[i:i + 2]
    files = common.project_files()
    srcs = [f.parent for f in files]
    if argv:
        srcs = [s for s in srcs if s.name in argv]
    rows = []
    fails = 0
    for src in srcs:
        try:
            r = one(src)
        except Exception as e:  # noqa: BLE001  (one project's failure is reported, the rest run)
            r = {"project": src.name, "error": str(e)}
        rows.append(r)
        good = "error" not in r and r["equal"] and r["equal_after_resave"] and r["verify"]
        fails += not good
        print(json.dumps(r), flush=True)
    (OUT / "roundtrip-rows.json").write_text(json.dumps(rows, indent=1))
    if table_file:
        table_file.write_text(table(rows))
    print(f"{len(rows) - fails}/{len(rows)} round trips equal" + ("" if not fails else f", {fails} FAILED"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
