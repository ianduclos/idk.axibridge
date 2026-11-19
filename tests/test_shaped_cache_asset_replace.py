"""Replacing an asset's bytes under the same name must change what an effect
that reads it draws. The shaped cache used to key on the layer's own settings
only, so a depth_displace layer kept its pre-upload geometry until something
else about the layer changed."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from axibridge import compose
from axibridge.app import create_app
from axibridge.assets import asset_store
from axibridge.compose import CanvasLayer, EffectStep, LayerSource


def _png(shade_left: int, shade_right: int) -> bytes:
    from PIL import Image

    image = Image.new("L", (32, 32), shade_left)
    image.paste(shade_right, (16, 0, 32, 32))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def clean_asset_store():
    before = asset_store.all()
    asset_store.replace_all({})
    yield
    asset_store.replace_all(before)


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


def _points(client, layer_id: str) -> list:
    resolved = client.get("/api/compose/resolved?stats=false").json()
    layer = next(lay for lay in resolved["layers"] if lay["id"] == layer_id)
    return [path["points"] for path in layer["paths"]]


def test_reuploading_an_asset_changes_the_layer_that_reads_it(client):
    upload = lambda data: client.post(
        "/api/assets", files={"file": ("depth.png", data, "image/png")})
    assert upload(_png(0, 0)).status_code == 200
    layer = client.post("/api/layers/generate", json={"module": "grid", "params": {}}).json()
    patched = client.patch(f"/api/layers/{layer['id']}", json={
        "effects": [{"effect": "depth_displace", "params": {"image": "depth.png", "anchor": "paper"}}]})
    assert patched.status_code == 200, patched.text

    before = _points(client, layer["id"])
    assert before == _points(client, layer["id"])     # stable while nothing changes

    assert upload(_png(0, 255)).status_code == 200
    assert _points(client, layer["id"]) != before


def test_asset_version_only_enters_the_key_of_layers_with_enabled_effects():
    """An upload must not cost effect-free layers their cached shape."""
    src: list = []
    plain = CanvasLayer(source=LayerSource(type="svg", file="x"))
    shaped = CanvasLayer(source=LayerSource(type="svg", file="x"),
                         effects=[EffectStep(effect="depth_displace", params={"image": "d.png"})])
    keys = compose._shape_key(plain, src), compose._shape_key(shaped, src)
    asset_store.put("d.png", _png(0, 255))
    assert compose._shape_key(plain, src) == keys[0]
    assert compose._shape_key(shaped, src) != keys[1]
