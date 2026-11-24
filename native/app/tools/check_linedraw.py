"""Step 14z of check.py (document mode): the Linedraw bench, branch native/linedraw.

Linedraw (sketch) in Rust: opened from the catalogue's Open in Bench, an image chosen, a dial moved (the redraw times
are the status line's own, Rust's), its groups in order, the source image under the drawing, a clip's frame stepped on
the time axis. Linedraw v3 through the door: synthetic model evidence (`linedraw_synthetic_worker.py`, named by a
`linedraw.json` in the run's isolated config, never the user's), Analyse finds a face region, face regions made,
moved and resized on the stage with the pointer, each undoable with Command-Z and redoable inside the bench (the
document's history untouched), Delete removes the selected one; Regional face + form with a person outline clicked
point by point and a detail region dragged out and reshaped by a vertex; Redraw, Keep as layer (one step), reopened
with Command-B with its guides, a guide moved and Update (one step), reopened by a double click on its row; undone.
Kept apart from check.py so branches that each add a step merge without touching each other's code.
"""

import json
import os
import re
import time

READY = re.compile(r"^frame [\d.]+ · seed \d+ · [\d.]+ m ink · (\d+) strokes · (\d+) ms · (Rust|Python)$")


def portrait(x, y, w=240, h=300):
    """A plain portrait-like picture: a pale ground, a skin-toned head with two eyes, a dark coat (not a photograph)."""
    if ((x - 98) ** 2 + (y - 85) ** 2) < 30 or ((x - 142) ** 2 + (y - 85) ** 2) < 30:
        rgb = (40, 30, 30)
    elif ((x - 120) / 55.0) ** 2 + ((y - 95) / 70.0) ** 2 < 1:
        rgb = (224, 172, 140)
    elif y > 175 and abs(x - 120) < 85 - (y - 175) * 0.1:
        rgb = (60, 70, 120)
    else:
        rgb = (226, 232, 238)
    k = 1 - 0.25 * x / w
    return tuple(int(c * k) for c in rgb)


def synthetic_models(run, repo):
    """`linedraw.json` in the run's own config naming the synthetic worker: the real runtime around stand-in evidence."""
    models = os.path.join(run.home, "linedraw-models")
    os.makedirs(os.path.join(models, "code"), exist_ok=True)
    for name in ("line.pth", "person.pth", "normal.pth", "face.task"):
        with open(os.path.join(models, name), "wb") as f:
            f.write(b"synthetic stand-in, not a model: " + name.encode())
    wrapper = os.path.join(models, "python")
    worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linedraw_synthetic_worker.py")
    with open(wrapper, "w", encoding="utf-8") as f:
        f.write(f'#!/bin/sh\nexec "{os.path.join(repo, ".venv", "bin", "python")}" -I "{worker}" "$@"\n')
    os.chmod(wrapper, 0o755)
    config = os.path.join(run.config, "linedraw.json")
    with open(config, "w", encoding="utf-8") as f:
        json.dump({"python": wrapper, "line_code": os.path.join(models, "code"), "line_weights": os.path.join(models, "line.pth"),
                   "person_weights": os.path.join(models, "person.pth"), "normal_code": os.path.join(models, "code"),
                   "normal_weights": os.path.join(models, "normal.pth"), "normal_dependencies": [],
                   "face_python": wrapper, "face_weights": os.path.join(models, "face.task")}, f)
    return config


def step_linedraw(run, g):
    check, centre, one_step, wait = g["check"], g["centre"], g["one_step"], g["wait"]
    bench_click, bench_texts, bench_select, bench_dial = g["bench_click"], g["bench_texts"], g["bench_select"], g["bench_dial"]
    bench_closed, bench_layers, workbench, stage_button = g["bench_closed"], g["bench_layers"], g["workbench"], g["stage_button"]
    open_catalogue, catalogue_row, layers_row = g["open_catalogue"], g["catalogue_row"], g["layers_row"]
    colour_png = __import__("check_images").colour_png
    repo = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
    work = os.path.join(run.home, "linedraw-step")
    os.makedirs(work, exist_ok=True)
    inst = lambda s: ((s.get("workbench") or {}).get("instrument") or {})  # noqa: E731

    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new, empty document")
    picture = os.path.join(work, "portrait.png")
    colour_png(picture, 240, 300, portrait)
    frames = []
    for i in range(3):
        f = os.path.join(work, f"blink_{i + 1:04d}.png")
        colour_png(f, 120, 150, lambda x, y, i=i: portrait(2 * x + 6 * i, 2 * y))
        frames.append(f)
    run.call("doc.apply", {"op": "put_assets", "paths": [picture]})
    run.call("doc.apply", {"op": "import_sequence", "paths": frames})
    names = lambda: [a["name"] for a in run.call("doc.apply", {"op": "assets"})["answer"]["assets"]]  # noqa: E731
    wait("the portrait and the clip in the document", lambda: {"portrait.png", "blink#"} <= set(names()), timeout=60)
    config = synthetic_models(run, repo)
    try:
        return walk(run, g, locals())
    finally:
        os.remove(config)


def walk(run, g, v):
    check, centre, one_step, wait = g["check"], g["centre"], g["one_step"], g["wait"]
    bench_click, bench_texts, bench_dial = g["bench_click"], g["bench_texts"], g["bench_dial"]
    # A select's label may share its words with a group's heading (Image): the label with a select's face on its line.
    bench_select = g["bench_select_row"]
    bench_closed, bench_layers, workbench, stage_button = g["bench_closed"], g["bench_layers"], g["workbench"], g["stage_button"]
    open_catalogue, catalogue_row, layers_row = g["open_catalogue"], g["catalogue_row"], g["layers_row"]
    inst = v["inst"]

    def seek(words):
        """Scrolls the bench's column until `words` shows wholly inside the window: from the top, down, the wheel over
        the labels' column (never over a control)."""
        def shown(s):
            h = s["window"]["h"]
            return [t for t in bench_texts(s, words) if t["y"] > 100 and t["y"] + t["h"] < h - 40]
        state = run.settled(lambda s: True, "the app to settle before scrolling")
        if shown(state):
            return state
        x, h = state["window"]["w"] - 290, state["window"]["h"]
        for dy in [300] * 12 + [-90] * 30:
            run.call("ui.wheel", {"x": x, "y": h / 2, "dx": 0, "dy": dy})
            time.sleep(0.25)
            state = run.inspect()
            if shown(state):
                time.sleep(0.3)
                return run.settled(lambda s: shown(s), f"`{words}` in the bench's column")
        check(False, f"`{words}` never showed in the bench's column")

    def bench_click(words):
        seek(words)
        g["bench_click"](run, words)

    def select(label, choice):
        seek(label)
        bench_select(run, label, choice)

    interfered = []

    def os_lines():
        """The OS pointer events the app has traced so far (a real cursor over the window: `main.rs`)."""
        with open(run.log.name, encoding="utf-8", errors="replace") as handle:
            return [line.strip() for line in handle if "os pointer" in line]

    def stage_drag(x0, y0, x1, y1, what, landed, steps=12):
        """A drag on the stage that must land (`landed(state)` within 5 s). One that did not land while a real cursor
        crossed the window is dragged again, once, and reported; one that did not land with no OS event fails."""
        for attempt in range(2):
            seen = len(os_lines())
            run.call("ui.move", {"x": x0, "y": y0})
            time.sleep(0.3)
            run.drag(x0, y0, x1, y1, steps=steps)
            try:
                return wait(what, lambda: landed(run.inspect()), timeout=5)
            except g["Failed"]:
                extra = os_lines()[seen:]
                check(extra and attempt == 0, f"{what}: the drag did not land; OS pointer events meanwhile: {extra[:6]}")
                interfered.append(what)

    def ready(s, engine):
        m = READY.match(s["status"])
        return m and m.group(3) == engine and not s["workbench"]["waiting"]

    # ---- Linedraw (sketch): the catalogue's Open in Bench, Rust
    open_catalogue(run)
    run.call("ui.type", {"text": "Linedraw"})
    state = run.settled(lambda s: [t for t in s["texts"] if t["text"] == "Linedraw (sketch)" and t["layer"] == "Foreground"], "Linedraw (sketch) found in the catalogue")
    run.click(*centre(catalogue_row(state, "Linedraw (sketch)")))
    state = run.settled(lambda s: [t for t in s["texts"] if t["text"] == "Open in Bench" and t["layer"] == "Foreground"], "Open in Bench for Linedraw (sketch)")
    run.click(*centre([t for t in state["texts"] if t["text"] == "Open in Bench" and t["layer"] == "Foreground"][0]))
    state = run.settled(lambda s: inst(s).get("kind") == "linedraw" and not inst(s).get("v3") and bench_texts(s, "Drawn by Rust") and bench_texts(s, "Tone"),
                        "the Linedraw (sketch) bench, saying Rust draws it", 30)
    order = [min(bench_texts(state, h), key=lambda t: t["y"])["y"] for h in ("Image", "Drawing", "Tone") if bench_texts(state, h)]
    check(len(order) == 3 and order == sorted(order), f"the sketch bench's groups Image, Drawing, Tone: {order}")
    bench_select(run, "Image (asset)", "portrait.png")
    state = run.settled(lambda s: ready(s, "Rust"), "the portrait drawn in Rust", 60)
    times = [int(READY.match(state["status"]).group(2))]
    run.shot("linedraw-sketch")
    for by in (60, -40, 30):
        bench_dial(run, "Hatch scale (px)", by)
        state = run.settled(lambda s: ready(s, "Rust"), "the sketch redrawn after a dial", 60)
        times.append(int(READY.match(state["status"]).group(2)))
    check(max(times) < 1500, f"the sketch's redraws in Rust took {times} ms")
    bench_click("Show the image")
    state = run.settled(lambda s: inst(s).get("show_image") and (inst(s).get("image") or {}).get("texture"), "the image under the sketch")
    run.shot("linedraw-sketch-image")
    # A clip: its frames on the time axis (Rust draws each).
    bench_select(run, "Image (asset)", "blink# (3 frames)")
    state = run.settled(lambda s: ready(s, "Rust") and (inst(s).get("image") or {}).get("name", "").startswith("blink#"), "the clip drawn", 60)
    first = inst(state)["image"]["name"]
    # The time axis's value field, typed: frame 0.6 is the clip's second frame of three.
    state = run.inspect()
    w = state["window"]["w"]
    step = [t for t in state["texts"] if t["text"] == "Step +" and t["x"] < w - 330][0]
    field = max([t for t in state["texts"] if abs(centre(t)[1] - centre(step)[1]) < 8 and t["x"] > step["x"] and t["x"] < w - 330], key=lambda t: t["x"])
    g["type_into"](run, field, "0.6")
    state = run.settled(lambda s: ready(s, "Rust") and inst(s)["image"]["name"] != first, "the clip's next frame drawn", 60)
    check(state["status"].startswith("frame 0.6 "), f"the typed frame: {state['status']}")
    run.shot("linedraw-sketch-clip")
    bench_closed(run)

    # ---- Linedraw v3: the door, with synthetic evidence
    run.call("app.command", {"id": "axibridge.open_bench", "params": {"module": "linedraw_v3"}})
    state = run.settled(lambda s: inst(s).get("v3") and (inst(s).get("models") or {}).get("available"), "the Linedraw v3 bench with its (synthetic) models", 60)
    select("Image", "portrait.png")
    state = run.settled(lambda s: ready(s, "Python"), "the portrait drawn by Python (no guides yet)", 120)
    bench_click("Analyse")
    state = run.settled(lambda s: inst(s).get("faces") == 1 and not inst(s).get("task") and ready(s, "Python") and inst(s)["undo"] == 1, "Analyse: one face region found and drawn", 120)
    rev = run.engine.rev()
    face0 = dict(inst(state)["guides"]["faces"][0])
    check(face0["origin"] == "automatic", f"the analysed face: {face0}")
    run.shot("linedraw-v3-analysed")
    x0, y0, x1, y1 = inst(state)["image_rect"]
    at = lambda u, v: (x0 + (x1 - x0) * u, y0 + (y1 - y0) * v)  # noqa: E731
    # A face region dragged out on the image: made, selected, automatic redraw paused (it asks the models for crops).
    stage_drag(*at(0.12, 0.62), *at(0.32, 0.82), "a face region dragged out", lambda s: inst(s).get("faces") == 2)
    state = run.settled(lambda s: inst(s).get("faces") == 2 and not inst(s).get("auto") and inst(s)["selected"][0] == 1, "a second face region drawn on the stage")
    made = inst(state)["guides"]["faces"][1]
    check(abs(made["cx"] - 0.22) < 0.03 and abs(made["cy"] - 0.72) < 0.03 and made["origin"] == "manual", f"the face region made: {made}")
    check(state["status"].startswith("settings changed"), f"the status after a guide is added: {state['status']!r}")
    run.shot("linedraw-v3-face-made")
    bench_click("Redraw")
    state = run.settled(lambda s: ready(s, "Python"), "Redraw with the new face region", 120)
    bench_click("Automatic redraw")
    run.settled(lambda s: inst(s).get("auto"), "automatic redraw on again")
    # Moved by dragging inside it, resized by its dot; each redrawn at once.
    c = inst(run.inspect())["drawn"]["faces"][1]["centre"]
    stage_drag(c[0], c[1], c[0] + (x1 - x0) * 0.2, c[1] - (y1 - y0) * 0.1, "the face region moved", lambda s: abs(inst(s)["guides"]["faces"][1]["cx"] - made["cx"]) > 0.1)
    state = run.settled(lambda s: abs(inst(s)["guides"]["faces"][1]["cx"] - made["cx"] - 0.2) < 0.02 and ready(s, "Python"), "the face region moved and redrawn", 120)
    moved = inst(state)["guides"]["faces"][1]
    hx, hy = inst(state)["drawn"]["faces"][1]["handle"]
    stage_drag(hx, hy, hx + (x1 - x0) * 0.05, hy + (y1 - y0) * 0.05, "the face region resized", lambda s: inst(s)["guides"]["faces"][1]["rx"] != moved["rx"], steps=10)
    state = run.settled(lambda s: inst(s)["guides"]["faces"][1]["rx"] > moved["rx"] + 0.03 and ready(s, "Python"), "the face region resized and redrawn", 120)
    sized = inst(state)["guides"]["faces"][1]
    run.shot("linedraw-v3-face-moved")
    check(run.engine.rev() == rev, "editing guides in the bench stored a document change")
    # Command-Z walks the guides back inside the bench, Command-Shift-Z forward; the document is untouched.
    run.key("Z", command=True)
    state = run.settled(lambda s: inst(s)["guides"]["faces"][1]["rx"] == moved["rx"], "Command-Z: the resize undone")
    run.key("Z", command=True)
    state = run.settled(lambda s: inst(s)["guides"]["faces"][1]["cx"] == made["cx"], "Command-Z: the move undone")
    run.key("Z", command=True, shift=True)
    state = run.settled(lambda s: inst(s)["guides"]["faces"][1]["cx"] == moved["cx"], "Command-Shift-Z: the move redone")
    run.key("Z", command=True, shift=True)
    state = run.settled(lambda s: inst(s)["guides"]["faces"][1] == sized and ready(s, "Python"), "Command-Shift-Z: the resize redone, drawn")
    check(run.engine.rev() == rev and len(run.engine.project()["layers"]) == 0, "Command-Z in the bench reached the document")
    # Delete removes the selected face region; Command-Z brings it back.
    run.key("Delete")
    state = run.settled(lambda s: inst(s).get("faces") == 1, "Delete: the selected face region removed")
    run.key("Z", command=True)
    state = run.settled(lambda s: inst(s).get("faces") == 2 and inst(s)["guides"]["faces"][1] == sized and ready(s, "Python"), "Command-Z: the face region back")
    # Regional face + form wants one face per person: with one face the person it makes owns it.
    run.key("Delete")
    state = run.settled(lambda s: inst(s).get("faces") == 1 and ready(s, "Python"), "the second face region deleted again, drawn")
    # Regional face + form: people and detail regions.
    select("Drawing style", "Regional face + form")
    state = run.settled(lambda s: inst(s).get("mode") == "details", "Regional face + form edits detail regions")
    stage_drag(*at(0.25, 0.68), *at(0.75, 0.92), "a detail region dragged out", lambda s: inst(s).get("details") == 1)
    state = run.settled(lambda s: inst(s).get("details") == 1 and inst(s).get("people") == 1, "a detail region dragged out (and its person made)")
    detail = inst(state)["guides"]["detail_regions"][0]
    check(detail["person_id"] == inst(state)["guides"]["people"][0]["id"] and detail["category"] == "hands_feet", f"the detail region: {detail}")
    vx, vy = inst(state)["drawn"]["polygons"][0][2]
    stage_drag(vx, vy, vx + (x1 - x0) * 0.05, vy + (y1 - y0) * 0.04, "a detail vertex dragged", lambda s: inst(s)["guides"]["detail_regions"][0]["polygon"][2] != detail["polygon"][2], steps=10)
    state = run.settled(lambda s: inst(s)["guides"]["detail_regions"][0]["polygon"][2] != detail["polygon"][2], "a detail region's vertex dragged")
    run.shot("linedraw-v3-detail")
    select("Edit", "People")
    state = run.settled(lambda s: inst(s).get("mode") == "people", "the people's guides")
    # A new person by an outline clicked point by point: none selected, so Draw outline makes one.
    state = run.inspect()
    if inst(state)["selected"][1] is not None:
        run.click(*at(1.2, 0.5))  # off the image: nothing selected
        run.settled(lambda s: inst(s)["selected"][1] is None, "no person selected")
    bench_click("Draw outline")
    run.settled(lambda s: inst(s).get("outline") == 0, "an outline being drawn")
    for u, w_ in ((0.55, 0.05), (0.95, 0.05), (0.95, 0.6), (0.55, 0.6)):
        run.click(*at(u, w_))
        time.sleep(0.15)
    state = run.settled(lambda s: inst(s).get("outline") == 4, "four outline points")
    run.shot("linedraw-v3-outline")
    run.key("Enter")
    state = run.settled(lambda s: inst(s).get("people") == 2 and inst(s).get("outline") is None, "the outline finished: a second person")
    person = inst(state)["guides"]["people"][1]["polygon"]
    check(abs(person[0][0] - 0.55) < 0.02 and abs(person[2][1] - 0.6) < 0.02, f"the person's outline: {person}")
    bench_click("Redraw")
    state = run.settled(lambda s: ready(s, "Python"), "Regional face + form drawn", 120)
    run.shot("linedraw-v3-regional")
    undo_depth = inst(state)["undo"]
    # Keep as a layer: one step, with its guides.
    select("Drawing style", "Light form")
    if not inst(run.inspect()).get("auto"):
        bench_click("Automatic redraw")
    state = run.settled(lambda s: ready(s, "Python") and inst(s).get("mode") == "faces", "Light form drawn again", 120)
    rev = run.engine.rev()
    bench_click("Keep as layer")
    wait("the kept Linedraw v3 layer", lambda: len(bench_layers(run, "linedraw_v3")) == 1, timeout=120)
    one_step(run, rev, "Keep")
    kept = bench_layers(run, "linedraw_v3")[0]
    p = kept["source"]["params"]
    check(len(p["faces"]) == 1 and len(p["people"]) == 2 and len(p["detail_regions"]) == 1 and p["model_identity"], f"the kept recipe's guides: {[len(p[k]) for k in ('faces', 'people', 'detail_regions')]}")
    check(len(run.engine.paths_of(kept["id"])) > 0, "the kept layer has no paths")
    bench_closed(run)
    # Command-B on the kept layer: its guides back; a face moved; Update (one step).
    wait("the kept layer selected", lambda: run.inspect()["selected"] == [kept["id"]], timeout=10)
    run.key("B", command=True)
    state = run.settled(lambda s: inst(s).get("v3") and inst(s).get("faces") == 1 and inst(s).get("people") == 2 and (s.get("workbench") or {}).get("reopened") and ready(s, "Python"), "Command-B reopening the kept layer with its guides", 120)
    check(bench_texts(state, "Update") and bench_texts(state, "Keep as new"), "the reopened bench has no Update and Keep as new")
    run.shot("linedraw-v3-reopened")
    x0, y0, x1, y1 = inst(state)["image_rect"]
    c = inst(state)["drawn"]["faces"][0]["centre"]
    stage_drag(c[0], c[1], c[0] - (x1 - x0) * 0.12, c[1] + (y1 - y0) * 0.02, "the reopened layer's face moved", lambda s: inst(s)["guides"]["faces"][0]["cx"] < p["faces"][0]["cx"] - 0.08)
    state = run.settled(lambda s: inst(s)["guides"]["faces"][0]["cx"] < p["faces"][0]["cx"] - 0.08 and ready(s, "Python"), "the reopened layer's face moved and drawn", 120)
    shown = inst(state)["guides"]["faces"][0]["cx"]
    rev = run.engine.rev()
    bench_click("Update")
    wait("the layer updated in place", lambda: run.engine.layer(kept["id"])["source"]["params"]["faces"][0]["cx"] == shown, timeout=120)
    one_step(run, rev, "Update")
    check(len(bench_layers(run, "linedraw_v3")) == 1, "Update made another layer")
    bench_closed(run)
    # A double click on its row reopens it too.
    state = run.settled(lambda s: layers_row(s, kept["name"]), "the kept layer's row")
    run.click(*centre(layers_row(state, kept["name"])), count=2)
    run.settled(lambda s: inst(s).get("v3") and (s.get("workbench") or {}).get("reopened") and abs(inst(s)["guides"]["faces"][0]["cx"] - shown) < 1e-9, "the double click reopening the updated layer", 60)
    bench_closed(run)
    run.call("app.command", {"id": "edit.undo"})
    run.call("app.command", {"id": "edit.undo"})
    wait("the keep and the update undone", lambda: len(run.engine.project()["layers"]) == 0, timeout=30)
    return (f"sketch in Rust: groups Image, Drawing, Tone; redraws {times} ms; image under; clip frame stepped. "
            f"v3 through the door (synthetic evidence): analysed, face made, moved, resized, Command-Z/Shift-Z and Delete in the bench "
            f"(document untouched), person outlined, detail dragged and reshaped ({undo_depth} guide steps); kept (one step), Command-B "
            f"reopened, Update (one step), double click reopened; undone"
            + (f"; dragged again after a real cursor crossed the window: {interfered}" if interfered else ""))
