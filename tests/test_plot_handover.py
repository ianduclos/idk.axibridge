"""The native app's plotting handoff: POST /api/plot/document and /api/plan/document.

The contract (native/DOCUMENT.md section G): a drawing handed over as the
canvas resolved it plots through the SAME path as the session's own plot, so
the plot document built from it equals ``Session.plot_document()`` on the same
project, coordinate for coordinate (reloop off: it is nondeterministic). The
session's project and undo history never move. Simulator backend only.
"""
from __future__ import annotations

import base64
import math
import struct
import time

import pytest
from fastapi.testclient import TestClient

from axibridge import plot_handover
from axibridge.app import create_app
from axibridge.compose import PlotOptions
from axibridge.machine import manager
from axibridge.model import Path
from axibridge.plot_handover import Handover, PlotHandover, decode_geometry, encode_geometry
from axibridge.session import session
from axibridge.stores import Pen, pen_library, settings_store

FINE = Pen(id="fine", name="fine liner", color="#1144aa", barrel_diameter_mm=9.0, pen_pos_down=31)
MARKER = Pen(id="marker", name="marker", color="#aa2211", barrel_diameter_mm=16.0,
             pen_pos_down=44, pen_pos_up=70)
BRUSH = Pen(id="brush", name="brush pen", color="#118833", barrel_diameter_mm=12.5)


@pytest.fixture()
def client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture()
def pens(monkeypatch):
    """Library pens for this test only (the library store is machine-level)."""
    monkeypatch.setattr(pen_library, "_pens", {p.id: p for p in (FINE, MARKER, BRUSH)})


@pytest.fixture()
def limits(monkeypatch):
    """manager.limits is process-wide: restore it after a test changes it."""
    monkeypatch.setattr(manager, "limits", manager.limits.model_copy())


def handover_body(target: str = "all", **over) -> dict:
    """What a native client sends for the session's open project: every layer
    in drawing order, its exact resolved geometry, the document's pens,
    plot options, backend params, guide and view."""
    resolved = session.resolved()
    p = session.project
    layers = []
    for layer in p.layers:
        layers.append({
            "id": layer.id, "name": layer.name, "pen_id": layer.pen_id,
            "visible": layer.visible and not layer.animation_owner_id,
            "geometry": encode_geometry(resolved[layer.id]) if layer.id in resolved else None,
        })
    body = {
        "name": p.name, "layers": layers,
        "pens_used": {k: v.model_dump() for k, v in p.pens_used.items()},
        "plot_options": p.plot_options.model_dump(),
        "backend_params": p.backend_params,
        "guide": p.guide.model_dump(), "view": p.view, "target": target,
    }
    body.update(over)
    return body


def same_doc(a, b) -> None:
    """Coordinate for coordinate, exactly (no tolerance)."""
    assert (a.width, a.height, a.source) == (b.width, b.height, b.source)
    assert [(l.id, l.name, l.color) for l in a.layers] == [(l.id, l.name, l.color) for l in b.layers]
    for la, lb in zip(a.layers, b.layers):
        assert len(la.paths) == len(lb.paths)
        for pa, pb in zip(la.paths, lb.paths):
            assert pa.filled == pb.filled
            assert pa.points == pb.points  # float equality: bit for bit


def wait_idle(client, timeout=20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if client.get("/api/state").json()["machine"]["job_state"] == "idle":
            return
        time.sleep(0.05)
    pytest.fail("simulator plot did not finish")


# -- projects built in the test ----------------------------------------------------

def project_single():
    """One generator layer, default plot options (sort + merge on)."""
    session.add_generated_layer("polygon", {"sides": 7, "radius": 40})


def project_multipen():
    """Three pens, a hidden layer, pen offsets on, guide crop, extra simplify."""
    settings_store.update({"holder_calibration": {"dx_per_mm": 0.031, "dy_per_mm": -0.017}})
    a = session.add_generated_layer("lissajous", {})
    b = session.add_generated_layer("polygon", {"sides": 5, "radius": 30})
    c = session.add_generated_layer("flowfield", {})
    d = session.add_generated_layer("polygon", {"sides": 3, "radius": 12})
    session.update_layer(a.id, {"pen_id": "fine"})
    session.update_layer(b.id, {"pen_id": "marker",
                                "transform": {"a": 0.8, "b": 0.3, "c": -0.3, "d": 0.8, "e": 141.7, "f": 99.1}})
    session.update_layer(c.id, {"pen_id": "fine"})
    session.update_layer(d.id, {"pen_id": "brush", "visible": False})
    session.project.guide = session.project.guide.model_copy(update={"x": 20, "y": 15, "width": 210, "height": 160})
    session.project.plot_options = PlotOptions(crop="guide", crop_margin_mm=2.5, simplify=True,
                                               simplify_tolerance_mm=0.07, merge_tolerance_mm=0.2)


def project_occluded():
    """Occlusion, an effect stack, a no-pen layer, bed crop, sort off."""
    settings_store.update({"holder_calibration": {"dx_per_mm": -0.02, "dy_per_mm": 0.045}})
    under = session.add_generated_layer("flowfield", {})
    over = session.add_generated_layer("polygon", {"sides": 6, "radius": 35})
    extra = session.add_generated_layer("lissajous", {})
    session.update_layer(under.id, {"pen_id": "marker",
                                    "effects": [{"effect": "freehand", "params": {}}]})
    session.update_layer(over.id, {"occluder": True, "pen_id": "fine",
                                   "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 150, "f": 109}})
    session.update_layer(extra.id, {"transform": {"a": 1.3, "b": 0, "c": 0, "d": 1.3, "e": -10, "f": -5}})
    session.project.plot_options = PlotOptions(crop="bed", sort=False, merge=True)


PROJECTS = {"single": project_single, "multipen": project_multipen, "occluded": project_occluded}


def targets() -> list[str]:
    out = ["all"] + [l.id for l in session.project.layers]
    out += sorted({f"pen:{l.pen_id or ''}" for l in session.project.layers})
    return out


# -- parity ----------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(PROJECTS))
def test_handed_over_drawing_plots_what_the_session_plots(name, pens):
    PROJECTS[name]()
    assert not session.project.plot_options.reloop
    for target in targets():
        want = session.plot_document(target)
        h = Handover(PlotHandover.model_validate(handover_body(target)))
        same_doc(h.document(), want)
        # motion params: the session's rule for "all" and a layer target; a pen
        # pass wears its pen, exactly as a sheet or tray pass does
        if target.startswith("pen:"):
            pen = session.pens().get(target[4:]) if target[4:] else None
            assert h.params("simulator") == session.effective_params("simulator", pen=pen)
        else:
            assert h.params("simulator") == session.effective_params("simulator", target)


def test_the_parity_projects_exercise_what_they_claim(pens):
    project_multipen()
    doc = session.plot_document("all")
    assert len(doc.layers) == 3 and [l.id for l in doc.layers] == [1, 2, 3]  # hidden 4th skipped
    assert session._pen_offsets()  # compensation is on
    assert any(isinstance(x, float) and x != round(x, 6)
               for l in doc.layers for p in l.paths for pt in p.points for x in pt)


@pytest.mark.parametrize("name", sorted(PROJECTS))
def test_plan_document_matches_the_session_plan(name, client, pens):
    PROJECTS[name]()
    for target in ["all", session.project.layers[0].id]:
        want = client.get("/api/plan", params={"target": target})
        got = client.post("/api/plan/document", json=handover_body(target))
        assert want.status_code == got.status_code == 200, got.text
        assert got.json()["job"] == want.json()["job"]
        assert got.json()["target"] == target


def test_geometry_round_trips_bit_for_bit():
    pts = [(0.1 + 0.2, 1 / 3), (math.pi, math.e), (5e-324, 299.99999999999994), (0.0, 218.0)]
    paths = [Path(points=pts, filled=True), Path(points=[(1.5, 2.5)])]
    back = decode_geometry(encode_geometry(paths))
    assert [p.points for p in back] == [pts, [(1.5, 2.5)]]
    assert [p.filled for p in back] == [True, False]
    for (x, y), (bx, by) in zip(pts, back[0].points):
        assert struct.pack("<dd", x, y) == struct.pack("<dd", bx, by)


# -- plotting on the simulator ---------------------------------------------------------

def test_plot_document_runs_on_the_simulator_and_reports_progress(client, pens, monkeypatch):
    project_multipen()
    sent, events = [], []
    real_start = manager.start_plot
    monkeypatch.setattr(manager, "start_plot",
                        lambda doc, params, **kw: sent.append((doc, params, kw)) or real_start(doc, params, **kw))
    from axibridge.events import bus
    real_emit = bus.emit
    monkeypatch.setattr(bus, "emit", lambda e: events.append(e) or real_emit(e))
    client.put("/api/params/simulator", json={"time_scale": 1000})
    body = handover_body("all")
    assert client.post("/api/connect", json={}).status_code == 200
    r = client.post("/api/plot/document", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["backend"] == "simulator" and out["target"] == "all"
    assert out["plotted"]["layers"] == 3
    wait_idle(client)
    same_doc(sent[0][0], session.plot_document("all"))
    assert sent[0][2] == {"bed": plot_handover.BED}
    kinds = {e.get("kind") for e in events if e.get("type") == "job"}
    assert {"started", "progress", "finished"} <= kinds, kinds  # the usual SSE job events
    assert any(e.get("type") == "status" for e in events)


def test_multi_pen_pass_queue(client, pens, monkeypatch):
    project_multipen()
    body = handover_body("all")
    plan = client.post("/api/plan/document", json=body).json()
    # z-order of each pen's first visible layer with geometry; the hidden
    # brush layer is no pass
    assert [p["pen_id"] for p in plan["passes"]] == ["fine", "marker"]
    assert plan["passes"][0] == {"pen_id": "fine", "name": "fine liner", "color": "#1144aa",
                                 "target": "pen:fine"}
    sent = []
    real_start = manager.start_plot
    monkeypatch.setattr(manager, "start_plot",
                        lambda doc, params, **kw: sent.append((doc, params)) or real_start(doc, params, **kw))
    client.put("/api/params/simulator", json={"time_scale": 1000})
    assert client.post("/api/connect", json={}).status_code == 200
    for p in plan["passes"]:
        r = client.post("/api/plot/document", json={**body, "target": p["target"]})
        assert r.status_code == 200, r.text
        assert r.json()["passes"] == plan["passes"]
        wait_idle(client)
    assert len(sent) == 2
    for (doc, params), pen in zip(sent, (FINE, MARKER)):
        same_doc(doc, session.plot_document(f"pen:{pen.id}"))
        assert params.pen_pos_down == pen.pen_pos_down
    assert sent[1][1].pen_pos_up == 70
    # the pass queue's pass lists exactly what its target plots
    assert sum(len(d.layers) for d, _ in sent) == len(session.plot_document("all").layers)


def test_session_project_and_history_untouched(client, pens):
    project_single()
    session.add_generated_layer("flowfield", {})
    geo = dict(session.source_geometry)
    # a drawing that has nothing to do with the open project
    other = [Path(points=[(10.0, 10.0), (60.0, 40.0), (90.0, 12.5)]),
             Path(points=[(100.0, 100.0), (120.0, 140.0)])]
    body = {"name": "native doc", "plot_options": PlotOptions().model_dump(),
            "layers": [{"id": "n1", "name": "native", "pen_id": "marker", "geometry": encode_geometry(other)}],
            "pens_used": {"marker": MARKER.model_dump()}}
    client.put("/api/params/simulator", json={"time_scale": 1000})
    hist, redo, rev = len(session._history), len(session._redo), session.edit_rev
    before = session.project.model_dump_json()
    assert client.post("/api/connect", json={}).status_code == 200
    assert client.post("/api/plan/document", json=body).status_code == 200
    r = client.post("/api/plot/document", json=body)
    assert r.status_code == 200, r.text
    wait_idle(client)
    assert session.project.model_dump_json() == before
    assert (len(session._history), len(session._redo), session.edit_rev) == (hist, redo, rev)
    assert session.source_geometry == geo
    assert "n1" not in {l.id for l in session.project.layers}


# -- refusals ----------------------------------------------------------------------------

def simple_body(points, **over) -> dict:
    body = {"plot_options": PlotOptions(sort=False, merge=False).model_dump(),
            "layers": [{"id": "a", "geometry": encode_geometry([Path(points=points)])}]}
    body.update(over)
    return body


def test_refused_when_not_connected(client):
    r = client.post("/api/plot/document", json=simple_body([(10.0, 10.0), (20.0, 20.0)]))
    assert r.status_code == 409 and "not connected" in r.json()["detail"]


def test_refused_while_busy(client):
    client.put("/api/params/simulator", json={"time_scale": 0.1})  # slow: still running
    assert client.post("/api/connect", json={}).status_code == 200
    long = [(10.0 + i, 10.0 + (i % 2) * 150) for i in range(200)]
    assert client.post("/api/plot/document", json=simple_body(long)).status_code == 200
    try:
        r = client.post("/api/plot/document", json=simple_body([(10.0, 10.0), (20.0, 20.0)]))
        assert r.status_code == 409 and "busy" in r.json()["detail"]
    finally:
        client.post("/api/plot/stop", json={})
        wait_idle(client)


@pytest.mark.parametrize("layers", [
    [],
    [{"id": "a", "geometry": base64.b64encode(struct.pack("<Q", 0)).decode()}],
    [{"id": "a", "geometry": None}],
    [{"id": "a", "visible": False, "geometry": encode_geometry([Path(points=[(5.0, 5.0), (9.0, 9.0)])])}],
])
def test_refused_when_the_drawing_is_empty(client, layers):
    assert client.post("/api/connect", json={}).status_code == 200
    r = client.post("/api/plot/document", json={"plot_options": {}, "layers": layers})
    assert r.status_code == 409 and "nothing to plot" in r.json()["detail"]


@pytest.mark.parametrize("points", [
    [(10.0, 10.0), (300.5, 20.0)],
    [(-0.25, 10.0), (20.0, 20.0)],
    [(10.0, 10.0), (20.0, 218.001)],
    [(10.0, -1e-3), (20.0, 20.0)],
    [(10.0, 10.0), (300.00001, 20.0)],
])
def test_nothing_outside_the_bed_reaches_the_machine(client, limits, monkeypatch, points):
    sent = []
    backend = manager.backends["simulator"]
    monkeypatch.setattr(backend, "plot", lambda *a, **k: sent.append(a))
    assert client.post("/api/connect", json={}).status_code == 200
    # the soft-limit toggle (and a widened envelope) cannot lift the bed check
    manager.limits = manager.limits.model_copy(update={"enabled": False, "width": 1200, "height": 1200})
    r = client.post("/api/plot/document", json=simple_body(points))
    assert r.status_code == 409, r.text
    assert "outside the bed" in r.json()["detail"]
    assert client.get("/api/state").json()["machine"]["job_state"] == "idle"
    assert not sent
    plan = client.post("/api/plan/document", json=simple_body(points)).json()
    assert any("outside the bed" in w for w in plan["warnings"])


def test_the_bed_edges_themselves_plot(client, monkeypatch):
    sent = []
    monkeypatch.setattr(manager.backends["simulator"], "plot", lambda doc, *a, **k: sent.append(doc))
    assert client.post("/api/connect", json={}).status_code == 200
    r = client.post("/api/plot/document", json=simple_body([(0.0, 0.0), (300.0, 0.0), (300.0, 218.0), (0.0, 218.0)]))
    assert r.status_code == 200, r.text
    wait_idle(client)
    assert sent


def test_a_drawing_cropped_to_the_bed_plots(client, monkeypatch):
    """vpype's crop lands a hair past the edge (300.00000000000006): float
    noise, not a point outside the bed."""
    import random
    rng = random.Random(3)
    paths = [Path(points=[(rng.uniform(-40, 340), rng.uniform(-40, 260)) for _ in range(30)])
             for _ in range(60)]
    body = {"plot_options": PlotOptions(crop="bed").model_dump(),
            "layers": [{"id": "a", "geometry": encode_geometry(paths)}]}
    doc = Handover(PlotHandover.model_validate(body)).document()
    xmin, ymin, xmax, ymax = doc.bounds()
    assert xmin < 0 or ymin < 0 or xmax > 300 or ymax > 218  # the noise is real
    sent = []
    monkeypatch.setattr(manager.backends["simulator"], "plot", lambda doc, *a, **k: sent.append(doc))
    assert client.post("/api/connect", json={}).status_code == 200
    r = client.post("/api/plot/document", json=body)
    assert r.status_code == 200, r.text
    wait_idle(client)
    assert sent


def test_pen_offset_pushing_past_the_bed_is_refused(client, limits, pens):
    # a nib offset of (+0.5, 0) mm per 10 mm barrel: the toolpath moves by -offset
    settings_store.update({"holder_calibration": {"dx_per_mm": 0.05, "dy_per_mm": 0.0}})
    assert client.post("/api/connect", json={}).status_code == 200
    manager.limits = manager.limits.model_copy(update={"enabled": False})
    body = simple_body([(0.2, 10.0), (50.0, 10.0)])
    body["layers"][0]["pen_id"] = "fine"
    r = client.post("/api/plot/document", json=body)
    assert r.status_code == 409 and "outside the bed" in r.json()["detail"]


def test_the_machine_origin_counts_against_the_bed(client, limits, monkeypatch):
    monkeypatch.setattr(manager.backends["simulator"], "origin_offset", lambda: (100.0, 0.0))
    assert client.post("/api/connect", json={}).status_code == 200
    manager.limits = manager.limits.model_copy(update={"enabled": False})
    r = client.post("/api/plot/document", json=simple_body([(150.0, 10.0), (250.0, 20.0)]))
    assert r.status_code == 409 and "outside the bed" in r.json()["detail"]
    assert "origin is offset" in r.json()["detail"]


def test_the_soft_envelope_still_refuses(client, limits):
    assert client.post("/api/connect", json={}).status_code == 200
    manager.limits = manager.limits.model_copy(update={"enabled": True, "width": 100, "height": 100})
    r = client.post("/api/plot/document", json=simple_body([(10.0, 10.0), (150.0, 20.0)]))
    assert r.status_code == 409 and "soft envelope" in r.json()["detail"]


def _raw(*parts: bytes) -> str:
    return base64.b64encode(b"".join(parts)).decode()


@pytest.mark.parametrize("geometry, why", [
    ("not base64!!", "base64"),
    (_raw(struct.pack("<Q", 1), struct.pack("<BQ", 0, 2), struct.pack("<dd", 1, 2)), "truncated"),
    (_raw(struct.pack("<Q", 1), struct.pack("<BQ", 0, 1), struct.pack("<dd", 1, 2), b"\0"), "trailing"),
    (_raw(struct.pack("<Q", 1), struct.pack("<BQ", 0, 1), struct.pack("<dd", float("nan"), 2)), "finite"),
    (_raw(struct.pack("<Q", 1), struct.pack("<BQ", 0, 1), struct.pack("<dd", float("inf"), 2)), "finite"),
    (_raw(struct.pack("<Q", 1), struct.pack("<BQ", 2, 1), struct.pack("<dd", 1, 2)), "filled"),
    (_raw(struct.pack("<Q", 1), struct.pack("<BQ", 0, 0)), "no points"),
    (_raw(struct.pack("<Q", 2**40)), "truncated"),
    (_raw(struct.pack("<Q", 1), struct.pack("<BQ", 0, 2**62)), "truncated"),
])
def test_malformed_geometry_is_refused(client, geometry, why):
    assert client.post("/api/connect", json={}).status_code == 200
    body = {"plot_options": {}, "layers": [{"id": "a", "geometry": geometry}]}
    for route in ("/api/plot/document", "/api/plan/document"):
        r = client.post(route, json=body)
        assert r.status_code == 400, (route, r.text)
        assert why in r.json()["detail"]


def test_invalid_drawings_are_refused(client, pens):
    assert client.post("/api/connect", json={}).status_code == 200
    g = encode_geometry([Path(points=[(10.0, 10.0), (20.0, 20.0)])])
    cases = [
        ({"plot_options": {}, "layers": [{"id": "a", "geometry": g}, {"id": "a", "geometry": g}]}, "duplicate"),
        ({"plot_options": {}, "target": "nope", "layers": [{"id": "a", "geometry": g}]}, "unknown target"),
        ({"plot_options": {}, "layers": [{"id": "a", "pen_id": "ghost", "geometry": g}]}, "ghost"),
        ({"plot_options": {"crop": "guide"}, "layers": [{"id": "a", "geometry": g}]}, "guide"),
        ({"plot_options": {}, "pens_used": {"x": FINE.model_dump()}, "layers": [{"id": "a", "geometry": g}]},
         "differs"),
        ({"plot_options": {}, "backend_params": {"simulator": {"time_scale": 99999}},
          "layers": [{"id": "a", "geometry": g}]}, "time_scale"),
    ]
    nan_guide = ('{"plot_options": {"crop": "guide"}, "guide": {"x": NaN, "y": 0, "width": 99, "height": 99},'
                 ' "layers": [{"id": "a", "geometry": "%s"}]}' % g)
    r = client.post("/api/plot/document", content=nan_guide, headers={"content-type": "application/json"})
    assert r.status_code in (400, 422) and "finite" in r.text, r.text
    for body, why in cases:
        r = client.post("/api/plot/document", json=body)
        assert r.status_code == 400, (body, r.text)
        assert why in r.json()["detail"], r.json()
    assert client.get("/api/state").json()["machine"]["job_state"] == "idle"
    # body shape: 422, as FastAPI refuses any malformed body
    assert client.post("/api/plot/document", json={"layers": [{"id": "a", "geometry": g}]}).status_code == 422
    assert client.post("/api/plot/document",
                       json={"plot_options": {}, "layers": [], "mystery": 1}).status_code == 422
    assert client.post("/api/plot/document",
                       json={"plot_options": {"merge_tolerance_mm": 50}, "layers": []}).status_code == 422


def test_call_api_refuses_the_handover_plot_but_not_its_plan():
    from mcp.server.mcpserver.exceptions import ToolError
    from axibridge_mcp.tools_api import check_allowed
    for target in ("live", "native", "sandbox"):
        for path in ("/api/plot/document", "/api//plot/./document/", "/api/plot/%64ocument"):
            with pytest.raises(ToolError):
                check_allowed("POST", path, target)
        check_allowed("POST", "/api/plan/document", target)
