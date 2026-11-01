"""Gesture Studies: measurements a study draws itself keep on layers of their own.

Ian (2026-11-01): "for drawing+specimen plate or the other ones that have
measurements like dance+atlas, make separate layers for the measurements …
when using many measurements, make them separate layers each."

Covered here: which ink is which measurement (the frozen kit's ink meta, read
app-side), Keep makes a group (drawing + one "Measure · …" layer per kind
present) in one undo step whose members' union is exactly the unsplit sheet,
a sheet of one kind of ink keeps as one layer, the selector is validated, and
it composes with measuring devices. Older kept layers (no `measure_role`)
resolve the whole sheet as before (the parity fixtures in
test_gesture_studies.py still hold)."""
import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from axibridge.registry import get_source, load_builtin_modules
from axibridge.sources._gesture_studies import engine
from axibridge.sources._gesture_studies import frozen_library as FL
from axibridge.sources._gesture_studies import studies as ST

load_builtin_modules()
SRC = get_source("gesture_studies")
ROSE = {"id": "heading_rose", "place": "beside", "side": "right", "size": 60}


def params(sid, values=None, **extra):
    return {"study": ST.builtin(sid).model_dump(mode="json"), "values": values or {}, **extra}


def doc_of(p):
    return SRC.generate(SRC.Params(**p))


def paths_of(doc):
    return [q for layer in doc.layers for q in layer.paths]


def bag(paths):
    return Counter(json.dumps(q.model_dump(), sort_keys=True) for q in paths)


@pytest.mark.parametrize("sid, names, roles", [
    ("specimen_plate", ["Drawing and its specimen plate", "Measure · Chart", "Measure · Numbers"],
     ["drawing", "chart", "index"]),
    ("dance_atlas", ["Dance and its atlas", "Measure · Chart", "Measure · Numbers"], ["drawing", "chart", "index"]),
    # its chart is the `annotate` modulator's, known by the voice id the kit gives it
    ("drawing_and_measure", ["Drawing and its measure", "Measure · Chart"], ["drawing", "chart"]),
    ("dance_triptych", ["Dance, atlas, one line", "Measure · Chart", "Measure · Numbers", "Measure · Re-chain"],
     ["drawing", "chart", "index", "rechain"]),
])
def test_keep_splits_measurements_and_conserves_every_path(sid, names, roles):
    from axibridge.session import session
    from axibridge.stores import pen_library

    before = session.project.model_copy(deep=True)
    p = params(sid)
    full = doc_of(p)
    assert [r["label"] for r in SRC.preview_extra(full)["measure_roles"]] == names[1:]
    group, layers = session.keep_gesture_study_group(p)
    assert group.name == ST.builtin(sid).label and [l.name for l in layers] == names
    assert [l.source.params["measure_role"] for l in layers] == roles
    assert all(l.group_id == group.id and l.source.params.get("voice") is None for l in layers)
    assert len({json.dumps(l.transform.model_dump(), sort_keys=True) for l in layers}) == 1
    assert len({l.source.params["library"] for l in layers}) == 1 and layers[0].source.params["library"]
    # nothing lost, nothing drawn twice: the members partition the unsplit sheet
    assert all(session.source_geometry[l.id] for l in layers)
    assert sum(map(bag, (session.source_geometry[l.id] for l in layers)), Counter()) == bag(paths_of(full))
    for layer in layers:                    # regeneration (and reload) keeps the same ink
        assert paths_of(doc_of(layer.source.params)) == session.source_geometry[layer.id]
    drawing, *measures = layers
    assert drawing.pen_id is None
    for m in measures:                       # measurements on a black pen of their own
        assert m.pen_id and pen_library.get(m.pen_id).color.lower() == "#100f0f"
    session.undo()                                                     # one undo for the whole keep
    assert [l.id for l in session.project.layers] == [l.id for l in before.layers]
    assert [g.id for g in session.project.groups] == [g.id for g in before.groups]


@pytest.mark.parametrize("sid", ["danced_chain", "merged_shadow", "rechain", "hand_drift"])
def test_a_sheet_of_one_kind_of_ink_keeps_as_one_layer(sid):
    # danced_chain / hand_drift: no measurement; merged_shadow: all shadow; rechain: all drawing
    from axibridge.session import session

    assert not (SRC.preview_extra(doc_of(params(sid))) or {}).get("measure_roles")
    with pytest.raises(ValueError, match="keeps as one layer"):
        session.keep_gesture_study_group(params(sid))


def test_role_of_reads_the_kit_meta():
    sheet = engine.run_kit(ST.resolve(ST.builtin("specimen_plate"), {}, FL.FrozenLibrary()), FL.FrozenLibrary())
    assert Counter(engine.role_of(k) for k in sheet.inks) == Counter(
        {None: 1, "chart": 341, "index": 130})
    sheet = engine.run_kit(ST.resolve(ST.builtin("drawing_and_measure"), {}, FL.FrozenLibrary()),
                           FL.FrozenLibrary())
    assert {engine.role_of(k) for k in sheet.inks if k.meta.get("voice") == "annotate"} == {"chart"}


def test_hand_drift_has_no_measurement_ink():
    p = params("hand_drift", {"length": 2.0})
    assert paths_of(doc_of({**p, "measure_role": "drawing"})) == paths_of(doc_of(p))
    assert not paths_of(doc_of({**p, "measure_role": "chart"}))


def test_measure_role_selector_is_validated():
    with pytest.raises(ValidationError):
        SRC.Params(**params("specimen_plate", measure_role="ruler"))
    with pytest.raises(ValidationError):                               # a role layer takes no voice
        SRC.Params(**params("chorus", {"arranger.voices": 2}, voice=0, measure_role="chart"))
    SRC.Params(**params("chorus", {"arranger.voices": 2}, voice=0, measure_role="drawing"))
    for show in ("all", "measure"):          # with devices, only a drawing-side member takes a role
        with pytest.raises(ValidationError):
            SRC.Params(**params("specimen_plate", devices=[ROSE], show=show, measure_role="chart"))
    SRC.Params(**params("specimen_plate", devices=[ROSE], show="drawing", measure_role="chart"))


def test_keep_with_devices_keeps_devices_and_measurements_apart():
    from axibridge.session import session

    p = params("specimen_plate", devices=[ROSE])
    full = doc_of(p)
    group, layers = session.keep_gesture_study_measured(p)
    assert [l.name for l in layers] == ["Drawing and its specimen plate", "Measure · Chart", "Measure · Numbers",
                                      "Measure · Heading rose"]
    assert [(l.source.params["show"], l.source.params.get("measure_role"), l.source.params.get("measure_device"))
            for l in layers] == [("drawing", "drawing", None), ("drawing", "chart", None),
                                 ("drawing", "index", None), ("measure", None, "heading_rose")]
    assert sum(map(bag, (session.source_geometry[l.id] for l in layers)), Counter()) == bag(paths_of(full))
    assert len({json.dumps(l.transform.model_dump(), sort_keys=True) for l in layers}) == 1
    session.undo()


def test_keep_voices_without_measurements_is_unchanged():
    from axibridge.session import session

    group, layers = session.keep_gesture_study_voices(params("chorus", {"arranger.voices": 2}))
    assert [l.name for l in layers] == ["Chorus, several pens · black", "Chorus, several pens · red"]
    assert all("measure_role" not in l.source.params and "show" not in l.source.params for l in layers)
    session.undo()


def test_keep_and_preview_endpoints():
    from axibridge.app import create_app

    with TestClient(create_app()) as c:
        r = c.post("/api/generators/preview", json={"module": "gesture_studies", "params": params("dance_atlas")})
        assert r.status_code == 200, r.text
        assert [x["id"] for x in r.json()["measure_roles"]] == ["chart", "index"]
        r = c.post("/api/generators/preview", json={"module": "gesture_studies", "params": params("danced_chain")})
        assert "measure_roles" not in r.json()
        r = c.post("/api/gesture-studies/keep", json={"params": params("dance_atlas")})
        assert r.status_code == 200, r.text
        assert [l["name"] for l in r.json()["layers"]] == ["Dance and its atlas", "Measure · Chart",
                                                           "Measure · Numbers"]
        r = c.post("/api/gesture-studies/keep", json={"params": params("danced_chain")})
        assert r.status_code == 400 and "one layer" in r.text
