"""Door parity (native/DOCUMENT.md F, stage 4's check, reduced to what benches need).

A layer made through the Python door equals the same layer made by a Python `Session`, bit for
bit: the same edit scripts run on a Python `Session` and on the Rust `Document` (`axdoc replay`,
which starts `python -m axibridge.door` for every generator the Rust engine lacks), compared
after every step by `docops.py`'s comparison (the project JSON with its types, every layer's
source geometry as raw bits, the resolved drawing, undo and redo, refusals, revisions). Then
the worker's start time to `hello`, measured from a cold process.

    .venv/bin/python native/document/parity/door.py              # every script + timing
    .venv/bin/python native/document/parity/door.py NAME ...     # some scripts
    .venv/bin/python native/document/parity/door.py --timing     # the start time only

Isolation as docops: `AXIBRIDGE_CONFIG_DIR` is a fresh temp dir (set by `common` before
axibridge is imported; the door inherits it from `axdoc`), the fixture is synthetic.
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path as P

HERE = P(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import docops  # noqa: E402  (imports common first: isolated config dir)
from docops import common  # noqa: E402

REPO = docops.REPO


def study(sid: str) -> dict:
    from axibridge.sources._gesture_studies import studies as ST
    s = next(x for x in ST.builtin_studies() if x.id == sid)
    return s.model_dump(mode="json")


def scripts() -> dict[str, tuple[str, list]]:
    hd = study("hand_drift")
    shape = study("shape_atlas")
    return {
        # Gesture Studies: completes its params (pins the library), placed by its frame.
        "door-gesture": ("family", [
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": shape, "values": {"seed": 11}}},
            {"op": "regenerate", "id": "@-1", "params": {"study": shape, "values": {"seed": 12, "amount": 2.0}}},
            {"op": "regenerate", "id": "@-1", "params": {"study": shape, "values": {"seed": 13}}, "coalesce": True},
            {"op": "regenerate", "id": "@-1", "params": {"study": shape, "values": {"seed": 14}}, "coalesce": True},
            {"op": "undo"},
            {"op": "redo"},
            {"op": "regenerate", "id": "@-1", "params": None},
            {"op": "patch_layer", "id": "@-1", "patch": {"effects": [{"effect": "freehand", "params": {}}]}},
            {"op": "undo"}, {"op": "undo"}, {"op": "undo"},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": hd, "values": {"plateau": 0.3}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": {"id": "broken"}}},  # refused
        ]),
        # Seeded generators the engine lacks: the seed rolled by the document, the rest in Python.
        "door-seeded": ("family", [
            {"op": "add_generator_layer", "module": "magnetic_field", "params": {}},
            {"op": "add_generator_layer", "module": "venation", "params": {}},
            {"op": "add_generator_layer", "module": "homeostat", "params": {}},
            {"op": "add_generator_layer", "module": "second_reading", "params": {}},
            {"op": "regenerate", "id": "@-4", "params": {"seed": 4242}},
            {"op": "undo"},
            {"op": "add_generator_layer", "module": "magnetic_field", "params": {"seed": "x"}},  # refused
        ]),
        # Placement in portrait (orientation "geometry" turns, placement frames fit the turned bed).
        "door-portrait": ("family", [
            {"op": "update_project", "patch": {"view": "portrait"}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": shape, "values": {"seed": 3}}},
            {"op": "add_generator_layer", "module": "magnetic_field", "params": {"seed": 9}},
            {"op": "add_generator_layer", "module": "text", "params": {}},
            {"op": "add_generator_layer", "module": "text_fill", "params": {}},
            {"op": "update_project", "patch": {"view": "landscape"}},
        ]),
        "door-synthesis": ("family", [
            {"op": "add_generator_layer", "module": "synthesis", "params": {}},
            {"op": "add_generator_layer", "module": "hand_drift", "params": {}},
        ]),
    }


# -- without Python ---------------------------------------------------------------------------

def no_python() -> bool:
    """A project holding layers only Python makes, opened with the door turned off
    (`AXIBRIDGE_NO_DOOR=1`): it opens and resolves, those layers keep their geometry through
    every edit Rust can make, and an edit that needs Python is refused, saying it waits for it."""
    s = docops._fresh_session()
    s.add_generated_layer("gesture_studies", {"study": study("shape_atlas"), "values": {"seed": 5}})
    s.add_generated_layer("magnetic_field", {"seed": 3})
    s.add_generated_layer("rectangle", {"width": 50, "height": 30})
    folder = docops._save(s, "door-python-layers")
    ops = [
        {"op": "patch_layer", "id": "@0", "patch": {"name": "kept"}},                                       # ok
        {"op": "patch_layer", "id": "@0", "patch": {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 5, "f": 5}}},  # ok
        {"op": "regenerate", "id": "@0", "params": {"study": study("shape_atlas"), "values": {"seed": 6}}},  # waits
        {"op": "regenerate", "id": "@1", "params": None},                                                   # waits
        {"op": "patch_layer", "id": "@1", "patch": {"effects": [{"effect": "freehand", "params": {}}]}},    # ok
        {"op": "add_generator_layer", "module": "gesture_studies", "params": {}},                           # waits
        {"op": "add_generator_layer", "module": "rectangle", "params": {"width": 20, "height": 20}},        # ok (Rust)
        {"op": "delete_layers", "ids": ["@2"]},                                                             # ok
        {"op": "undo"},                                                                                     # ok
    ]
    want = [True, True, False, False, True, False, True, True, True]
    os.environ["AXIBRIDGE_NO_DOOR"] = "1"
    try:
        rs = docops.run_rust(folder, ops, True)
    finally:
        del os.environ["AXIBRIDGE_NO_DOOR"]
    problems = []
    got = [st["ok"] for st in rs[1:]]
    if got != want:
        problems.append(f"ok per step {got}, wanted {want}")
    for st in rs[1:]:
        if not st["ok"] and "waits for Python" not in (st["error"] or ""):
            problems.append(f"step {st['step']} refused without saying it waits for Python: {st['error']}")
        if not isinstance(st["resolved"], dict) or "unsupported" in st["resolved"] or "error" in st["resolved"]:
            problems.append(f"step {st['step']} did not resolve: {st['resolved']}")
    first = rs[0]["geometry"]
    ids = [l["id"] for l in rs[0]["project"]["layers"][:2]]
    for st in rs[1:]:
        for lid in ids:
            if lid in st["geometry"] and st["geometry"][lid] != first[lid]:
                problems.append(f"step {st['step']}: layer {lid} lost its geometry")
    print(f"{'PASS' if not problems else 'FAIL'} no-python               {len(ops)} steps: Python's layers keep their geometry, "
          f"edits Rust can make go through, the rest wait for Python")
    for p in problems[:6]:
        print(f"     {p}")
    return not problems


# -- the worker's start time to hello -------------------------------------------------------

def _frame(cmd: str, header: dict) -> bytes:
    def s(x: str) -> bytes:
        b = x.encode()
        return struct.pack("<I", len(b)) + b
    body = s(cmd) + s(json.dumps(header))
    return struct.pack("<Q", len(body)) + body


def _reply(f) -> tuple[int, dict]:
    (n,) = struct.unpack("<Q", f.read(8))
    b = f.read(n)
    (m,) = struct.unpack("<I", b[1:5])
    return b[0], json.loads(b[5:5 + m])


def timing(runs: int = 5) -> list[float]:
    """Seconds from spawning the worker to its `hello` reply, `runs` cold starts (the file
    cache warm after the first), then `catalog`'s time on the last."""
    out = []
    for i in range(runs):
        t = time.perf_counter()
        p = subprocess.Popen([str(REPO / ".venv" / "bin" / "python"), "-m", "axibridge.door"], cwd=REPO,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=dict(os.environ))
        p.stdin.write(_frame("hello", {}))
        p.stdin.flush()
        st, h = _reply(p.stdout)
        out.append(time.perf_counter() - t)
        assert st == 0, h
        if i == runs - 1:
            t = time.perf_counter()
            p.stdin.write(_frame("catalog", {}))
            p.stdin.flush()
            st, c = _reply(p.stdout)
            print(f"  catalog: {time.perf_counter() - t:.2f} s, {len(c['modules']['sources'])} sources, "
                  f"{len(c['modules']['effects'])} effects, studies {'yes' if c.get('gesture_studies') else 'no'}")
        p.stdin.close()
        p.wait(timeout=10)
    return out


def main(argv: list[str]) -> int:
    if "--timing" not in argv:
        docops.build_axdoc()
        common.load_modules()
        docops.SCR.mkdir(parents=True, exist_ok=True)
        table = scripts()
        names = [a for a in argv if a in table] or list(table)
        ok = all([docops.run_one(n, *table[n]) for n in names])
        if not [a for a in argv if a in table]:
            ok = no_python() and ok
        print("door layers identical to Python's" if ok else "DIFFERENCES FOUND")
        if not ok:
            return 1
    t = timing()
    print(f"  start to hello: {', '.join(f'{x:.2f}' for x in t)} s (first cold, median {sorted(t)[len(t) // 2]:.2f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
