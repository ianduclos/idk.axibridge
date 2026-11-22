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

## Shape and knife (2026-11-22, second round)

The lead asked for the bundle and then for Shape and Knife; fill is still not started. Differences 1 and 2 above
(editing with a key held, straight segments not bending) are unchanged, waiting for Ian's ruling.

**State:** built; the check passes 20 of 20 steps with step 14e extended; `cargo test` in `native/document` passes 22
of 22; the parity scripts `shape-ops` and `pen-gestures` are identical to Python. **Not tried by hand.** The bundle
`native/app/dist/AxiBridge Native.app` was built twice with `native/app/bundle.sh`: first with the pen, then again
with shape and knife. It was never opened.

### What was built

- **`native/document/src/ops.rs`: `append_shape_op`, a new document operation.** It is `Session.append_shape_op`
  ported line by line:
  - one add or subtract op appended to a `shape` layer;
  - a plain `pen` layer converts first: its subpaths become leading `add` pen ops;
  - a plain `brush` layer converts first too: paint strokes become `add` brush ops, erase strokes `subtract` ones;
  - the converted layer is renamed to the shape source's label;
  - one undo step for the conversion and the op together;
  - the new params are generated before anything changes, so a refused op leaves no step and no revision. Python
    validates the params, then checkpoints.

  Wiring and tests:
  - replay vocabulary: `{"op": "append_shape_op", "id", "shape": {...}}`. The shape op travels as `shape`, because
    `op` already names the operation;
  - HTTP: `POST /api/layers/{id}/shape_op` (`http.rs`);
  - a unit test (`a_shape_op_converts_a_pen_layer_in_one_step_and_a_refused_one_changes_nothing`);
  - a parity script `shape-ops` on the `family` fixture: a pen layer bitten and added to, undo and redo, a brush layer
    converted by a subtract, and two ops both sides refuse.
- **`native/app/src/pen.rs`: the Shape tool** (`ShapeTool`), after `shapes.js`.
  - One rail slot holds Rectangle (U), Ellipse and Line; its flyout lists the three and the button shows the last one
    used. The three are also in the Tools menu.
  - ⇧ makes a square or a circle, or keeps a line on 45° steps; ⌥ draws a rectangle or ellipse from its centre.
  - A drag under 0.5 mm is a click and stores nothing.
  - The ellipse is four anchors with KAPPA arms, as in `shapes.js`.
  - **A rectangle or ellipse stores as `commitPenSubpath` stores it**:
    - appended to the selected pen layer as one more subpath;
    - an `add` op on a selected shape or brush layer;
    - a new pen layer when nothing fitting is selected;
    - with Subtract on, a `subtract` op on the selected pen, shape or brush layer (a pen or brush layer converts);
      with no such layer selected the status bar asks for one and nothing is stored.
  - **A line is a two-point stroke** in the selected drawing layer, or a new drawing layer, timed with the drag.
  - Subtract: E while the Shape tool is the tool (the tool claims the one key), the minus button under the rail, or
    Tools › Shapes Subtract. A subtracting shape previews dashed.
  - Back to Select after a stored shape unless Repeat is on; Escape leaves the tool.
- **`native/app/src/pen.rs`: the Knife** (`KnifeTool`, K, scissors in the rail).
  - A straight cut dragged across the selected pen layer. While it drags, a dashed line shows the cut and dots show
    where it will cut.
  - On release every subpath it crosses is replaced by its pieces: an open line splits, a closed one opens. One
    `regenerate`, one undo step.
  - ⇧ snaps the cut's direction to 15° steps, as `pen_knife.js`. The pen's own ⇧ is 45°.
  - With no pen layer selected the status bar says so. The knife stays the tool after a cut; Escape leaves it.
  - **How it cuts** follows `pen_ops.js`'s `knife`, on Craft and kurbo instead of a JavaScript port:
    - crossings come from kurbo's `PathSeg::intersect_line`; its hits are inclusive at segment ends, so the parameter
      is clamped and duplicate hits at one anchor are merged;
    - curved segments split with Craft's `EditSubpath::insert_at` (de Casteljau, so the shape is unchanged);
    - straight segments split along the line: Craft's `insert_at` would put the point at the cubic's parameter,
      which is not the crossing on a straight segment;
    - several splits on one segment are made from the last back, with the parameter rescaled;
    - cut ends become corners, their arm on the cut side retracted;
    - pieces get `kind` `bezier`.
- **`native/app/src/main.rs`.**
  - Commands: `ToolRect` (U), `ToolEllipse`, `ToolLine`, `ToolKnife` (K), and the toggle `ToolSubtract`.
  - The rail gains the shape slot (it remembers the last shape used), the knife, and a second button under the pin:
    Subtract.
  - The Tools menu lists them all.
  - `ui.inspect`'s `canvas.tool` adds `shape`, `subtract`, `shapes` and `cuts`.
- **`native/app/src/canvas.rs`**: the Shape and Knife passes.
- **`native/app/tools/check.py`, step 14e, extended:**
  - Empty paper clears the selection; U and a drag make a new pen layer of four corners at the dragged box (one
    step, selected, back to Select).
  - K, then a ⇧-drag across that rectangle with a 2 mm rise: the cut lands level, all four cut ends at one height at
    the press's 35 mm, one step. The rectangle becomes two open pieces and the drawing keeps its extent. The knife
    stays the tool; Escape leaves it.
  - The save and reopen at the end now covers these layers too.
  - The replay helper (14c) can translate `append_shape_op` back to its HTTP request.
  - Pictures: `26-shape-rectangle`, `27-knife-drag`, `28-knife-cut`.

### Commands run, with real results

- `zsh native/app/bundle.sh`, twice: `built …/native/app/dist/AxiBridge Native.app`, `Info.plist: OK`. `dist/` is
  git-ignored.
- `cargo test` in `native/document`: 22 passed, 0 failed.
- `cargo build --release --bin axdoc`, then `docops.py shape-ops pen-gestures`:
  - `PASS shape-ops family 12 steps (2 refused on both sides)`;
  - `PASS pen-gestures family 17 steps`;
  - "all scripts identical".
- `cargo build --release` in `native/app`: clean on the first try, 10.5 minutes.
- `check.py` (document mode), two runs:
  1. FAIL 14e: my check wanted the cut at exactly y = 35.000000. It came out at 34.99999727, the press point having
     passed through screen points. All four cut ends were at that same height, so the snap worked. The check now
     tests that the ends are level and within 0.05 mm of 35.
  2. 20 of 20 passed, in 61 s.

### Choices made

1. **`append_shape_op` is ported now**, not later. The web Shape tool's Subtract, and its add onto a shape or brush
   layer, go through it. Python's Session has the same operation, so it got a parity script.
2. **Keys:** U for the shapes (Photoshop's) and K for the knife. The web app has no tool keys.
3. **The Shape tool lets go of R, O and L.** In the web app those keys pick the shape kind while the Shape tool is
   active; here the rail's flyout and the Tools menu pick it. Claiming plain letters would also have needed the
   tool to give V, P, N, U and K back to the tool commands. E is the one key the tool claims.
4. **The knife snaps Shift to 15°**, as the web knife and the lead's brief ("Shift snaps the cut angle") say. The
   pen's own ⇧ stays Craft's 45°.

### Differences from the web tools (for Ian to judge)

1. **No R, O, L keys** in the Shape tool (choice 3).
2. **The knife shows no anchors** of the layer it cuts: the pen layer's overlay is not drawn under the knife. The web
   knife is a mode of the pen, so its anchors show.
3. **The knife is a tool of its own** (K, its own rail button). In the web app it is one of the Pen's modes, next to
   Bézier, Curvature and Sketch.
4. **Shapes are clamped to the bed**, as on the web. Pen anchors are not (difference 8 above).
5. **The Shape tool's Subtract has no Pen counterpart yet.** The web pen's own E (subtract a pen path) is not built.
   `append_shape_op` is ready for it.

### What Ian should try by hand

1. U and drag a rectangle; ⇧ for a square; ⌥ from the centre. In the rail flyout, Ellipse and Line.
2. With a pen layer selected, drag a rectangle: it is added to that layer. Press E (or the minus button) and drag
   again: the layer turns into a "Shape (add/subtract)" mass with a bite out of it. Then Cmd+Z: one step back to the
   pen layer.
3. K across a pen path; ⇧ for 15° steps. Then the Pen with ⌘: the pieces' ends can be dragged apart.
4. The rail: is a shape slot with a flyout, plus pin and minus buttons underneath, the right amount of chrome?

### Unverified

- **Nothing was checked by hand.**
- **Not scripted:** ellipse, line, ⌥ from centre, ⇧ square, Subtract, an add onto a shape or brush layer, the knife
  on a curved segment or a closed curve, several crossings on one segment, the knife on a moved or grouped layer.
  The knife's handling of curves is untested anywhere.
- **Engine mode was not run.** `POST /api/layers/{id}/shape_op` is the endpoint Python already serves.

**Knife tests (2026-11-22, third round):**
- Five unit tests now cover the cutting function (`cargo test --release` in `native/app`, `pen::knife_tests`): a curved open path, a closed curve, two crossings on one segment, a cut through an anchor, and a layer placed turned 30°, scaled 1.5 and moved. They check that the pieces trace the shape within 0.001 mm and that every cut end lies on the cut line (1e-6 mm). All 5 pass, all 7 app tests pass, and `check.py` passes 20 of 20.
- They found one bug, now fixed. With three or more crossings on one segment, the knife rescaled each later split by the previous split's rescaled parameter instead of its place on the whole segment (`pen_ops.js` keeps the original). On an S curve a cut end came out 0.0066 mm off the line.
- Each crossing of a curve is now also refined with Newton's method on the signed distance to the line. This guards against kurbo's closed-form root drifting where the curve is steep; it was not what the S curve needed. `store_cut` now goes through a pure `cut_subpaths`, which is what the placed-layer test exercises.
