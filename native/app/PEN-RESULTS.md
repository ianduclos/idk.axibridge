# Pen tools in the native app: results (2026-11-22)

Backlog item 6 (`native/BACKLOG.md`, "Next builds: benches and pen tools"), parts 1 and 2: the Pen and freehand
Draw. Shape, knife and fill are not started. Built on branch `native/pen-tools`, in its own worktree.

**State:** built; the scripted check (document mode) passes 20 of 20 steps, twice; `cargo test` in `native/document`
passes 21 of 21; the new parity script is identical to Python. **Nothing here has been tried by hand.** The feel is
Ian's to judge.

## What was built, file by file

- `native/app/src/pen.rs` (new). The two tools and everything they store.
  - **Pen.** The path being drawn is `craft::draw`'s `PenTool`. It is wrapped once (`PenHost`) so that Escape cancels the
    draft; the Craft pen keeps it. The selected pen layer's anchors are shown and edited by `craft::draw`'s
    `BezierOverlay`. The overlay's tool on each pass comes from Craft's `PathMode::resolve(PathTool::Pen, mods, drawing,
    auto_add_delete = true)`, which is Photoshop's table:
    - No key held: a click on a line adds an anchor (dragging moves it) and a click on an inner anchor removes it.
    - ⌘ held: Direct Selection. Drag anchors, handles and lines (a curved line bends); marquee; Delete removes the
      selected anchors.
    - ⌥ held: Convert Point.
    - While drawing with ⌘ held, the draft is one more path in the overlay. Its edits go back to the pen through
      `PenTool::replace`.
    - A press on an open end of the selected pen layer continues that line (`PenEvent::Resumed`). The finished draft
      replaces the subpath it continued.
  - **What reaches the document.** Exactly the web pen's requests, through the existing operations; there are no new
    ones:
    - A finished path is appended to the selected pen layer with `regenerate` (no coalesce, one undo step), or makes a
      new pen layer with `add_generator_layer("pen")`, which is then selected.
    - An overlay gesture is a run of `regenerate`s with `coalesce: "pen-<n>"`, one token per gesture. It runs live while
      the pointer moves, one request at a time (the newest waits until the document has answered: `pen_flush`), and
      makes one undo step.
    - A cancelled overlay gesture that already sent something is taken back with one Undo.
  - **Frames.** Anchors are edited on the bed and written back through the layer's placement (group world · transform),
    as `pen_space.js` does. Subpaths an edit leaves alone are written back verbatim. An edited subpath gets `join` from
    Craft's smooth flag (`corner`, `smooth`, or `symmetric` when both arms have equal length); `kind` `curvature` becomes
    `bezier`. A layer placed flat (determinant 0) is not editable: the pen draws a new layer instead.
  - **Draw** (`Freehand`, a `CanvasTool` of its own). One drag is one stroke of `[x, y, t]` points on the bed, `t` in
    seconds since the press, clamped to the bed as `drawing.py` does. It is mapped into the selected drawing layer's
    frame and appended with one `regenerate`, or makes a new `drawing` layer. Draw stays the tool after a stroke.
  - **Landing line.** A stored path or stroke is drawn thin until the document's drawing has it, so nothing blinks out
    in between.
  - **Tool switching.** Leaving the Pen with two or more anchors stores the path, as both the Craft pen and the web pen
    do. After a finished path (Enter or closing it) the tool goes back to Select unless Repeat is on. Escape with no
    draft leaves the Pen or Draw for Select.
  - **Edit commands.** Undo while drawing takes back the last anchor and Redo waits. Delete under the pen tools removes
    the selected anchors and never deletes layers.
- `native/app/src/main.rs`.
  - Commands: `ToolSelect` (V), `ToolPen` (P), `ToolDraw` (N), and `ToolRepeat`, a toggle with no key.
  - A tool rail at the canvas's start: the framework's `ToolRail::show_column`, with Repeat as a pin button under it.
  - A Tools menu in the macOS menu bar, with Repeat as a checked item.
  - The Scene fields; `pen_flush` called each pass; live sync waits while a pen gesture runs.
  - `ui.inspect`'s `canvas.tool` reports the tool, Repeat, the draft's anchor count, the target's subpaths and whether
    an overlay gesture is live.
- `native/app/src/canvas.rs`: the canvas runs the pen pass or the draw pass in place of the picker; `world_of` is now
  `pub(crate)`.
- `native/app/src/ops.rs`: `call` is now `pub(crate)`.
- `native/app/tools/check.py`: new step `14e pen tools` (document mode, after 14d).
  - P, two clicks and a drag; the draft has 3 anchors and nothing has reached the document yet. Enter: one undo step,
    a new pen layer of 3 anchors at the clicked points with symmetric arms on the dragged one, selected, back to Select.
  - P again, then a ⌘-drag on the curved segment. The bend is checked in the document while the button is still held;
    after the release the anchors have not moved. One Cmd+Z takes back the whole bend, a second one the layer: the
    layers are as before the pen. Redo twice brings both back.
  - N, then a 24-step drag: one undo step, a new drawing layer with one stroke of `[x, y, t]` points, `t` rising. Draw
    stays the tool; Escape goes to Select.
  - P, two clicks, Escape: no change stored, back to Select. Repeat on, two clicks and Enter: stored, and the Pen stays
    the tool.
  - Save, quit, start again: the project and the exact drawing are equal to what was saved, the bend included.
  - Pictures: `19-pen-draft` to `26-pen-reopened`.
- `native/document/src/ops.rs`: `pen_tests`, three unit tests.
  - A new pen layer, a 5-move coalesced bend (5 revisions, one undo step), a second gesture its own step, undo to
    nothing, redo, a closed subpath that fills, an appended subpath.
  - A stroke appended to a drawing layer is one step.
  - A refused pen edit leaves no step.
- `native/document/parity/docops.py`: a script `pen-gestures` on the synthetic `family` fixture. It runs the same
  gestures as document operations: a new pen layer, a bend as one coalesced token run, a move as another, undo and
  redo, a closed subpath, an appended subpath, a drawing layer and an appended stroke. No new parity rows: nothing new
  was added to the document's operations.

## Commands run, with real results

All from the worktree, with `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`.

- `cargo build --release` in `native/app`:
  - Before any of my code: the first run failed. `GEOS source missing: run native/engine/geos/fetch.sh`. The worktree
    had no tarball. I ran `sh native/engine/geos/fetch.sh`, which downloads into the git-ignored
    `native/engine/target/geos/`; the checksum was OK.
  - Then: one compile error (`BezPath` has no `.flatten` method; fixed with `kurbo::flatten`). After that every build
    was clean, about 11.5 minutes each (fat LTO).
- `cargo test` in `native/document`: 21 passed, 0 failed (three of them new).
- `cargo build --release --bin axdoc` in `native/document`, then
  `.venv/bin/python native/document/parity/docops.py pen-gestures`: `PASS pen-gestures family 17 steps`, "all scripts
  identical". I did not run the whole parity set: its other scripts read scratch copies of real projects.
- `.venv/bin/python native/app/tools/check.py --shots …`, in document mode. Seven runs; every failure was in my new
  step's own scripting:
  1. FAIL 14e: the check read a path as a list (`{points, filled}`).
  2. FAIL 14e: in portrait the pulled handle lay along the segment, so the segment stayed straight. The check now pulls
     it 15 mm across, in mm.
  3. FAIL 14e: `ui.release` takes no modifier fields.
  4. FAIL 14e: Escape in Draw did not return to Select. The app read Escape from raw input, which never saw it. Fixed in
     the app: Escape now arrives as the tool's `ToolKey::Cancel`. Rebuilt.
  5. FAIL 14e: the reopen probe expected the project name `check-doc`. The project inside is named `check-fixture`,
     because 14d undoes the Save As rename.
  6. All 20 passed, in 40 s.
  7. All 20 passed again.
- Engine mode (`--engine`) and `--deep` were not run: the new step is document-only, and the walk before it passes in
  document mode.

## Choices made

1. **No new document operations.** Every pen and draw gesture is `add_generator_layer` or `regenerate` with a coalesce
   token, as the web pen sends them. "Add, move, close, delete an anchor, continue a path" are all a `regenerate` with
   new subpaths. Dedicated operations would duplicate `regenerate`, and Python's Session has none to match them.
2. **Editing a committed layer follows Craft's Pen table**, which is Photoshop's (see the differences below), not the
   web pen's plain drags.
3. **Escape cancels**, as the brief says, where the Craft pen keeps the path. One Escape drops the draft and leaves the
   tool, as in the web app. Escape during a press drops the draft too: the Craft pen's commit from that interruption is
   discarded.
4. **Keys:** V Select, P Pen, N Draw (the web app has no tool keys). Repeat has no key. It is in the rail (pin icon:
   the icon set has no "repeat") and in the Tools menu.
5. **Auto Add/Delete is on** (the Craft option; Photoshop's default).
6. **Layout:** a one-column tool rail at the canvas's start. Ian's layout hold still applies; this is the simplest
   place for "a toolbar entry".
7. **The pen's target** is the lead selected layer when it is a pen layer. With anything else selected, the next path
   makes a new pen layer. The web pen also remembers the last pen layer after it is deselected; this app does not.
8. **Freehand strokes are mapped into the drawing layer's frame.** The web app stores bed coordinates whatever the
   layer's placement.

## Differences from the web pen (for Ian to judge)

The reference is `docs/superpowers/plans/2026-10-22-pen-v2-RESULTS.md` and `axibridge/static/js/pen*.js`.

1. **Editing a pen layer needs a key held.** The web pen drags anchors, arms and lines with no key held. Here, with no
   key held, a click on a line adds an anchor (dragging moves it), a click on an inner anchor removes it, and a click on
   an open end continues the line. ⌘ is Direct Selection (drag anchors, handles and lines; marquee; Delete) and ⌥ is
   Convert Point.
2. **A straight segment cannot be bent.** Craft's Direct Selection moves a straight segment, with both its anchors, and
   bends only a curved one. ⌥ on a segment does nothing. The web pen bends any segment, giving it arms.
3. **Corner and smooth:** the web app flips them with a double-click on a point; here it is ⌥-click (corner) or ⌥-drag
   (smooth arms) on the point. There is no J key and no join cycling.
4. **Angle snap:** Shift snaps to 45° here and to 15° in the web pen.
5. **While drawing**, only the last anchor's arms can be grabbed: a press on it retracts its out arm, ⌥ on one of its
   arms grabs that arm alone. Earlier anchors of the draft are edited with ⌘ held (Direct Selection). The web pen
   re-edits any pending anchor or arm with no key held.
6. **Closing with a drag** pulls both arms of the first anchor, symmetric. The web pen pulls only the first anchor's
   in-arm, curving only the closing segment.
7. **No rubber band** from the last anchor to the pointer (Craft's default, as Photoshop). The web pen shows one.
8. **Anchors are not clamped to the bed** while they are placed. The engine still clamps each anchor to within one
   bed-size of the bed. The web pen clamps to the bed.
9. **No curvature, sketch, knife or subtract (E) modes yet.** Craft has a Curvature pen (`PenMode::Curvature`) ready
   for later.
10. **A flattened target layer** gets no hint here; the pen silently draws a new layer.
11. **Draw has no brush presets** (sketchy, tube, wobble, response); new drawing layers use the source's defaults.
12. **Live editing is the same:** one coalesced regenerate run per gesture, one request in flight. Undo mid-draft
    removes the last anchor and Redo waits, as in the web pen.

## What Ian should try by hand

Open the bundle built from this branch; I did not rebuild it, and it is not open on the screen.

1. P, then click, click, drag, Enter. Does placing and pulling arms feel right? Should the tool go back to Select?
2. With that layer selected and the Pen active, ⌘-drag a curved segment, ⌘-drag an anchor, ⌘-drag a handle, ⌥-drag on an
   anchor. Is a held key for editing acceptable, or should a plain drag edit as in the web app (difference 1)?
3. With no key held, click on a line (adds a point) and click an inner point (removes it).
4. Click an open end of the selected pen layer and carry the line on; click its first point to close it.
5. Cmd+Z while drawing (the last point goes), then after Enter (the whole path goes).
6. N: draw several strokes into one layer, then select another drawing layer and draw into that.
7. The rail at the canvas's start and the Tools menu: placement, icons, the pin standing for Repeat.
8. Escape while drawing and while dragging.

## Unverified, and known gaps

- **Nothing was checked by hand.** Input in the check is synthetic. The pointer events from the OS were counted, as
  always, and changed nothing.
- **Not scripted:** ⌥ (Convert Point), continuing a line from its end, closing a path, Auto Add/Delete clicks, ⌘
  marquee and Delete of anchors, editing the draft with ⌘ held, an overlay gesture cancelled by Escape (taken back with
  one Undo), and pen editing in a group or on a moved layer (the placement round trip).
- **The bend in the check makes a tight hook** at the third anchor (picture `22-pen-bent`). That is what Craft's bend
  gives for that drag: the third anchor's in-arm grows long. Whether it reads as a good bend is for Ian's eye.
- **Engine mode:** the tools send the same HTTP-shaped requests, so they should work there; this was not run.
- **The engine lacks nothing for parts 1 and 2:** `pen` and `drawing` are both ported. Shape and fill will need the
  engine's `shape` source (present) and face-finding (not present), as the backlog says.
- **Not rebuilt:** the bundle (`native/app/bundle.sh`).
