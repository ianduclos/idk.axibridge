# Native frontend survey — Rust/egui on the Craft libraries (2026-11-19)

A read-only survey of four open-source repositories, to judge whether axibridge
could get a native (non-webview) frontend in Rust, and whether any Rust geometry
is worth adopting, followed by two throwaway spikes run the same day. The survey
sections describe what was read; **"Spike results" at the end is what was
measured, and it overturns finding C.** This note exists so the findings outlive
the scratch clones they came from.

## Why this was looked at

Ian, 19 Nov: "i just dont want a packaged web app." The current app is a
pywebview window over the web frontend. After trying PhotoCraft's macOS build:
"not only does it feel like a real app, i think theres a lot of stuff here we
could benefit from. in the end our app is heavily photoshop/adobe inspired."

Rulings from the same conversation:

- **The web axibridge stays intact** and keeps being developed. Native work
  happens "in parallel little by little".
- **Checkpoint:** tag `web-v0.2.0` on `87f4a54` (local, not pushed), plus a
  frozen runnable copy at
  `~/Applications/idk.axibridge-checkpoints/AxiBridge-2026-11-19-87f4a54/`
  (own venv with the same package versions, own built frontend; launch its
  `launch/AxiBridge.app`). It shares `~/.axibridge` and port 2942 with the
  live app, and the app attaches to any server already running, so only one
  of the two should be open at a time. Keep checkpoint paths free of spaces:
  a path with spaces broke `tests/test_depth_pro_assets.py`.
- **Location for Rust work:** a `native/` Cargo workspace in this repo, so the
  client follows the API in the same commit, as `axibridge_mcp/` does. It does
  not exist yet.
- **Status: exploring.** Ian has not committed to building this. The Python
  server keeps owning geometry, the serial port and the API in every variant
  considered here.

## What was read

| # | Repository | Revision | What it is |
|---|---|---|---|
| 1 | `storytold/photocraft` | `856f865` (v0.23.1) | Photoshop-like raster editor |
| 2 | `storytold/craft-libs`, `main` | `1acd07f` | shared libraries, default branch |
| 3 | `storytold/craft-libs`, `next` | `18ffc07` | the "Craft framework" UI branch PhotoCraft pins |
| 4 | `storytold/vectorcraft` | `2bc41ae` (v0.24.1) | Illustrator-like vector editor |
| 5 | `storytold/cadcraft` | `a770fa5` (v0.21.0) | 2D CAD |

All are MIT OR Apache-2.0, egui 0.37 on wgpu, and all describe themselves as
alpha or earlier. The ArtCraft names and logos are trademarks and are not
licensed. Every app patches egui and winit to `storytold` forks.

**Trap:** `craft-libs` `main` and `next` are very different. `main` has docking,
menus, keymap, dialogs and window chrome only. The canvas, tools, layers panel,
colour picker, forms, themes and timeline exist only on `next` (about 508k
lines, 29 extra crates, unreleased). A first survey read `main` and wrongly
concluded those pieces did not exist.

## Findings

### A. UI: `craft-libs` `next` is the thing to build on

Its design reports edits out (Begin / Update / Commit / Cancel) and never owns
the document, which fits a frontend whose engine is a remote server.

1. **Canvas** (`crates/ui-canvas`, `crates/behavior`): pan, zoom, trackpad
   pinch and rotate, rulers with a millimetre unit, guides, grid, snapping,
   scrollbars, page frames. Document space is f64 with y down, as ours is. The
   app paints by handing over `egui::Shape`s each pass
   (`CanvasSpace::paint_picture`). Zoom is "device pixels per unit", so set
   `ViewTarget::fit_ceiling` and `.ppi(25.4)` for millimetres.
2. **Tools:** the `CanvasTool` trait and `ToolHost`
   (`crates/ui-canvas/src/canvas/tool.rs`). Smallest example:
   `crates/ui-canvas/tests/it/canvas/tool_story.rs`.
3. **Inspector from runtime data:** `Param` / `ParamKind` with `ParamRows` and
   `Inspector` (`crates/ui-patterns/src/patterns/form_dialogs/`,
   `.../panels/inspector.rs`). Number with min/max/step, choice, bool, text,
   colour, custom rows, `visible_when` / `enabled_when`. This maps onto our
   JSON Schema params by hand; no derive macros are involved.
4. **Layers panel** (`crates/layers`): generic over a `LayerTree` trait, with
   effect sub-rows, drag reorder, multi-select, rename. Photoshop vocabulary
   (blend modes, masks, fx footer) is built in; some of it can be switched off.
   The trait is synchronous, so it needs a local mirror of server state.
5. **Pen and transform tools** (`crates/draw`): own `Knot` / `EditSubpath`
   types; the host converts its paths each frame and applies the reported
   edits. Pulls in the colour UI and colour management.
6. **Timeline UI** (`crates/timeline`): keyframe lanes, graph editor, transport
   bar. Marked "built, fix pass pending"; oriented to media time.
7. **Themes:** ten built-in theme files, most with dark variants; custom
   colours through a theme JSON.
8. **Template:** `EditorMock` in `crates/ui-gallery/src/mock/` (about 1.4k
   lines) wires title bar, menus, dock, canvas, tool host and a parameter
   dialog. Its picture is raster.
9. **Native macOS menu bar** (muda), non-blocking file dialogs, inset title
   bar: on both branches.

### B. Canvas speed: CADCraft is the fallback design

`next` tessellates shapes on the CPU every pass and its GPU canvas is not built
yet. Nobody has measured it on a dense plot. CADCraft's own canvas (about 5.8k
lines: `crates/ui-egui/src/canvas.rs`, `canvas/list.rs`, `canvas/rebuild.rs`,
`gpu.rs`) is the design to copy if that proves too slow: a world-space display
list built off the UI thread, uploaded to wgpu once with f32 vertices relative
to an origin, redrawn by changing one view uniform, rebuilt on a worker when
zoom crosses a band. Its world is y-up.

### C. Geometry: VectorCraft's `pathops` (superseded for occlusion, see Spike results)

1. `crates/pathops` has exact booleans on cubic curves (the `linesweeper`
   crate, described upstream as beta), offsetting, stroke outlining,
   simplifying and exact curve crossings. Dependencies: `vectorcraft-geom`,
   kurbo, thiserror, linesweeper. Usable as a git dependency or behind PyO3.
2. **It does not do our occlusion out of the box.** Booleans close open paths.
   Cutting open polylines under filled shapes would be composed from
   `pathtools::crossings_on`, `trim::spans` and a winding test per span. Caps:
   10,000 segments per crossings call, 65,536 for the planar-map functions.
   Untested on dense, near-collinear plotter art. Shapely stays the reference.
3. PhotoCraft's booleans are pixel coverage plus tracing, and CADCraft's region
   booleans fail on overlapping shapes. Neither is useful for occlusion.

### D. Code worth lifting (small, few dependencies)

- VectorCraft `crates/cad/src/hpgl/write.rs` `reorder`: nearest-neighbour path
  ordering with reversal and closed-path rotation. `write/nest.rs`:
  inside-first ordering. `write/clip.rs`: polyline-by-region clip.
- VectorCraft `crates/pathops/src/addons/cleanup.rs` `rejoin`: join plot
  fragments. `crates/effects/src/distort.rs`: roughen, zig-zag, tweak with
  seeded noise.
- CADCraft `crates/render/src/hatch.rs`: scanline hatch generation clipped to
  boundary loops. `crates/render/src/clip.rs` `PolyClip`: cut open polylines
  inside or outside a polygon.

### E. Patterns (several already match axibridge)

- One command registry behind menus, shortcuts, CLI, control channel and MCP,
  with an `enabled` function that returns a reason when disabled.
- One `edit(label, |doc| …)` choke point with snapshot undo and a `coalesce`
  key for drags. We already have `_checkpoint()` with coalescing.
- Effects as a list of `{id, params, visible}` with per-stage caching.
- UI state serialisable and inspectable over the control channel
  (`ui.inspect`, `ui.pointer` in document coordinates, scripted screenshots).
- Layering enforced by a script (`cargo xtask layers`), and a lexical check
  that click handlers dispatch commands instead of mutating the document.
- A slow reference implementation as oracle for a fast one, with a stated
  tolerance. For us: Python as oracle for any Rust geometry.

### F. What does not carry over

- All three apps assume the engine is in the same process. A frontend for our
  server needs a local mirror of the project and an async request layer. The
  existing `edit_rev` and `project` SSE event are the starting point.
- No app has pens, pen passes or AxiDraw output. VectorCraft and CADCraft have
  no keyframe animation.
- VectorCraft stores geometry in page coordinates with no per-layer affine,
  and its effect params are a doc-string mini-language, not JSON Schema.
- VectorCraft and CADCraft each wrote their own canvas; neither is on `next`
  yet, so there is no existing vector canvas built on the framework.

## Risks

1. `next` is unreleased and changing fast, with no deprecated-alias policy. It
   is meant to merge to `main` in one PR once the Craft apps are ported.
2. Using it means copying the egui and winit fork patches into our workspace.
3. Its runtime takes over focus, Tab, Escape, edit shortcuts and quit for the
   whole window.
4. The libraries are built for the Craft suite; outside consumers are not a
   stated audience.
5. Footprint: roughly 300k lines for the minimal UI set, about 240 dependency
   crates, Rust 1.95.

## Spike results (2026-11-19)

Both spikes live in `native/spikes/` and are throwaway. Toolchain: Rust 1.100
through Homebrew's keg-only `rustup` (`PATH="/opt/homebrew/opt/rustup/bin:$PATH"`);
the default `rustc` on this Mac is 1.87 and too old for these crates.

### UI spike (`native/spikes/ui`)

A `craft-libs` `next` window (rev `18ffc07`) whose canvas draws the resolved
polylines fetched from `/api/compose/resolved?stats=false`, panned with the
framework's Hand tool. About 200 lines.

1. **It builds outside its own workspace.** First attempt, 2 min 7 s release
   build, as a path dependency on a local checkout with the framework's
   `[patch.crates-io]` block (egui family, winit, and its vendored PDF crates)
   repeated in our manifest. Not tried as a git dependency. Build folder 2.5 GB.
2. **Draw speed**, every polyline rebuilt as an `egui::Shape` and tessellated
   on the CPU each frame, M-series Mac, plot "nibblepop" multiplied:

   | Vertices | Frame rate |
   |---|---|
   | 39k (the real plot) | 310 fps |
   | 157k | 98 fps |
   | 313k | 45 fps |
   | 627k | 21 fps |
   | 2.5M | 9 fps, then a crash |

   Roughly 65 to 70 ns per vertex, so 60 fps holds to about 240k vertices.
   The crash is hard: egui's index buffer exceeded wgpu's 256 MB buffer limit.
3. **Our projects:** of 38 that loaded on the test server, the median is 12k
   resolved vertices, the 90th percentile 111k, and two exceed 200k (205k and
   1.36M). Three failed to load; not investigated.
4. **Consequence:** the plain canvas is enough for most work but a real build
   needs either a retained GPU mesh (finding B) or simplifying lines to screen
   resolution, plus a vertex cap so a dense project cannot crash the window.
5. **Not verified:** the picture's correctness and how pan and pinch feel.
   Nobody has looked at the window; that is Ian's to judge. The dock, layers
   panel and schema-built inspector were not attempted.

### UI spike, second pass: dock, theme, Layers panel, live inspector

Ian, after trying all three apps: "photocraft is the prettiest one ui-wise,
really similar to vectorcraft in that sense, and has the layers thing." The
spike was extended to show that look around his own project. About 650 lines
across `main.rs`, `layers.rs` and `server.rs`.

1. **PhotoCraft's look is two lines for us:** its desktop default is the
   framework's suite theme (`craft.artcraft`) in dark mode, set with
   `RootEnv::new().mode(ModeChoice::Dark)`.
2. **Dock:** implement `DockPanels<Panel>` (`spec`, `body`, and `group_view`
   for the canvas) and bind a `Workspace<Panel>`. No macros or registration.
3. **Layers panel:** the framework's `LayersPanel` over a `LayerTree`
   implemented on our flat layer list, with effect sub-rows and the pen colour
   as a trailing swatch. Blend rows, filter bar and thumbnails are switched
   off. **The footer cannot be hidden:** its link, fx, mask, adjustment,
   group, new and delete buttons always draw (three can be greyed), and the
   label colour is a fixed 11-colour palette, so a real build would fork or
   wrap this panel.
4. **Inspector from JSON Schema at runtime:** each effect's `properties`
   become `Param`s (number with both bounds: slider; other number or integer:
   field; boolean; enum: select; plain string: text) shown with `ParamRows`
   inside an `Inspector`. Keys and labels are runtime strings. `ParamRows`
   reports that a value changed but not whether a drag is still in progress,
   so there is no commit signal to hang an undo step on; the spike sends every
   change and a worker thread keeps only the newest.
5. **Round trip:** a change patches the layer's effect stack
   (`PATCH /api/layers/{id}`) and refetches the resolved geometry off the UI
   thread. The same patch sent by script took 241 ms on "angels".
6. **Verified by the window's own screenshot** (`--screenshot FILE`): the dark
   theme, dock, layer rows with eyes, fx badges and effect sub-rows, and the
   freehand effect's sliders render. **Not verified:** any interaction.
   Nobody has dragged a slider, toggled an eye or panned; that is Ian's check.
7. **Known gaps in the spike:** eyes are local, and the server sends no
   geometry for layers hidden in the project, so turning one on shows
   nothing; the plot is drawn in the machine frame, so a portrait project
   reads rotated (the canvas view has a rotation that would fix it); effect
   eyes and the footer buttons do nothing; no menus, undo or save.

### UI spike, third pass: the shell

Ian on the second pass: "very very rough but it is what it is." This pass adds
what makes a window read as an app. About 900 lines in total.

1. **Title bar:** `AppSpec::frame(decide_for(.., TitleBarPref::Integrated))`
   gives macOS an inset frame (traffic lights over the app's own bar);
   `AppShell::title_bar_if` with `TitleBar::show_titled` centres the project
   name.
2. **Native menus are the app's job.** The shell does nothing for the system
   menu bar, and on macOS the in-window `MenuBar` draws nothing unless the
   frame is fully integrated. The spike builds one `craft::menu::MenuBar` from
   command ids, lays it out with `mac_layout`, installs it with
   `mac::install`, and each frame polls clicks and re-syncs. macOS reports
   File, Edit (Undo, Redo, Cut, Copy, Paste) and View (zoom and rotate) in the
   system bar. It re-syncs every frame, which a real build would key on state.
3. **Commands:** `#[derive(CommandSet)]` on an enum registers itself. App
   commands and `EditCommands::Undo` / `Redo` arrive in
   `ShellApp::output().fired`; the canvas applies its own zoom commands.
4. **Status bar:** `StatusReadout` is an editable zoom field bound to the
   view. It reads in device pixels per millimetre (a fitted A4 bed shows about
   500%), and there is no setting to make 100% mean real size.
5. **Orientation:** `project.view == "portrait"` opens the canvas with
   `CanvasView::rotation(90.0)`; the fit and the Hand tool respect it.
6. **Edits follow the web frontend's contract:** while a control moves, the
   candidate effect stack goes to `POST /api/layers/{id}/effects/preview`
   and only that layer's lines are replaced; when the pointer lets go, one
   `PATCH` stores it, so a drag is one undo step. `ParamRows` gives no
   commit signal, so "pointer released" stands in for it, and a typed value
   is stored per keystroke. Undo and redo call the server's `/api/undo` and
   `/api/redo`. Layer eyes patch `visible`, so hidden layers now get
   geometry.
7. **Verified:** the window's own screenshot (title, upright portrait plot,
   status bar, full Freehand form) and the system menu bar's contents as
   macOS reports them. **Not verified:** every interaction (dragging, undo,
   eyes, menu clicks, pan and pinch). That is Ian's check.
8. **Still missing:** rulers in millimetres, a tool rail, save, the Layers
   footer problem from the second pass, and an app bundle (the menu bar shows
   the binary's name).

9. **Ian tried it** (19 Nov, "angels", 15 previews and 5 stored edits in the
   server log, no errors): "this is absurdly faster. good stuff". The server
   does the same work as for the web frontend, so the difference is the front
   end: lines go to the GPU instead of being rebuilt as SVG nodes, and
   requests run off the UI thread. The spike skips the per-layer stats and
   estimates the web frontend also fetches, and "angels" is 51k vertices, well
   under the canvas's limit. Undo and redo were not exercised.

### Geometry spike (`native/spikes/pathops-occlusion`)

Profiled cold resolves of eight real projects, captured the occlusion step's
real inputs, and ran them through `vectorcraft-pathops` and through a small
hand-written Rust clipper, both bound with PyO3 and loaded without installing.

1. **`pathops` is the wrong engine for occlusion.** It returns the same ink
   but ran from 1.5x faster to 15x slower than shapely (slower on four of the
   six projects with real clipping). About 99% of its time is in
   `crossings_on`, which has no spatial index and also computes self-crossings
   occlusion does not need. It did work unmodified as a git dependency (full
   history clone, about 600 MB; 13 s build).
2. **A hand-written Rust clipper is faster:** 1.5 to 12x end to end, 14 to
   50x inside the kernel. Once the kernel is fast, 60 to 80% of what remains
   is converting data across the Python boundary and building pydantic `Path`
   objects. Mask building and union stay in shapely.
3. **It would change output.** GEOS splits surviving lines at their own
   self-crossings and at a closed ring's first vertex; the Rust versions do
   not, so they produce fewer pieces (fewer pen lifts). Rust keeps retraced
   ink that GEOS merges. Drawn length otherwise matches to 1e-16 relative.
4. **A possible bug in today's output:** in one project, 17 fragments of cut
   filled outlines come back from shapely's clip as `filled=True`, against the
   "only if it survived intact" rule. Impact not assessed.
5. **Where cold-resolve time goes:** occlusion is 5 to 64% where it is used,
   but the largest costs are pure-Python per-point and per-pixel loops
   (`_lineart.near` / `grow`, `apply_image_processing_value` / `_clamp01`,
   `image_threshold.bilinear`, `_fm_threading.walk`, the freehand effect's
   `_hash01` / `_noise1`). Try numpy before Rust.
6. **Cheaper wins that need no Rust:** calling shapely on whole arrays gave
   identical output up to 1.8x faster; and one project's warm resolve takes
   1.15 s because of the known region-layer cache miss.

**Follow-up the same day:** item 6's whole-array clip is in
`compose.clip_paths` (identical output on all captures, 8 full resolves and
1,500 fuzz cases; 1.1x to 2.9x on the clip step). The region cache miss was
investigated and not fixed: the region step has no memo, so everything
downstream misses (about 950 ms per warm resolve on "teste"). A memo cannot be
proven safe until a stale-cache bug found on the way is settled: the shaped
cache key omits the asset store's version, so replacing an asset under the
same name leaves old geometry cached. Both are in ROADMAP's robustness debts.

Rerun commands are in the spike's `build.sh` and scripts; `out/` holds capture
pickles derived from real projects and is gitignored.

## What this changes

- **UI:** still `craft-libs` `next`, now known to build for us. Plan a
  retained or simplified canvas from the start.
- **Geometry:** drop `pathops` for occlusion. Rust occlusion only pays as a
  larger move (own clipper, mask building, array-backed paths) and alters
  output; it is not a first step. The profile points at numpy work in Python
  first.

## Still not known

- Whether `next` builds as a git dependency, and how its API churn feels
  across a few weeks of updates.
- How the dock, layers panel and runtime-built inspector behave with our data.
- Whether `pathops` is useful for mask building, offsetting or simplifying
  (not measured).
