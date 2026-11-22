"""Stage 2 phase B (native/DOCUMENT.md K tasks 6-10): the document's file life through the
host, driven by `axdoc session` (one JSON command per line in, one JSON event per line out).

Scenarios, each a fresh isolated `AXIBRIDGE_CONFIG_DIR` (never the real one) and scratch
copies of real projects only (`common.copy_project`):

  open-save     open an old folder (D8: untitled, named after it, its stored history attached
                after the drawing, the first Save proposed beside it), Save refused without a
                file, Save As, dirty by content (edit, undo back clean, redo), Save, a save
                right after an edit (stale drawing, rewritten when the exact one lands), reopen
                (stored drawing shown at once, check silent, state equal), undo past the reopen;
                the old folder never written
  recovery      a recovery point (document.json untouched), kill -9, reopen: the offer, Restore
                (state equal to the recovered one, dirty), Save removes it; again with Discard;
                the 30 s timer (shortened) writing points by itself; SIGTERM writing one
  untitled      a never-saved document's points in CONFIG_DIR/untitled, offered at the next
                start, restored, moved on Save As; another discarded (its package removed)
  lock          a package held by one session opens read-only in another process: Save
                refused, Save As allowed; free again once the first quits
  held          D6 (a): a package whose stored drawing differs from today's: shown, the layer
                held and marked, Refresh shows today's; an edit of a held layer releases it

    .venv/bin/python native/document/parity/filelife.py            # every scenario
    .venv/bin/python native/document/parity/filelife.py lock held  # some
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path as P

HERE = P(__file__).resolve().parent
DOCUMENT = HERE.parent
REPO = DOCUMENT.parents[1]
sys.path.insert(0, str(REPO / "native" / "engine" / "parity"))
import common  # noqa: E402  (isolated config dir; scratch copies only)

AXDOC = DOCUMENT / "target" / "release" / "axdoc"
WORK = common.SCRATCH / "stage2" / "filelife"
REAL_UNTITLED = P.home() / ".axibridge" / "untitled"


class Session:
    """One `axdoc session` process."""

    def __init__(self, cfg: P, *args: str):
        env = dict(os.environ)
        env["AXIBRIDGE_CONFIG_DIR"] = str(cfg)
        self.p = subprocess.Popen([str(AXDOC), "session", *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=env)
        self.q: queue.Queue = queue.Queue()
        self.seen: list = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            line = line.strip()
            if line:
                self.q.put(json.loads(line))
        self.q.put(None)

    def send(self, **cmd):
        self.p.stdin.write(json.dumps(cmd) + "\n")
        self.p.stdin.flush()

    def expect(self, pred, timeout=60.0, what=""):
        """The first line (from now on) for which `pred` holds; every line read is kept."""
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise AssertionError(f"timed out waiting for {what}; last lines: {self.seen[-6:]}")
            try:
                line = self.q.get(timeout=left)
            except queue.Empty:
                continue
            if line is None:
                raise AssertionError(f"session ended while waiting for {what}; stderr: {self.p.stderr.read()[-500:]}")
            self.seen.append(line)
            if line.get("event") == "failed" and "failed" not in what:
                print(f"     (event failed: {line.get('error')})")
            if pred(line):
                return line

    def event(self, kind, what=None, timeout=60.0):
        return self.expect(lambda l: l.get("event") == kind and (what is None or l.get("what") == what), timeout, f"{kind} {what or ''}")

    def failed(self, timeout=30.0):
        return self.expect(lambda l: l.get("event") == "failed", timeout, "failed")

    def state(self):
        self.send(cmd="state")
        return self.expect(lambda l: l.get("reply") == "state", 30, "state")

    def wait(self, exact=True):
        self.send(cmd="wait", exact=exact)
        r = self.expect(lambda l: l.get("reply") == "wait", 120, "wait")
        assert r["ok"], f"wait did not settle: {r}"
        return r

    def apply(self, **op):
        self.send(cmd="apply", op=op)
        return self.expect(lambda l: l.get("event") in ("changed", "failed"), 60, f"apply {op.get('op')}")

    def quit(self):
        try:
            self.send(cmd="quit")
        except (BrokenPipeError, OSError):
            pass
        try:
            self.p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.p.kill()

    def kill9(self):
        self.p.send_signal(signal.SIGKILL)
        self.p.wait(timeout=30)


def same(a: dict, b: dict) -> bool:
    """Two `state` replies describe the same document state (project and geometry)."""
    return a["project"] == b["project"] and a["geometry"] == b["geometry"]


def verify(pkg: P) -> dict:
    r = subprocess.run([str(AXDOC), "verify", str(pkg)], capture_output=True, text=True)
    v = json.loads(r.stdout) if r.stdout.strip() else {"ok": False, "problems": [r.stderr]}
    assert v["ok"], f"verify {pkg}: {v['problems'][:3]}"
    return v


def fresh(name: str) -> tuple[P, P]:
    d = WORK / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    return d, d / "cfg"


CHECKS: list[str] = []


def ok(what: str):
    CHECKS.append(what)
    print(f"  ok  {what}")


# -- scenarios ----------------------------------------------------------------------------------

def open_save():
    d, cfg = fresh("open-save")
    src = common.copy_project(common.PROJECTS_SRC / "angels")
    before_folder = common._manifest(src)
    s = Session(cfg)
    s.event("changed", "opened")
    s.send(cmd="open", path=str(src))
    ch = s.event("changed", "opened")
    f = ch["file"]
    assert f["path"] is None and not f["dirty"] and f["title"] == "angels", f
    assert f["proposed"] == str(src.parent / "angels.axibridge"), f["proposed"]
    ok("old folder opens as an untitled document named after it, clean, Save proposed beside it")
    h = s.event("file", "history")
    assert h["info"]["entries"] == 4 and h["info"]["can_undo"], h
    ok("its stored history (4 entries) attached after the drawing")
    s.send(cmd="save")
    assert "Save As" in s.failed()["error"]
    ok("Save without a file is refused (Save As)")
    s.wait()
    pkg = d / "angels-doc.axibridge"
    s.send(cmd="save_as", path=str(pkg))
    saved = s.event("file", "saved")
    assert saved["info"]["drawing"] == "current", saved["info"]
    st = s.state()
    assert not st["dirty"] and st["file"]["path"] == str(pkg) and st["project"]["name"] == "angels-doc", st["file"]
    verify(pkg)
    ok("Save As: renamed to the file's name (an undo step), clean, drawing current, verify ok")
    clean = st
    s.apply(op="patch_layer", id="@0", patch={"name": "dirty now"})
    assert s.state()["dirty"]
    s.apply(op="undo")
    st = s.state()
    assert not st["dirty"] and same(st, clean)
    s.apply(op="redo")
    assert s.state()["dirty"]
    ok("dirty by content: an edit dirties, undo back to the saved state is clean, redo dirty again")
    s.send(cmd="save")
    s.event("file", "saved")
    assert not s.state()["dirty"]
    ok("Save: clean")
    # A save right after an edit, before the exact resolve: stale, then rewritten.
    s.apply(op="transform_targets", targets=[{"kind": "layer", "id": "@0"}], delta={"a": 1, "b": 0, "c": 0, "d": 1, "e": 3, "f": 1})
    s.send(cmd="save")
    saved = s.event("file", "saved")
    kept = saved["info"]["drawing"]
    assert kept == "stale", f"a save right after an edit kept a '{kept}' drawing, not the stale one"
    dj = json.loads((pkg / "document.json").read_text())
    assert dj["resolved"].get("stale") and dj["resolved"]["inputs"] is None, dj["resolved"]
    s.event("file", "drawing", timeout=30)
    dj = json.loads((pkg / "document.json").read_text())
    assert not dj["resolved"].get("stale") and dj["resolved"]["inputs"], dj["resolved"]
    verify(pkg)
    ok("a save before the exact resolve keeps the last exact drawing as stale, rewritten when the exact one lands")
    s.wait()
    last = s.state()
    s.quit()
    verify(pkg)
    # Reopen: the stored drawing at once, the check silent.
    s = Session(cfg, "--open", str(pkg))
    ch = s.event("changed", "opened")
    assert not ch["dirty"] and ch["can_undo"], ch
    r = s.event("resolved")
    assert r["ms"] == 0.0 and r["exact"], r
    s.wait()
    time.sleep(0.5)
    st = s.state()
    assert same(st, last), "reopened state differs"
    assert st["drawing"] == last["drawing"] or [x[1] for x in st["drawing"]["layers"]] == [x[1] for x in last["drawing"]["layers"]]
    assert not any(l.get("event") == "file" and l.get("what") == "held" for l in s.seen), "held layers on an unchanged reopen"
    assert not any(l.get("event") == "resolved" and l.get("ms", 0) > 0 for l in s.seen), "the check was not silent"
    ok("reopen: stored drawing shown at once, exact check silent, state equal to the one saved")
    s.apply(op="undo")
    st = s.state()
    assert st["dirty"] and st["project"]["layers"][0]["transform"]["e"] != last["project"]["layers"][0]["transform"]["e"]
    ok("undo past the reopen")
    s.quit()
    assert common._manifest(src) == before_folder, "the old folder changed"
    ok("the old folder was never written")


def recovery():
    d, cfg = fresh("recovery")
    src = common.copy_project(common.PROJECTS_SRC / "earlobe")
    pkg = d / "ear.axibridge"
    subprocess.run([str(AXDOC), "save", str(src), str(pkg)], check=True, capture_output=True)
    doc_bytes = (pkg / "document.json").read_bytes()
    for answer in ("restore", "discard"):
        s = Session(cfg, "--open", str(pkg), "--recovery-every", "3600")
        s.event("changed", "opened")
        saved = s.state()
        s.apply(op="patch_layer", id="@0", patch={"name": f"recover me ({answer})"})
        edited = s.state()
        s.send(cmd="checkpoint")
        r = s.expect(lambda l: l.get("reply") == "checkpoint", what="checkpoint")
        assert r["result"]["written"], r
        assert (pkg / "recovery.json").is_file() and (pkg / "document.json").read_bytes() == doc_bytes
        s.kill9()
        verify(pkg)
        s = Session(cfg, "--open", str(pkg))
        ch = s.event("changed", "opened")
        assert ch["file"]["recovery"], ch["file"]
        assert same(s.state(), saved)
        s.send(cmd=answer)
        if answer == "restore":
            s.event("changed", "recovered")
            st = s.state()
            assert same(st, edited) and st["dirty"], "restored state differs"
            s.send(cmd="save")
            s.event("file", "saved")
            assert not (pkg / "recovery.json").exists()
            doc_bytes = (pkg / "document.json").read_bytes()
            ok("recovery point (document.json untouched), kill -9, offer, Restore equals it and is dirty, Save removes it")
        else:
            s.event("file", "recovery discarded")
            st = s.state()
            assert same(st, saved) and not st["dirty"] and not (pkg / "recovery.json").exists()
            ok("again with Discard: recovery.json removed, the saved state kept")
        s.quit()
    # The timer, shortened.
    s = Session(cfg, "--open", str(pkg), "--recovery-every", "0.3")
    s.event("changed", "opened")
    s.apply(op="patch_layer", id="@0", patch={"name": "timer"})
    e = s.event("file", "recovery point", timeout=10)
    assert P(e["info"]["path"]) == pkg
    n_points = sum(1 for l in s.seen if l.get("what") == "recovery point")
    time.sleep(1.0)
    s.state()
    assert sum(1 for l in s.seen if l.get("what") == "recovery point") == n_points, "a point without new work"
    ok("the timer writes a recovery point by itself while dirty, and none again without new work")
    s.apply(op="patch_layer", id="@0", patch={"name": "signal"})
    s.state()
    s.p.send_signal(signal.SIGTERM)
    line = s.expect(lambda l: "signal" in l, 30, "signal line")
    s.p.wait(timeout=30)
    assert line["signal"] == 15 and line["checkpoint"]["written"] and s.p.returncode == 143, (line, s.p.returncode)
    info = json.loads((pkg / "recovery.json").read_text())
    assert info["format"] == "axibridge-recovery"
    verify(pkg)
    ok("SIGTERM writes a recovery point, then the process exits 143")
    s = Session(cfg, "--open", str(pkg))
    s.event("changed", "opened")
    s.send(cmd="restore")
    s.event("changed", "recovered")
    assert s.state()["project"]["layers"][0]["name"] == "signal"
    s.quit()
    ok("the SIGTERM point restores")


def untitled():
    d, cfg = fresh("untitled")
    real_before = REAL_UNTITLED.exists() and sorted(p.name for p in REAL_UNTITLED.iterdir())
    s = Session(cfg)
    s.event("changed", "opened")
    s.apply(op="add_generator_layer", module="lissajous", params={})
    edited = s.state()
    assert edited["dirty"]
    s.send(cmd="checkpoint")
    r = s.expect(lambda l: l.get("reply") == "checkpoint")
    upath = P(r["result"]["path"])
    assert upath.parent == cfg / "untitled" and upath.suffix == ".axibridge", upath
    s.kill9()
    s = Session(cfg)
    s.event("changed", "opened")
    s.send(cmd="untitled")
    offers = s.expect(lambda l: l.get("reply") == "untitled")["offers"]
    assert [P(o["path"]) for o in offers] == [upath], offers
    ok("a never-saved document's recovery point lives in CONFIG_DIR/untitled and is offered at the next start")
    s.send(cmd="open", path=str(upath))
    s.event("changed", "opened")
    st = s.state()
    assert same(st, edited) and st["dirty"] and st["file"]["untitled"] == str(upath)
    target = d / "kept.axibridge"
    s.send(cmd="save_as", path=str(target))
    s.event("file", "saved")
    assert not upath.exists() and (target / "document.json").is_file() and not (target / "recovery.json").exists()
    st = s.state()
    assert not st["dirty"] and st["file"]["untitled"] is None
    verify(target)
    ok("restored, then Save As moves it out of the untitled store; clean")
    s.send(cmd="new")
    s.event("changed", "opened")
    s.apply(op="add_generator_layer", module="lissajous", params={})
    s.send(cmd="checkpoint")
    upath2 = P(s.expect(lambda l: l.get("reply") == "checkpoint")["result"]["path"])
    s.kill9()
    s = Session(cfg)
    s.event("changed", "opened")
    s.send(cmd="open", path=str(upath2))
    s.event("changed", "opened")
    s.send(cmd="discard")
    s.event("file", "recovery discarded")
    s.send(cmd="untitled")
    assert s.expect(lambda l: l.get("reply") == "untitled")["offers"] == []
    assert not upath2.exists()
    s.quit()
    ok("Discard of an untitled document removes its package; nothing left to offer")
    real_after = REAL_UNTITLED.exists() and sorted(p.name for p in REAL_UNTITLED.iterdir())
    assert real_before == real_after, "the real CONFIG_DIR/untitled changed"
    ok("the real ~/.axibridge/untitled was not touched")


def lock():
    d, cfg = fresh("lock")
    src = common.copy_project(common.PROJECTS_SRC / "earlobe")
    pkg = d / "held.axibridge"
    subprocess.run([str(AXDOC), "save", str(src), str(pkg)], check=True, capture_output=True)
    a = Session(cfg, "--open", str(pkg))
    assert not a.event("changed", "opened")["file"]["read_only"]
    info = json.loads(subprocess.run([str(AXDOC), "info", str(pkg)], capture_output=True, text=True).stdout)
    assert info["locked_by_another"], info
    b = Session(cfg, "--open", str(pkg))
    assert b.event("changed", "opened")["file"]["read_only"]
    ok("a package one process holds opens read-only in another (and `info` says it is held)")
    b.apply(op="patch_layer", id="@0", patch={"name": "from b"})
    b.send(cmd="save")
    assert "read-only" in b.failed()["error"]
    other = d / "copy.axibridge"
    b.send(cmd="save_as", path=str(other))
    b.event("file", "saved")
    assert not b.state()["file"]["read_only"]
    verify(other)
    ok("read-only: Save refused, Save As to another file works and takes that file's lock")
    a.send(cmd="save_as", path=str(other), replace=True)
    assert "open" in a.failed()["error"]
    ok("Save As over a document another process holds is refused")
    b.quit()
    a.quit()
    c = Session(cfg, "--open", str(pkg))
    assert not c.event("changed", "opened")["file"]["read_only"]
    c.quit()
    ok("free again once the holder quits")


def held():
    d, cfg = fresh("held")
    src = common.copy_project(common.PROJECTS_SRC / "angels")
    pkg = d / "drift.axibridge"
    subprocess.run([str(AXDOC), "save", str(src), str(pkg)], check=True, capture_output=True)
    # Make the stored drawing of one layer differ from today's: point it at another piece of
    # the package (its source geometry), so every hash still holds.
    dj = json.loads((pkg / "document.json").read_text())
    lid = next(l["id"] for l in dj["project"]["layers"] if l["visible"] and l["id"] in dj["resolved"]["layers"])
    src_piece = dj["geometry"][lid]["piece"]
    assert dj["resolved"]["layers"][lid] != src_piece
    dj["resolved"]["layers"][lid] = src_piece
    (pkg / "document.json").write_text(json.dumps(dj, indent=1))
    verify(pkg)
    s = Session(cfg, "--open", str(pkg))
    s.event("changed", "opened")
    r = s.event("resolved")
    assert r["ms"] == 0.0
    h = s.event("file", "held", timeout=60)
    assert h["info"]["layers"] == [lid], h
    st = s.state()
    shown = dict(st["drawing"]["layers"])
    assert st["held"] == [lid]
    ok("a stored drawing that today's exact resolve does not reproduce: shown, the layer held and marked")
    s.send(cmd="refresh")
    s.event("file", "held")
    # Refresh bumps no revision, so `wait` can return on the exact drawing published before it
    # (RESULTS-stage3.md rows 8-9): poll until the drawing Refresh asked for has landed.
    deadline = time.time() + 120
    while True:
        s.wait()
        st2 = s.state()
        if st2["held"] == [] and dict(st2["drawing"]["layers"])[lid] != shown[lid]:
            break
        assert time.time() < deadline, f"Refresh's drawing never landed: held {st2['held']}"
        time.sleep(0.2)
    ok("Refresh shows today's drawing")
    s.quit()
    s = Session(cfg, "--open", str(pkg))
    s.event("changed", "opened")
    s.event("file", "held", timeout=60)
    s.apply(op="patch_layer", id=lid, patch={"name": "edited"})
    e = s.event("file", "held")
    assert e["info"]["layers"] == [], e
    ok("editing a held layer releases it")
    s.quit()


SCENARIOS = {"open-save": open_save, "recovery": recovery, "untitled": untitled, "lock": lock, "held": held}


def main(argv: list[str]) -> int:
    names = [a for a in argv if a in SCENARIOS] or list(SCENARIOS)
    failed = []
    for n in names:
        print(n)
        try:
            SCENARIOS[n]()
        except AssertionError as e:
            print(f"  FAIL {e}")
            failed.append(n)
    print(f"{len(CHECKS)} checks passed; " + ("all scenarios passed" if not failed else f"FAILED: {', '.join(failed)}"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
