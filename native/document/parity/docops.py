"""The document-operation parity harness (native/DOCUMENT.md J step 4, risk H1).

Replays the same script of edits on a Python `Session` and on the Rust `Document`
(`axdoc replay`), and compares after EVERY step: the project JSON (`model_dump(mode="json")`,
types included: 3 is not 3.0), every layer's source geometry as raw bits, the resolved drawing
(`Session.resolved()` vs the document's Exact resolve), `can_undo`, `can_redo`, whether the step
was refused, and the revision delta (`edit_rev` vs `rev`).

    .venv/bin/python native/document/parity/docops.py            # every script
    .venv/bin/python native/document/parity/docops.py NAME ...   # some scripts
    .venv/bin/python native/document/parity/docops.py --list
    .venv/bin/python native/document/parity/docops.py --random N # N extra random scripts per fixture
    .venv/bin/python native/document/parity/docops.py --catalog  # data/modules.json fresh vs the registry

Isolation: `AXIBRIDGE_CONFIG_DIR` is a fresh temp dir (set by the engine harness's `common`
before axibridge is imported); real projects are only ever read from scratch COPIES of
~/AxidrawProjects (`common.copy_project`); the synthetic fixture is built in the scratch dir.

Pinned randomness: new ids are `f0000000`, `f0000001`, ... on both sides (`uuid.uuid4`
patched; `axdoc --pin`), and seed rolls follow `a + (n*7919 + 13) % (b - a + 1)`. Python mints
ids in set-iteration order in places (`duplicate_selection`), so ids of that form are compared
canonically: renamed by their order of appearance (layers, then groups) on each side.

Tween layers' source geometry is not compared: Python writes every tween materialisation
back into `source_geometry` as derived state, the document never stores it; the resolved
drawing is compared instead.

Deliberate differences (DOCUMENT.md B2), so never scripted: an edit Python checkpoints before
refusing (`update_layer` with an unknown key) leaves an empty undo step there and none in the
document. History imported from the folder: Python restores `history/`, the document does not
in stage 1, so the Python session's history is cleared after load.
"""
from __future__ import annotations

import hashlib
import json
import random as _random
import re
import struct
import subprocess
import sys
import types
import uuid
from pathlib import Path as P

HERE = P(__file__).resolve().parent
DOCUMENT = HERE.parent
REPO = DOCUMENT.parents[1]
sys.path.insert(0, str(REPO / "native" / "engine" / "parity"))
import common  # noqa: E402  (sets AXIBRIDGE_CONFIG_DIR before axibridge is imported)

AXDOC = DOCUMENT / "target" / "release" / "axdoc"
SCR = common.SCRATCH / "docops"
NEW_ID = re.compile(r"^f[0-9a-f]{7}$")
_REAL_UUID4 = uuid.uuid4


# -- pinned randomness (Python side) ------------------------------------------------------

class _Pinned:
    def __init__(self):
        self.n = 0
        self.k = 0

    def uuid4(self):
        h = f"f{self.n:07x}" + "0" * 24
        self.n += 1
        return types.SimpleNamespace(hex=h)

    def randint(self, a, b):
        v = a + (self.k * 7919 + 13) % (b - a + 1)
        self.k += 1
        return v


def pin_python():
    import axibridge.session as session_mod
    pinned = _Pinned()
    uuid.uuid4 = pinned.uuid4
    # `Random` for `_misregister` (string-seeded, not pinned: the document reproduces it).
    session_mod.random = types.SimpleNamespace(randint=pinned.randint, Random=_random.Random)
    return pinned


# -- hashes, as `replay::paths_sha` ---------------------------------------------------------

def paths_sha(paths) -> str:
    b = bytearray(struct.pack("<Q", len(paths)))
    for p in paths:
        pts = list(p.points)
        b += bytes([1 if p.filled else 0]) + struct.pack("<Q", len(pts))
        for x, y in pts:
            b += struct.pack("<dd", float(x), float(y))
    return hashlib.sha256(bytes(b)).hexdigest()


# -- fixtures ------------------------------------------------------------------------------

REAL = ["angels", "earlobe", "teste", "anim test"]


def _fresh_session():
    import axibridge.session as session_mod
    from axibridge.session import Session
    uuid.uuid4 = _REAL_UUID4
    session_mod.random = _random
    _random.seed(7)
    return Session()


def _save(s, name: str) -> P:
    from axibridge import project_io
    out = SCR / f"fixture-{name}"
    s.project.name = f"fixture-{name}"
    out.mkdir(parents=True, exist_ok=True)
    project_io.save_project(s.project, s.source_geometry, s.svg_files, out)
    return out


def build_family() -> P:
    """A synthetic project with what the real ones lack: an Animate family (a tween owning
    its keys), an occluder, a region, a filled-effect layer. No groups (the `grouped` fixture has
    them; tweens inside groups resolve in Rust since 2026-11-23). Built with the Python Session,
    saved by `project_io.save_project`, in the scratch dir.
    Layers after load: 0 rect, 1 polygon (occluder), 2 key B, 3 key A, 4 tween, 5 grid, 6 region."""
    if (SCR / "fixture-family" / "project.json").exists():
        return SCR / "fixture-family"
    s = _fresh_session()
    s.add_generated_layer("rectangle", {"width": 120, "height": 80})
    b = s.add_generated_layer("polygon", {"sides": 6, "radius": 30})
    c = s.add_generated_layer("lissajous", {})
    d = s.add_generated_layer("grid", {})
    e = s.add_generated_layer("rectangle", {"width": 40, "height": 40})
    s.update_layer(b.id, {"occluder": True, "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 30, "f": 20}})
    s.update_layer(d.id, {"effects": [{"effect": "freehand", "params": {}}]})
    s.update_layer(e.id, {"region": True, "effects": [{"effect": "coherent_jitter", "params": {}}]})
    s.animate_layer(c.id)
    return _save(s, "family")


def build_grouped() -> P:
    """Nested groups with placements, an occluder inside a group, no tweens.
    Layers: 0 rect, 1 polygon (occluder), 2 lissajous, 3 grid, 4 rect; groups: g0 "pair"
    (layers 0, 1, placed), g1 "outer" (holds g0), g2 "tail" (layers 3, 4)."""
    if (SCR / "fixture-grouped" / "project.json").exists():
        return SCR / "fixture-grouped"
    s = _fresh_session()
    a = s.add_generated_layer("rectangle", {"width": 120, "height": 80})
    b = s.add_generated_layer("polygon", {"sides": 6, "radius": 30})
    s.add_generated_layer("lissajous", {})
    d = s.add_generated_layer("grid", {})
    e = s.add_generated_layer("rectangle", {"width": 40, "height": 40})
    s.update_layer(b.id, {"occluder": True, "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 30, "f": 20}})
    s.update_layer(d.id, {"effects": [{"effect": "freehand", "params": {}}]})
    g = s.create_group([{"kind": "layer", "id": a.id}, {"kind": "layer", "id": b.id}], "pair")
    s.create_group([{"kind": "group", "id": g.id}], "outer")
    s.create_group([{"kind": "layer", "id": d.id}, {"kind": "layer", "id": e.id}], "tail")
    s.update_group(g.id, {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 5, "f": -3}})
    return _save(s, "grouped")


def build_fill() -> P:
    """Pen layers whose lines bound faces for the Fill tool: a square, a ring (a square with a square hole), a circle
    of four arcs, and an open square with a 1 mm gap in its top edge (closed by Gap)."""
    if (SCR / "fixture-fill" / "project.json").exists():
        return SCR / "fixture-fill"
    s = _fresh_session()
    k = 0.5522847498 * 15
    corner = lambda x, y: {"x": x, "y": y, "in_handle": None, "out_handle": None}  # noqa: E731
    sq = lambda x, y, w: {"anchors": [corner(x, y), corner(x + w, y), corner(x + w, y + w), corner(x, y + w)], "closed": True}  # noqa: E731
    circle = {"anchors": [
        {"x": 200.0, "y": 35.0, "in_handle": [-k, 0.0], "out_handle": [k, 0.0]},
        {"x": 215.0, "y": 50.0, "in_handle": [0.0, -k], "out_handle": [0.0, k]},
        {"x": 200.0, "y": 65.0, "in_handle": [k, 0.0], "out_handle": [-k, 0.0]},
        {"x": 185.0, "y": 50.0, "in_handle": [0.0, k], "out_handle": [0.0, -k]}], "closed": True}
    opened = {"anchors": [corner(161.0, 120.0), corner(200.0, 120.0), corner(200.0, 160.0), corner(160.0, 160.0), corner(160.0, 120.0)], "closed": False}
    s.add_generated_layer("pen", {"subpaths": [sq(20.0, 20.0, 50.0)]})
    s.add_generated_layer("pen", {"subpaths": [sq(90.0, 20.0, 60.0), sq(110.0, 40.0, 20.0)]})
    s.add_generated_layer("pen", {"subpaths": [circle]})
    s.add_generated_layer("pen", {"subpaths": [opened]})
    return _save(s, "fill")


def build_images() -> P:
    """Image assets for colour separation and clip-follow (native/app/RESULTS-images.md): a colourful still
    `swatch.png` (48 x 32, every hue across, light to dark down) and a three-frame sequence `clip#` (JPEGs). One plain
    layer so the project is not empty."""
    if (SCR / "fixture-images" / "project.json").exists():
        return SCR / "fixture-images"
    import colorsys
    import io as _io
    from PIL import Image
    s = _fresh_session()
    img = Image.new("RGB", (48, 32))
    for x in range(48):
        for y in range(32):
            r, g, b = colorsys.hls_to_rgb(x / 48, 0.15 + 0.7 * y / 31, 0.9)
            img.putpixel((x, y), (round(r * 255), round(g * 255), round(b * 255)))
    buf = _io.BytesIO()
    img.save(buf, "PNG")
    assets = {"swatch.png": buf.getvalue()}
    for i in range(3):
        f = Image.new("L", (40, 30))
        for x in range(40):
            for y in range(30):
                f.putpixel((x, y), (x * 6 + y * 3 * (i + 1)) % 256)
        b = _io.BytesIO()
        f.save(b, "JPEG", quality=85)
        assets[f"clip#{i:04d}.jpg"] = b.getvalue()
    s.add_generated_layer("rectangle", {"width": 30, "height": 20})
    from axibridge import project_io
    out = SCR / "fixture-images"
    s.project.name = "fixture-images"
    out.mkdir(parents=True, exist_ok=True)
    project_io.save_project(s.project, s.source_geometry, s.svg_files, out, assets=assets)
    return out


#: `compose.js` SEPARATION_MODES and TONE_BANDS, as the native Separate row offers them.
SEPARATION_MODES = {
    "cmyk": [["yellow", "y"], ["magenta", "m"], ["cyan", "c"], ["black", "k"]],
    "cmy": [["yellow", "y"], ["magenta", "m"], ["cyan", "c"]],
    "rgb": [["red", "r"], ["green", "g"], ["blue", "b"]],
    "hsl": [["hue", "h"], ["saturation", "s"], ["lightness", "l"]],
}
TONE_BANDS = [["lights", {"tone_from": 0, "tone_to": 0.34}], ["mids", {"tone_from": 0.34, "tone_to": 0.67}], ["darks", {"tone_from": 0.67, "tone_to": 1}]]


def fixture(name: str) -> P:
    if name == "images":
        return build_images()
    if name == "fill":
        return build_fill()
    if name == "family":
        return build_family()
    if name == "grouped":
        return build_grouped()
    return common.copy_project(common.PROJECTS_SRC / name)


# -- the Python side -----------------------------------------------------------------------

def py_session(folder: P):
    from axibridge import project_io
    from axibridge.assets import asset_store
    from axibridge.session import Session
    project, geometry, svg, assets, staging, _h = project_io.load_project(folder)
    s = Session()
    s.project = project
    s.project_dir = None  # never let anything save back
    s.source_geometry = geometry
    s.svg_files = svg
    s.staging_documents = staging
    asset_store.replace_all(assets)
    s.clear_history()
    return s


def py_bind(s, v):
    if isinstance(v, str) and v.startswith("@"):
        groups = v.startswith("@g")
        try:
            i = int(v[2:] if groups else v[1:])
        except ValueError:
            return v
        items = s.project.groups if groups else s.project.layers
        try:
            return items[i].id
        except IndexError:
            return v
    if isinstance(v, list):
        return [py_bind(s, x) for x in v]
    if isinstance(v, dict):
        return {k: py_bind(s, x) for k, x in v.items()}
    return v


def py_apply(s, op):
    from axibridge import compose
    op = py_bind(s, op)
    name = op["op"]
    if name == "patch_layer":
        return s.update_layer(op["id"], op["patch"])
    if name == "regenerate":
        return s.regenerate_layer(op["id"], op.get("params"), coalesce=op.get("coalesce", False))
    if name == "add_generator_layer":
        if op.get("assets") and op["module"] == "mosca":
            # The Mosca bench prepared the recording: in Python its bytes sit in the process's cache until a keep
            # stores them (the document receives the bench's copy as a file).
            from axibridge import mosca
            for asset, path in op["assets"].items():
                mosca._cache_put(asset, open(path, "rb").read())
        return s.add_generated_layer(op["module"], op.get("params") or {})
    if name == "delete_layers":
        return s.delete_layers(op["ids"], cascade=op.get("cascade", True))
    if name == "delete_targets":
        return s.delete_selection(op["targets"])
    if name == "duplicate_layer":
        return s.duplicate_layer(op["id"])
    if name == "duplicate_targets":
        return s.duplicate_selection(op["targets"])
    if name == "group_targets":
        return s.create_group(op["targets"], op.get("name", "Group"))
    if name == "ungroup_targets":
        return s.ungroup_selection(op["targets"])
    if name == "transform_targets":
        return s.transform_selection(op["targets"], compose.Affine.model_validate(op["delta"]))
    if name == "patch_group":
        return s.update_group(op["id"], op["patch"])
    if name == "reorder_layers":
        return s.reorder_layers(op["ids"])
    if name == "reparent_targets":
        return s.reparent_selection(op["targets"], op.get("parent_id"), op.get("before_id"))
    if name == "keep_gesture_study_group":
        return s.keep_gesture_study_group(op["params"])
    if name == "keep_synthesis_group":
        return s.keep_synthesis(op["params"], op.get("replace"))
    if name == "append_shape_op":
        return s.append_shape_op(op["id"], op["shape"])
    if name == "insert_gallery_asset":
        from axibridge.model import Path
        paths = [Path(points=[tuple(pt) for pt in q["points"]], filled=q.get("filled", False)) for q in op["paths"]]
        return s.insert_gallery_asset(op["name"], paths)
    if name == "add_fill_layer":
        return s.add_fill_layer(point=tuple(op["point"]), revision=op.get("revision", s.edit_rev), gap_mm=op.get("gap_mm", 0.0),
                                detail=op.get("detail", 1.0), fill_effect=op.get("fill_effect"), outline=op.get("outline", True))
    if name == "update_project":
        from axibridge.api import ProjectPatch
        return s.update_project(ProjectPatch.model_validate(op["patch"]).model_dump(exclude_none=True))
    if name == "set_bed":
        return s.set_bed(op["width"], op["height"])
    if name == "animate_layer":
        return s.animate_layer(op["id"])
    if name == "unanimate_layer":
        return s.unanimate_layer(op["id"])
    if name == "add_chain_keyframe":
        return s.add_chain_keyframe(op["id"])
    if name == "remove_chain_keyframe":
        return s.remove_chain_keyframe(op["id"], op["key"])
    if name == "reorder_chain_keyframes":
        return s.reorder_chain_keyframes(op["id"], op["ids"])
    if name == "set_tween_params":
        return s.set_tween_params(op["id"], op["values"])
    if name == "separate":
        plates = op.get("plates")
        if plates is None:
            mode = op["mode"]
            plates = ([{"name": n, "params": p} for n, p in TONE_BANDS] if mode == "tone"
                      else [{"name": n, "params": {"channel": c}} for n, c in SEPARATION_MODES[mode]])
        return s.add_separation_stack(op["module"], op.get("params") or {}, plates, op.get("misregistration_mm", 0.0), op.get("seed", 0))
    if name == "set_visibility":
        # No Session method: the web sends update_layer(id, {visible}) per layer. The reference is update_layer's
        # writes for `visible` (inherited_visible set true with it) under ONE checkpoint, validated first.
        wanted = [(py_bind(s, k), v) for k, v in op["visible"].items()]
        with s._lock:
            layers = [(s.project.layer(k), v) for k, v in wanted]
            if any(v and l.animation_owner_id for l, v in layers):
                raise RuntimeError("visibility and occlusion belong to the animation master")
            todo = [(l, v) for l, v in layers if not (l.visible == v and l.inherited_visible)]
            if not todo:
                raise ValueError("those layers are already shown that way")
            s._checkpoint()
            for l, v in todo:
                l.visible = v
                l.inherited_visible = True
        return None
    if name == "create_tween_layer":
        return s.create_tween_layer(op["a"], op["b"])
    if name == "explode_tween":
        return s.explode_tween(op["id"])
    if name == "undo":
        if not s.undo():
            raise RuntimeError("nothing to undo")
        return None
    if name == "redo":
        if not s.redo():
            raise RuntimeError("nothing to redo")
        return None
    if name == "noop":
        return None
    raise ValueError(f"unknown op {name}")


def py_step(s, step, op, error, want_resolve, master_t=None):
    geometry = {l.id: paths_sha(s.source_geometry[l.id]) for l in s.project.layers if l.id in s.source_geometry}
    resolved = None
    if want_resolve:
        try:
            resolved = {k: paths_sha(v) for k, v in s.resolved(master_t=master_t).items()}
        except Exception as e:  # noqa: BLE001
            resolved = {"error": f"{type(e).__name__}: {e}"}
    return {
        "step": step, "op": op, "ok": error is None, "error": error, "rev": s.edit_rev,
        "can_undo": s.can_undo(), "can_redo": s.can_redo(),
        "project": json.loads(s.project.model_dump_json()), "geometry": geometry, "resolved": resolved,
    }


def run_python(folder: P, ops: list, resolve: bool) -> list:
    s = py_session(folder)
    pin_python()  # after the Session: its own construction mints a uuid
    out = [py_step(s, 0, "import", None, resolve)]
    for i, op in enumerate(ops):
        try:
            py_apply(s, op)
            error = None
        except Exception as e:  # noqa: BLE001
            error = f"{type(e).__name__}: {e}"
        out.append(py_step(s, i + 1, op["op"], error, resolve and op.get("resolve", True), op.get("master_t")))
    return out


def pens_file() -> P:
    from axibridge.stores import pen_library
    f = SCR / "pens.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"pens": [p.model_dump() for p in pen_library.all()]}))
    return f


def run_rust(folder: P, ops: list, resolve: bool) -> list:
    script = SCR / "script.json"
    script.write_text(json.dumps(ops))
    args = [str(AXDOC), "replay", str(script), str(folder), "--pin", "--pens", str(pens_file()), "--budget-points", "500000"]
    if resolve:
        args.append("--resolve")
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"axdoc failed: {r.stderr.strip()}")
    return [json.loads(line) for line in r.stdout.splitlines() if line.strip()]


# -- comparison ----------------------------------------------------------------------------

def canonical(step: dict) -> dict:
    """New ids (`f???????`) renamed by order of appearance: layers, then groups."""
    names: dict[str, str] = {}
    proj = step["project"]
    for item in [*proj.get("layers", []), *proj.get("groups", [])]:
        i = item.get("id")
        if isinstance(i, str) and NEW_ID.match(i) and i not in names:
            names[i] = f"<new{len(names)}>"

    def walk(v):
        if isinstance(v, str):
            return names.get(v, v)
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, dict):
            return {names.get(k, k): walk(x) for k, x in v.items()}
        return v

    return {k: walk(v) for k, v in step.items()}


#: Scripts compared within a tolerance (mm) instead of bit for bit, and why. The Fill tool's curve fit sums in order
#: where numpy sums pairwise, so a fitted handle can differ in its last bits (seen: 1.6e-14 mm); Ian's ruling allows
#: under 0.05 mm. In these scripts the fitted layers' geometry and resolve hashes are set aside (their params are
#: compared within the tolerance); every other layer, and every structural field, is still compared bit for bit.
TOLERANT = {"fill-face": 1e-6}
TOLERANCE = 0.0


def diff(a, b, path="") -> str | None:
    """The first difference between two JSON values, types strict (int / float / bool); floats within TOLERANCE."""
    if type(a) is not type(b):
        return f"{path or '/'}: {type(a).__name__} {a!r:.80} vs {type(b).__name__} {b!r:.80}"
    if isinstance(a, dict):
        for k in a.keys() | b.keys():
            if k not in a or k not in b:
                return f"{path}/{k}: missing on the {'python' if k not in a else 'rust'} side"
        for k in a:
            d = diff(a[k], b[k], f"{path}/{k}")
            if d:
                return d
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: length {len(a)} vs {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return None
    if isinstance(a, float) and TOLERANCE and abs(a - b) <= TOLERANCE:
        return None
    if a != b and not (isinstance(a, float) and a != a and b != b):
        return f"{path or '/'}: {a!r:.80} vs {b!r:.80}"
    return None


#: What the engine refuses to resolve today, whatever the document does: a project with groups
#: and tweens (`tween.rs` `needs_group_frames`). Such a step's state is still compared; its
#: resolve cannot be, and is counted and printed as skipped.
ENGINE_GAPS: set[str] = set()  # "tween-groups" closed 2026-11-23 (engine tween_frames / tween_source_correction)
SKIPPED: list[str] = []


def compare(py: list, rs: list) -> list[str]:
    problems = []
    if len(py) != len(rs):
        return [f"steps: python {len(py)}, rust {len(rs)}"]
    for i, (p, r) in enumerate(zip(py, rs)):
        p, r = canonical(p), canonical(r)
        where = f"step {i} ({p['op']})"
        if p["ok"] != r["ok"]:
            problems.append(f"{where}: python {'ok' if p['ok'] else 'refused: ' + str(p['error'])}, "
                            f"rust {'ok' if r['ok'] else 'refused: ' + str(r['error'])}")
            break
        for k in ("can_undo", "can_redo"):
            if p[k] != r[k]:
                problems.append(f"{where}: {k} python {p[k]} rust {r[k]}")
        if i and (p["rev"] - py[i - 1]["rev"]) != (r["rev"] - rs[i - 1]["rev"]):
            problems.append(f"{where}: revision delta python {p['rev'] - py[i - 1]['rev']} rust {r['rev'] - rs[i - 1]['rev']}")
        d = diff(p["project"], r["project"], "project")
        if d:
            problems.append(f"{where}: {d}")
        # Tween geometry is derived state: Python writes each materialisation back into
        # source_geometry when it resolves; the document never stores it (the engine
        # materialises at every resolve). The resolved drawing below covers it.
        tweens = {l["id"] for l in p["project"]["layers"] if l["source"]["type"] == "tween"}
        fitted = {l["id"] for l in p["project"]["layers"] if l["name"] == "Found face"} if TOLERANCE else set()
        tweens |= fitted
        strip = lambda g: {k: v for k, v in g.items() if k not in tweens}  # noqa: E731
        d = diff(strip(p["geometry"]), strip(r["geometry"]), "geometry")
        if d:
            problems.append(f"{where}: {d}")
        if p["resolved"] is not None and r["resolved"] is not None:
            if "unsupported" in r["resolved"] and set(r["resolved"]["unsupported"]) <= ENGINE_GAPS:
                SKIPPED.append(f"{where}: resolve not compared, engine gap {r['resolved']['unsupported']}")
            elif "unsupported" in r["resolved"]:
                problems.append(f"{where}: rust cannot resolve: {r['resolved']['unsupported']}")
            else:
                aside = lambda g: {k: v for k, v in g.items() if k not in fitted}  # noqa: E731
                d = diff(aside(p["resolved"]), aside(r["resolved"]), "resolved")
                if d:
                    problems.append(f"{where}: {d}")
        if problems:
            break
    return problems


# -- scripts -------------------------------------------------------------------------------

T = lambda kind, i: {"kind": kind, "id": i}  # noqa: E731
L = lambda i: T("layer", i)  # noqa: E731
G = lambda i: T("group", i)  # noqa: E731
MOVE = {"a": 1, "b": 0, "c": 0, "d": 1, "e": 7.5, "f": -2.25}
TURN = {"a": 0.0, "b": 1.0, "c": -1.0, "d": 0.0, "e": 150, "f": 20}

def _corner(x, y):
    return {"x": x, "y": y, "in_handle": None, "out_handle": None, "join": "corner"}


def bent(k):
    """The middle anchor of PEN3 with symmetric arms `k` steps long: one frame of a bend drag."""
    middle = {"x": 80.5, "y": 20.25, "in_handle": [-4.0 * k, -6.5], "out_handle": [4.0 * k, 6.5], "join": "symmetric"}
    return {"anchors": [_corner(20.5, 20.25), middle, _corner(80.5, 70.75)], "closed": False}


PEN3 = {"anchors": [_corner(20.5, 20.25), _corner(80.5, 20.25), _corner(80.5, 70.75)], "closed": False}
PEN3_MOVED = {"anchors": [_corner(25.5, 20.25), _corner(80.5, 20.25), _corner(80.5, 70.75)], "closed": False}
PEN4_CLOSED = {"anchors": [_corner(20.5, 20.25), _corner(80.5, 20.25), _corner(80.5, 70.75), _corner(20.5, 70.75)], "closed": True}
PEN2 = {"anchors": [_corner(100.5, 100.25), _corner(150.5, 120.75)], "closed": False}


def SQUARE(x, y, w):  # noqa: N802
    return {"anchors": [_corner(x, y), _corner(x + w, y), _corner(x + w, y + w), _corner(x, y + w)], "closed": True}


def STROKE(y):  # noqa: N802
    return [[10.5, y, 0.0], [40.5, y + 5.5, 0.125], [70.5, y, 0.3125]]


SCRIPTS: dict[str, tuple[str, list]] = {
    # row 1, 11: patch_layer
    "patch-basic": ("earlobe", [
        {"op": "patch_layer", "id": "@1", "patch": {"name": "renamed"}},
        {"op": "patch_layer", "id": "@1", "patch": {"visible": False}},
        {"op": "patch_layer", "id": "@2", "patch": {"transform": MOVE}},
        {"op": "patch_layer", "id": "@3", "patch": {"occluder": True, "occlusion_margin_mm": 1}},
        {"op": "patch_layer", "id": "@3", "patch": {"receives_groups": ["A"], "occlude_groups": ["B"]}},
        {"op": "patch_layer", "id": "@0", "patch": {"draw": False, "receives_occlusion": False}},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "patch_layer", "id": "@1", "patch": {"effects": [{"effect": "freehand", "params": {"amplitude": 0.8}}]}},
        {"op": "patch_layer", "id": "@1", "patch": {"effect_seed": 12345}},
        {"op": "patch_layer", "id": "@2", "patch": {"group_id": "x"}},          # refused before anything
        {"op": "patch_layer", "id": "nope", "patch": {"name": "x"}},             # unknown layer
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "undo"},
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"},                          # past the start: refused
        {"op": "redo"}, {"op": "redo"},
        {"op": "patch_layer", "id": "@0", "patch": {"name": "branch"}},          # clears redo
        {"op": "redo"},
    ]),
    "patch-effects-angels": ("angels", [
        {"op": "patch_layer", "id": "@1", "patch": {"effects": [{"effect": "freehand", "params": {"amplitude": 1.2}}]}},
        {"op": "patch_layer", "id": "@1", "patch": {"effects": [{"effect": "freehand", "enabled": False, "params": {}}]}},
        {"op": "patch_layer", "id": "@4", "patch": {"occlusion_margin_mm": -1.5}},
        {"op": "patch_layer", "id": "@5", "patch": {"pen_id": "nosuchpen"}},
        {"op": "undo"}, {"op": "redo"}, {"op": "undo"}, {"op": "undo"},
    ]),
    "patch-teste-region": ("teste", [
        {"op": "patch_layer", "id": "@4", "patch": {"region": True, "region_boundary": "continuous"}},
        {"op": "patch_layer", "id": "@3", "patch": {"effects": [{"effect": "fat_tube", "params": {"width": 2.0}}]}},
        {"op": "undo"},
        {"op": "patch_layer", "id": "@0", "patch": {"transform": TURN}},
    ]),
    # row 2: regenerate, with coalescing
    "regenerate": ("earlobe", [
        {"op": "regenerate", "id": "@3"},
        {"op": "regenerate", "id": "@3", "params": {"seed": 7}, "coalesce": True},
        {"op": "regenerate", "id": "@3", "params": {"seed": 8}, "coalesce": True},
        {"op": "regenerate", "id": "@3", "params": {"seed": 9}, "coalesce": True},
        {"op": "undo"},                                 # back before the run
        {"op": "redo"},
        {"op": "regenerate", "id": "@3", "params": {"seed": 10}, "coalesce": True},
        {"op": "regenerate", "id": "@3", "params": {"seed": 11}, "coalesce": "drag-1"},
        {"op": "regenerate", "id": "@3", "params": {"seed": 12}, "coalesce": "drag-1"},
        {"op": "regenerate", "id": "@3", "params": {"seed": 13}, "coalesce": "drag-2"},
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"},
        {"op": "regenerate", "id": "@3", "params": {"seed": 14}, "coalesce": True},
        {"op": "patch_layer", "id": "@3", "patch": {"name": "between"}},
        {"op": "regenerate", "id": "@3", "params": {"seed": 15}, "coalesce": True},
        {"op": "undo"}, {"op": "undo"},
    ]),
    "regenerate-teste": ("teste", [
        {"op": "regenerate", "id": "@4", "params": {"width": 90, "height": 60}},
        {"op": "regenerate", "id": "@0"},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
    ]),
    # row 4: add a generator layer (seed roll, placement, portrait turn)
    "add-layers": ("earlobe", [
        {"op": "add_generator_layer", "module": "rectangle", "params": {"width": 250, "height": 40}},
        {"op": "add_generator_layer", "module": "flowfield", "params": {}},
        {"op": "add_generator_layer", "module": "lissajous", "params": {}},
        {"op": "add_generator_layer", "module": "polygon", "params": {"sides": 5}},
        {"op": "add_generator_layer", "module": "grid", "params": {"width": 280, "height": 100}},
        {"op": "add_generator_layer", "module": "two_hands", "params": {"seed": 3}},
        {"op": "add_generator_layer", "module": "nosuchmodule", "params": {}},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "patch_layer", "id": "@-1", "patch": {"name": "newest"}},
    ]),
    # rows 5, 6: delete
    "delete": ("teste", [
        {"op": "delete_layers", "ids": ["@1"]},
        {"op": "delete_layers", "ids": ["@0", "@2"]},
        {"op": "undo"},
        {"op": "delete_targets", "targets": [L("@3"), L("@0")]},
        {"op": "delete_layers", "ids": ["nope"]},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
    ]),
    "delete-tween": ("anim test", [
        {"op": "delete_layers", "ids": ["@2"], "cascade": False},       # refused: a tween references it
        {"op": "delete_layers", "ids": ["@2"]},                         # cascades to the tween
        {"op": "undo"},
        {"op": "delete_targets", "targets": [L("@1")]},
        {"op": "undo"}, {"op": "redo"},
    ]),
    # rows 7, 8: duplicate
    "duplicate": ("angels", [
        {"op": "duplicate_layer", "id": "@1"},
        {"op": "duplicate_targets", "targets": [L("@3"), L("@5")]},
        {"op": "patch_layer", "id": "@2", "patch": {"name": "the copy"}},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "duplicate_layer", "id": "nope"},
    ]),
    # rows 9, 10, 12, 13, 14, 15: groups, placement, order, reparent
    "groups": ("earlobe", [
        {"op": "group_targets", "targets": [L("@1"), L("@2")], "name": "middle"},
        {"op": "patch_group", "id": "@g0", "patch": {"name": "renamed group"}},
        {"op": "patch_group", "id": "@g0", "patch": {"visible": False}},
        {"op": "patch_group", "id": "@g0", "patch": {"visible": True, "transform": MOVE}},
        {"op": "transform_targets", "targets": [G("@g0")], "delta": TURN},
        {"op": "transform_targets", "targets": [L("@3")], "delta": MOVE},
        {"op": "group_targets", "targets": [G("@g0"), L("@3")], "name": "outer"},
        {"op": "transform_targets", "targets": [L("@1")], "delta": MOVE},
        {"op": "reparent_targets", "targets": [L("@0")], "parent_id": "@g0"},
        {"op": "reparent_targets", "targets": [L("@0")], "parent_id": None},
        {"op": "reparent_targets", "targets": [L("@0")], "parent_id": None, "before_id": "@1"},
        {"op": "ungroup_targets", "targets": [G("@g1")]},
        {"op": "duplicate_targets", "targets": [G("@g0")]},
        {"op": "delete_targets", "targets": [G("@g0")]},
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "group_targets", "targets": [L("@0"), L("@3")]},                # not neighbours: refused
        {"op": "ungroup_targets", "targets": [L("@0")]},                       # not a group: refused
    ]),
    "project-settings": ("teste", [
        {"op": "update_project", "patch": {"view": "landscape"}},          # flowfield, rectangle re-oriented
        {"op": "update_project", "patch": {"view": "landscape"}},          # no change: no step
        {"op": "update_project", "patch": {"name": "renamed project", "guide": {"x": 3, "width": 200}}},
        {"op": "update_project", "patch": {"plot_options": {"merge": False, "crop": "guide"}}},
        {"op": "update_project", "patch": {"view": "portrait"}},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "add_generator_layer", "module": "rectangle", "params": {"width": 200, "height": 30}},
        {"op": "update_project", "patch": {"view": "landscape"}},
    ]),
    # The document's bed (Project.bed): A2, hand-drawn sources clamped to it (a stroke and a pen path into the far
    # corner, a brush dab and a shape op there), the portrait turn on the A2 bed's height (view toggles re-orient
    # with H = 420), the bed crop, refusals (out of bounds), the same bed (no step), undo and redo across it.
    "bed-a2": ("family", [
        {"op": "set_bed", "width": 594.0, "height": 420.0},
        {"op": "set_bed", "width": 594.0, "height": 420.0},                    # the same bed: no step
        {"op": "set_bed", "width": 5000.0, "height": 420.0},                   # out of bounds: refused
        {"op": "add_generator_layer", "module": "drawing", "params": {"strokes": [[[10.5, 10.25, 0.0], [550.5, 400.25, 0.5], [590.0, 430.0, 0.75]]]}},
        {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [{"anchors": [_corner(100.5, 100.25), _corner(1150.5, 830.75)], "closed": False}]}},
        {"op": "add_generator_layer", "module": "brush", "params": {"strokes": [{"points": [[580.5, 410.25, 0.0]], "radius": 3.0}]}},
        {"op": "add_generator_layer", "module": "shape", "params": {"ops": [{"kind": "brush", "points": [[580.5, 410.25, 0.0], [520.5, 300.0, 0.5]], "radius": 4.0}]}},
        {"op": "regenerate", "id": "@-4", "params": {"strokes": [[[10.5, 10.25, 0.0], [560.5, 405.25, 0.5]]]}},
        {"op": "update_project", "patch": {"view": "landscape"}},
        {"op": "add_generator_layer", "module": "rectangle", "params": {"width": 500, "height": 30}},
        {"op": "update_project", "patch": {"view": "portrait", "plot_options": {"crop": "bed", "crop_w": 590, "crop_h": 410}}},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "set_bed", "width": 300.0, "height": 218.0},
        {"op": "regenerate", "id": "@-5", "params": {"strokes": [[[10.5, 10.25, 0.0], [560.5, 405.25, 0.5]]]}},  # back on the AxiDraw's bed
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
    ]),
    "reorder": ("teste", [
        {"op": "reorder_layers", "ids": ["@5", "@4", "@3", "@2", "@1", "@0"]},
        {"op": "reorder_layers", "ids": ["@1", "@0"]},                          # refused: not every id
        {"op": "undo"}, {"op": "redo"}, {"op": "undo"},
        {"op": "reorder_layers", "ids": ["@0", "@2", "@1", "@3", "@5", "@4"]},
    ]),
    # the native pen tools' gestures (native/app/src/pen.rs): a new pen layer, a bend as one coalesced run, a move
    # as another, a continued line closed, a path appended; a drawing layer and a stroke appended
    "pen-gestures": ("family", [
        {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [PEN3]}},
        *[{"op": "regenerate", "id": "@-1", "params": {"subpaths": [bent(k)], "flatten_tol": 0.05}, "coalesce": "pen-1"} for k in range(1, 5)],
        {"op": "regenerate", "id": "@-1", "params": {"subpaths": [PEN3_MOVED]}, "coalesce": "pen-2"},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "regenerate", "id": "@-1", "params": {"subpaths": [PEN4_CLOSED]}},
        {"op": "regenerate", "id": "@-1", "params": {"subpaths": [PEN4_CLOSED, PEN2]}},
        # a path's Filled box off and on (hand fixes B1): `filled: false` keeps a closed path an outline
        {"op": "regenerate", "id": "@-1", "params": {"subpaths": [{**PEN4_CLOSED, "filled": False}, PEN2]}},
        {"op": "regenerate", "id": "@-1", "params": {"subpaths": [PEN4_CLOSED, PEN2]}},
        {"op": "undo"},
        {"op": "add_generator_layer", "module": "drawing", "params": {"strokes": [STROKE(30.5)]}},
        {"op": "regenerate", "id": "@-1", "params": {"strokes": [STROKE(30.5), STROKE(60.25)], "resample_mm": 0.8, "smooth": 1, "render": "centerline"}},
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
    ]),
    # the native Shape tool's subtract (and the pen's, later): append_shape_op converts a pen or brush layer
    "shape-ops": ("family", [
        {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [SQUARE(10.5, 10.25, 40.5)]}},
        {"op": "append_shape_op", "id": "@-1", "shape": {"kind": "pen", "mode": "subtract", "anchors": SQUARE(20.5, 20.25, 10.5)["anchors"], "closed": True}},
        {"op": "append_shape_op", "id": "@-1", "shape": {"kind": "pen", "mode": "add", "anchors": SQUARE(45.5, 45.25, 20.5)["anchors"], "closed": True}},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "add_generator_layer", "module": "brush", "params": {"strokes": [{"points": [[60.5, 60.25, 0.0], [90.5, 70.75, 0.25]], "radius": 6.5}]}},
        {"op": "append_shape_op", "id": "@-1", "shape": {"kind": "pen", "mode": "subtract", "anchors": SQUARE(70.5, 55.25, 10.5)["anchors"], "closed": True}},
        {"op": "append_shape_op", "id": "@0", "shape": {"kind": "pen", "mode": "add", "anchors": [], "closed": True}},   # not a pen/brush/shape layer: refused
        {"op": "append_shape_op", "id": "@-1", "shape": {"kind": "pen", "mode": "nibble", "anchors": []}},             # refused before anything
        {"op": "undo"}, {"op": "redo"},
    ]),
    # the gallery's Add as layer (native/app/src/gallery.rs): a baked copy centred on the guide, one undo step
    "show-only": ("family", [
        {"op": "set_visibility", "visible": {"@0": True, "@1": False, "@4": False, "@5": False, "@6": False}},  # @2, @3 keys: untouched
        {"op": "set_visibility", "visible": {"@0": True}},  # nothing changes: refused on both sides
        {"op": "set_visibility", "visible": {"@2": True}},  # an animation key: refused
        {"op": "undo"},
        {"op": "redo"},
        {"op": "set_visibility", "visible": {"@1": True, "@4": True, "@5": True, "@6": True}},
        {"op": "patch_layer", "id": "@1", "patch": {"visible": False}},
        {"op": "set_visibility", "visible": {"@1": True, "@0": False}},
        {"op": "undo"},
    ]),
    "gallery-insert": ("family", [
        {"op": "insert_gallery_asset", "name": "leaf", "paths": [
            {"points": [[0.5, 0.25], [40.75, 3.5], [22.125, 31.0], [0.5, 0.25]], "filled": True},
            {"points": [[-12.0, 7.5], [61.0, 19.25]], "filled": False}]},
        {"op": "insert_gallery_asset", "name": "dot only", "paths": [{"points": [[3.0, 4.0]]}]},  # nothing drawable: refused
        {"op": "insert_gallery_asset", "name": "stroke", "paths": [{"points": [[100.0, 100.0], [180.5, 140.25], [210.0, 90.0]]}]},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "patch_layer", "id": "@-1", "patch": {"transform": MOVE}},
        {"op": "undo"},
    ]),
    # colour separation (native/app RESULTS-images.md): plates as one undo step, pens, a plate's own generator,
    # misregistration (Python's string-seeded random), tone bands, refusals; then a clip-backed layer at master_t
    "separate": ("images", [
        {"op": "separate", "module": "halftone", "params": {"image": "swatch.png", "width": 120},
         "plates": [{"name": "yellow", "params": {"channel": "y"}, "pen_id": "p-yellow"},
                    {"name": "magenta", "params": {"channel": "m"}, "pen_id": "p-magenta"},
                    {"name": "cyan", "params": {"channel": "c"}, "generator": "dots"},
                    {"name": "black", "params": {"channel": "k", "black_generation": 0.6}}],
         "misregistration_mm": 1.5, "seed": 3},
        {"op": "separate", "module": "linescan", "params": {"image": "swatch.png", "seed": 11}, "mode": "tone"},
        {"op": "separate", "module": "squiggle_lr", "params": {"image": "swatch.png"}, "mode": "rgb", "misregistration_mm": 0.4, "seed": 9999},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "separate", "module": "rectangle", "params": {}, "mode": "cmy"},                       # no channel: refused
        {"op": "separate", "module": "halftone", "params": {"image": "swatch.png"}, "plates": []},   # no plates: refused
        {"op": "separate", "module": "halftone", "params": {"image": "swatch.png"}, "plates": [{"name": "x", "generator": "nope"}]},  # refused
        {"op": "separate", "module": "halftone", "params": {"image": "swatch.png"}, "plates": [{"name": "blue", "params": {"channel": "b"}, "generator": "lineart_hatch"}]},
        {"op": "add_generator_layer", "module": "linescan", "params": {"image": "clip#", "seed": 5}},
        {"op": "noop", "master_t": 0.0}, {"op": "noop", "master_t": 0.5}, {"op": "noop", "master_t": 1.0},
        {"op": "patch_layer", "id": "@-1", "patch": {"frame_offset": 0.25}, "master_t": 0.5},
        # a clip-backed layer of a generator only Python has: through the door at each position (door_clip.rs)
        {"op": "add_generator_layer", "module": "fast_marching_contours", "params": {"image": "clip#", "seed_x": 0.3}},
        {"op": "noop", "master_t": 0.0}, {"op": "noop", "master_t": 1.0},
    ]),
    # the native Fill tool: faces found among the resolved lines, frozen as styled pen layers
    "fill-face": ("fill", [
        {"op": "add_fill_layer", "point": [30.5, 30.25], "fill_effect": "hatch_fill"},
        {"op": "add_fill_layer", "point": [95.5, 25.25], "fill_effect": "offset_fill", "outline": False},
        {"op": "add_fill_layer", "point": [120.5, 50.25]},                                   # inside the hole: the hole
        {"op": "add_fill_layer", "point": [200.5, 50.25], "detail": 0.4},
        {"op": "add_fill_layer", "point": [5.5, 5.25]},                                      # outside every face: refused
        {"op": "add_fill_layer", "point": [30.5, 30.25], "fill_effect": None, "outline": False},  # both off: refused
        {"op": "add_fill_layer", "point": [180.5, 140.25]},                                  # the open square: no face
        {"op": "add_fill_layer", "point": [180.5, 140.25], "gap_mm": 1.5, "fill_effect": "hatch_fill"},  # bridged
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
    ]),
    # the synthetic family: animation keys, nested groups, an occluder, a region
    "family-patch": ("family", [
        {"op": "patch_layer", "id": "@4", "patch": {"transform": MOVE}},       # the tween: keys move
        {"op": "patch_layer", "id": "@2", "patch": {"visible": True}},         # a key: refused
        {"op": "patch_layer", "id": "@2", "patch": {"name": "key A"}},
        {"op": "patch_layer", "id": "@4", "patch": {"occluder": True}},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
    ]),
    "family-groups": ("grouped", [
        {"op": "transform_targets", "targets": [G("@g1")], "delta": TURN},
        {"op": "transform_targets", "targets": [L("@2")], "delta": MOVE},
        {"op": "patch_group", "id": "@g2", "patch": {"visible": False}},
        {"op": "ungroup_targets", "targets": [G("@g2")]},
        {"op": "group_targets", "targets": [L("@2"), L("@3")], "name": "middle"},
        {"op": "reparent_targets", "targets": [L("@4")], "parent_id": "@g0"},
        {"op": "reparent_targets", "targets": [G("@g0")], "parent_id": None, "before_id": "@2"},
        {"op": "duplicate_targets", "targets": [G("@g1"), L("@4")]},
        {"op": "reparent_targets", "targets": [G("@g1")], "parent_id": "@g0"},   # a cycle: refused
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "delete_targets", "targets": [G("@g0")]},
        {"op": "undo"}, {"op": "undo"},
    ]),
    "family-tween-placement": ("family", [
        # a tween's own placement goes to its input transform (the engine's tween_frames)
        {"op": "transform_targets", "targets": [L("@4")], "delta": MOVE, "master_t": 0.5},
        {"op": "undo"},
        {"op": "duplicate_targets", "targets": [L("@4")]},
        {"op": "undo"}, {"op": "redo"},
    ]),
    "family-delete": ("family", [
        {"op": "delete_layers", "ids": ["@2"]},                                # one key: the survivor is restored
        {"op": "undo"},
        {"op": "delete_layers", "ids": ["@4"]},                                # the master: the family goes
        {"op": "undo"},
        {"op": "duplicate_layer", "id": "@4"},                                 # a whole family copied
        {"op": "duplicate_layer", "id": "@2"},                                 # a key copied into its chain
        {"op": "delete_layers", "ids": ["@2"]},
        {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
        {"op": "delete_targets", "targets": [G("@g1")]},
        {"op": "undo"},
    ]),
    # Animate on a plain layer, a chain grown, edited, reordered, cut back and un-animated, resolved at
    # several master t (animate.rs). Layers after Animate @0: 0 B', 1 A', 2 master', 3 polygon, 4 key B, ...
    "animate": ("family", [
        {"op": "animate_layer", "id": "@0"},
        {"op": "noop", "master_t": 0.0},
        {"op": "animate_layer", "id": "@1"},                                   # a key: refused
        {"op": "animate_layer", "id": "@2"},                                   # a master: refused
        {"op": "add_chain_keyframe", "id": "@2"},                              # 0 C', 1 B', 2 A', 3 master'
        {"op": "patch_layer", "id": "@0", "patch": {"transform": MOVE}, "master_t": 1.0},
        {"op": "noop", "master_t": 0.75},
        {"op": "patch_layer", "id": "@1", "patch": {"transform": TURN}, "master_t": 0.3},
        {"op": "set_tween_params", "id": "@3", "values": {"time_curve": "cosine"}, "master_t": 0.3},
        {"op": "set_tween_params", "id": "@3", "values": {"window_from": 0.2, "window_to": 0.8}, "master_t": 0.5},
        {"op": "set_tween_params", "id": "@3", "values": {"t": 2.0}},                   # out of bounds: refused
        {"op": "set_tween_params", "id": "@3", "values": {"keys": ["@0", "@4"]}},       # another family's key: refused
        {"op": "reorder_chain_keyframes", "id": "@3", "ids": ["@0", "@2", "@1"], "master_t": 0.6},
        {"op": "reorder_chain_keyframes", "id": "@3", "ids": ["@0", "@1"]},             # not the same keys: refused
        {"op": "remove_chain_keyframe", "id": "@3", "key": "@1", "master_t": 0.4},
        {"op": "remove_chain_keyframe", "id": "@2", "key": "@5"},                       # not its key: refused
        {"op": "undo", "master_t": 0.4}, {"op": "redo"},
        {"op": "unanimate_layer", "id": "@2"},
        {"op": "unanimate_layer", "id": "@0"},                                 # not an animation: refused
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "redo", "master_t": 0.9},
        {"op": "delete_layers", "ids": ["@0"], "master_t": 0.5},               # a key of a three-key chain
        {"op": "undo"},
    ]),
    # Tweens inside groups (the engine's tween_frames / tween_source_correction): Animate inside nested placed
    # groups, keys moved, the groups moved, ungrouped (input transforms), the master placed.
    "animate-grouped": ("grouped", [
        {"op": "animate_layer", "id": "@0", "master_t": 0.5},                  # rect in pair < outer: 0 B, 1 A, 2 master
        {"op": "patch_layer", "id": "@0", "patch": {"transform": MOVE}, "master_t": 0.5},
        {"op": "noop", "master_t": 1.0},
        {"op": "noop"},
        {"op": "transform_targets", "targets": [G("@g1")], "delta": TURN, "master_t": 0.25},
        {"op": "transform_targets", "targets": [L("@2")], "delta": MOVE, "master_t": 0.75},
        {"op": "add_chain_keyframe", "id": "@3", "master_t": 0.5},             # 0 C, 1 B, 2 A, 3 master
        {"op": "patch_layer", "id": "@0", "patch": {"transform": TURN}, "master_t": 0.9},
        {"op": "ungroup_targets", "targets": [G("@g0")], "master_t": 0.6},
        {"op": "ungroup_targets", "targets": [G("@g0")], "master_t": 0.6},
        {"op": "transform_targets", "targets": [L("@3")], "delta": MOVE, "master_t": 0.35},
        {"op": "animate_layer", "id": "@6", "master_t": 0.5},                  # grid in tail
        {"op": "patch_group", "id": "@g0", "patch": {"transform": TURN}, "master_t": 0.5},
        {"op": "unanimate_layer", "id": "@3"},
        {"op": "undo", "master_t": 0.2}, {"op": "undo"}, {"op": "redo", "master_t": 0.8},
    ]),
    # Manual tweens (tween_ops.rs): an interpolation layer between two rectangles (the parameter route), refusals
    # (the same layer, rect and polygon, an owned key, two steps of different structure), t and sweep, explode (one baked layer per sweep step, the
    # tween hidden), a tween between two exploded steps (the structural route), sweep 7 (t=0.125 names), undo.
    # Layers after the first step: 0 rect, 1 polygon, 2 key B, 3 key A, 4 master, 5 grid, 6 tween, 7 region rect.
    "manual-tween": ("family", [
        {"op": "create_tween_layer", "a": "@0", "b": "@6"},
        {"op": "create_tween_layer", "a": "@0", "b": "@0"},                    # the same layer: refused
        {"op": "create_tween_layer", "a": "@0", "b": "@1"},                    # rect and polygon: refused
        {"op": "create_tween_layer", "a": "@2", "b": "@0"},                    # an owned key: refused
        {"op": "set_tween_params", "id": "@6", "values": {"t": 0.25, "sweep": 3}},
        {"op": "explode_tween", "id": "@6"},                                   # 7, 8, 9 baked; the tween hidden
        {"op": "explode_tween", "id": "@0"},                                   # not a tween: refused
        {"op": "undo"}, {"op": "redo"},
        {"op": "create_tween_layer", "a": "@7", "b": "@8"},                    # 5 and 281 points (the jitter steps in): refused
        {"op": "duplicate_layer", "id": "@7"},
        {"op": "create_tween_layer", "a": "@7", "b": "@8"},                    # a baked step and its copy: structural
        {"op": "set_tween_params", "id": "@6", "values": {"sweep": 7}},
        {"op": "explode_tween", "id": "@6"},
        {"op": "set_tween_params", "id": "@6", "values": {"sweep": 1, "t": 0.7}},
        {"op": "explode_tween", "id": "@6"},
        {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "undo"}, {"op": "redo"},
    ]),
    # In groups: a tween between layers of different groups (inserted after the upper one's block), exploded; a
    # tween between two layers of one group (it joins the group).
    "manual-tween-grouped": ("grouped", [
        {"op": "create_tween_layer", "a": "@0", "b": "@4"},
        {"op": "explode_tween", "id": "@5"},
        {"op": "undo"}, {"op": "undo"},
        {"op": "duplicate_layer", "id": "@0"},
        {"op": "create_tween_layer", "a": "@0", "b": "@1"},
        {"op": "undo"}, {"op": "redo"},
    ]),
}


def budget_script() -> tuple[str, list]:
    """Regenerates of the largest layer until the 500k-point undo budget trims, then undo all."""
    ops = [{"op": "regenerate", "id": "@1", "params": {"seed": s}, "resolve": False} for s in range(20)]
    ops += [{"op": "undo", "resolve": False} for _ in range(22)]
    ops += [{"op": "redo", "resolve": False} for _ in range(3)]
    return ("angels", ops)


SCRIPTS["budget-trim"] = budget_script()


def random_script(fixture_name: str, seed: int, n: int = 40) -> list:
    """A long random script of safe operations, addressed by position."""
    rng = _random.Random(seed)
    ops = []
    for _ in range(n):
        k = rng.random()
        i = lambda: f"@{rng.randrange(0, 4)}"  # noqa: E731
        if k < 0.25:
            ops.append({"op": "patch_layer", "id": i(), "patch": rng.choice([
                {"visible": rng.random() < 0.5}, {"name": f"n{rng.randrange(100)}"},
                {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": rng.uniform(-5, 5), "f": rng.uniform(-5, 5)}},
                {"occlusion_margin_mm": round(rng.uniform(-2, 2), 3)}, {"draw": rng.random() < 0.5}])})
        elif k < 0.35:
            ops.append({"op": "undo"})
        elif k < 0.42:
            ops.append({"op": "redo"})
        elif k < 0.5:
            ops.append({"op": "transform_targets", "targets": [L(i())], "delta": {"a": 1, "b": 0, "c": 0, "d": 1, "e": rng.uniform(-3, 3), "f": 1.5}})
        elif k < 0.58:
            ops.append({"op": "duplicate_layer", "id": i()})
        elif k < 0.64:
            ops.append({"op": "delete_layers", "ids": [i()]})
        elif k < 0.72:
            ops.append({"op": "group_targets", "targets": [L("@0"), L("@1")]})
        elif k < 0.78:
            ops.append({"op": "ungroup_targets", "targets": [G("@g0")]})
        elif k < 0.84:
            ops.append({"op": "reparent_targets", "targets": [L(i())], "parent_id": rng.choice([None, "@g0"])})
        elif k < 0.9:
            ops.append({"op": "patch_group", "id": "@g0", "patch": {"visible": rng.random() < 0.5}})
        else:
            ops.append({"op": "regenerate", "id": i(), "coalesce": rng.random() < 0.5})
    return ops


# -- main ----------------------------------------------------------------------------------

def build_axdoc():
    import os
    env = dict(os.environ)
    env["PATH"] = "/opt/homebrew/opt/rustup/bin:" + env.get("PATH", "")
    subprocess.run(["cargo", "build", "--release", "-q"], cwd=DOCUMENT, check=True, env=env)


def run_one(name: str, fixture_name: str, ops: list, resolve: bool = True) -> bool:
    global TOLERANCE
    TOLERANCE = TOLERANT.get(name, 0.0)
    folder = fixture(fixture_name)
    py = run_python(folder, ops, resolve)
    rs = run_rust(folder, ops, resolve)
    before = len(SKIPPED)
    problems = compare(py, rs)
    refused = sum(1 for s in py[1:] if not s["ok"])
    skipped = len(SKIPPED) - before
    status = ("PASS" if not problems else "FAIL") + (f" (within {TOLERANCE} mm)" if TOLERANCE else "")
    note = f", {skipped} resolves not comparable (engine gap: tweens in a grouped project)" if skipped else ""
    print(f"{status} {name:24s} {fixture_name:10s} {len(ops):3d} steps ({refused} refused on both sides{note})")
    for p in problems[:5]:
        print(f"     {p}")
    return not problems


def main(argv: list[str]) -> int:
    if "--catalog" in argv:
        return subprocess.run([sys.executable, str(DOCUMENT / "tools" / "catalog.py"), "--check"]).returncode
    if "--list" in argv:
        for k, (f, ops) in SCRIPTS.items():
            print(f"{k:24s} {f:10s} {len(ops)} steps")
        return 0
    build_axdoc()
    common.load_modules()
    SCR.mkdir(parents=True, exist_ok=True)
    n_random = 0
    if "--random" in argv:
        n_random = int(argv[argv.index("--random") + 1])
    names = [a for a in argv if a in SCRIPTS]
    todo = [(k, *SCRIPTS[k]) for k in (names or SCRIPTS)]
    if not names or n_random:
        for f in (["family", "grouped", *REAL] if n_random else []):
            for k in range(n_random):
                todo.append((f"random-{f.replace(' ', '_')}-{k}", f, random_script(f, 1000 + k)))
    ok = all([run_one(name, f, ops) for name, f, ops in todo])
    print("all scripts identical" if ok else "DIFFERENCES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
