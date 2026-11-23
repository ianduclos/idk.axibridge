"""Step 14q of check.py (document mode): images, branch native/images.

The Images dialog (File > Images…): two images added through its file panel at once, a frame sequence imported from
three images through the panel (the Python door makes the frames), one from a video through an agent; a clip-backed
layer following the master timeline (its drawing changes with t); Separate in the dialog (CMYK, four layers in one
undo step, pens), undo and redo; the image generators only Python has (lineart, fast marching, Linedraw v3) made
through the door from an image; rename (layers follow, one step), delete refused while used, remove unused, replace
(the layer drawn again, one step); save and reopen with the images. Kept apart from check.py so the branches that each
add a step merge without touching each other's code; `check.py` imports it lazily. Makes and removes what it needs.
"""

import os
import struct
import subprocess
import time
import zlib


def colour_png(path, w, h, pixel):
    """An RGB PNG; `pixel(x, y)` gives (r, g, b)."""
    rows = b"".join(b"\0" + bytes(c for x in range(w) for c in pixel(x, y)) for y in range(h))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)  # noqa: E731
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def hue(x, y, w, h):
    import colorsys
    r, g, b = colorsys.hls_to_rgb(x / w, 0.2 + 0.6 * y / max(h - 1, 1), 0.9)
    return round(r * 255), round(g * 255), round(b * 255)


def step_images(run, g):
    check, centre, one_step = g["check"], g["centre"], g["one_step"]
    home = run.home
    work = os.path.join(home, "images-step")
    os.makedirs(work, exist_ok=True)
    answer = os.path.join(home, "asset-files-answer")
    assets = lambda s: s["canvas"]["tool"]["assets"]  # noqa: E731
    names = lambda s: [a["name"] for a in assets(s)["assets"]]  # noqa: E731

    def panel(paths):
        with open(answer, "w", encoding="utf-8") as f:
            f.write("\n".join(paths))

    def text(state, words):
        return next((t for t in state["texts"] if t["text"] == words), None)

    def press(words, what):
        state = run.settled(lambda s: text(s, words) is not None and assets(s)["pending"] is None, f"`{words}` in the Images dialog")
        before = assets(state)["message"]
        run.click(*centre(text(state, words)))
        # The panel answers on a later frame, then the job runs: wait for its message.
        return run.settled(lambda s: assets(s)["pending"] is None and assets(s)["message"] not in ("", before), what, timeout=90)

    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new, empty document")
    swatch, mark = os.path.join(work, "swatch.png"), os.path.join(work, "mark.png")
    colour_png(swatch, 90, 60, lambda x, y: hue(x, y, 90, 60))
    colour_png(mark, 30, 30, lambda x, y: (0, 0, 0) if (x // 6 + y // 6) % 2 else (255, 255, 255))
    frames = []
    for i in range(3):
        f = os.path.join(work, f"walk_{i + 1:04d}.png")
        colour_png(f, 40, 30, lambda x, y, i=i: ((x * 6 + y * 3 * (i + 1)) % 256,) * 3)
        frames.append(f)

    # The dialog: two images at once through its file panel.
    run.call("app.command", {"id": "axibridge.assets"})
    run.settled(lambda s: assets(s)["open"] and assets(s)["pending"] is None, "the Images dialog open")
    panel([swatch, mark])
    state = press("Add Images…", "two images added")
    check(names(state) == ["mark.png", "swatch.png"], f"the list after Add Images: {names(state)}; {assets(state)['message']}")
    first = assets(state)["assets"][1]
    check(first["width"] == 90 and first["height"] == 60 and first["used_by"] == [], f"swatch.png as listed: {first}")
    run.shot("images-added")

    # A sequence from three images through the panel; Python makes the frames.
    panel(frames)
    state = press("Import Frames…", "a sequence imported")
    seq = next((a for a in assets(state)["assets"] if a["name"] == "walk#"), None)
    check(seq is not None and seq["frames"] == 3, f"the imported sequence: {seq}; {assets(state)['message']}")
    # A video, by an agent (the same operation, through the door's decoder).
    video = os.path.join(work, "spin.mp4")
    repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    made = subprocess.run([os.path.join(repo, ".venv", "bin", "python"), "-c",
                           "import sys, numpy as np, imageio.v3 as iio\n"
                           "f = [np.full((32, 48, 3), 30 * i, np.uint8) for i in range(8)]\n"
                           "iio.imwrite(sys.argv[1], np.stack(f), fps=8, plugin='FFMPEG', codec='libx264', macro_block_size=16)", video],
                          capture_output=True, text=True)
    if made.returncode == 0:
        done = run.call("doc.apply", {"op": "import_sequence", "paths": [video], "frames": 4})
        check(done["answer"]["name"] == "spin#" and done["answer"]["frames"] == 4, f"the video import: {done['answer']}")
        video_note = "a video's 4 frames by an agent"
    else:
        video_note = f"no video made here ({made.stderr.strip().splitlines()[-1] if made.stderr.strip() else 'imageio'})"

    # A clip-backed layer follows the master timeline: its drawing changes with t.
    run.call("doc.apply", {"op": "add_generator_layer", "module": "linescan", "params": {"image": "walk#", "seed": 4}})
    clip = run.engine.project()["layers"][-1]
    check(clip["frame_follow"] is True, f"a clip-backed layer follows the timeline: {clip['frame_follow']}")
    shas = []
    for t in (0.0, 1.0):
        run.call("doc.timeline", {"t": t})
        run.settled(lambda s, t=t: run.call("doc.timeline")["drawn_t"] == t, f"the drawing at t={t}", timeout=30)
        r = run.call("doc.resolved")
        shas.append(next(l["sha"] for l in r["layers"] if l["id"] == clip["id"]))
    run.shot("images-clip-at-end")
    run.call("doc.timeline", {"t": None})
    check(shas[0] != shas[1], "the clip-backed layer draws the same at t=0 and t=1")
    run.call("doc.apply", {"op": "delete_layers", "ids": [clip["id"]]})

    # Separate, in the dialog: the selected still into four CMYK layers, one undo step.
    state = run.settled(lambda s: text(s, "swatch.png") is not None, "swatch.png in the list")
    run.click(*centre(text(state, "swatch.png")))
    state = run.settled(lambda s: assets(s)["selected"] == "swatch.png" and text(s, "Separate into 4 layers") is not None, "the Separate section for swatch.png")
    rev = run.engine.rev()
    state = press("Separate into 4 layers", "the separation")
    one_step(run, rev, "Separate")
    layers = run.engine.project()["layers"]
    check([l["name"] for l in layers] == ["Halftone · yellow", "Halftone · magenta", "Halftone · cyan", "Halftone · black"],
          f"the plates: {[l['name'] for l in layers]}; {assets(state)['message']}")
    check([l["source"]["params"]["channel"] for l in layers] == ["y", "m", "c", "k"], "the plates' channels")
    drawn = run.engine.resolved()
    check(all(l["points"] > 0 for l in drawn["layers"]), f"a plate drew nothing: {[l['points'] for l in drawn['layers']]}")
    run.shot("images-separate-dialog")
    # Edit > Undo is disabled while the dialog (modal) is open: close it, undo and redo, open it again.
    run.key("Escape")
    run.settled(lambda s: not assets(s)["open"] and s["pending"] == 0, "the Images dialog closed")
    run.shot("images-separated-canvas")
    run.call("app.command", {"id": "edit.undo"})
    run.settled(lambda s: not run.engine.project()["layers"], "the separation undone in one step")
    run.call("app.command", {"id": "edit.redo"})
    state = run.settled(lambda s: len(run.engine.project()["layers"]) == 4 and s["pending"] == 0, "the separation redone")
    run.call("app.command", {"id": "axibridge.assets"})
    run.settled(lambda s: assets(s)["open"] and assets(s)["pending"] is None, "the Images dialog open again")
    used = next(a for a in run.call("doc.apply", {"op": "assets"})["answer"]["assets"] if a["name"] == "swatch.png")
    check(len(used["used_by"]) == 4, f"swatch.png is used by the four plates: {used['used_by']}")
    run.shot("images-separated")

    # The image generators only Python has, through the door, from the image.
    made = []
    linedraw = "made"
    for module in ("lineart_hatch", "fast_marching_contours", "linedraw_v3"):
        n = len(run.engine.project()["layers"])
        done = run.try_call("doc.apply", {"op": "add_generator_layer", "module": module, "params": {"image": "swatch.png"}})
        if module == "linedraw_v3" and "not configured" in str(done.get("error", "")):
            # Its models are a machine setting the isolated config lacks: Python's own refusal, passed through.
            check(len(run.engine.project()["layers"]) == n, "a refused Linedraw v3 left a layer")
            linedraw = "refused by Python (models not configured here), its words passed through"
            continue
        check(len(run.engine.project()["layers"]) == n + 1, f"{module}: no layer ({done})")
        made.append(run.engine.project()["layers"][-1]["id"])
    drawn = {l["id"]: l["points"] for l in run.engine.resolved(timeout=90)["layers"]}
    check(all(drawn.get(i, 0) > 0 for i in made), f"a door image generator drew nothing: {[drawn.get(i) for i in made]}")
    door_points = [drawn[i] for i in made]
    run.shot("images-door-generators")
    run.call("doc.apply", {"op": "delete_layers", "ids": made})

    # Rename: the plates follow, one step; delete refused while used; remove unused; replace redraws.
    rev = run.engine.rev()
    done = run.call("doc.apply", {"op": "rename_asset", "name": "swatch.png", "to": "photo.png"})
    one_step(run, rev, "Rename")
    check(all(l["source"]["params"]["image"] == "photo.png" for l in run.engine.project()["layers"]), "the plates do not follow the rename")
    check(done["answer"]["old_kept_for_undo"] is True, f"the old name is dropped though an undo step names it: {done['answer']}")
    refused = run.try_call("doc.apply", {"op": "delete_asset", "name": "photo.png"})
    check("used by" in str(refused.get("error", "")), f"deleting a used image: {refused}")
    done = run.call("doc.apply", {"op": "remove_unused_assets"})
    removed = set(done["answer"]["removed"])
    check({"mark.png", "swatch.png", "walk#0000.jpg"} <= removed and "photo.png" not in removed, f"remove unused: {done['answer']}")
    before = {l["id"]: l["sha"] for l in run.call("doc.resolved")["layers"]} if run.call("doc.resolved").get("ready") else {}
    rev = run.engine.rev()
    done = run.call("doc.apply", {"op": "replace_asset", "name": "photo.png", "path": mark})
    check(len(done["answer"]["redrawn"]) == 4, f"replace redraws the four plates: {done['answer']}")
    one_step(run, rev, "Replace")
    run.engine.resolved(timeout=60)
    after = {l["id"]: l["sha"] for l in run.call("doc.resolved")["layers"]}
    check(not before or any(before.get(k) != v for k, v in after.items()), "the plates drew the same after Replace")
    state = run.settled(lambda s: assets(s)["pending"] is None, "the dialog idle")

    # Save and reopen: the images travel inside the document.
    path = os.path.join(run.projects, "images-check.axibridge")
    run.call("doc.save_as", {"path": path, "replace": True})
    run.settled(lambda s: os.path.exists(os.path.join(path, "document.json")), "the document saved")
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new document")
    run.call("doc.open", {"path": path, "recovery_action": "discard"})
    run.settled(lambda s: len(run.engine.project()["layers"]) == 4, "the document reopened")
    listed = [a["name"] for a in run.call("doc.apply", {"op": "assets"})["answer"]["assets"]]
    check(listed == ["photo.png"], f"the images after reopening: {listed}")
    check(len(run.engine.resolved(timeout=60)["layers"]) == 4, "the reopened plates do not draw")
    state = run.settled(lambda s: assets(s)["pending"] is None, "the dialog idle")
    run.shot("images-reopened")
    run.click(*centre(text(state, "Close")))
    run.settled(lambda s: not assets(s)["open"], "the Images dialog closed by Close")
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "the step's document closed")
    return (f"2 images by the panel, a 3-frame sequence by the panel, {video_note}; a clip-backed layer drew differently at t=0 and 1; "
            f"Separate CMYK in the dialog: 4 layers, one step, undo/redo; door generators drew {door_points} points, Linedraw v3 {linedraw}; rename (one step, "
            f"old name kept for undo), delete refused, remove unused, replace redrew 4 (one step); saved and reopened with {listed}")
