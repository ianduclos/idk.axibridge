# Tools and library, what was left: results (branch `native/toolsmore`, 2026-11-23)

The brief's list from `RESULTS-tools.md` and `RESULTS-library.md`, in its order, then the Layers panel, then the lead's
mid-run request (the status bar's zoom). Document mode throughout. **Nothing here has been tried by hand**: all input
in the check is synthetic, on a window in the back. Placement choices are first placements for Ian to judge; the main
window's layout is unchanged (new controls sit in the existing tool strip, dialogs, the bench column and the row menu).

## What was built, file by file

### App (`native/app/src`)

- `pen.rs` (shared with the first wave's pen; edits local):
  - **The pen's own Subtract.** `Scene::commit_subpath` is the web pen's `commitPenSubpath`: with Subtract on, a
    finished path is a `subtract` shape op on the selected pen, shape or brush layer (`append_shape_op`, a pen or brush
    layer converts in the same undo step); with Subtract off, an `add` op on a selected shape or brush layer, one more
    subpath of the selected pen layer, or a new pen layer. `store_draft` and Sketch both go through it.
  - With Subtract on and nothing to bite into, nothing is stored, the status says so, and the anchors placed go back
    to the pen as an open draft (`reseed_refused`), so the work is not lost.
  - E flips Subtract in the Pen too (the tool claims E; the `ToolSubtract` command now also owns E as its default
    shortcut, because a tool's claimed key reaches it only while the canvas has focus: after a click in the Layers
    panel, E did nothing — found by the check). The subtracting draft is dashed over in the theme's guide colour (the
    web pen turns it rust). `Scene::flip_subtract` is the one place that flips it.
  - `#[path = "pen_sketch.rs"] mod sketch;` and one line in `pen_pass` hand the pass to Sketch mode.
- `pen_sketch.rs` (new, a child module of `pen`): **Sketch then fit.** A freehand drag sampled on the bed (0.2 mm
  steps, clamped to the bed, at most 20 000 samples, a click or a wobble under 1 mm ignored), closed when the ends
  meet within 2 mm on a stroke of 8 mm or more, fitted by `axibridge_engine::curvefit::fit_bezier` at the strip's
  Detail (0.5 by default) and stored as one pen subpath through `commit_subpath` (one undo step; subtract needs a
  closed stroke, as on the web). The fit keeps the fitter's joins and `kind: "bezier"`, mapped into the layer's frame.
  **Detail refits the latest sketch** in place, every refit under the sketch's own coalesce token (one undo step for
  the whole run, the sketch itself the step before), one request in flight (`pen_flush`). The refit ends when the
  subpath changed elsewhere (compared on the bed within 1e-6 mm), another layer is selected, the next sketch, a mode
  or tool change. ⌘ edits anchors (Direct Selection) in Sketch mode; with no key held a press always sketches.
  Entering Sketch with a path being drawn stores it first (pen-v2 ruling 14). 2 unit tests.
- `pen_modes.rs`: Sketch's state in `Modes`; **brush presets merged** (`merged_effects`): the steps any brush sets are
  replaced by the new brush's, placed where the first of them was (at the start when there was none), and the layer's
  own steps stay in their order; plain takes the brush steps away. `apply_brush_as(true)` is the old replace. 1 unit
  test.
- `tool_options.rs`: the Pen's mode segment gains **Sketch** and its **Detail** slider; "Subtract (E)" shows while
  subtracting; Draw's strip offers **Replace all effects** after a merge that kept the layer's own effects.
- `fill.rs`: **Fill on the timeline's frame.** The face was already found on the drawing shown (the frame at
  `master_t`); the commit now carries `master_t` (the drawn one), so the document's own search (agents) resolves at the
  same frame as Python's `preview_fill_face`; the message says which frame.
- `quick.rs` (new): **stars narrow the quick lists** (`quickModules`): New Layer gets a Starred / All switch (on
  Starred when anything is starred; the Draw entries always show); the inspector's Add effect lists the starred
  effects plus **All effects…**, which opens the Module Library on Effects. 1 unit test. Hooks: `browser.rs` (the
  switch and the filter), `inspector.rs` (`Input.starred`, the narrowed entries), `library.rs` (opens on Effects),
  `main.rs` (`starred` in `Input`, `modlib.watch()` before it: the window's copy of library.json was only re-read
  while the library dialog was open — found by the check).
- `library_keys.rs` (new): **keyboard navigation** of the Module Library's list: ↑ ↓, Home, End, the list scrolls to
  it; not while a popup has the keys. 1 unit test. Hook: two lines in `library.rs`.
- `bench_presets.rs` (new, a child module of `bench`): **presets offered in the bench**: a Preset select (Defaults and
  the module's named presets) in the bench column of the generic bench (every generator without an instrument,
  Magnetic field included) and Gesture Studies; a pick sets the current try to `library::resolve` (defaults, the
  preset, image inputs kept) and redraws, as a dial would. Territory and Synthesis offer none (a kept frozen recipe
  with strokes, a score). Saving stays in the Module Library. Hooks: three lines in `bench.rs` (incl. `watch()`).
- `gallery.rs`: Save to Gallery captures the selected layer **at the frame shown** (`master_t`), and a selected
  **group** (a kept bench group) as one asset. `library.rs` control: `gallery.save` takes `master_t` and `group_id`.
- `agent_uses.rs` (new): **usage counted for agents' changes**: `doc.apply` and `doc.request` record the uses
  `library::uses_of` finds once the document took the change; a coalesced regenerate run counts once (`api.py`'s
  `continuing`). `uses_of` now records `shape` for a shape op, as `api.py` does (it recorded the pre-conversion
  generator). Hook: two lines in `control.rs`.
- `show_only.rs` (new): **Show only this layer** (Alt-click on an eye): one undo step through the new document
  operation; Alt-click it again while it is still the only one shown and the eyes come back as they were (one step);
  Escape during an Alt sweep undoes it. Keyframes are left to their master. Document mode only. Hook: `layers.rs`.
- `layer_pens.rs` (new): **pen colour swatches in the row menu**: "No pen" and every library pen with its swatch;
  a pick gives the pen to the selection in one step (`assign_pen`). The rows, the inspector's picker and the Pens
  dialog already had swatches. Hook: `layers.rs`.
- `real_size.rs` (new, the lead's request): **the status bar's zoom reads a percentage of real size** (100 % = a
  millimetre on the paper is a millimetre on this screen) **or Fit** when the view is fitted; typing a percentage or
  "fit" and Enter zooms; **View › Print Size is the real size** (the canvas's `screen_ppi` is the screen's real
  device ppi). The screen's size comes from CoreGraphics (main display: `CGDisplayPixelsWide` / `CGDisplayScreenSize`;
  here 5.02 points per mm, 127.5 per inch), else Craft's 72 ppi. 1 unit test. Hooks: one line in `canvas.rs`, the status bar in
  `main.rs` (Craft's `StatusReadout` replaced: its info items had nothing to show).
- `main.rs`: module lines, the Subtract label/shortcut, `ui.inspect`'s `canvas.tool.sketch`.

### Document (`native/document`)

- `src/visibility_ops.rs` (new, `#[path]` child of `ops`): `set_visibility {id: bool}` — several eyes in one undo
  step, each written as `update_layer`'s `visible` writes it (`inherited_visible` true), validated first (unknown id,
  an animation key shown, nothing to change: refused, no step). 1 unit test. `replay.rs` (op, `@N` keys), `http.rs`
  (`POST /api/layers/visibility`, document only), `ops.rs` (module line).
- `src/gallery.rs`: `capture_at(state, pens, id, master_t)` (tweens materialised, clip-follow layers regenerated, as
  `Session.gallery_capture(layer_id, master_t)`; `capture` is `capture_at(.., None)` and unchanged for every
  non-tween layer) and `capture_group` (a group's visible layers, nested groups included, one asset named after it;
  Python has no group capture: origin kind `layer`).
- `parity/docops.py`: `set_visibility` on a Python `Session` (Python has no such method: the reference is one
  `_checkpoint()` and `update_layer`'s field writes per layer) and a `show-only` script (9 steps, 2 refused).

### Engine (`native/engine`)

- `src/project.rs`: `LoadedProject::geometry_at(master_t)` (additive): the source geometry a resolve at `master_t`
  starts from (clip overrides, tweens materialised), for the gallery's frame capture.

### Elsewhere

- `axibridge_mcp/native.py`: the native target answers the engine's `/api/module-library*` and `/api/gallery*`
  routes through the `library.*` / `gallery.*` control methods (the gallery's prepare-then-save kept in the client;
  layers only; thumbnails and previews refused). `docs/MCP.md` says so. `tests/test_mcp_native.py`: 2 tests. No
  change under `axibridge/`.
- `native/app/tools/check_toolsmore.py` (new) and `check.py`: step **14t** (a lazy wrapper and one line), and one
  line in 14h (an agent's change now counts as a use, so its baseline is read after it).

## Commands run, with real results

All with `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config/projects (check.py's own), temporary ports,
simulator only. The machine was shared (load average 30 to 37): the cold release build took about an hour, each
rebuild 10 to 40 minutes.

| # | command | result |
|---|---|---|
| 1 | `cargo test --release` (document) | **66 passed**, 0 failed |
| 2 | `docops.py` the 11 synthetic-fixture scripts | **11 PASS**, "all scripts identical" (`show-only` 9 steps, 2 refused on both sides; fill-face within 1e-6 mm as before). The scripts on `~/AxidrawProjects` copies were not run. |
| 3 | `door.py` | "door layers identical to Python's" |
| 4 | `pytest tests/test_mcp_native.py tests/test_mcp_freshness.py tests/test_mcp_wiring.py` | **18 passed** |
| 5 | `cargo build --release` (app) | first: 2 errors (`id_salt` needs `Props`; egui's `Memory::any_popup_open` is private), fixed; then clean (one old warning) |
| 6 | 14t alone (a scratch wrapper running 1, 14t, quit) | 13 runs. App defects found and fixed: E not reaching the tool (now a command shortcut); stars and presets not seen until the Library dialog opened (`watch()` where read). Check-script fixes: pointer over the canvas, a coalesced drag counted by undo not revisions, a click on a curve's real midpoint, the real module labels, the Add effect select scrolled into view, a pen layer cannot tween in Rust (a rectangle animated instead), the frame compared with the drawing at its own time, a retried click while New Layer settles. Last: **PASS** |
| 7 | `check.py` (document, full) run 1 | 21 of 22: 14h failed ("the apply counted as a use": an agent's regenerate is now counted too). 14h's baseline moved after it. |
| 8 | run 2 | 24 of 25: 14t failed on the brush (14j leaves Draw's brush on tube). 14t now starts from plain. |
| 9 | run 3 | 24 of 25: 14t's own New Layer case assumed Lissajous unstarred; 14h stars generators of its own. 14t now picks an unstarred one. |
| 10 | run 4 | 25 of 26: **14k** failed ("the list narrowed to Flow field"): with a star present, New Layer's typed search hid unstarred generators. App fixed: stars narrow only while the search is empty; a typed name searches every generator. |
| 11 | run 5 | **29 passed, 0 failed, 0 skipped, 149 s** |
| 12 | `cargo test --release` (app) | **33 passed** (incl. the new sketch, merge, quick, keys and real-size tests; a 16 668-sample sketch fits in 21.7 ms) |

## Choices made

1. **Pen add onto shape and brush layers** now follows the web (`commitPenSubpath`): an `add` shape op. Before, the
   native pen made a new pen layer when a shape or brush layer was selected.
2. **A refused subtract keeps the draft** (reopened as an open path) instead of dropping it; the web keeps it too.
3. **E is Subtract's shortcut everywhere** (it flips the shared Subtract for the Pen and Shape tools), not only while
   the canvas has focus. The command is now labelled "Subtract" (was "Shapes Subtract").
4. **Sketch mode: a press always sketches** (⌘ edits); the web lets a press exactly on an anchor drag it.
5. **Brush merge order**: the brush's steps where the first brush step was, else first; "Replace all effects" is the
   old replace, shown only after a merge that kept something.
6. **Show only** remembers the eyes before it for the way back (Photoshop); the document has a general
   `set_visibility` (one step), not a "solo" flag.
7. **Quick lists**: New Layer, a search dialog, gets a Starred / All switch (Starred by default when anything is
   starred) rather than hiding unstarred generators outright, and a typed search always looks through every generator; Add effect, a select, gets "All effects…" to the Module
   Library (the web's Browse…).
8. **Gallery group capture** is native only (Python has none); the asset's origin says `layer`, module the members'
   when they share one.
9. **Zoom**: Craft's "100%" (View menu, ⌘1) still means one device pixel per millimetre; the field's 100 % is real
   size, as is Print Size. The main display is measured; a second screen of another density is not.

Placement (first placements, Ian's): Sketch and Detail in the Pen's existing tool strip; Replace all effects in
Draw's strip; the Starred / All switch under New Layer's search; the bench's Preset select above its controls; pen
swatches in the Layers row menu. Alternatives: Detail in the Inspector's pen row; a star toggle per row in New Layer;
presets in the inspector (as the web) instead of the bench and the library.

## What Ian should try by hand

1. Select a pen layer, P, E (the minus lights), draw a closed path inside it: a bite. ⌘Z: the pen layer back. E with
   nothing selected and Enter: the anchors stay.
2. P, Sketch in the strip, draw a loop freehand: an editable closed path. Drag Detail: the anchors thin or follow
   closely live; one ⌘Z takes the whole drag. ⌘-drag an anchor of the sketch.
3. A drawing layer with an effect of its own: N, Brush tube: the tube joins the effect. Replace all effects.
4. Alt-click an eye; Alt-click it again.
5. Star a generator and an effect in the Module Library: New Layer opens on Starred; Add effect lists the starred
   ones and All effects…; in the library, ↑ ↓.
6. A bench of a generator with a preset: Preset › the preset; Keep.
7. Animate a layer, scrub to a frame: Layer › Save to Gallery saves that frame; G fills a face of that frame. Select a
   kept bench group: Save to Gallery saves the group.
8. The status bar: Fit, then View › Print Size (100 %): hold a ruler to the screen.
9. The row menu of a layer: the pens with swatches.

## What is left (a fresh agent can continue from here)

1. **Fill on a sheet preview** (the Sheets workspace): not built. The web has no such feature; it would be a click on
   a sheet cell filling the face of that cell's frame (`master_t` of the cell, its offset on the page).
2. **The footer's Photoshop buttons** (adjustment, mask, style, link): the pinned Craft's `show_footer` still draws a
   fixed array of seven with no option to leave any out (checked at `crates/layers/src/ui/panel/footer.rs`); link and
   mask are greyed, adjustment and style open empty menus. Needs a framework change.
3. **Sketch**: no rubber stroke smoothing preview of the fit while dragging; Repeat is ignored (as the web).
4. **Show only** on a group's eye is refused with a status line.
5. **Presets in Territory and Synthesis benches**; saving a preset from the bench (the library dialog saves from a
   kept layer).
6. **Engine mode**: Show only, the row menu's pen pick through `assign_pen`, Sketch refit and the gallery frame are
   document-mode features (engine mode says so or patches per layer).
7. **Real size on a second display**: the main display's density is used for every window.
8. Usage: an agent's change that the window itself also makes (rare) is counted on both paths only once each.

## Unverified

- **Nothing was tried by hand.**
- The pen-editing cases (Auto Add/Delete, Convert Point, continue, ⌘ marquee + Delete, a moved layer, a moved group)
  are scripted with synthetic input only.
- The CoreGraphics real-size reading was checked on this Mac's built-in display only (5.02 points/mm); an external
  monitor that reports no physical size falls back to 72 ppi.
- The bundle (`bundle.sh`) was not rebuilt.
- Sketch fits and refits on the window's thread: about 22 ms for a 16 700-sample stroke, so a Detail drag over a very
  long sketch may stutter; a thread like the Fill tool's refit would remove that.
- Pictures looked at: the subtracting draft (dashed, "Subtract (E)" in the strip, the rail's minus lit), the sketch
  refit (a smooth two-anchor loop at Detail 0), the New Layer browser on Starred, Print Size at 100 % (a 40 mm circle
  about 200 points wide). Run 5's folder: the scratchpad's `shots/full5`.
