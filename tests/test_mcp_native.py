"""The MCP's `native` target maps the engine's project endpoints onto the native app's
document file commands (native/DOCUMENT.md stage 2, task 14). The control channel is
replaced by a recorder here; the real channel is driven end to end by
native/app/tools/check.py (its agent and file steps)."""

import pytest

from axibridge_mcp.native import NativeClient


class Recorder(NativeClient):
    def __init__(self, file=None):
        super().__init__(port=1, token_file="/nonexistent")
        self.calls = []
        self.file = file or {"file": {"path": "/p/doc.axibridge", "recovery": None},
                             "documents": [{"name": "a", "path": "/p/a.axibridge", "document": True},
                                           {"name": "a", "path": "/p/a", "document": False},
                                           {"name": "b", "path": "/p/b", "document": False}]}

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "doc.file":
            return self.file
        if method == "doc.state":
            return {"project": {"name": "a", "layers": [{"id": "x"}]}, "assets": []}
        if method == "doc.catalog":
            return {"modules": {"sources": [], "effects": []}}
        return {"event": "file", "what": "saved"}


def test_save_without_a_name_is_doc_save():
    c = Recorder()
    c.post("/api/project/save", {"name": None})
    assert c.calls == [("doc.save", {})]


def test_save_with_a_name_is_save_as_replacing_like_the_engine():
    c = Recorder()
    c.post("/api/project/save", {"name": "kept"})
    assert c.calls == [("doc.save_as", {"name": "kept", "replace": True})]


def test_open_and_new_carry_the_recovery_action():
    c = Recorder()
    p = c.post("/api/project/load", {"name": "a", "recovery_action": "recover"})
    assert c.calls[0] == ("doc.open", {"name": "a", "recovery_action": "recover"})
    assert p["name"] == "a"
    c.calls.clear()
    c.post("/api/project/load", {"name": "b", "recovery_action": None})
    assert c.calls[0] == ("doc.open", {"name": "b"})
    c.calls.clear()
    c.post("/api/project/new", {"recovery_action": "discard"})
    assert c.calls == [("doc.new", {"recovery_action": "discard"})]


def test_open_needs_a_name():
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="name"):
        Recorder().post("/api/project/load", {"name": ""})


def test_projects_list_documents_and_old_folders_once_each():
    assert Recorder().get("/api/projects") == ["a", "b"]


def test_status_reads_the_file_facts():
    c = Recorder(file={"file": {"path": "/p/doc.axibridge", "recovery": {"at": "2026-11-20T10:00:00Z"}}, "documents": []})
    assert c.get("/api/state")["project_dir"] == "/p/doc.axibridge"
    assert c.get("/api/recovery") == {"offer": {"at": "2026-11-20T10:00:00Z"}}


def test_other_edits_still_go_through_doc_request():
    c = Recorder()
    c.patch("/api/layers/x", {"name": "y"})
    assert c.calls == [("doc.request", {"method": "PATCH", "path": "/api/layers/x", "body": {"name": "y"}})]



def test_fill_and_versions_go_through_doc_request():
    c = Recorder()
    c.post("/api/layers/fill", {"point": [10, 20], "fill_effect": "hatch_fill"})
    c.post("/api/versions/list", {})
    assert c.calls == [("doc.request", {"method": "POST", "path": "/api/layers/fill", "body": {"point": [10, 20], "fill_effect": "hatch_fill"}}),
                       ("doc.request", {"method": "POST", "path": "/api/versions/list", "body": {}})]


class StoreRecorder(Recorder):
    """The library and gallery control methods answered as the app answers them."""

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "library.list":
            return {"presets": [{"id": "p1", "name": "kept"}], "preferences": [], "warnings": [], "path": "/c/library.json"}
        if method == "gallery.list":
            return {"items": [{"id": "g1", "name": "shape"}], "tag_counts": [], "generators": [], "warnings": [], "dir": "/c/gallery"}
        return {"ok": True}


def test_the_module_library_maps_onto_the_library_methods():
    c = StoreRecorder()
    assert c.get("/api/module-library") == {"presets": [{"id": "p1", "name": "kept"}], "preferences": [], "warnings": []}
    assert c.get("/api/module-library/presets/p1")["name"] == "kept"
    c.calls.clear()
    c.post("/api/module-library/presets", {"kind": "source", "module": "polygon", "name": "hex", "params": {"sides": 6}})
    c.patch("/api/module-library/presets/p1", {"name": "renamed"})
    c.delete("/api/module-library/presets/p1")
    c.post("/api/module-library/resolve", {"kind": "source", "module": "polygon", "preset_id": "p1"})
    c.put("/api/module-library/preferences/effect/hatch_fill", {"starred": True})
    c.put("/api/module-library/preferences/source/polygon", {"rating": None})
    assert c.calls == [
        ("library.change", {"change": "create", "kind": "source", "module": "polygon", "name": "hex", "params": {"sides": 6}}),
        ("library.change", {"change": "update", "id": "p1", "name": "renamed"}),
        ("library.change", {"change": "delete", "id": "p1"}),
        ("library.resolve", {"kind": "source", "module": "polygon", "preset_id": "p1"}),
        ("library.change", {"change": "preference", "kind": "effect", "module": "hatch_fill", "starred": True}),
        ("library.change", {"change": "preference", "kind": "source", "module": "polygon", "rating": None}),
    ]


def test_the_gallery_maps_onto_the_gallery_methods_with_its_two_step_save():
    from mcp.server.mcpserver.exceptions import ToolError
    c = StoreRecorder()
    assert c.get("/api/gallery", q="sha")["items"][0]["id"] == "g1"
    assert c.calls[-1] == ("gallery.list", {"q": "sha"})
    prepared = c.post("/api/gallery/prepare", {"kind": "layer", "layer_id": "x", "master_t": 0.25})
    c.calls.clear()
    c.post("/api/gallery", {"capture_id": prepared["capture_id"], "name": "frame", "tags": ["a"], "note": ""})
    assert c.calls == [("gallery.save", {"layer_id": "x", "master_t": 0.25, "name": "frame", "tags": ["a"], "note": ""})]
    with pytest.raises(ToolError, match="expired"):
        c.post("/api/gallery", {"capture_id": prepared["capture_id"], "name": "again"})
    with pytest.raises(ToolError, match="captures layers"):
        c.post("/api/gallery/prepare", {"kind": "generator", "module": "polygon"})
    c.calls.clear()
    c.patch("/api/gallery/g1", {"name": "n", "tags": [], "note": "x"})
    c.post("/api/gallery/g1/insert", {})
    c.delete("/api/gallery/g1")
    assert c.calls == [("gallery.update", {"id": "g1", "name": "n", "tags": [], "note": "x"}),
                       ("gallery.insert", {"id": "g1"}), ("gallery.delete", {"id": "g1"})]
    with pytest.raises(ToolError, match="not available"):
        c.get("/api/gallery/g1/thumbnail")
