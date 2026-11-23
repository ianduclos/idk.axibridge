# Tools and file loose ends: results (branch `native/tools`, 2026-11-22)

The brief's five parts, in the order built: the Fill tool, region and occlusion on the canvas, File > Versions… with
its agent methods, the Pen's modes and Draw's brushes (part), and opening a document from Finder. **Nothing here has
been tried by hand**; input in the check is synthetic. Placement choices are first placements for Ian to judge.

## What was built, file by file

### Engine (`native/engine`)

- `src/curvefit.rs` (new): `axibridge/curvefit.py` ported (Schneider fit with up-front corner detection, the 2000-anchor
  cap, Detail 0..1 → 2.0..0.05 mm tolerance, `PenAnchor`-shaped output). Not bit for bit: numpy sums pairwise, this sums
  in order; seen difference 1.6e-14 mm. 4 unit tests (square keeps 4 corners, circle within tolerance and smooth at
  three Details, open stroke ends, NaN refused).
- `src/face.rs` (new): `fill_geometry.find_face` / `fit_face` and `Session.preview_fill_face`'s checks, on GEOS as
  shapely calls it: node all resolved segments (`unary_union`), Gap repair (dangling ends, Dijkstra over the line graph
  so a branch's own bend is not a gap, nearest non-covered connector), `polygonize`, smallest face strictly containing
  the click, the same limits (20k input / 50k noded segments, 250k bbox pairs by a sweep, 2M gap comparisons, 20k ring
  vertices, 2000 anchors) and the same refusal messages; `fit_face` samples long edges at ≤ 0.5 mm, fits each ring, and
  refuses a fit that changes topology, holes or strays beyond tolerance (Hausdorff); `check_capture` (the click inside
  the fit, the pen draws exactly the fit). 3 unit tests (square with hole and the hole itself, Gap bridging a 1 mm
  opening, crossing lines).
- `src/geom/poly.rs`: two GEOS calls added, `polygonize` and `hausdorff_distance` (additive, end of file).
- `src/lib.rs`: `pub mod curvefit; pub mod face;`.

### Document (`native/document`)

- `src/fill_ops.rs` (new, `#[path]` module of `ops.rs` like `door_layer.rs`): `Document::add_fill_layer`, ported from
  `Session.add_fill_layer`. Validates before anything changes (unknown fill, Fill and Outline both off, stale
  `revision`, bounds, no face, a refused fit: no step, no revision); one undo step makes a "Found face" pen layer
  (`{subpaths, flatten_tol: 0.05}`, identity transform) with the fill effect's catalog defaults and `outline`. The app
  sends the `subpaths` it found on the drawing of `revision` (checked again here); without them (agents, parity) the
  document resolves its state exactly and finds the face itself. 1 unit test.
- `src/version_ops.rs` (new): `Document::delete_version` (named versions only; the dated list thins itself; unkept
  work until the next save, whose GC removes the pieces), and `keep_version`, `restore_version`, `delete_version`,
  `versions` as JSON operations. 1 unit test.
- `src/replay.rs`: `add_fill_layer` in the vocabulary; the version operations dispatched first.
- `src/http.rs`: `POST /api/layers/fill` (the engine's route and body), and the document's own version routes
  `POST /api/versions {name}`, `POST /api/versions/list`, `POST /api/versions/{id}/restore`, `DELETE /api/versions/{id}`.
- `src/ops.rs`, `src/lib.rs`: one module line each.
- `parity/docops.py`: a `fill` fixture (pen squares, a ring, a four-arc circle, an open square with a 1 mm gap) and a
  `fill-face` script (8 fills incl. Gap bridging and a hole, 3 refusals, undo/redo), compared within 1e-6 mm for that
  script only (`TOLERANT`): the fitted layers' hashes are set aside and their params compared within the tolerance;
  everything else, and every other script, still bit for bit.

### App (`native/app`)

- `src/fill.rs` (new): the Fill tool (G, paint-bucket in the rail and the Tools menu). Hover finds the face off the UI
  thread (one search at a time, newest pointer next, a result for an older drawing dropped) and draws its rings in the
  accent (holes dashed). A click inside the highlighted face stores it at once; a click before the face is found waits
  and stores it when it comes; with Gap > 0 the repaired face is shown first and a second click stores it (the web
  rule). A search over 0.15 s shows "finding the face… N s · Escape stops it" in the status bar and the options bar,
  with a Stop button; Escape stops waiting, a second Escape leaves the tool. While the face just made is the selected
  layer, Detail refits it (off thread; one coalesced regenerate token per slider gesture, so one undo step) and Fill or
  Outline restyle it (one patch); otherwise they are the next face's style. Outline is forced on with Fill None.
  Document mode only (the engine path is not wired; the status says so).
- `src/occlusion.rs` (new): what occludes what. With the Select tool and one lead layer, the layers it masks (an
  occluder) or reshapes (a region) are outlined dashed in the accent, the layers masking it (or regions over it) in the
  warning colour, and a legend in the canvas's corner names them ("occluder: masks Curve, Ring (2 below)", "masked by
  …", "under the region …"). The rules are the compositor's (`compose.py` steps 1 and 2: groups A–D, receives,
  visibility, animation keys left out). 1 unit test. The **controls** were already complete in the inspector's "Pen &
  occlusion" row (`layer_form.rs`: occluder, receives occlusion, region, boundary cut/continuous, margin, A–D group
  toggles for "occludes into" and "receives from"), so nothing there was changed.
- `src/versions.rs` (new): File > Versions… (document mode), a dialog: Keep This Version (a name field), Named
  versions with Restore and Delete (asks: "Delete: click again"), the dated list with Restore (greyed when its pieces
  are not at hand). Every action runs on a thread against the document host and shows "Keeping… 0.3 s" while pending.
- `src/pen_modes.rs` (new): the Pen's mode, Bézier or Curvature (Craft's `PenMode::Curvature`; the anchor overlay
  follows with `PathTool::Curvature`), and Draw's brush presets from `draw.js` (plain, sketchy, tube, wobble, response
  with eyelets before parasite_line on the open centerline). A new drawing layer takes the brush's source params and
  then its effects (the web app's two steps); picking a brush with a drawing layer selected restyles it.
- `src/tool_options.rs` (new): the tool's options in a strip floating over the canvas's top edge (an egui `Area`, the
  rail's side), only while Fill, Pen or Draw is the tool: Fill / Outline / Gap / Detail / status; Pen mode (segmented);
  Brush (select).
- `src/finder.rs` (new): opening a document from Finder (H5). **Not** an application delegate: this winit build
  registers its own and panics ("tried to get a delegate that was not the one Winit has registered") when another is
  set; DOCUMENT.md H5's note that winit registers none is out of date. Instead an observer object (objc2
  `define_class!`) made at the top of `main` installs an Apple Event handler for Open Documents (`aevt`/`odoc`,
  `NSAppleEventManager`) when `NSApplicationWillFinishLaunchingNotification` fires, AppKit's documented moment, before
  the launch document is sent. The handler reads the direct object's file URLs into a queue; the window opens the
  newest as File > Open does (the unkept-work question first). `app.open_urls {paths}` (control channel) builds an
  Open Documents event and hands it to the installed handler, for the check.
- `Cargo.toml`: objc2 0.6.5, objc2-foundation 0.3.2, objc2-app-kit 0.3.2 as macOS dependencies (the versions winit
  already locks; minimal features).
- Shared files, small hooks only: `main.rs` (modules, `ToolFill` and `Versions` commands, Scene fields, the rail slot,
  the Tools and File menu rows, the Finder queue, `canvas.tool.fill/versions/occlusion/finder` in
  `ui.inspect`), `pen.rs` (`Tool::Fill`, `line_look` pub, the overlay's path tool from the mode, a new drawing layer's
  params through the brush), `canvas.rs` (the Fill pass, the tool strip, the occlusion overlay), `local.rs`/`backend.rs`
  (`shown_rev`), `control.rs` (`doc.versions`, `doc.keep_version`, `doc.restore_version`, `doc.delete_version`,
  `app.open_urls`).
- `tools/check_tools.py` (new) and `tools/check.py` (a lazy-import wrapper and one step line): step **14h**.

### Elsewhere

- `docs/MCP.md`: the native target's fill and version routes. `tests/test_mcp_native.py`: one test that they go
  through `doc.request`. No change under `axibridge/`.

## Choices made

1. **Fill finds the face in the app, the document checks it.** The app searches the drawing it shows (its lines, off
   the UI thread) and sends the fitted rings with that drawing's revision; the document refuses a stale revision and
   re-checks the fit (`check_capture`). Without rings the document resolves exactly and finds the face itself, which is
   what agents and the parity harness use. Python resolves at commit time instead; this keeps the window responsive.
2. **The fill search uses the canvas's lines** (Fast resolve when interactive, Exact after a second). A face can differ
   from Python's by under 0.05 mm where Fast and Exact differ (polygon modules only). The parity script uses Exact.
3. **Keys:** G for Fill (Photoshop's paint bucket), P/N as before. The web app has no tool keys.
4. **Placement (first placements, Ian's to judge):** Fill is a rail button and a Tools menu row; the tool options are a
   strip floating over the canvas's top edge (alternatives: Craft's options bar, a layout slot that pushes the canvas
   down, which made the canvas jump on every tool change; an Inspector tab); Versions is a dialog (alternatives: a
   panel tab, a workspace); the occlusion view is an overlay and a legend over the canvas with Select (alternative: a
   column in the Layers panel).
5. **Occlusion and region controls were already complete** in the inspector's "Pen & occlusion" row; the new part is
   showing on the canvas what occludes what. Nothing there was rearranged.
6. **Detail on the face just made** refits it with one coalesced token per slider gesture (one undo step); Fill and
   Outline restyle it with one patch each, as the web app does.
7. **Versions' delete is not undoable** (it is not an edit, as keeping is not); the dialog asks twice. Its pieces stay
   until the next save's garbage collection, so an unsaved delete loses nothing on disk.
8. **The Pen's Curvature mode is Craft's own** (`PenMode::Curvature`), not a port of the web curvature mode.
9. **Parity for fill is tolerant (1e-6 mm)**, for that script only; the fit sums in a different order from numpy.
10. **The hook rewriting large file writes** in this session corrupted three writes (one landed: a broken line in
    `curvefit.rs`, caught by the compiler). Files were written in pieces after that; worth knowing for the next agent.

## What Ian should try by hand

1. Some closed shapes and crossing lines; G; move over them: the face under the pointer lights up blue (holes dashed).
   Click: a "Found face" pen layer, selected. Fill Hatch before clicking: the face comes hatched. Cmd+Z: one step.
2. With the face just made still selected, drag Detail: the anchors thin out or follow closely; one Cmd+Z undoes the
   drag. Change Fill or untick Outline: the face restyles.
3. An open shape with a small gap: Gap 1.5, click once (it shows the repaired face), click again (it stores it).
4. A large drawing: the strip and the status bar count seconds while a face is being found; Escape stops it.
5. Select an occluder or a region: the layers it reaches are outlined, and the legend names them; select a layer
   under one: what masks it is outlined in the other colour. Toggle the A–D groups in Pen & occlusion and watch.
6. File > Versions…: name and keep a version, edit, Restore it (Cmd+Z takes the restore back), Delete (twice).
7. P, then Curvature in the strip: clicks make a flowing curve. N, Brush tube or response: a stroke makes a tube.
8. With the bundle built from this branch registered by Launch Services, double-click a `.axibridge` in Finder, with
   the app closed and with it open.

## Commands run, with real results

All with `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config and projects (check.py's own), temporary ports,
simulator only. The machine was shared (load average 15 to 42): release builds took 9 to 64 minutes.

| # | command | result |
|---|---|---|
| 1 | `cargo test --lib -- curvefit face` (engine) | first run: compile error, a line of `curvefit.rs` corrupted by the write hook; fixed; **7 passed** |
| 2 | `cargo test --release` (document) | **53 of 54**: `door::tests::interrupt_stops_a_long_request` failed once under load (a timing test of the Python door, untouched here); re-run alone: **passed** |
| 3 | `docops.py fill-face shape-ops pen-gestures` | first: FAIL fill-face, a handle 16.66666666666667 vs 16.666666666666686 (the fit's summation order); with the script's 1e-6 mm tolerance: PASS |
| 4 | `docops.py` all 7 synthetic-fixture scripts | **7 PASS** (fill-face within 1e-6 mm, the rest bit for bit). The scripts on real projects (they read `~/AxidrawProjects` copies) were not run. |
| 5 | `docops.py` + `door.py` | `door.py`'s log came back empty (run in the background behind docops; not re-run): **door parity unverified** this session; the door code is untouched |
| 6 | `pytest tests/test_mcp_native.py test_mcp_freshness.py test_mcp_wiring.py` | first: freshness FAIL (a `GET /api/versions` mapping the engine lacks; removed); then **16 passed** |
| 7 | `check.py` run 1 | 0 of 1: the app aborted at start: winit panics "tried to get a delegate that was not the one Winit has registered" (my first Finder route replaced NSApp's delegate). Rebuilt on an Apple Event handler. |
| 8 | `check.py` run 2 | 18 of 19: 14e (the earlier pen step) anchors 6.7 mm off: the options bar slot pushed the canvas down on P. Moved the options into a strip over the canvas. |
| 9 | runs 3 to 6 | 21 of 22 each, 14h's own scripting: Escape held by the hover candidate (app fixed: Escape leaves unless a search or click is waiting); ring selected by a canvas click inside it (check: by its Layers row); Versions dialog not closed by Escape (check: its Close); a curvature path appended to the selected pen layer (check: counts subpaths) |
| 10 | run 7 | **24 of 24**, 127 s; committed `671f221` |
| 11 | `cargo test --release` (app) | **21 passed** |
| 12 | run 8, after widening the occlusion outline | **24 of 24**, 104 s |

Pictures looked at: `48-fill-hover` (the square's face in the accent, the strip over the canvas's top edge),
`50-occlusion-overlay` (the ring selected, the square outlined dashed beside its ink, legend "occluder: masks Pen
(anchors) (1 below)"), `51-versions-dialog` (one named version with Restore and Delete, "Dated (0)").

## What is left (a fresh agent can continue from here)

1. **Pen subtract (the pen's own E)**: a finished pen path with Subtract on should go through `append_shape_op`
   (`{"kind": "pen", "mode": "subtract", "anchors", "closed": true}`) on the selected pen/shape/brush layer, as the
   Shape tool's rectangles do (`pen.rs` `store_shape`). Not built: the Pen still always adds.
2. **Sketch-then-fit with a Detail slider**: the fitter is ported (`axibridge_engine::curvefit::fit_bezier`); not
   built is the mode itself: a freehand drag in the Pen's Sketch mode, fitted (closed when the ends meet within the
   close ring), stored as one pen subpath; Detail in the strip refits the latest sketch with one coalesce token per
   slider gesture (the Fill tool's `fill_refit` is the pattern). Reference: `pen_sketch.js`, pen-v2 RESULTS rulings 4,
   13, 14.
3. **Fill in engine mode** is not wired (status says "needs document mode"); `POST /api/layers/fill` would need the
   engine's own preview/revision flow.
4. **Fill on sheets/tray previews and the timeline time** (`master_t`): the tool always fills the live frame.
5. **Brush presets on a drawing layer that already has effects** replace its whole effect list (as `draw.js` does);
   Ian may want them merged.
6. **The D7 marker** ("made with an older version of X") in the inspector, from stage 3 phase C, is not built.
7. **Versions dialog**: no preview of a version before restoring; restoring a dated entry whose pieces are only in a
   package the document no longer reads is greyed, not explained.
8. **DOCUMENT.md H5 should be corrected**: winit does register an application delegate; the route is the Apple Event
   handler (`finder.rs`). `native/README.md`'s "A double-clicked `.axibridge` in Finder does not reach the window yet"
   is now wrong; not edited here because README and BACKLOG are shared and the lead merges.

## Unverified

- **Nothing was tried by hand.** Synthetic input only.
- **Finder double-click** was not tried: the check hands an Open Documents event to the installed handler; AppKit's
  own dispatch after a double click, with the app closed and open, and whether Launch Services needs the bundle
  rebuilt (`bundle.sh`, not run), are untested.
- Fill's Gap > 0 review-then-click flow, the Detail refit drag and Fill/Outline restyling are not driven by the check
  (the document side of Gap is covered by parity, the refit by the regenerate coalesce path the pen already uses).
- The occlusion overlay with regions, groups A–D and portrait view is unit-tested (relations) but not pictured.
- `door.py` parity was not re-run this session (item 5 above).
