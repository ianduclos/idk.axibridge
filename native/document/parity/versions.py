"""Stage 3 phase A (native/DOCUMENT.md L task 5): restore parity and the size table, on scratch
copies of every real project, with each folder's stored history imported.

For each project (`common.copy_project`; ~/AxidrawProjects is never opened for write):

* **Restore parity**: `axdoc restore-check COPY PKG --with-history` keeps a version of the
  imported project, edits, saves as a package, keeps another, edits and saves again, reopens,
  restores each version and the oldest dated save and compares the state (Python-shaped
  project, every block's coordinates as raw bits, uploads) and the exact resolved drawing with
  what was kept; undoes and redoes the restore; saves with garbage collection, verifies,
  reopens and restores again.
* **Sizes**: the copy imported with its stored history and the round trip's edit script, saved
  twice, with `--no-cap` (every undo and redo state written) and with the cap (D5 (a), the
  default), both with garbage collection; both verified. The cap's own measure is reported
  too: the drawing alone (the current state's pieces and its resolved drawing) and what
  history adds before and after it.

    .venv/bin/python native/document/parity/versions.py              # every project
    .venv/bin/python native/document/parity/versions.py angels teste # some
    .venv/bin/python native/document/parity/versions.py --table FILE # also write the table (markdown)

Packages go to <scratch>/stage3; they are rewritten from scratch on every run.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path as P

HERE = P(__file__).resolve().parent
DOCUMENT = HERE.parent
REPO = DOCUMENT.parents[1]
sys.path.insert(0, str(REPO / "native" / "engine" / "parity"))
import common  # noqa: E402  (isolated config dir; scratch copies only)

AXDOC = DOCUMENT / "target" / "release" / "axdoc"
OUT = common.SCRATCH / "stage3"

#: The round trip's script (roundtrip.py), so both stacks hold something besides the stored
#: history.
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


def du(path: P) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def fresh(p: P) -> P:
    if p.exists():
        shutil.rmtree(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def verified(pkg: P) -> dict:
    v = run("verify", pkg, check=False)
    return json.loads(v.stdout) if v.stdout.strip() else {"ok": False, "problems": [v.stderr.strip()]}


def one(src: P) -> dict:
    name = src.name
    copy = common.copy_project(src)
    row = {"project": name, "old": du(copy) - (copy / common._MANIFEST).stat().st_size,
           "history_files": len(list((copy / "history").glob("undo_*.json"))) if (copy / "history").is_dir() else 0}

    # Restore parity.
    pkg = fresh(OUT / "restore" / f"{name}.axibridge")
    r = run("restore-check", copy, pkg, "--with-history", check=False)
    try:
        rc = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        rc = {"ok": False, "failed": [r.stderr.strip()[:300]]}
    row["restore_ok"] = rc.get("ok", False)
    row["restore_drawing"] = rc.get("drawing")
    row["restore_checks"] = rc.get("checks", 0)
    row["restore_failed"] = rc.get("failed", [])
    row["restore_gc_swept"] = (rc.get("gc") or {}).get("swept")

    # Sizes, before and after the cap.
    script = OUT / "script.json"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(json.dumps(SCRIPT))
    for label, flags in (("nocap", ["--no-cap"]), ("cap", [])):
        pkg = fresh(OUT / "sizes" / f"{name}-{label}.axibridge")
        first = json.loads(run("save", copy, pkg, "--with-history", "--script", script, "--gc", *flags).stdout)
        again = json.loads(run("save", pkg, pkg, "--keep-resolved", "--gc", *flags).stdout)
        ver = verified(pkg)
        row[f"{label}_bytes"] = du(pkg)
        row[f"{label}_verify"] = ver["ok"] and ver["unreferenced"] == 0 and ver["stray"] == 0
        row[f"{label}_problems"] = ver["problems"][:3]
        row[f"{label}_gc"] = [first["gc"].get("cancelled"), again["gc"].get("cancelled")]
        row[f"{label}_save_s"] = first["write"]["total_s"]
        if label == "cap":
            row["cap"] = again["write"]["cap"]
            row["cap_first"] = first["write"]["cap"]
        exported = json.loads(run("export-state", pkg).stdout)
        row[f"{label}_undo"] = len(exported["undo"])
        row[f"{label}_redo"] = len(exported["redo"])
    return row


def mb(n) -> str:
    return "" if n is None else f"{n / 1e6:.1f}"


def table(rows: list[dict]) -> str:
    head = ("| # | Project | Old folder MB | Stored history files | Package, no cap MB | Package, cap MB | Undo/redo written, no cap | "
            "Undo/redo written, cap | Drawing alone MB | History MB | History written MB | Restore parity |")
    lines = [head, "|" + "---|" * 12]
    for i, r in enumerate(rows, 1):
        if "error" in r:
            lines.append(f"| {i} | {r['project']} | | | | | | | | | | error: {r['error'][:80]} |")
            continue
        # The first save's measure: the second save re-reads a package the cap already trimmed.
        cap = r.get("cap_first") or {}
        rp = f"{r['restore_checks']}/{r['restore_checks']} checks" if r["restore_ok"] else f"FAILED {r['restore_failed'][:2]}"
        if r["restore_ok"] and not r["restore_drawing"]:
            rp += ", states only (not resolvable in Rust)"
        ok = r["nocap_verify"] and r["cap_verify"]
        lines.append(
            f"| {i} | {r['project']} | {mb(r['old'])} | {r['history_files']} | {mb(r['nocap_bytes'])} | {mb(r['cap_bytes'])}{'' if ok else ' (verify FAILED)'} | "
            f"{r['nocap_undo']}/{r['nocap_redo']} | {r['cap_undo']}/{r['cap_redo']} | {mb(cap.get('drawing_bytes'))} | "
            f"{mb(cap.get('history_bytes'))} | {mb(cap.get('history_bytes_written'))} | {rp} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    table_file = None
    if "--table" in argv:
        i = argv.index("--table")
        table_file = P(argv[i + 1])
        del argv[i:i + 2]
    srcs = [f.parent for f in common.project_files()]
    if argv:
        srcs = [s for s in srcs if s.name in argv]
    rows, fails = [], 0
    for src in srcs:
        try:
            r = one(src)
        except Exception as e:  # noqa: BLE001  (one project's failure is reported, the rest run)
            r = {"project": src.name, "error": str(e)}
        rows.append(r)
        good = "error" not in r and r["restore_ok"] and r["nocap_verify"] and r["cap_verify"] \
            and all(c is None for c in r["nocap_gc"] + r["cap_gc"])
        fails += not good
        print(json.dumps(r), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "versions-rows.json").write_text(json.dumps(rows, indent=1))
    if table_file:
        table_file.write_text(table(rows))
    print(f"{len(rows) - fails}/{len(rows)} projects: restore parity and both packages verified" + ("" if not fails else f", {fails} FAILED"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
