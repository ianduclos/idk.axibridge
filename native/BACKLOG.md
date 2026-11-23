# Native app: the basics, built in a loop

Ian's rulings (2026-11-19): build the basic parts of the native app in an automated loop,
**in batches of two or three items**, then stop and show him screenshots and what to try. Order
of the first items is his. He judges feel; scripted checks only prove behaviour.

Read first: `native/README.md` (build, engine contract, driving the app from a script) and
`docs/research/native-frontend-survey-2026-11-19.md` (why, and what the framework offers).

## The loop

For each item, in order:

1. Build it in `native/app`. The engine is the single resolve path: the app reads and edits
   through the HTTP API and adds no geometry of its own. Look at how the web frontend does the same
   thing (`axibridge/static/js/`) for the exact endpoints and the edit contract (preview while
   dragging, one stored change on release, so one undo step).
2. Extend the scripted check (step 0 below) with a scenario for it, and run the whole check.
3. Look at the screenshots yourself. A check that passes with a picture that looks wrong is a fail.
4. Commit (conventional style). Do not push without Ian asking.
5. After two or three items: stop. Report what was built, what the check covers, what only a hand
   on the mouse can judge, with screenshot paths. Rebuild the bundle (`native/app/bundle.sh`) so
   he can open it.

Stop early and ask when an item forces a design choice that is Ian's (layout, naming, what a
gesture does), or when the framework cannot do something without a workaround worth more than a
day.

Constraints that do not bend: never use port 2942 or the real config for checks (temporary ports,
`AXIBRIDGE_CONFIG_DIR` isolated); never save, modify or delete projects in `~/AxidrawProjects`
from a check (open only, or work on projects created inside the isolated run); no emoji in the UI;
the web app and its tests stay untouched and green.

## Step 0: the scripted check (do this before item 1)

`native/app/tools/check.py`, plain Python: starts the app with `--port`, `--control-port` and an
isolated config, runs scenarios through `ctl.py`'s protocol, asserts against the engine's API
(`/api/project`, `/api/compose/resolved`), saves a screenshot per scenario to a given directory,
quits the app, and fails if anything is left listening. First scenarios, all already known to work
by hand: open a project; click a layer row and see it selected; toggle an eye; drag an effect
slider and see one stored change; type a value into a number field; undo and redo (never yet
exercised by anyone: verify it); close. Screen positions should come from something sturdier than
hard-coded points where the framework allows it (`ui.inspect` exists in the automation crate;
PhotoCraft implements it, this app does not yet).

## Items, in Ian's order

1. **Full inspector.** Every parameter kind the web inspector renders from a module's JSON
   Schema (`axibridge/static/js/forms.js` is the reference): asset pickers
   (`json_schema_extra.format == "asset"`), colours, grouped and collapsed fields, view-dependent
   fields (`viewAxis`, `viewRotate`, `viewAngle`, `viewSize`), enums, bounded and unbounded
   numbers. Then the layer's own properties: name, pen, transform, visibility, effect enable,
   add, remove and reorder effects. The source's own parameters (generator layers) with
   regenerate.
2. **Layer operations.** Add a generator layer (module browser can be a plain list at first),
   delete, duplicate, reorder by drag in the Layers panel, rename. Groups if the panel's tree
   makes them cheap; otherwise note it and move on.
3. **File basics.** New, Save, Save As, Open with the engine's unkept-work flow (the load
   endpoints take a `recovery_action`; see `_guard_replacement` in `axibridge/api.py`), the
   recovery offer at start, and live sync: follow the engine's `project` SSE event and `edit_rev`
   so the native and web apps track each other.
4. **Canvas selection.** Click the drawing to select its layer, with a visible highlight;
   shift-click to add; click empty paper to clear. Then move and scale the selection on the
   canvas with the same preview-then-store contract.

## Next builds: benches and pen tools (Ian, 2026-11-22)

Ian: "tbh idc if old projects are picture perfect. today is a new day", then asked for the benches
and the pen tools in Rust soon, drawing on the Craft libraries. Rulings the same day: stage three
of the document stops after phase A (versions and cleanup in the library; no module revisions, no
Versions menu yet); benches and pen tools are built at once by two helpers. Consequence for all
work below: an old project must open and lose nothing, no more. No effort goes into making old
pieces look exactly as they did, into the old undo history, or into `flat` and `sentinel`.

5. **The Python door and the first bench.**
   - *The door* (`DOCUMENT.md` section F, stage 4 reduced to what benches need): a stateless
     worker `python -m axibridge.door` started by the app from the repo's `.venv`, speaking the
     parity harness's binary format over stdin and stdout: `hello`, `catalog`, `generate`,
     `apply`. A layer made through it is frozen into the document like any other, one undo step.
     With no Python the document still opens and edits; such a layer keeps its geometry and says
     it waits for Python. Engine mode is not retired yet.
   - *A bench* in the native app is a workspace that takes over the window for one generator:
     its drawing large, its few controls, dice and locks, a strip of recent tries, Keep as a
     layer (one undo step), and reopening a kept layer in its bench. This is also the first
     case of the layout rethink Ian asked for before more panels: build it for one real bench,
     show him, and only then generalise. The web benches are the reference for behaviour, not
     for layout (`docs/MODULES.md` "Client-engine benches", `static/js/territory_bench.js`).
   - *First bench: Territory, ported to Rust.* Its engine is 3.2k lines of JavaScript
     (`axibridge/static/js/territory/engine.js`, parity pinned today by
     `tests/test_territory_engine_js.py`); port it into `native/engine` as a source module and
     check it against the JS engine on fixed seeds, inside 0.05 mm (Ian's limit), not bit for
     bit. Live dials should redraw as they move; that is the point of doing it in Rust.
   - *Second bench: one research bench through the door* (Gesture Studies), to prove the bench
     shell works when the engine is Python. Slower dials are accepted there.
   - Check: one broad path added to `check.py` (open the bench, move a dial, shuffle, keep,
     reopen the kept layer, undo), plus door parity (a layer made through the door equals the
     same layer made by a Python `Session`).

6. **Pen tools on the canvas.**
   - Start from the Craft libraries, not from the web app's JavaScript: `crates/draw` (pen and
     transform tools, `Knot` / `EditSubpath`; the `draw` feature is already on in
     `app/Cargo.toml`) and the canvas's `CanvasTool` trait and `ToolHost`
     (`crates/ui-canvas/src/canvas/tool.rs`). The tool reports edits (Begin / Update / Commit /
     Cancel); the document owns the layer.
   - The document side: the `pen` source keeps its anchors in params (`axibridge/sources/pen.py`,
     already ported to the engine); add the operations a pen gesture needs (new pen layer, add
     and move anchors and handles, close, delete an anchor, continue a path) with one undo step
     per gesture through the existing coalesce keys. Same for `drawing` (freehand strokes,
     `sources/drawing.py`).
   - Order: pen (click and drag anchors, bend, close, Enter commits, Escape cancels, back to
     Select unless Repeat), then freehand draw, then shape, then knife. Fill comes last and
     needs face-finding in the engine (GEOS is there). Curve tolerance defaults to 0.05 mm.
   - What the web pen does that Ian accepted is the behaviour reference
     (`docs/superpowers/plans/2026-10-22-pen-v2-RESULTS.md`); where the Craft tool already does
     something well its own way, keep the Craft way and list the difference for Ian.
   - Check: one broad path in `check.py` (draw a three-anchor path, bend one, undo to nothing,
     redo, freehand stroke, save and reopen), with pictures. The feel is Ian's to judge by hand.
   - State (2026-11-22, branch `native/pen-tools`): Pen and freehand Draw built on the Craft pen and
     path overlay, check step 14e green; shape, knife and fill not started. Report, choices and every
     difference from the web pen: `native/app/PEN-RESULTS.md`. Not yet tried by hand.

7. **Pens** (2026-11-22, branch `native/pens`): the library editor (File > Pens…, a dialog as a first placement),
   pens on layers (picker swatches, one undo step for several layers, colour, width and opacity on the canvas),
   the shared `pens.json` written through the engine's routes or atomically, holder-calibration shifts in the Plot
   dialog's passes. Report and what to try by hand: `native/app/PENS-RESULTS.md`. The calibration wizard itself is
   not built (it plots); what it would need is in the report.

## Window shape: Ian's picks (2026-11-20, layout page)

Not a final design; the direction his answers point in. **Ruling, 2026-11-20, later:** hold the
remaining layout work (parameter palette, keyframe lanes, plot arrangement, panels that appear
only when used) until the benches exist in the native app: "we can figure out the ideal way to
sort the clutter when we have something closer to the app".

- A stack reads as a **list**, not a chain. Liked: the stack as one-line rows in the side panel
  with one step open at a time, and parameters on the canvas (a palette for the selected step,
  handles on the drawing for spatial ones).
- The bottom bar is undecided ("unsure, not closed"). The device chain and the workspace
  switcher were left unmarked.
- The timeline is on screen only when animating. He is open to keyframes sitting to the right of
  the parameter rows (parameter list with keyframe lanes beside it).
- Trays: open to the plot workspace, the side panel, or their own window; not the bottom zone.
- While plotting, always visible: the drawing with the pen position, the time left, the next pen
  change, a stop button. The tray only when the project uses trays at all. Editing controls can
  go away.
- Instant feedback from a Rust engine might change the pick. Unanswered: which shape to build
  first, what is missing from all five.

## Project file: direction (Ian, 2026-11-20)

Proposed for the Rust app; not designed in detail. Old projects import one way; the web app's
format is untouched.

- One document: a package Finder shows as a single file, a plain folder inside.
- Readable description as text; geometry stored as binary numbers, SVG only as an export.
- Versions inside the file (snapshots, recovery points, undo history, sharing stored pieces by
  content): "sounds interesting".
- Each layer records the module version that made it, and the file keeps the last resolved
  drawing, so old pieces open as they looked: "sounds right".
- No plot journal as such ("probably overkill"; the app cannot know which physical pen was in
  the machine). Instead an optional free-text note on the document.

## Known gaps to keep in view (not items yet)

- Drawing very large projects (2026-11-20): the canvas draws lines with its own GPU renderer (`app/src/lines.rs`,
  README "Drawing large projects"). Measured with `app/tools/bench.py` (no vsync, M2 Max, another agent compiling):
  2M vertices pan in about 8 ms a frame, 5M in about 16 ms (GPU-bound, no crash), anand (1.36M) in 4 to 5 ms; the
  egui shapes took 70 ms at 1M and 140 ms at 2M. No level of detail yet: a 5M drawing sits at the edge of 60 fps.
  The synthetic drawings retrace one curve many times; dense drawings of short strokes are measured only through
  the real projects.
- The scripted check's typed-number-field scenario failed once in five runs (2026-11-19): the
  typed seed never reached the engine. Cause unknown. A second click on a field already in edit
  leaves edit, which may be related. Not seen since (2026-11-20: 3 path runs and 1 deep run; later
  the same day, none in 26 deep runs). Possibly the same pointer-input shape as the `--deep` failure
  in "Document in Rust, stage one" below.
- Inspector hazards (2026-11-20), mitigated in the app, not fixed in the framework: the focus is
  let go of on Enter and when the pointer leaves the focused control, so the wheel and Cmd+Z reach
  the panel and the engine. While text is being typed the field still takes the wheel wherever the
  pointer is (the framework splits the wheel before any app code runs). Dragging an effect's
  header to reorder is still unverified by hand (Move up / Move down in the menu is verified).
- The inspector is a list with one row open (2026-11-20); readouts, the pair rows of Placement and
  the order (source above the effects) are first guesses for Ian to judge.
- Asset upload takes one image; sequences and video are not wired.
- Signals and a killed app (2026-11-20): SIGTERM, SIGINT and SIGHUP checkpoint and stop an engine the app started;
  SIGKILL closes the engine's stdin pipe and the engine stops itself once no plot runs. An engine started by an
  older build has no pipe and still outlives a killed app.
- The Craft libraries are pinned to an unreleased branch; record anything that breaks when the pin
  moves.
- Plot tab, timeline, benches, the module library and the gallery are all later than this list.
- Layer operations and file basics (2026-11-20): Show only this layer is not wired (the engine has no
  one-step way; N patches would be N undo steps); an eye click on a multi-selection is one patch, so
  one undo step, per row. Alt-drag copies land beside the originals, not at the drop. The footer
  still shows Photoshop's link, style, mask and adjustment buttons: the framework's `show_footer` draws a fixed
  array of seven and takes no option to leave any out (checked 2026-11-20; needs a framework change).
  The recovery offer at start is not driven by the check. The New Layer browser takes the window's
  height (a fixed box around its list did not hold).
- Canvas selection (item 4, 2026-11-20): click, Shift/Cmd-click, marquee, double click (the layer inside its group;
  empty paper fits), drag to move, the framework's transform box (corners and edges scale, Shift keeps proportions,
  the band outside a corner rotates, arrows 1 mm / Shift 10 mm in the screen's direction), Escape cancels; one
  `/api/compose/selection/transform` per gesture. Lines outside the paper are hidden by the canvas's surround, so a
  layer dragged partly off the bed loses that part from view (the web app shows it). The hover outline is the
  framework's accent line, not a faint one. No floating parameter palette yet (it would attach to the selection box,
  beside its top edge, and show the open inspector row's spatial params). Paper-anchored effects change shape on
  release (a 4 mm paper-anchored depth displace: 0.5 mm mean, 0.9 mm max); layer-anchored ones do not.

## Document in Rust, stage one: state after the build (2026-11-20)

Built as `native/DOCUMENT.md` stage 1 describes. To keep in view:

- **Document mode is the app's default.** It saves since stage 2 (below). `--engine` starts the
  old path through the Python engine, which saves as before.
- Intermittent check failures (2026-11-20). **Engine mode, step 13, found and fixed (in the check):**
  after Ungroup, undo and redo, the check waited for the engine to have redone and then read the
  Layers panel at once. The engine redoes before the app has read the project and its drawing back
  (the app's redo is still in flight, `pending` 1), so the panel still showed the undo's state: the
  group back, closed over `Check curve`. A load-slowed resolve widened that window. Proved by delaying
  the app's read after undo/redo (1.5 s): the same failure every run, the dump showing `Check group`
  closed and `pending` 1; the check now waits for the panel without the group, and passes under the
  delay. **`--deep` (d, e, f, t, x together), not reproduced** in 26 runs (8 under a 12-core load
  beside an engine-mode loop, 18 as three deep runs side by side). The one failing run's pictures
  (2026-11-20 11:00) show where it broke: in d, `reveal` of the jitter row turned the wheel over the
  Inspector at least six times and the list never moved (Generator open at the top, as expected
  there); f failed only because d never opened the jitter row; t and x then failed on canvas clicks
  that did not take. A run here failed w and x the same way (a press on the rotate band cleared the
  selection and drew a marquee elsewhere). Common shape: injected pointer input not landing where it
  was sent. Suspect, unproved: OS pointer events (a real cursor over the uncovered part of the window
  in the back) mixed among the injected steps; the framework does not filter them. The app now
  traces them (`AXIBRIDGE_TRACE_POINTER=1`, set by the check; the check's last line counts them) and
  a failure saves `ui.inspect` beside its picture: read those on the next failure.
- A stale resolve is not cancelled mid-flight; it finishes and is discarded.
- Opening a project the Rust engine cannot resolve from the Open menu restarts the window in
  engine mode. (An old folder's stored undo history is imported since stage 2.)
- Tweens in a project with groups resolve in Rust since 2026-11-23 (branch `native/animation`, `app/RESULTS-animation.md`).
- Agent operations run on the UI thread. The MCP's `native` target expects the app started with
  `--control-port` (default 2943, token in `~/.axibridge/native-control-token`); the bundle does
  not pass that flag yet.

## Document in Rust, stage two: state after the build (2026-11-20)

Built as `native/DOCUMENT.md` section K describes (phases A, B, C); the full report, with the
commands run, the tables and the choices made, is `native/document/parity/RESULTS-stage2.md`.
To keep in view:

- **The file.** A document is a `NAME.axibridge` package: `document.json` plus content-addressed
  pieces, saved atomically (pieces, a full flush, then `document.json` by rename). Undo and redo
  stacks and a `saves` entry per Save are kept; browsing versions, named snapshots, thinning, the
  size cap and garbage collection are stage 3. Nothing deletes a piece yet: leftover temporary
  files and unreferenced pieces stay until then (`axdoc verify` counts them).
- **Open from Finder does not work** (risk H5): winit delivers no open-file event; a custom
  `NSApplicationDelegate` would, but needs objc2 code and a hand test. File > Open is the way in.
  The bundle registers the document type anyway, so Finder shows a package as one file once
  Launch Services knows the app.
- **Recovery** points every 30 s while unkept, on close and on SIGTERM/SIGINT/SIGHUP. A kill -9
  loses at most the last 30 s. The check proves the offer after a kill -9 and after a SIGTERM.
- **Agents** save, open and start documents through `doc.save`, `doc.save_as`, `doc.open`,
  `doc.new`, `doc.file` and the MCP's `native` target. They run on the window's thread, so a
  large save (anand: about 0.3 s) holds the window that long.
- **Dirty is by content**, assets included: an edit undone, or a toggle toggled back, is clean.
- **D6 (a), a module that changed since a save**, keeps the saved drawing for the layers it
  would change, says so in the status bar and updates on View > Update Drawing or an edit of
  that layer. Only tested with a doctored package: no module has changed since packages exist.
- **Save As renames the project** to the file's name, one undo step, as the web app's Save with
  a new name does; Save As over another document asks first.
- **Open Recent** lists documents opened or saved in this app (`CONFIG_DIR/recent.json`); the
  Open dialog lists the projects folder's documents and old folders.
- Intermittent check failures, as before: canvas clicks that do not take (one run of the first
  five stopped at step 12; the step passed in the next run).
