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
