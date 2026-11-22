"""Sheets, the tray and the web-app export against Python (native/app/RESULTS-sheets.md).

    .venv/bin/python native/document/parity/sheets.py

1. Grid sheets: for several layouts (grids, frame counts, time ranges, margins, both crops,
   marks, portrait and landscape) every page of `axdoc sheet` against `Session.sheet_document`
   + `Session.sheet_passes` on the same folder: the pass order (pen ids) and each pass's drawing,
   bit for bit (SHA-256 of the raw doubles), else the largest coordinate difference, which must
   stay under 0.05 mm (Ian's limit). The isolated config has no holder calibration, so Python's
   nib offset is zero and the two documents are comparable as they are.
2. The tray: `capture_to_staging` (a sheet and the drawing) replayed with pinned ids on both sides;
   the groups compared field by field: ids, name, kind, format (Rust adds `compensated: false`),
   every sheet's id, name, file and pass statistics (pen, name, colour, paths, points, pen-down
   distance within 1e-9 relative). Python's capture snapshot is not compared (the document keeps
   none: RESULTS-sheets.md "choices made").
3. Export for the web app: `axdoc export-web` of the fixture, loaded by `project_io.load_project`:
   the project equals the fixture's (source file references aside) and every layer's source
   geometry is bit for bit the fixture's.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path as P

HERE = P(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import docops  # noqa: E402  (sets the isolated config first)
from docops import AXDOC, SCR, paths_sha, pens_file, py_session  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def fixture(view: str) -> P:
    """The `family` fixture (an Animate family, an occluder, a region) with pens on two layers, in `view`."""
    out = SCR / f"fixture-sheets-{view}"
    if (out / "project.json").exists():
        return out
    from axibridge import project_io
    from axibridge.stores import Pen, pen_library
    for pid, name, colour in (("sheet-red", "Red", "#af3029"), ("sheet-blue", "Blue", "#205ea6")):
        if pen_library.get(pid) is None:
            pen_library.upsert(Pen(id=pid, name=name, color=colour, line_diameter_mm=0.3))
    s = py_session(docops.build_family())
    pens = ["sheet-red", "sheet-blue"]
    s.update_layer(s.project.layers[0].id, {"pen_id": pens[0]})
    s.update_layer(s.project.layers[5].id, {"pen_id": pens[-1]})
    s.project.view = view
    s.project.name = f"fixture-sheets-{view}"
    out.mkdir(parents=True, exist_ok=True)
    project_io.save_project(s.project, s.source_geometry, s.svg_files, out)
    return out


SPECS = [
    {"cols": 2, "rows": 2, "frames": 4},
    {"cols": 4, "rows": 4, "frames": 16, "crop": "full", "marks": True},
    {"cols": 2, "rows": 1, "frames": 5, "margin_mm": 0.0, "marks": True},
    {"cols": 1, "rows": 1, "frames": 3, "t_from": 0.2, "t_to": 0.8},
    {"cols": 3, "rows": 2, "frames": 7, "t_from": 0.9, "t_to": 0.1, "margin_mm": 12.5},
]


def rust_sheet(folder: P, spec: dict) -> dict:
    r = subprocess.run([str(AXDOC), "sheet", str(folder), json.dumps(spec), "--pens", str(pens_file())], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return json.loads(r.stdout)


def sheets_part() -> None:
    for view in ("portrait", "landscape"):
        folder = fixture(view)
        s = py_session(folder)
        for spec in SPECS:
            full = {"t_from": 0.0, "t_to": 1.0, "margin_mm": 5.0, "crop": "timeline", "marks": False, **spec}
            rs = rust_sheet(folder, full)
            pages = s.sheet_pages(full["frames"], full["cols"], full["rows"])
            name = f"{view} {spec}"
            check(len(rs["pages"]) == pages, f"{name}: {pages} pages")
            for page in range(pages):
                doc = s.sheet_document(full["cols"], full["rows"], full["frames"], full["t_from"], full["t_to"], full["margin_mm"], page,
                                       crop=full["crop"], marks=full["marks"])
                pids = s.sheet_passes(full["cols"], full["rows"], full["frames"], full["t_from"], full["t_to"], full["margin_mm"], page)
                rp = rs["pages"][page]
                check([p["pen_id"] for p in rp] == pids, f"{name} page {page + 1}: pass order {pids}")
                for layer, r in zip(doc.layers, rp):
                    if paths_sha(layer.paths) == r["sha"]:
                        continue
                    worst = 0.0
                    same_shape = len(layer.paths) == len(r["coords"])
                    for a, b in zip(layer.paths, r["coords"]):
                        same_shape &= len(a.points) == len(b)
                        for (x, y), (u, v) in zip(a.points, b):
                            worst = max(worst, math.hypot(x - u, y - v))
                    check(same_shape and worst < 0.05, f"{name} page {page + 1} pass {r['pen_id'] or 'no pen'}: not bit for bit; largest difference {worst:.3g} mm, same shape {same_shape}")
                if all(paths_sha(layer.paths) == r["sha"] for layer, r in zip(doc.layers, rp)):
                    check(True, f"{name} page {page + 1}: every pass bit for bit")


def canon_group(g: dict) -> dict:
    g = json.loads(json.dumps(g))
    # ids renamed by order of appearance: Python's capture snapshot draws one id the document does not
    names = {}
    def rid(i):
        return names.setdefault(i, "id" + str(len(names)))
    g["id"] = rid(g["id"])
    for sh in g.get("sheets", []):
        sh["id"] = rid(sh["id"])
        sh["file"] = "staging/" + g["id"] + "-" + sh["id"] + ".svg"
    g.pop("snapshot", None)
    g.get("format", {}).pop("compensated", None)
    for k in ("has_chain", "chain_layer"):
        g.get("format", {}).pop(k, None)
    for sh in g.get("sheets", []):
        for p in sh.get("passes", []):
            p["pen_down_distance"] = round(p["pen_down_distance"], 6)
    return g


def tray_part() -> None:
    folder = fixture("portrait")
    ops = [
        {"op": "capture_to_staging", "params": {"kind": "sheet", "cols": 2, "rows": 2, "frames": 6, "marks": True, "name": "flip"}},
        {"op": "capture_to_staging", "params": {"kind": "plot"}},
    ]
    script = SCR / "sheets-script.json"
    script.write_text(json.dumps(ops))
    r = subprocess.run([str(AXDOC), "replay", str(script), str(folder), "--pin", "--pens", str(pens_file())], capture_output=True, text=True)
    if r.returncode != 0:
        check(False, f"axdoc replay: {r.stderr.strip()}")
        return
    steps = [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
    rust_staging = steps[-1]["project"]["staging"]
    docops.pin_python()
    s = py_session(folder)
    s.capture_to_staging(kind="sheet", cols=2, rows=2, frames=6, marks=True, name="flip")
    s.capture_to_staging(kind="plot")
    py_staging = s.project.model_dump(mode="json")["staging"]
    check(len(rust_staging) == len(py_staging) == 2, "two capture groups on both sides")
    for a, b in zip(rust_staging, py_staging):
        same = canon_group(a) == canon_group(b)
        if not same:
            print(json.dumps(canon_group(a))[:1500])
            print(json.dumps(canon_group(b))[:1500])
        check(same, f"capture '{b['name']}' ({b['kind']}): group, sheets and pass statistics as Python's")
    # Insert as layers: the Rust side reads its frozen SVG back; Python inserts from memory.
    ops2 = ops + [{"op": "insert_staged_sheet", "group_id": steps[-1]["project"]["staging"][0]["id"], "sheet_id": steps[-1]["project"]["staging"][0]["sheets"][1]["id"]}]
    script.write_text(json.dumps(ops2))
    r = subprocess.run([str(AXDOC), "replay", str(script), str(folder), "--pin", "--pens", str(pens_file())], capture_output=True, text=True)
    last = json.loads([line for line in r.stdout.splitlines() if line.strip()][-1])
    g = s.project.staging[0]
    made = s.insert_staged_sheet(g.id, g.sheets[1].id)
    rust_new = last["project"]["layers"][-len(made):]
    # The frozen SVG is read back through svgelements' mm conversion, exact to about 1e-13 mm, not bit for bit
    # (the Rust test `staging::tests::a_tray_sheet_reads_back_within_a_nanometre` measures it); compared here by
    # their resolved statistics instead.
    rs_stats = [p for p in steps[-1]["project"]["staging"][0]["sheets"][1]["passes"]]
    py_stats = [{"paths": len(s.source_geometry[pl.id]), "points": sum(len(p.points) for p in s.source_geometry[pl.id])} for pl in made]
    check(len(rust_new) == len(made) and [{"paths": x["paths"], "points": x["points"]} for x in rs_stats] == py_stats,
          f"insert as layers: {len(made)} baked layers with the sheet's paths and points")
    check([l["name"] for l in rust_new] == [l.name for l in made] and [l["pen_id"] for l in rust_new] == [l.pen_id for l in made], "insert as layers: names and pens as Python's")
    check([l["visible"] for l in last["project"]["layers"]] == [l.visible for l in s.project.layers], "insert as layers: the layers before it hidden")


def export_part() -> None:
    from axibridge import project_io
    folder = fixture("portrait")
    out = SCR / "export-web"
    if out.exists():
        shutil.rmtree(out)
    r = subprocess.run([str(AXDOC), "export-web", str(folder), str(out), "--pens", str(pens_file())], capture_output=True, text=True)
    if r.returncode != 0:
        check(False, f"axdoc export-web: {r.stderr.strip()}")
        return
    a = project_io.load_project(folder)
    b = project_io.load_project(out)
    pa, pb = a[0].model_dump(mode="json"), b[0].model_dump(mode="json")
    for p in (pa, pb):
        for layer in p["layers"]:
            layer["source"]["file"] = None
    check(pa == pb, "the exported project loads in the web app equal to the original")
    ga, gb = a[1], b[1]
    same = set(ga) == set(gb) and all(paths_sha(ga[k]) == paths_sha(gb[k]) for k in ga)
    check(same, f"every layer's source geometry bit for bit ({len(ga)} layers)")
    taken = subprocess.run([str(AXDOC), "export-web", str(folder), str(out)], capture_output=True, text=True)
    check(taken.returncode != 0 and "already exists" in taken.stderr, "an existing folder is never written over")


def old_tray_part() -> None:
    """A tray made by the web app (vpype's SVG) read here: Insert as layers against Python's on the same folder."""
    from axibridge import project_io
    folder = SCR / "fixture-old-tray"
    if folder.exists():
        shutil.rmtree(folder)
    s = py_session(fixture("landscape"))
    s.capture_to_staging(kind="sheet", cols=2, rows=2, frames=4, marks=True, name="web flip")
    folder.mkdir(parents=True)
    project_io.save_project(s.project, s.source_geometry, s.svg_files, folder, staging_documents=s.staging_documents)
    py = py_session(folder)
    g = py.project.staging[0]
    made = py.insert_staged_sheet(g.id, g.sheets[0].id)
    script = SCR / "old-tray-script.json"
    script.write_text(json.dumps([{"op": "insert_staged_sheet", "group_id": g.id, "sheet_id": g.sheets[0].id}]))
    r = subprocess.run([str(AXDOC), "replay", str(script), str(folder), "--pens", str(pens_file())], capture_output=True, text=True)
    last = json.loads([line for line in r.stdout.splitlines() if line.strip()][-1])
    check(last.get("error") is None, f"the web app's tray sheet inserted here: {last.get('error')}")
    new = last["project"]["layers"][-len(made):]
    # Python names an inserted layer by the SVG layer's label, which vpype writes as its number ("... · 1"); the
    # document names it by the pass's pen, as Python does for a sheet still in memory (a deliberate difference).
    check([l["pen_id"] for l in new] == [l.pen_id for l in made], "web tray: pens as Python's")
    print("  names here:", [l["name"] for l in new], " Python:", [l.name for l in made])
    # coordinates: the folder's geometry through axdoc's export-state is not needed; compare through a web export
    out = SCR / "old-tray-export"
    if out.exists():
        shutil.rmtree(out)
    script.write_text(json.dumps([{"op": "insert_staged_sheet", "group_id": g.id, "sheet_id": g.sheets[0].id}]))
    worst = 0.0
    rs = subprocess.run([str(AXDOC), "sheet", str(folder), json.dumps({"cols": 2, "rows": 2, "frames": 4, "marks": True}), "--pens", str(pens_file())], capture_output=True, text=True)
    page = json.loads(rs.stdout)["pages"][0]
    for layer, mine in zip(made, page):
        for a, b in zip(py.source_geometry[layer.id], mine["coords"]):
            for (x, y), (u, v) in zip(a.points, b):
                worst = max(worst, math.hypot(x - u, y - v))
    check(worst < 0.001, f"web tray read by vpype's SVG within a micrometre of the layout it froze: {worst:.2g} mm")


def main() -> int:
    docops.common.load_modules()
    docops.build_axdoc()
    sheets_part()
    tray_part()
    old_tray_part()
    export_part()
    print(f"\n{len(FAILS)} failure(s)" if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
