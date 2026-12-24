"""Step 14f0 of check.py (document mode): Finishes, a surface of Matter's on drawn shapes
(`docs/design/2026-12-23-finishes-bench.md`, branch native/finishes), one walk:

- nothing selected, or only an open line: Layer > Finishes says why it does not open;
- a rectangle and an ellipse drawn with the Shape tool, both selected: the bench shows them large, drawn by Rust, with
  the open line left out counted; another starting point; the Depth dial redraws while it moves (one try, no veil); the
  faster side's dial; an ink set to a pen of the library, whose width then counts; Surprise and Back;
- Keep as group: one undo step, a group "Grown in" of four layers light to dark on their pens, the shapes hidden, the
  library file untouched; undo brings the shapes back, redo keeps again;
- a shape moved, the kept group opened again: the bench says the shapes changed and draws them where they are now;
  Update group swaps the members in place (same ids, one step);
- saved and opened again: the same drawing, and the group still opens in its bench; with the shapes deleted it opens on
  the outlines stored at Keep and says so.

Kept apart from check.py so branches that each add a step merge without touching each other.
"""

import os


def step_finishes(run, g):
    check, centre, to_screen, one_step, wait = g["check"], g["centre"], g["to_screen"], g["one_step"], g["wait"]
    find, row_of, workbench, bench_ready = g["find"], g["row_of"], g["workbench"], g["bench_ready"]
    layers = lambda: run.engine.project()["layers"]  # noqa: E731
    groups = lambda: run.engine.project()["groups"]  # noqa: E731
    members = lambda: [l for l in layers() if l["source"].get("generator") == "finishes"]  # noqa: E731
    fin = lambda s: (s.get("workbench") or {}).get("finishes")  # noqa: E731
    command = lambda name: run.call("app.command", {"id": f"axibridge.{name}"})  # noqa: E731
    pens_file = os.path.join(run.config, "pens.json")
    library = lambda: open(pens_file, encoding="utf-8").read() if os.path.exists(pens_file) else ""  # noqa: E731
    notes = []

    def points(ids):
        return [p for l in run.engine.resolved(exact=True)["layers"] if l["id"] in ids for path in l["paths"] for p in path["points"]]

    def ready(what, probe=lambda s: True):
        return run.settled(lambda s: fin(s) and g["BENCH_READY"].match(s["status"]) and not s["workbench"]["waiting"] and probe(s), f"the finish drawn ({what})", 30)

    def pick(names):
        """The rows `names` selected: the first with a click, the others with Command."""
        state = run.settled(lambda s: all(find(s, "Layers", n) for n in names), f"{names} listed")
        for i, n in enumerate(names):
            run.click(*centre(row_of(state, "Layers", n)), **({"command": True} if i else {}))
        return run.settled(lambda s: len(s["selected"]) == len(names), f"{names} selected")

    def refused(words):
        """Finishes does not open and says `words`. The status line is a passing message (a pen library read again says
        "pens"), so it is asked again when another message covered the answer."""
        for _ in range(5):
            command("finishes")
            for _ in range(10):
                state = run.inspect()
                check(not state.get("workbench"), f"Finishes opened, though it should say `{words}`")
                if words in state["status"]:
                    return
                g["time"].sleep(0.1)
        raise g["Failed"](f"Finishes never said `{words}`: `{state['status']}`")

    run.python.request("POST", "/api/pens", {"id": "check-fine", "name": "Check fine", "color": "#205EA6", "line_diameter_mm": 0.4})
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not layers(), "a new, empty document")

    # -- nothing to finish ---------------------------------------------------------------------------------------------
    refused("select one or more layers with closed shapes")
    run.call("doc.apply", {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [{"closed": False, "anchors": [
        {"x": 20.0, "y": 200.0, "in_handle": None, "out_handle": None}, {"x": 120.0, "y": 205.0, "in_handle": None, "out_handle": None}]}]}})
    line = layers()[-1]["id"]
    run.call("doc.apply", {"op": "patch_layer", "id": line, "patch": {"name": "FI line"}})
    pick(["FI line"])
    refused("no closed shape (1 open line)")

    # -- two shapes drawn by hand --------------------------------------------------------------------------------------
    names = {}
    for tool, name, a, b in (("tool_rect", "FI bar", (30.0, 25.0), (150.0, 95.0)), ("tool_ellipse", "FI round", (185.0, 60.0), (275.0, 185.0))):
        state = run.settled(lambda s: True, "the canvas settled")
        if state["selected"]:
            run.click(*to_screen(state, 290.0, 8.0))
            state = run.settled(lambda s: not s["selected"], "nothing selected")
        before = {l["id"] for l in layers()}
        command(tool)
        state = run.settled(lambda s: s["canvas"]["tool"]["name"] == "shape", f"{tool} taken")
        run.drag(*to_screen(state, *a), *to_screen(state, *b))
        names[name] = wait(f"the {name} layer", lambda: [l["id"] for l in layers() if l["id"] not in before])[0]
        run.call("doc.apply", {"op": "patch_layer", "id": names[name], "patch": {"name": name}})
        command("tool_select")
        run.settled(lambda s: s["canvas"]["tool"]["name"] == "select" and find(s, "Layers", name), f"{name} drawn")
    shapes = [names["FI bar"], names["FI round"]]
    pick(["FI line", "FI bar", "FI round"])
    run.shot("finishes-shapes")
    before_keep = library()

    # -- the bench ------------------------------------------------------------------------------------------------------
    command("finishes")
    state = ready("the first preset")
    f = fin(state)
    check((f["shapes"], f["open"]) == (2, 1), f"the bench counts {f['shapes']} shapes and {f['open']} open lines, not 2 and 1")
    check(state["workbench"]["drawn_by"] == "rust" and f["recipe"]["preset"] == "e11", f"opened on {f['recipe'].get('preset')}, drawn by {state['workbench']['drawn_by']}")
    check(all(m > 0 for m in f["drawing"]["metres"]), f"an ink drew nothing: {f['drawing']}")
    check(any(" min" in t["text"] and "marks" in t["text"] and "1 open line left out" in t["text"] for t in state["texts"]), "no line with the marks, the time and the open line left out")
    first_ms = state["workbench"]["drawn_ms"]
    run.shot("finishes-bench")
    run.click(*centre(g["bench_texts"](state, "Slipped")[0]))
    state = ready("the second preset", lambda s: fin(s)["recipe"]["preset"] == "e12" and s["workbench"]["tries"] == 2)
    check(fin(state)["recipe"]["mark"] == f["recipe"]["mark"], "another starting point changed the mark size")
    run.shot("finishes-preset")
    # A dial redraws under the hand, in place.
    statuses, d0, d1 = g["bench_dial"](run, "Depth", 45)
    state = ready("the depth moved")
    check(float(d1) != float(d0) and state["workbench"]["tries"] == 2, f"Depth {d0} -> {d1}, {state['workbench']['tries']} tries")
    redrawn = len({s for s in statuses if g["BENCH_READY"].match(s)})
    check(redrawn >= 2, f"the drawing did not follow the drag: {statuses}")
    # The faster side: pressed at the dial's lower rim it points down (90 degrees as shown).
    lean = fin(state)["recipe"]["lean"]
    check(lean > 0, "the Slipped preset has no faster side")
    x, y, w, h = state["workbench"]["controls"]["angle"]
    run.click(x + w / 2, y + h / 2 + 9)
    want = 0.0 if fin(state)["portrait"] else 90.0
    state = ready("the faster side turned", lambda s: abs(fin(s)["recipe"]["angle"] - want) < 1e-6)
    run.shot("finishes-dials")
    # An ink on a pen of the library: its colour and its real width.
    marks = fin(state)["drawing"]["marks"][3]
    lab = g["bench_texts"](state, "Edge")
    for _ in range(12):
        if lab and centre(lab[0])[1] < state["window"]["h"] - 60:
            break
        run.call("ui.wheel", {"x": state["window"]["w"] - 160, "y": state["window"]["h"] - 200, "dx": 0, "dy": -120})
        g["time"].sleep(0.3)
        state = run.inspect()
        lab = g["bench_texts"](state, "Edge")
    check(lab, "no Edge ink row in the column")
    face = min([t for t in state["texts"] if abs(centre(t)[1] - centre(lab[0])[1]) < 7 and t["x"] > lab[0]["x"] + lab[0]["w"]], key=lambda t: t["x"])
    g["pick_from_select"](run, face, "Check fine · 0.4 mm")
    state = ready("the edge on a pen", lambda s: fin(s)["recipe"]["inks"][3]["pen_id"] == "check-fine")
    ink = fin(state)["recipe"]["inks"][3]
    check((ink["width"], ink["color"]) == (0.4, "#205EA6"), f"the ink did not take the pen's colour and width: {ink}")
    check(fin(state)["drawing"]["marks"][3] > marks, "a finer pen needs more marks")
    run.shot("finishes-ink")
    run.call("ui.wheel", {"x": state["window"]["w"] - 160, "y": state["window"]["h"] - 200, "dx": 0, "dy": 4000})
    chosen = fin(state)["recipe"]
    g["bench_click"](run, "Surprise")
    state = ready("Surprise", lambda s: s["workbench"]["tries"] == 3)
    check(fin(state)["recipe"]["mark"] == chosen["mark"] and fin(state)["recipe"]["inks"] == chosen["inks"], "Surprise moved the locked mark size or the inks")
    g["bench_click"](run, "Back")
    state = ready("Back", lambda s: fin(s)["recipe"] == chosen)
    notes.append(f"2 shapes and 1 open line left out; first drawing {first_ms:.0f} ms; preset, Depth {d0} -> {d1} ({redrawn} redraws in the drag), side, a 0.4 mm pen for the edge")

    # -- Keep, undo, redo ------------------------------------------------------------------------------------------------
    rev = run.engine.rev()
    g["bench_click"](run, "Keep as group")
    wait("the kept group", lambda: len(members()) == 4 and groups())
    one_step(run, rev, "Keep as group")
    kept, group = members(), groups()[0]
    ids = [l["id"] for l in kept]
    check(group["name"] == "Grown in" and all(l["group_id"] == group["id"] for l in kept), f"the group: {group}")
    check([l["name"] for l in kept] == ["Innermost", "Inner", "Outer", "Edge"], f"members {[l['name'] for l in kept]}")
    used = run.engine.project()["pens_used"]
    check([used[l["pen_id"]]["line_diameter_mm"] for l in kept] == [1.5, 1.0, 1.0, 0.4] and kept[3]["pen_id"] == "check-fine", f"pens {[l['pen_id'] for l in kept]}")
    check(library() == before_keep, "Keep changed the pen library file")
    hidden = lambda: [not run.engine.layer(i)["visible"] for i in shapes]  # noqa: E731
    check(hidden() == [True, True], "Keep did not hide the shapes")
    check(run.engine.layer(line)["visible"], "Keep hid the open line, which is no part of the finish")
    command_undo = lambda what: run.call("app.command", {"id": f"edit.{what}"})  # noqa: E731
    command_undo("undo")
    wait("undo takes the group back and shows the shapes", lambda: not members() and hidden() == [False, False])
    command_undo("redo")
    wait("redo keeps again", lambda: [l["id"] for l in members()] == ids and hidden() == [True, True])
    g["bench_click"](run, "Close")
    state = run.settled(lambda s: not s.get("workbench") and find(s, "Layers", "Grown in"), "the document with its group")
    run.shot("finishes-kept")
    was = points(ids)
    check(min(p[0] for p in was) > 29.9 and max(p[0] for p in was) < 275.1, "marks outside the shapes")

    # -- a shape moved, the group opened again, updated in place --------------------------------------------------------
    run.call("doc.apply", {"op": "transform_targets", "targets": [{"kind": "layer", "id": shapes[0]}], "delta": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 0, "f": 90}})
    state = run.settled(lambda s: find(s, "Layers", "Grown in"), "the group listed")
    run.click(*centre(row_of(state, "Layers", "Grown in")))
    run.settled(lambda s: s["selected"] == [group["id"]] or s["selected"], "the group selected")
    command("finishes")
    state = ready("opened again")
    f = fin(state)
    check(f["group"] == group["id"] and "changed since Keep" in (f["said"] or ""), f"the bench says `{f['said']}`")
    same = {k: v for k, v in f["recipe"].items() if k != "inks"} == {k: v for k, v in chosen.items() if k != "inks"}
    check(same and f["recipe"]["inks"][3]["pen_id"] == "check-fine", f"another recipe came back: {f['recipe']}")
    check([i["pen_id"] for i in f["recipe"]["inks"][:3]] == [None] * 3, f"the preset's inks came back as pens: {f['recipe']['inks']}")
    run.shot("finishes-again")
    rev = run.engine.rev()
    g["bench_click"](run, "Update group")
    wait("the members swapped", lambda: run.engine.rev() > rev)
    one_step(run, rev, "Update group")
    check([l["id"] for l in members()] == ids and len(groups()) == 1, "Update group did not keep the members in place")
    g["bench_click"](run, "Close")
    run.settled(lambda s: not s.get("workbench"), "the bench closed")
    now = points(ids)
    check(min(p[1] for p in now if p[0] < 160) > 114, "the moved bar's marks did not move with it")
    run.shot("finishes-updated")
    notes.append("kept as a group of four (one step), undone, redone; bar moved 90 mm, group reopened (says so), updated in place")

    # -- saved and opened again ------------------------------------------------------------------------------------------
    run.call("doc.save_as", {"name": "check-finishes", "replace": True})
    g["reopen"](run, "check-finishes", "Grown in")
    check(points(ids) == now, "the reopened document draws the finish differently")
    run.call("doc.apply", {"op": "delete_layers", "ids": shapes})
    state = run.settled(lambda s: not find(s, "Layers", "FI bar") and find(s, "Layers", "Grown in"), "the shapes deleted")
    run.click(*centre(row_of(state, "Layers", "Grown in")))
    run.settled(lambda s: s["selected"], "the group selected again")
    command("open_bench")
    state = ready("on the stored outlines")
    check("stored at Keep" in (fin(state)["said"] or ""), f"the bench says `{fin(state)['said']}`")
    run.shot("finishes-stored")
    g["bench_click"](run, "Close")
    run.settled(lambda s: not s.get("workbench"), "the bench closed")
    run.call("doc.apply", {"op": "undo"})
    wait("the shapes back", lambda: len(layers()) == 7)
    run.call("doc.save", {})
    notes.append("saved, opened again the same; shapes deleted: the bench opens on the stored outlines")
    return "; ".join(notes)


def step_mould_worn(run, g):
    """Step 14f1: Mould and Worn surface (docs/design/2026-12-24-finishes-mould-worn.md), one walk on two shapes:

    - Mould from the finish row, keeping seed and a pen chosen by hand; a starting spot dragged under the hand, one added
      by a double click, taken away with Delete (the shape layers stay); One drop has three ink rows;
    - Worn surface: slid by a drag on the drawing, turned, its scrape and frayed edge;
    - each kept, undone, redone, a shape moved, opened again (same recipe, the spots where they were put), updated in
      place; a kept Worn surface made a One drop: three layers, the group's name with it;
    - saved, opened again: the same drawing;
    - a document kept before there was a second finish (`fixtures/finishes-before.tgz`, saved by that build): opens with
      the same lines, its group opens as Grown in and updates in place.
    """
    import json
    import tarfile

    check, centre, wait, find, row_of = g["check"], g["centre"], g["wait"], g["find"], g["row_of"]
    one_step, click, texts = g["one_step"], g["bench_click"], g["bench_texts"]
    layers = lambda: run.engine.project()["layers"]  # noqa: E731
    groups = lambda: run.engine.project()["groups"]  # noqa: E731
    members = lambda gid=None: [l for l in layers() if l["source"].get("generator") == "finishes" and gid in (None, l["group_id"])]  # noqa: E731
    fin = lambda s: (s.get("workbench") or {}).get("finishes")  # noqa: E731
    command = lambda name: run.call("app.command", {"id": name})  # noqa: E731
    lines = lambda ids: {l["id"]: [p["points"] for p in l["paths"]] for l in run.engine.resolved(exact=True)["layers"] if l["id"] in ids}  # noqa: E731
    notes = []

    def ready(what, probe=lambda s: True):
        return run.settled(lambda s: fin(s) and g["BENCH_READY"].match(s["status"]) and not s["workbench"]["waiting"] and probe(s), f"the finish drawn ({what})", 30)

    def follow(x0, y0, x1, y1, steps=14):
        """A drag on the drawing, slow enough to see it follow: the different drawings shown on the way."""
        seen = set()
        run.call("ui.click", {"x": x0, "y": y0, "hold": True})
        for i in range(1, steps + 1):
            run.call("ui.move", {"x": x0 + (x1 - x0) * i / steps, "y": y0 + (y1 - y0) * i / steps})
            g["time"].sleep(0.08)
            s = run.inspect()
            seen.add(json.dumps(fin(s)["drawing"]))
        run.call("ui.release", {"x": x1, "y": y1})
        return len(seen)

    def select(name):
        state = run.settled(lambda s: not s.get("workbench") and find(s, "Layers", name), f"`{name}` listed")
        run.click(*centre(row_of(state, "Layers", name)))
        run.settled(lambda s: s["selected"], f"`{name}` selected")

    def keep_move_update(name, words, inks, moved):
        """Keep, undo, redo, a shape moved by `moved` (mm), the group opened again, Update group."""
        chosen = fin(run.inspect())["recipe"]
        had = {l["id"] for l in layers()}
        rev = run.engine.rev()
        click(run, "Keep as group")
        wait(f"the kept {name}", lambda: len(members()) == inks)
        one_step(run, rev, "Keep as group")
        gid, ids = members()[0]["group_id"], [l["id"] for l in members()]
        check(next(q["name"] for q in groups() if q["id"] == gid) == name, f"the group is not called {name}: {groups()}")
        check([l["name"] for l in members()] == words, f"members {[l['name'] for l in members()]}")
        command("edit.undo")
        wait("undo", lambda: {l["id"] for l in layers()} == had and all(run.engine.layer(i)["visible"] for i in shapes))
        command("edit.redo")
        wait("redo", lambda: [l["id"] for l in members()] == ids and not any(run.engine.layer(i)["visible"] for i in shapes))
        click(run, "Close")
        select(name)
        before = lines(ids)
        run.call("doc.apply", {"op": "transform_targets", "targets": [{"kind": "layer", "id": shapes[0]}], "delta": {"a": 1, "b": 0, "c": 0, "d": 1, "e": moved[0], "f": moved[1]}})
        command("axibridge.finishes")
        state = ready(f"{name} opened again")
        f = fin(state)
        check(f["group"] == gid and "changed since Keep" in (f["said"] or ""), f"the bench says `{f['said']}`")
        check(f["recipe"] == chosen, f"another recipe came back: {f['recipe']} for {chosen}")
        rev = run.engine.rev()
        click(run, "Update group")
        wait("the members swapped", lambda: run.engine.rev() > rev)
        one_step(run, rev, "Update group")
        check([l["id"] for l in members(gid)] == ids, "Update group did not keep the members in place")
        check(lines(ids) != before, "the drawing did not change with the shape")
        return gid, ids

    # -- two shapes, one of them wide ------------------------------------------------------------------------------------
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not layers(), "a new, empty document")
    corner = lambda x, y: {"x": x, "y": y, "in_handle": None, "out_handle": None}  # noqa: E731
    shapes = []
    for name, pts in (("MW wide", [(20, 20), (150, 30), (165, 120), (70, 135), (25, 100)]), ("MW tall", [(200, 25), (265, 40), (250, 190), (190, 170)])):
        run.call("doc.apply", {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [{"closed": True, "anchors": [corner(float(x), float(y)) for x, y in pts]}]}})
        shapes.append(layers()[-1]["id"])
        run.call("doc.apply", {"op": "patch_layer", "id": shapes[-1], "patch": {"name": name}})
    state = run.settled(lambda s: find(s, "Layers", "MW wide") and find(s, "Layers", "MW tall"), "the shapes listed")
    run.click(*centre(row_of(state, "Layers", "MW wide")))
    run.click(*centre(row_of(state, "Layers", "MW tall")), command=True)
    run.settled(lambda s: len(s["selected"]) == 2, "both selected")
    command("axibridge.finishes")
    state = ready("Grown in")
    check(fin(state)["recipe"]["finish"] == "grown" and not fin(state)["handles"], "the bench does not start on Grown in")

    # -- Mould -----------------------------------------------------------------------------------------------------------
    run.click(*centre(texts(state, "Mould")[0]))
    state = ready("Damp", lambda s: fin(s)["recipe"]["preset"] == "damp")
    f = fin(state)
    check(f["recipe"]["seed"] == 8 and len(f["handles"]) == 2 == len(f["recipe"]["spots"]), f"{len(f['handles'])} handles for {f['recipe']['spots']}")
    check(all(texts(state, w) for w in ("Spread", "Rings", "Raggedness", "Crossing", "Mark size")), "a dial of Mould is missing")
    check(not texts(state, "Depth") and all(m > 0 for m in f["drawing"]["metres"]), f"{f['drawing']}")
    damp_ms = state["workbench"]["drawn_ms"]
    run.shot("mould-damp")
    x, y = f["handles"][0]
    tries = state["workbench"]["tries"]
    seen = follow(x, y, x + 70, y + 25)
    state = ready("the spot dragged")
    moved = fin(state)
    check(seen >= 2, f"the stain did not follow the spot: {seen} drawings")
    check(moved["recipe"]["spots"][0] != f["recipe"]["spots"][0] and moved["recipe"]["spots"][1] == f["recipe"]["spots"][1], "another spot moved, or none")
    check(state["workbench"]["tries"] == tries, "a drag made new tries")
    # Dragged far outside it stays in the shape.
    x, y = moved["handles"][0]
    follow(x, y, x, 2.0, 6)
    state = ready("the spot dragged off the shape")
    y_mm = fin(state)["recipe"]["spots"][0][1]
    check(y_mm > 20.0, f"the spot left the shapes: {fin(state)['recipe']['spots'][0]}")
    x, y = fin(state)["handles"][1]
    run.click(x, y + 40, count=2)
    state = ready("a spot added", lambda s: len(fin(s)["recipe"]["spots"]) == 3)
    check(fin(state)["spot"] == 2, "the new spot is not the chosen one")
    run.shot("mould-spots")
    command("edit.delete")
    state = ready("the spot taken away", lambda s: len(fin(s)["recipe"]["spots"]) == 2)
    command("edit.delete")
    g["time"].sleep(0.3)
    check([l["id"] for l in layers()] == shapes, "Delete without a spot took a shape layer")
    _, r0, r1 = g["bench_dial"](run, "Rings", 40)
    check(float(r1) != float(r0), "the Rings dial did not move")
    ready("the rings")
    mould, mould_ids = keep_move_update("Mould", ["Ground", "Front", "Growth", "Rings"], 4, (0, 60))
    run.shot("mould-updated")
    notes.append(f"Damp drawn in {damp_ms:.0f} ms; a spot dragged ({seen} drawings on the way), held inside, one added and deleted; kept, undone, redone, reopened, updated")

    # -- One drop: three inks --------------------------------------------------------------------------------------------
    # (The status line says "kept as a group" now, not the drawing's readout.)
    state = run.settled(lambda s: fin(s) and not s["workbench"]["waiting"], "the bench still open after Update group")
    run.click(*centre(texts(state, "One drop")[0]))
    state = ready("One drop", lambda s: fin(s)["recipe"]["preset"] == "drop")
    check(len(fin(state)["drawing"]["metres"]) == 3 == len(fin(state)["recipe"]["inks"]), f"One drop has {fin(state)['drawing']}")
    run.shot("mould-drop")
    click(run, "Update group")
    wait("the fourth layer gone", lambda: [l["name"] for l in members(mould)] == ["Ground", "Halo", "Core"])
    command("edit.undo")
    wait("undo brings it back", lambda: [l["id"] for l in members(mould)] == mould_ids)
    click(run, "Close")
    run.call("doc.apply", {"op": "delete_layers", "ids": mould_ids})
    for i in shapes:
        run.call("doc.apply", {"op": "patch_layer", "id": i, "patch": {"visible": True}})

    # -- Worn surface ----------------------------------------------------------------------------------------------------
    select("MW wide")
    state = run.inspect()
    run.click(*centre(row_of(state, "Layers", "MW tall")), command=True)
    run.settled(lambda s: len(s["selected"]) == 2, "both selected again")
    command("axibridge.finishes")
    state = ready("a new bench")
    run.click(*centre(texts(state, "Worn surface")[0]))
    state = ready("Scraped", lambda s: fin(s)["recipe"]["preset"] == "scraped")
    f = fin(state)
    check(len(f["handles"]) == 1 and all(texts(state, w) for w in ("Turn", "Scrape", "Patches", "Frayed edge")), "a control of Worn surface is missing")
    worn_ms = state["workbench"]["drawn_ms"]
    run.shot("worn-scraped")
    paper = state["workbench"]["controls"]["paper"]
    x, y = paper[0] + 0.2 * paper[2], paper[1] + 0.3 * paper[3]
    seen = follow(x, y, x + 90, y + 45)
    state = ready("the surface slid")
    a, b = f["recipe"]["slide"], fin(state)["recipe"]["slide"]
    check(seen >= 2 and abs(b[0] - a[0]) > 5 and abs(b[1] - a[1]) > 3, f"slid from {a} to {b}, {seen} drawings on the way")
    x, y, w, h = state["workbench"]["controls"]["turn"]
    run.click(x + w / 2, y + h / 2 + 9)
    want = 0.0 if fin(state)["portrait"] else 90.0
    state = ready("turned", lambda s: abs(fin(s)["recipe"]["turn"] - want) < 1e-6)
    run.shot("worn-turned")
    run.click(*centre(texts(state, "Rose and olive")[0]))
    state = ready("Rose and olive", lambda s: fin(s)["recipe"]["preset"] == "pelt")
    whole = sum(fin(state)["drawing"]["metres"])
    run.shot("worn-pelt")
    g["bench_dial"](run, "Frayed edge", 60)
    state = ready("frayed", lambda s: fin(s)["recipe"]["fray"] > 0)
    check(sum(fin(state)["drawing"]["metres"]) < whole, "a frayed edge takes nothing away")
    run.shot("worn-frayed")
    worn, worn_ids = keep_move_update("Worn surface", ["Ground", "Second", "Third", "Top"], 4, (0, -40))
    click(run, "Close")
    run.settled(lambda s: not s.get("workbench"), "the bench closed")
    run.shot("worn-updated")
    notes.append(f"Scraped drawn in {worn_ms:.0f} ms, slid {a} -> {b} ({seen} drawings), turned, frayed; kept, undone, redone, reopened, updated")

    # -- saved and opened again ------------------------------------------------------------------------------------------
    now = lines(worn_ids)
    run.call("doc.save_as", {"name": "check-mould-worn", "replace": True})
    g["reopen"](run, "check-mould-worn", "Worn surface")
    check(lines(worn_ids) == now, "the reopened document draws the finish differently")

    # -- a group from before ---------------------------------------------------------------------------------------------
    with tarfile.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "finishes-before.tgz")) as t:
        t.extractall(run.projects, filter="data")
    run.call("doc.open", {"name": "old-group", "recovery_action": "discard"})
    run.settled(lambda s: find(s, "Layers", "Grown in"), "the old document")
    old, gid = [l["id"] for l in members()], members()[0]["group_id"]
    was = lines(old)
    select("Grown in")
    command("axibridge.finishes")
    state = ready("the old group")
    f = fin(state)
    check(f["group"] == gid and f["recipe"]["finish"] == "grown" and not f["said"] and texts(state, "Slipped"), f"the old group opened as {f}")
    run.shot("finishes-before")
    click(run, "Update group")
    wait("the old group updated", lambda: [l["id"] for l in members()] == old and lines(old) == was)
    check(groups()[0]["name"] == "Grown in" and [l["name"] for l in members()] == ["Innermost", "Inner", "Outer", "Edge"], "the old group changed its names")
    click(run, "Close")
    run.settled(lambda s: not s.get("workbench"), "the bench closed")
    notes.append("saved and opened again the same; a group of the first build opens and updates to the very same lines")
    return "; ".join(notes)
