"""A kept finish through the file and out to the web app (docs/design/2026-12-23-finishes-bench.md).

    $MAIN/.venv/bin/python native/document/parity/finishes.py [AXDOC [PRESET]]      PRESET: e13 (default), damp, drop, scraped, pelt

Two pen shapes, a finish kept on them, saved as a package, checked, read back and saved again (same state, same undo
stack); then "Export for the web app" loaded by Python's own `project_io.load_project` and resolved by a `Session`: the
finish's layers must be there as baked layers with the lines the native app drew, on their pens. Everything in a
temporary folder with its own config; no server, no hardware.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
AXDOC = sys.argv[1] if len(sys.argv) > 1 else str(REPO / "native/document/target/release/axdoc")
PRESET = sys.argv[2] if len(sys.argv) > 2 else "e13"
NAMES = dict(damp=["Ground", "Front", "Growth", "Rings"], drop=["Ground", "Halo", "Core"], scraped=["Ground", "Second", "Third", "Top"], pelt=["Ground", "Second", "Third", "Top"]).get(PRESET, ["Innermost", "Inner", "Outer", "Edge"])
GROUP = dict(damp="Mould", drop="Mould", scraped="Worn surface", pelt="Worn surface").get(PRESET, "Grown in")
sys.path.insert(0, str(REPO))
tmp = Path(tempfile.mkdtemp(prefix="finishes-")); os.environ["AXIBRIDGE_CONFIG_DIR"] = str(tmp / "config"); (tmp / "config").mkdir()


def axdoc(*a):
    p = subprocess.run([AXDOC, *map(str, a)], capture_output=True, text=True, cwd=tmp)
    assert p.returncode == 0, (a, p.stderr[-2000:], p.stdout[-500:]); return p.stdout


def pen(x, y, w, h):
    c = lambda x, y: dict(x=x, y=y, in_handle=None, out_handle=None)
    return dict(op="add_generator_layer", module="pen", params=dict(flatten_tol=.05, subpaths=[dict(closed=True, anchors=[c(x, y), c(x + w, y), c(x + w, y + h), c(x, y + h)])]))


import axibridge.project_io as pio
from axibridge.compose import Project
from axibridge.session import Session

old = tmp / "old"; pio.save_project(Project(name="finishes", view="landscape"), {}, {}, old)
script = tmp / "script.json"
script.write_text(json.dumps([pen(20, 20, 90, 60), pen(150, 40, 60, 120), dict(op="keep_finish_group", recipe=dict(preset=PRESET, mark=.6, depth=14, spread=60, patches=.5, slide=[115, 90]), sources=["@0", "@1"], hide=True)]))
pkg, again, web = tmp / "a.axibridge", tmp / "b.axibridge", tmp / "web"
said = json.loads(axdoc("save", old, pkg, "--script", script)); steps = said["script"]; assert len(steps) == 3 and all(q["ok"] for q in steps), steps
axdoc("verify", pkg)
a = json.loads(axdoc("export-state", pkg)); axdoc("save", pkg, again); b = json.loads(axdoc("export-state", again))
assert len(a["current"]["project"]["layers"]) == 2 + len(NAMES) and a["undo"], a.keys()
assert json.dumps([a["current"], a["undo"]], sort_keys=True) == json.dumps([b["current"], b["undo"]], sort_keys=True), "the reopened document differs"
print("package: saved, verified, reopened and saved again, the same;", f"{sum(f.stat().st_size for f in pkg.rglob('*') if f.is_file()) / 1e6:.1f} MB")
axdoc("export-web", pkg, web)
raw = json.loads((web / "project.json").read_text()); kinds = [(l["name"], l["source"]["type"], l["source"]["generator"], l["visible"]) for l in raw["layers"]]; print("web folder:", kinds)
project, geometry, svg, assets, staging, _ = pio.load_project(web); s = Session()
s.project, s.project_dir, s.source_geometry, s.svg_files, s.staging_documents = project, None, geometry, svg, staging; s.clear_history()
P = s.project; R = s.resolved(); fin = [l for l in P.layers if l.source.type == "baked"]
assert [l.name for l in fin] == NAMES and all(l.source.generator is None for l in fin)
for l in fin:
    print(f"  {l.name:10} {len(R[l.id]):5} lines, pen {P.pens_used[l.pen_id].color} {P.pens_used[l.pen_id].line_diameter_mm} mm"); assert R[l.id]
assert not any(l.visible for l in P.layers if l.source.type == "generator") and P.groups[0].name == GROUP
s.update_layer(fin[0].id, {"visible": False}); s.undo()
print(f"PASS {PRESET}: the web app loads, resolves and edits it")
