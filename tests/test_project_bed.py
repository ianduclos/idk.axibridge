"""The document's own bed (``Project.bed``): a drawing made for the UUNA TEK A2.

A project records the bed it was made for; the canvas, the hand-drawn
sources, the "bed" crop, sheets, exports and renders read it; the plot
handover still refuses on the ACTIVE machine's bed. A project saved before the
field existed loads as 300 x 218 and resolves exactly as before.
"""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from axibridge import compose, gencache, plotting, project_io
from axibridge.app import create_app
from axibridge.compose import Bed, PlotOptions, Project
from axibridge.machine import manager
from axibridge.plot_handover import encode_geometry
from axibridge.registry import get_source
from axibridge.session import session
from axibridge.stores import settings_store

A2 = (594.0, 420.0)
FAR = [[[10.0, 10.0, 0.0], [550.0, 400.0, 0.5]]]  # a stroke that leaves the AxiDraw's bed


@pytest.fixture()
def client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture()
def machine(monkeypatch):
    """Restore the manager's process-wide state after a test switches machine."""
    before = (manager.active_id, manager._shared_limits, dict(manager._own_limits))
    monkeypatch.setattr(manager, "active_id", manager.active_id)
    yield manager
    manager.active.deactivate()
    manager.active_id, manager._shared_limits = before[0], before[1]
    manager._own_limits = before[2]
    settings_store.update({"soft_limits_by_backend": {}, "backend_params": {}})


def points(layer_id: str) -> list[tuple[float, float]]:
    return [pt for p in session.resolved()[layer_id] for pt in p.points]


def a2_project():
    """An A2 drawing: a hand-drawn stroke into the far corner, a polygon
    moved out past 300 x 218, an A2 guide, bed crop."""
    session.set_bed(*A2)
    d = session.add_generated_layer("drawing", {"strokes": FAR, "smooth": 0})
    p = session.add_generated_layer("polygon", {"sides": 6, "radius": 30})
    session.update_layer(p.id, {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 420, "f": 260}})
    session.project.guide = session.project.guide.model_copy(
        update={"x": 0, "y": 0, "width": 594, "height": 420})
    session.project.plot_options = PlotOptions(crop="bed", sort=False)
    return d, p


# -- the model ----------------------------------------------------------------------------

def test_the_default_bed_is_the_axidraw():
    assert Project().bed == Bed(width=300.0, height=218.0)
    assert compose.project_bed(None) == (compose.BED_WIDTH, compose.BED_HEIGHT)


@pytest.mark.parametrize("w,h", [(9, 200), (300, 1201), (float("nan"), 200)])
def test_the_bed_is_bounded(w, h):
    with pytest.raises(ValueError):
        Bed(width=w, height=h)


def test_crop_bounds_admit_a2():
    opts = PlotOptions(crop="custom", crop_x=10, crop_y=10, crop_w=570, crop_h=400)
    assert (opts.crop_w, opts.crop_h) == (570, 400)
    with pytest.raises(ValueError):
        PlotOptions(crop_w=1201)


def test_an_old_project_loads_on_the_default_bed_and_resolves_as_before(tmp_path):
    a = session.add_generated_layer("drawing", {"strokes": FAR, "smooth": 0})
    session.add_generated_layer("lissajous", {})
    assert points(a.id)[-1] == (300.0, 218.0), "clamped to the AxiDraw's bed"
    folder = tmp_path / "old"
    project_io.save_project(session.project, session.source_geometry, session.svg_files, folder)
    doc = json.loads((folder / "project.json").read_text())
    assert doc["bed"] == {"width": 300.0, "height": 218.0}

    def resolved_from_folder():
        project, geo, svgs, *_ = project_io.load_project(folder)
        session.project, session.source_geometry, session.svg_files = project, geo, svgs
        session._shaped_cache.clear()
        return project, {k: [p.points for p in v] for k, v in session.resolved().items()}

    _, with_field = resolved_from_folder()
    del doc["bed"]  # a project saved before the field existed
    (folder / "project.json").write_text(json.dumps(doc))
    project, old = resolved_from_folder()
    assert project.bed == Bed()
    assert old == with_field
    session.regenerate_layer(a.id, {"strokes": FAR, "smooth": 0})
    assert points(a.id)[-1] == (300.0, 218.0), "still the AxiDraw's bed"


# -- set_bed: one undo step, the bed only -------------------------------------------------

def test_set_bed_is_one_undo_step_and_moves_nothing():
    layer = session.add_generated_layer("polygon", {"sides": 5, "radius": 20})
    transform = layer.transform.model_dump()
    rev = session.edit_rev
    session.set_bed(*A2)
    assert (session.project.bed.width, session.project.bed.height) == A2
    assert session.project.layer(layer.id).transform.model_dump() == transform
    assert session.edit_rev != rev
    session.undo()
    assert session.project.bed == Bed()
    session.redo()
    assert (session.project.bed.width, session.project.bed.height) == A2


def test_set_bed_to_the_same_bed_or_out_of_bounds_changes_nothing():
    session.add_generated_layer("polygon", {})
    session.set_bed(*A2)
    depth = len(session._history)
    session.set_bed(*A2)
    assert len(session._history) == depth, "no empty undo step"
    with pytest.raises(ValueError):
        session.set_bed(5000, 420)
    assert len(session._history) == depth
    assert (session.project.bed.width, session.project.bed.height) == A2


def test_the_api_sets_the_bed_and_state_reports_it(client):
    r = client.post("/api/project/bed", json={"width": 594, "height": 420})
    assert r.status_code == 200, r.text
    assert r.json()["bed"] == {"width": 594.0, "height": 420.0}
    state = client.get("/api/state").json()
    assert state["bed"] == {"width": 594.0, "height": 420.0}
    assert state["project"]["bed"] == {"width": 594.0, "height": 420.0}
    assert client.get("/api/compose/resolved").json()["bed"] == {"width": 594.0, "height": 420.0}
    assert client.post("/api/project/bed", json={"width": 2, "height": 420}).status_code == 400
    assert client.post("/api/undo").status_code == 200
    assert client.get("/api/state").json()["bed"] == {"width": 300.0, "height": 218.0}


# -- hand-drawn sources follow the project's bed -----------------------------------------

def test_hand_drawn_sources_clamp_to_the_projects_bed():
    session.set_bed(*A2)
    d = session.add_generated_layer("drawing", {"strokes": FAR, "smooth": 0})
    assert points(d.id)[-1] == (550.0, 400.0)
    b = session.add_generated_layer("brush", {"strokes": [{"points": [[580, 410, 0]], "radius": 3}]})
    xs = [x for x, _ in points(b.id)]
    assert max(xs) > 580, "the dab is not squashed onto x = 300"
    s = session.add_generated_layer("shape", {"ops": [{"kind": "brush", "points": [[580, 410, 0]], "radius": 3}]})
    assert max(x for x, _ in points(s.id)) > 580
    pen = session.add_generated_layer("pen", {"subpaths": [{"anchors": [
        {"x": 100, "y": 100}, {"x": 1100, "y": 800}]}]})
    # the pen keeps one bed-size of margin around the bed: 2 x 594, 2 x 420
    assert points(pen.id)[-1] == (1100.0, 800.0)
    # the stored params never carry the bed: it is filled in at generate time
    for layer in (d, b, s, pen):
        assert "bed_width" not in session.project.layer(layer.id).source.params


def test_a_source_reports_the_bed_as_its_size():
    for module in ("drawing", "brush", "pen", "shape"):
        src = get_source(module)
        assert src.uses_bed
        doc = gencache.generate_cached(src, {}, bed=A2)
        assert (doc.width, doc.height) == A2
        doc = gencache.generate_cached(src, {})
        assert (doc.width, doc.height) == (300.0, 218.0)


def test_the_memo_keys_on_the_bed():
    src = get_source("drawing")
    small = gencache.generate_cached(src, {"strokes": FAR, "smooth": 0}, bed=(300.0, 218.0))
    large = gencache.generate_cached(src, {"strokes": FAR, "smooth": 0}, bed=A2)
    assert small is not large
    assert small.layers[0].paths[0].points[-1] == (300.0, 218.0)
    assert large.layers[0].paths[0].points[-1] == (550.0, 400.0)


def test_other_sources_ignore_the_bed():
    src = get_source("polygon")
    assert not getattr(src, "uses_bed", False)
    assert gencache.generate_cached(src, {}, bed=A2) is gencache.generate_cached(src, {})


def test_an_existing_drawing_picks_up_a_larger_bed_when_it_regenerates():
    d = session.add_generated_layer("drawing", {"strokes": FAR, "smooth": 0})
    assert points(d.id)[-1] == (300.0, 218.0)
    session.set_bed(*A2)
    assert points(d.id)[-1] == (300.0, 218.0), "set_bed regenerates nothing"
    session.regenerate_layer(d.id, {"strokes": FAR, "smooth": 0})
    assert points(d.id)[-1] == (550.0, 400.0)


# -- resolve, crop, sheets, exports, plans at A2 -----------------------------------------

def test_an_a2_project_resolves_and_crops_to_its_bed():
    d, p = a2_project()
    assert plotting.crop_rect(session.project) == (0.0, 0.0, 594.0, 420.0)
    doc = session.plot_document("all")
    assert (doc.width, doc.height) == A2
    pts = [pt for layer in doc.layers for path in layer.paths for pt in path.points]
    assert max(x for x, _ in pts) > 440 and max(y for _, y in pts) > 280
    assert all(0 <= x <= 594 and 0 <= y <= 420 for x, y in pts)
    assert any(abs(x - 550) < 1e-9 and abs(y - 400) < 1e-9 for x, y in pts)


def test_an_a2_project_exports_at_its_size(client):
    a2_project()
    svg = client.get("/api/doc/all/svg")
    assert svg.status_code == 200
    assert 'width="59.4cm"' in svg.text and 'height="42.0cm"' in svg.text, svg.text[:600]


def test_an_a2_project_sheets_on_its_bed():
    a2_project()
    doc = session.sheet_document(2, 2, 4, 0.0, 1.0, 5.0, 0, marks=True)
    assert (doc.width, doc.height) == A2
    marks = session._sheet_marks(2, 2)
    xs = [x for m in marks for x, _ in m.points]
    assert max(xs) == 594.0, "marks clamp to the project's bed, not 300"


def test_an_a2_project_plans(client):
    a2_project()
    r = client.get("/api/plan", params={"target": "all"})
    assert r.status_code == 200, r.text
    assert r.json()["job"]["pen_down_distance"] > 0


def test_the_render_follows_the_beds_aspect():
    a2_project()
    from axibridge.api import _render_animation_frame
    img, any_geo = _render_animation_frame(0.0, 594)
    assert any_geo
    assert img.size == (420, 594), "portrait turns the 594 x 420 render"
    session.project.view = "landscape"
    img, _ = _render_animation_frame(0.0, 594)
    assert img.size == (594, 420)


def test_the_portrait_turn_uses_the_projects_bed():
    assert session._orientation_turn().f == 218.0
    session.set_bed(*A2)
    assert session._orientation_turn().f == 420.0


# -- the plot handover: the document's bed, the machine's limit ---------------------------

def handover_body() -> dict:
    resolved = session.resolved()
    p = session.project
    return {
        "name": p.name,
        "layers": [{"id": l.id, "name": l.name, "pen_id": l.pen_id, "visible": l.visible,
                    "geometry": encode_geometry(resolved[l.id]) if l.id in resolved else None}
                   for l in p.layers],
        "plot_options": p.plot_options.model_dump(),
        "guide": p.guide.model_dump(), "view": p.view, "target": "all",
        "bed": p.bed.model_dump(),
    }


def wait_idle(client, timeout=30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if client.get("/api/state").json()["machine"]["job_state"] == "idle":
            return
        time.sleep(0.05)
    pytest.fail("simulator plot did not finish")


def test_the_handover_crops_to_the_documents_bed(client):
    a2_project()
    plan = client.post("/api/plan/document", json=handover_body())
    assert plan.status_code == 200, plan.text
    from axibridge.plot_handover import Handover, PlotHandover
    h = Handover(PlotHandover(**handover_body()))
    doc = h.document()
    assert (doc.width, doc.height) == A2
    pts = [pt for layer in doc.layers for path in layer.paths for pt in path.points]
    assert any(abs(x - 550) < 1e-9 and abs(y - 400) < 1e-9 for x, y in pts)
    same = session.plot_document("all")
    assert [p.points for l in same.layers for p in l.paths] == \
        [p.points for l in doc.layers for p in l.paths], "the handover plots what the session plots"


def test_the_plain_simulator_refuses_an_a2_drawing(client, machine):
    a2_project()
    assert machine.active_id == "simulator"
    plan = client.post("/api/plan/document", json=handover_body()).json()
    assert plan["warnings"], "the AxiDraw's bed is named in the plan"
    assert client.post("/api/connect", json={}).status_code == 200
    r = client.post("/api/plot/document", json=handover_body())
    assert r.status_code == 409, r.text
    assert "bed" in r.text.lower() or "outside" in r.text.lower()


def test_the_simulator_standing_in_for_the_uunatek_plots_it(client, machine):
    a2_project()
    client.put("/api/params/simulator", json={"time_scale": 1000})
    session.set_params("simulator", {"machine": "uunatek", "time_scale": 1000})
    assert machine.machine_bed() == A2
    plan = client.post("/api/plan/document", json=handover_body()).json()
    assert plan["warnings"] == []
    assert client.post("/api/connect", json={}).status_code == 200
    r = client.post("/api/plot/document", json=handover_body())
    assert r.status_code == 200, r.text
    wait_idle(client)
