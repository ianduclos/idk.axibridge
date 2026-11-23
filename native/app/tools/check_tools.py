"""Step 14h of check.py (document mode): the tools and file loose ends of branch native/tools.

Fill (hover preview, click stores a styled Found face in one step, a face with a hole and the hole itself, undo,
redo, refusals), what occludes what on the canvas, versions (keep, list, restore as one undo step, delete; the
tab), the Pen's Curvature mode, Draw's brushes, and the open-from-Finder delegate. Kept apart from check.py so
the branches that each add a step merge without touching each other's code; `check.py` imports it lazily.
"""

import os
import time


def sq(x, y, w):
    c = lambda a, b: {"x": a, "y": b, "in_handle": None, "out_handle": None}  # noqa: E731
    return {"anchors": [c(x, y), c(x + w, y), c(x + w, y + w), c(x, y + w)], "closed": True}


def hover_until(run, g, x, y, probe, what, timeout=20.0):
    """Holds the pointer at (x, y) until `probe(inspect)` holds: the hover is sent again every second, since a real
    pointer moving over the window (the person at the machine) replaces a synthetic one (merge of 2026-11-23)."""
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        run.call("ui.move", {"x": x, "y": y})
        again = time.monotonic() + 1.0
        while time.monotonic() < again:
            last = run.inspect()
            if probe(last):
                return last
            time.sleep(0.1)
    g["check"](False, f"timed out after {timeout:.0f} s waiting for {what} (last: {None if last is None else last.get('canvas', {}).get('tool', {}).get('fill')})")


def step_tools(run, g):
    check, centre, to_screen, one_step = g["check"], g["centre"], g["to_screen"], g["one_step"]
    tool = lambda s: s["canvas"]["tool"]  # noqa: E731
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new, empty document")
    # Two pen layers on empty paper: a square, and a ring (a square with a square hole).
    run.call("doc.apply", {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [sq(40.0, 40.0, 50.0)]}})
    run.call("doc.apply", {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [sq(130.0, 40.0, 60.0), sq(150.0, 60.0, 20.0)]}})
    square, ring = [l["id"] for l in run.engine.project()["layers"]]
    run.engine.resolved(exact=True)
    state = run.settled(lambda s: s["pending"] == 0 and s["canvas"]["lines"]["vertices"] >= 15, "the two pen layers drawn")
    run.key("G")
    # The strip's own texts, not the first pass that reports the tool: under load that pass can still be painting the
    # document before `doc.new` (its layers, its Inspector), with no strip yet (merge of 2026-11-23).
    strip = lambda s: {"Gap (mm)", "Detail", "Fill"} <= {t["text"] for t in s["texts"]}  # noqa: E731
    try:
        state = run.settled(lambda s: tool(s)["name"] == "fill" and strip(s), "G takes the Fill tool and its strip shows")
    except Exception:
        state = run.inspect()
        check(False, f"the tool strip does not show the Fill controls: {sorted({t['text'] for t in state['texts']})[:40]}")
    # Hover inside the square: the face is found and drawn.
    hx, hy = to_screen(state, 60.0, 60.0)
    state = hover_until(run, g, hx, hy, lambda s: (tool(s)["fill"]["candidate"] or {}).get("rings") == 1, "the square's face under the pointer")
    run.shot("fill-hover")
    rev = run.engine.rev()
    run.click(hx, hy)
    state = run.settled(lambda s: tool(s)["fill"]["stored"] == 1 and len(run.engine.project()["layers"]) == 3, "a click stores the face")
    one_step(run, rev, "the face")
    face = run.engine.project()["layers"][-1]
    check(face["name"] == "Found face" and face["source"]["generator"] == "pen", f"the stored face: {face['name']} {face['source']}")
    subs = face["source"]["params"]["subpaths"]
    check(len(subs) == 1 and len(subs[0]["anchors"]) == 4 and subs[0]["closed"], f"the square's face: {subs}")
    xs = sorted(a["x"] for a in subs[0]["anchors"])
    check(abs(xs[0] - 40.0) < 0.05 and abs(xs[-1] - 90.0) < 0.05, f"the face's corners: {xs}")
    check(face["effects"] == [], f"Fill None stores the outline alone: {face['effects']}")
    state = run.settled(lambda s: s["selected"] == [face["id"]], "the new face selected")
    # The ring: a face with a hole; then inside the hole, the hole itself.
    for (x, y), rings in (((140.0, 50.0), 2), ((160.0, 70.0), 1)):
        px, py = to_screen(state, x, y)
        n = len(run.engine.project()["layers"])
        hover_until(run, g, px, py, lambda s, r=rings: (tool(s)["fill"]["candidate"] or {}).get("rings") == r, f"a face of {rings} ring(s) at {x, y}")
        run.click(px, py)
        run.settled(lambda s, n=n: len(run.engine.project()["layers"]) == n + 1, f"the face at {x, y} stored")
        made = run.engine.project()["layers"][-1]["source"]["params"]["subpaths"]
        check(len(made) == rings, f"the face at {x, y}: {len(made)} rings, wanted {rings}")
    run.shot("fill-stored")
    # A click on bare paper: no face, said so, nothing stored.
    n = len(run.engine.project()["layers"])
    px, py = to_screen(state, 250.0, 180.0)
    run.call("ui.move", {"x": px, "y": py})
    run.click(px, py)
    state = run.settled(lambda s: "no face" in tool(s)["fill"]["message"], "a click on bare paper is refused")
    check(len(run.engine.project()["layers"]) == n, "a click on bare paper stored something")
    # Agents: the same operation with a fill, through the document (the MCP's POST /api/layers/fill).
    done = run.call("doc.request", {"method": "POST", "path": "/api/layers/fill", "body": {"point": [60.5, 60.5], "fill_effect": "hatch_fill", "outline": False}})
    check(done["effects"][0]["effect"] == "hatch_fill" and done["effects"][0]["params"]["outline"] is False, f"agent fill: {done['effects']}")
    rev = run.engine.rev()
    run.call("doc.apply", {"op": "undo"})
    check(run.engine.rev() == rev + 1 and len(run.engine.project()["layers"]) == n, "undo of the agent's face")
    run.key("Escape")
    state = run.settled(lambda s: tool(s)["name"] == "select", "Escape leaves the Fill tool")
    fills = f"3 faces by click (1 ring, 2 rings, the hole), 1 by an agent with Hatch, bare paper refused"

    # What occludes what: the ring masks the square below it.
    run.call("doc.apply", {"op": "patch_layer", "id": ring, "patch": {"occluder": True, "name": "Check ring"}})
    state = run.settled(lambda s: g["find"](s, "Layers", "Check ring"), "the ring's row in the Layers panel")
    run.click(*centre(g["row_of"](state, "Layers", "Check ring")))
    state = run.settled(lambda s: (s["canvas"]["tool"]["occlusion"] or {}).get("role") == "occluder", "the occluder's relations shown")
    occl = state["canvas"]["tool"]["occlusion"]
    check(occl["layer"] == ring and square in occl["affects"], f"the ring masks the square: {occl}")
    check(any(t["text"].startswith("occluder: masks") for t in state["texts"]), "the canvas legend does not name what the occluder masks")
    run.shot("occlusion-overlay")

    # Versions: keep, edit, restore (one undo step), delete; the dialog.
    kept = run.call("doc.keep_version", {"name": "two layers and faces"})
    listed = run.call("doc.versions")
    check(listed["snapshots"][0]["name"] == "two layers and faces", f"versions: {listed}")
    before = len(run.engine.project()["layers"])
    run.call("doc.apply", {"op": "delete_layers", "ids": [square]})
    check(len(run.engine.project()["layers"]) == before - 1, "the delete")
    rev = run.engine.rev()
    run.call("doc.restore_version", {"id": kept["id"]})
    check(len(run.engine.project()["layers"]) == before and run.engine.rev() == rev + 1, "restore brought the layer back in one step")
    run.call("doc.apply", {"op": "undo"})
    check(len(run.engine.project()["layers"]) == before - 1, "undo of the restore")
    run.call("doc.apply", {"op": "redo"})
    # Versions is a tab beside Layers since uiplot (Z2): File > Versions… brings it to the front, the Layers tab
    # takes it back.
    run.call("app.command", {"id": "axibridge.versions"})
    state = run.settled(lambda s: (s["canvas"]["tool"]["versions"] or {}).get("open") and any(t["text"].startswith("Named (1)") for t in s["texts"]), "the Versions tab lists the named version")
    run.shot("versions-tab")
    run.call("doc.delete_version", {"id": kept["id"]})
    check(run.call("doc.versions")["snapshots"] == [], "the named version was not deleted")
    tab = [t for t in run.inspect()["texts"] if t["text"] == "Layers"]
    check(tab, "no Layers tab beside Versions")
    run.click(*centre(tab[0]))
    run.settled(lambda s: not (s["canvas"]["tool"]["versions"] or {}).get("open"), "the Layers tab in front again")

    # The Pen's Curvature mode: three clicks make smooth anchors.
    run.key("P")
    state = run.settled(lambda s: tool(s)["name"] == "pen" and any(t["text"] == "Curvature" for t in s["texts"]), "the Pen's mode in the options bar")
    run.click(*centre([t for t in state["texts"] if t["text"] == "Curvature"][-1]))
    run.settled(lambda s: "curvature" in s["status"], "Curvature mode")
    run.click(*to_screen(state, 40.0, 150.0))
    run.click(*to_screen(state, 80.0, 120.0))
    run.click(*to_screen(state, 120.0, 150.0))
    subs = lambda: [sp for l in run.engine.project()["layers"] if l["source"].get("generator") == "pen" for sp in l["source"]["params"]["subpaths"]]  # noqa: E731
    count = len(subs())
    run.key("Enter")
    run.settled(lambda s: tool(s)["draft"] == 0 and len(subs()) == count + 1, "the curvature path stored")
    # The Pen appends to the selected pen layer (the ring here), else it makes a new one: the newest subpath either way.
    layers = [l for l in run.engine.project()["layers"] if l["source"].get("generator") == "pen"]
    grown = [l for l in layers if l["id"] in run.inspect()["selected"]] or layers[-1:]
    curve = grown[0]["source"]["params"]["subpaths"][-1]["anchors"]
    check(any(a.get("in_handle") or a.get("out_handle") for a in curve), f"the curvature path has no handles: {curve}")
    if tool(run.inspect())["name"] != "pen":
        run.key("P")
    state = run.settled(lambda s: any(t["text"] == "Bézier" for t in s["texts"]), "the Pen's options again")
    run.click(*centre([t for t in state["texts"] if t["text"] == "Bézier"][-1]))
    run.key("Escape")

    # Draw with the tube brush: the new drawing layer takes fat_tube.
    run.key("N")
    state = run.settled(lambda s: tool(s)["name"] == "draw" and any(t["text"] == "Brush" for t in s["texts"]), "Draw's brush in the options bar")
    face = [t for t in state["texts"] if t["text"] == "plain"][-1]
    g["pick_from_select"](run, face, "tube")
    run.settled(lambda s: "tube" in s["status"], "the tube brush chosen")
    x0, y0 = to_screen(state, 160.0, 150.0)
    x1, y1 = to_screen(state, 230.0, 180.0)
    run.drag(x0, y0, x1, y1, steps=16)
    drawn = run.settled(lambda s: [l for l in run.engine.project()["layers"] if l["source"].get("generator") == "drawing" and l["effects"]], "the drawing layer with the brush's effect")
    effects = [l for l in run.engine.project()["layers"] if l["source"].get("generator") == "drawing"][-1]["effects"]
    check(effects[0]["effect"] == "fat_tube" and effects[0]["params"]["width"] == 5, f"the tube brush: {effects}")
    run.key("Escape")
    del drawn

    # Finder: the delegate is the application's; a document handed to it opens.
    finder = run.inspect()["canvas"]["tool"]["finder"]
    check(finder and finder["handler"], f"the Open Documents handler is not installed: {finder}")
    run.call("doc.save_as", {"name": "check-tools", "replace": True})
    path = run.call("doc.file")["file"]["path"]
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new document before the Finder open")
    run.call("app.open_urls", {"paths": [path]})
    run.settled(lambda s: len(run.engine.project()["layers"]) == before + 1 and run.call("doc.file")["file"].get("path") == path, "the document Finder handed over is open", timeout=20)
    check(os.path.isdir(path), f"no package at {path}")
    return (f"Fill: {fills}; occlusion overlay names the ring masking the square; versions kept, restored in one step, "
            f"undone, deleted, dialog listed; Curvature path with handles; tube brush; Finder Open Documents handler installed and "
            f"opened {os.path.basename(path)}")
