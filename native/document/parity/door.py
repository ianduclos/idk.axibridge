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
    .venv/bin/python native/document/parity/door.py --effects    # effects through the door and the memo only

Isolation as docops: `AXIBRIDGE_CONFIG_DIR` is a fresh temp dir (set by `common` before
axibridge is imported; the door inherits it from `axdoc`), the fixture is synthetic.
"""
from __future__ import annotations

import json
import os
import shutil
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


def mosca_recording() -> tuple[str, P]:
    """A small recording with pen lifts and timing, as `mosca.prepare_recording` makes one (its compact NPZ, named by
    its hash), written into the scratch folder for the document to read."""
    import hashlib
    import numpy as np
    from axibridge import mosca
    t = np.linspace(0, 6 * np.pi, 400)
    path = np.stack([40 + 30 * np.cos(t) + t, 60 + 25 * np.sin(1.5 * t)], axis=1)
    pen = (np.arange(400) % 97) > 6
    data = mosca._compact_bytes({"path": path, "pen_down": pen, "dt": 10.0, "config_json": None,
                                  "experiment": "parity", "label": "loops"})
    name = f"{hashlib.sha256(data).hexdigest()}.npz"
    docops.SCR.mkdir(parents=True, exist_ok=True)
    out = docops.SCR / name
    out.write_bytes(data)
    return name, out


def scripts() -> dict[str, tuple[str, list]]:
    hd = study("hand_drift")
    shape = study("shape_atlas")
    from axibridge.registry import get_source
    score1 = get_source("synthesis").Params().model_dump(mode="json")["score"]
    score2 = {**score1, "seed": score1["seed"] + 7, "label": "one line, again"}
    rec, rec_path = mosca_recording()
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
        # Seeded generators: the seed rolled by the document, the rest in Python (magnetic_field in Rust since rsmag,
        # unless AXENGINE_RSMAG=0).
        "door-seeded": ("family", [
            {"op": "add_generator_layer", "module": "magnetic_field", "params": {}},
            {"op": "add_generator_layer", "module": "venation", "params": {}},
            {"op": "add_generator_layer", "module": "homeostat", "params": {}},
            {"op": "add_generator_layer", "module": "second_reading", "params": {}},
            {"op": "regenerate", "id": "@-4", "params": {"seed": 4242}},
            {"op": "undo"},
            {"op": "add_generator_layer", "module": "magnetic_field", "params": {"seed": "x"}},  # refused
        ]),
        # Placement in portrait (orientation "geometry" turns, placement frames fit the turned bed; magnetic_field's
        # frame is Rust's own since rsmag: gesture_route::placement_frame).
        "door-portrait": ("family", [
            {"op": "update_project", "patch": {"view": "portrait"}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": shape, "values": {"seed": 3}}},
            {"op": "add_generator_layer", "module": "magnetic_field", "params": {"seed": 9}},
            {"op": "add_generator_layer", "module": "text", "params": {}},
            {"op": "add_generator_layer", "module": "text_fill", "params": {}},
            {"op": "update_project", "patch": {"view": "landscape"}},
        ]),
        # Keep as a group (Gesture Studies bench, measuring devices and the measurements a study draws itself): the
        # group Python's session keeps, made through the door; one undo step; a study that keeps as one layer refused.
        "door-keep-group": ("grouped", [
            {"op": "keep_gesture_study_group", "params": {"study": hd, "values": {}, "devices": [
                {"id": "scale_ruler", "place": "margin", "side": "bottom", "size": 22.0},
                {"id": "density_isoline", "place": "under"},
                {"id": "heading_rose", "place": "beside", "side": "right", "size": 60.0}]}},
            {"op": "undo"},
            {"op": "redo"},
            {"op": "keep_gesture_study_group", "params": {"study": study("drawing_and_measure"), "values": {}}},
            {"op": "keep_gesture_study_group", "params": {"study": study("drawing_and_measure"), "values": {},
                                                          "devices": [{"id": "survey_marks", "place": "over"}]}},
            {"op": "patch_layer", "id": "@-1", "patch": {"visible": False}},
            {"op": "keep_gesture_study_group", "params": {"study": hd, "values": {}}},  # refused: keeps as one layer
            {"op": "keep_gesture_study_group", "params": {"study": hd, "values": {}, "devices": [{"id": "nope"}]}},  # refused
        ]),
        # Keep a Synthesis score as a group (the Synthesis bench), and Replace group: the kept group's members swapped
        # in place, one undo step each; replacing a group that is not a kept synthesis is refused on both sides.
        "door-keep-synthesis": ("grouped", [
            {"op": "keep_synthesis_group", "params": {"score": score1}},
            {"op": "undo"},
            {"op": "redo"},
            {"op": "keep_synthesis_group", "params": {"score": score2}, "replace": "@g-1"},
            {"op": "undo"},
            {"op": "redo"},
            {"op": "keep_synthesis_group", "params": {"score": score1}, "replace": "@g0"},  # refused: not a synthesis
        ]),
        # A Mosca recording kept as a layer, its recording stored beside it as an asset (outside history): undone and
        # redone, regenerated from the stored asset alone (the door here never prepared it), kept again from the
        # document's own asset, and an unknown recording refused on both sides.
        "door-mosca": ("family", [
            {"op": "add_generator_layer", "module": "mosca", "params": {"recording": rec, "progress": 0.5, "tolerance": 0.05},
             "assets": {rec: str(rec_path)}},
            {"op": "undo"},
            {"op": "redo"},
            {"op": "regenerate", "id": "@-1", "params": {"recording": rec, "progress": 1.0, "tolerance": 0.0}},
            {"op": "add_generator_layer", "module": "mosca", "params": {"recording": rec, "progress": 0.25}},
            {"op": "add_generator_layer", "module": "mosca", "params": {"recording": "0" * 64 + ".npz"}},
        ]),
        "door-synthesis": ("family", [
            {"op": "add_generator_layer", "module": "synthesis", "params": {}},
            {"op": "add_generator_layer", "module": "hand_drift", "params": {}},
        ]),
    }


def stateless(table: dict) -> bool:
    """A door session leaves every file in its config dir byte-identical: the door is stateless and never writes a
    machine store (pens.json above all: a keep's measure pens come back in its reply instead). Run before the pens
    are seeded, so a keep that needs pens the library lacks is part of it."""
    import hashlib
    cfg = P(os.environ["AXIBRIDGE_CONFIG_DIR"])

    def snap() -> dict:
        return {str(f.relative_to(cfg)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(cfg.rglob("*")) if f.is_file()}
    folder = docops.fixture("grouped")
    # Files the door reads and must not touch: a library with a pen of no Flexoki ink (so a keep's measure pens are
    # all missing from it), and machine settings.
    for name, body in (("pens.json", {"pens": [{"id": "c0ffee01", "name": "Check pen", "color": "#c03030"}]}),
                       ("settings.json", {"projects_root": str(cfg / "projects")})):
        if not (cfg / name).exists():
            (cfg / name).write_text(json.dumps(body, indent=2))
    ops = table["door-keep-group"][1] + [table["door-gesture"][1][0],
                                         {"op": "patch_layer", "id": "@0", "patch": {"effects": [{"effect": "hand", "params": {}}]}}]
    before = snap()
    rs = docops.run_rust(folder, ops, True)
    after = snap()
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    kept = [r for r in rs if r.get("op") == "keep_gesture_study_group" and r.get("ok")]
    ok = not changed and len(kept) >= 2
    print(f"{'PASS' if ok else 'FAIL'} door-stateless           {len(ops)} door steps ({len(kept)} group keeps): "
          + (f"config dir byte-identical ({len(before)} files)" if not changed else f"CHANGED {changed}"))
    return ok


def seed_pens(table: dict) -> None:
    """The pens a group keep chooses (a measure pen by ink colour, a pen per voice) put in the machine's library
    before either side runs, by a throwaway session: the Python side and the door share that library, and whichever
    made a missing pen first would mint an id the other side never mints."""
    from axibridge.session import Session
    for _fixture, ops in table.values():
        for op in ops:
            if op["op"] == "keep_gesture_study_group":
                try:
                    Session().keep_gesture_study_group(dict(op["params"]))
                except ValueError:
                    pass


# -- without Python ---------------------------------------------------------------------------

def no_python() -> bool:
    """A project holding layers only Python makes, opened with the door turned off
    (`AXIBRIDGE_NO_DOOR=1`): it opens and resolves, those layers keep their geometry through
    every edit Rust can make, and an edit that needs Python is refused, saying it waits for it.

    The Python-only layers: a Gesture Studies layer with measuring devices (the engine answers `NotPorted` for
    devices, slice 7 of GESTURE-PORT.md; every study itself is in Rust now), and magnetic_field with its Rust port
    switched off (`AXENGINE_RSMAG=0`, pinned for the Rust side), since every seeded generator this used to name
    (venation, magnetic_field) is in Rust by default now."""
    s = docops._fresh_session()
    s.add_generated_layer("gesture_studies", {"study": study("hand_drift"), "values": {"seed": 5}, "devices": DEVICES})
    s.add_generated_layer("magnetic_field", {"seed": 3})  # Python's: the Rust side runs with AXENGINE_RSMAG=0
    s.add_generated_layer("rectangle", {"width": 50, "height": 30})
    folder = docops._save(s, "door-python-layers")
    ops = [
        {"op": "patch_layer", "id": "@0", "patch": {"name": "kept"}},                                       # ok
        {"op": "patch_layer", "id": "@0", "patch": {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 5, "f": 5}}},  # ok
        {"op": "regenerate", "id": "@0", "params": {"study": study("hand_drift"), "values": {"seed": 6}, "devices": DEVICES}},  # waits
        {"op": "regenerate", "id": "@1", "params": None},                                                   # waits
        {"op": "patch_layer", "id": "@1", "patch": {"effects": [{"effect": "freehand", "params": {}}]}},    # ok
        {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": study("shape_atlas"), "devices": DEVICES}},  # waits
        {"op": "add_generator_layer", "module": "gesture_studies", "params": {}},                           # ok (Hand Drift, in Rust)
        {"op": "add_generator_layer", "module": "rectangle", "params": {"width": 20, "height": 20}},        # ok (Rust)
        {"op": "delete_layers", "ids": ["@2"]},                                                             # ok
        {"op": "undo"},                                                                                     # ok
    ]
    want = [True, True, False, False, True, False, True, True, True, True]
    os.environ["AXIBRIDGE_NO_DOOR"] = "1"
    rsmag = os.environ.get("AXENGINE_RSMAG")
    os.environ["AXENGINE_RSMAG"] = "0"
    try:
        rs = docops.run_rust(folder, ops, True)
    finally:
        del os.environ["AXIBRIDGE_NO_DOOR"]
        if rsmag is None:
            del os.environ["AXENGINE_RSMAG"]
        else:
            os.environ["AXENGINE_RSMAG"] = rsmag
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


#: Measuring devices on a Gesture Studies layer: the part of the bench the engine does not draw yet.
DEVICES = [{"id": "scale_ruler", "place": "margin", "side": "bottom", "size": 22.0}]


# -- effects the Rust engine lacks ----------------------------------------------------------

#: The effects of the fixture that are Python's in this run. bitmap (rsfx) and hand (rsfx2) are Rust's: their layers
#: (one a region) reopen from Rust without the memo, and their drawing must still equal the saved one. eigen_fill
#: has a Rust port too, but it is not bit-identical, so `common` pins AXENGINE_RSFX2=exact for every harness
#: process, axdoc included: eigen_fill stays Python's here, and is the layer that must wait. That pin is what keeps
#: this check meaningful now that every effect has a Rust port.
UNPORTED = ("eigen_fill",)
assert os.environ.get("AXENGINE_RSFX2") == "exact", "door.py needs common's AXENGINE_RSFX2=exact pin (eigen_fill stays Python's)"


def effect_fixture() -> P:
    """Layers carrying hand (then a Rust effect after it), bitmap, eigen_fill, and a region whose
    stack is bitmap over the layers below it. Built and saved by a Python Session. (eigen_fill is Python's
    under the harness pin; hand and bitmap are Rust's.)"""
    s = docops._fresh_session()
    a = s.add_generated_layer("rectangle", {"width": 120, "height": 80})
    b = s.add_generated_layer("polygon", {"sides": 6, "radius": 30})
    c = s.add_generated_layer("rectangle", {"width": 60, "height": 50})
    s.add_generated_layer("lissajous", {})
    r = s.add_generated_layer("rectangle", {"width": 70, "height": 50})
    s.update_layer(a.id, {"effects": [{"effect": "hand", "params": {}}, {"effect": "freehand", "params": {}}]})
    s.update_layer(b.id, {"effects": [{"effect": "bitmap", "params": {}}]})
    s.update_layer(c.id, {"effects": [{"effect": "eigen_fill", "params": {}}],
                          "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 150, "f": 60}})
    s.update_layer(r.id, {"region": True, "effects": [{"effect": "bitmap", "params": {"scale": 1.5}}],
                          "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 90, "f": 70}})
    return docops._save(s, "door-effects")


def session_open(pkg: P, no_door: bool):
    env = dict(os.environ)
    if no_door:
        env["AXIBRIDGE_NO_DOOR"] = "1"
    else:
        env.pop("AXIBRIDGE_NO_DOOR", None)
    p = subprocess.Popen([str(docops.AXDOC), "session", "--open", str(pkg)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, env=env)
    lines = []

    def ask(cmd):
        p.stdin.write(json.dumps(cmd) + "\n")
        p.stdin.flush()
        while True:
            line = p.stdout.readline()
            if not line:
                raise AssertionError("session ended")
            v = json.loads(line)
            lines.append(v)
            if v.get("reply") == cmd["cmd"]:
                return v

    w = ask({"cmd": "wait", "exact": True, "timeout": 120})
    st = ask({"cmd": "state"})
    try:
        ask({"cmd": "quit"})
    except AssertionError:
        pass
    p.wait(timeout=30)
    waits = [v for v in lines if v.get("event") == "file" and v.get("what") == "waits"]
    return w, st, waits


def effects() -> bool:
    """A project using hand, bitmap and eigen_fill (and bitmap in a region) resolves through the
    door as Python resolves it, step by step; saved, it reopens without Python from the memo,
    after a cleanup too; without the memo its Python layers wait and keep their drawing."""
    folder = effect_fixture()
    ops = [
        {"op": "noop"},
        {"op": "patch_layer", "id": "@3", "patch": {"effects": [{"effect": "hand", "params": {}}]}},  # completed through the door
        {"op": "patch_layer", "id": "@1", "patch": {"effects": [{"effect": "bitmap", "params": {"scale": 2.0}}]}},
        {"op": "undo"},
        {"op": "undo"},
    ]
    py = docops.run_python(folder, ops, True)
    rs = docops.run_rust(folder, ops, True)
    problems = docops.compare(py, rs)
    used = sorted({st["effect"] for l in py[0]["project"]["layers"] for st in l.get("effects", [])})
    print(f"{'PASS' if not problems else 'FAIL'} door-effects             {len(ops)} steps: {', '.join(used)} "
          f"(a region's stack included) resolve as Python's, bit for bit")
    for p in problems[:5]:
        print(f"     {p}")
    ok = not problems
    want = {k: v for k, v in py[0]["resolved"].items()}

    work = docops.SCR / "door-memo"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    pkg = work / "effects.axibridge"
    subprocess.run([str(docops.AXDOC), "save", str(folder), str(pkg), "--pens", str(docops.pens_file())], check=True, capture_output=True)
    dj = json.loads((pkg / "document.json").read_text())
    memo = dj.get("door_memo") or {}
    w, st, waits = session_open(pkg, no_door=True)
    got = dict(st["drawing"]["layers"]) if st.get("drawing") else {}
    good = bool(memo) and not waits and got == want and st["drawing"]["exact"]
    print(f"{'PASS' if good else 'FAIL'} memo-reopen              saved with {len(memo)} door results; reopened without Python: "
          f"{'no layer waits' if not waits else 'layers wait: ' + str(waits[0]['info']['layers'])}, exact drawing "
          f"{'equal to' if got == want else 'DIFFERENT from'} Python's resolve")
    ok = ok and good
    gc = subprocess.run([str(docops.AXDOC), "gc", str(pkg)], capture_output=True, text=True)
    vf = subprocess.run([str(docops.AXDOC), "verify", str(pkg)], capture_output=True, text=True)
    w, st, waits = session_open(pkg, no_door=True)
    got = dict(st["drawing"]["layers"]) if st.get("drawing") else {}
    good = gc.returncode == 0 and vf.returncode == 0 and not waits and got == want
    print(f"{'PASS' if good else 'FAIL'} memo-after-cleanup       gc {gc.returncode}, verify {vf.returncode}; reopened without Python, "
          f"{'equal' if got == want else 'DIFFERENT'}")
    ok = ok and good
    bare = work / "bare.axibridge"
    shutil.copytree(pkg, bare)
    dj.pop("door_memo", None)
    (bare / "document.json").write_text(json.dumps(dj, indent=1))
    w, st, waits = session_open(bare, no_door=True)
    got = dict(st["drawing"]["layers"]) if st.get("drawing") else {}
    layers = sorted(waits[0]["info"]["layers"]) if waits else []
    expect = sorted(l["id"] for l in py[0]["project"]["layers"] if any(e["effect"] in UNPORTED for e in l.get("effects", [])))
    good = layers == expect and got == {k: v for k, v in dict(json.loads(json.dumps(want))).items()}
    print(f"{'PASS' if good else 'FAIL'} no-memo-no-python        {len(layers)} layer(s) wait for Python ({'the ones with Python effects' if layers == expect else layers}); "
          f"the drawing kept {'equals' if got == want else 'DIFFERS from'} the saved one")
    return ok and good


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
    if "--effects" in argv:
        docops.build_axdoc()
        common.load_modules()
        docops.SCR.mkdir(parents=True, exist_ok=True)
        return 0 if effects() else 1
    if "--timing" not in argv:
        docops.build_axdoc()
        common.load_modules()
        docops.SCR.mkdir(parents=True, exist_ok=True)
        table = scripts()
        names = [a for a in argv if a in table] or list(table)
        quiet = stateless(table)
        seed_pens(table)
        ok = all([docops.run_one(n, *table[n]) for n in names]) and quiet
        if not [a for a in argv if a in table]:
            ok = no_python() and ok
            ok = effects() and ok
        print("door layers identical to Python's" if ok else "DIFFERENCES FOUND")
        if not ok:
            return 1
    t = timing()
    print(f"  start to hello: {', '.join(f'{x:.2f}' for x in t)} s (first cold, median {sorted(t)[len(t) // 2]:.2f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
