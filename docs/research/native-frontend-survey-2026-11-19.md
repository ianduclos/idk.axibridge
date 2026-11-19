# Native frontend survey — Rust/egui on the Craft libraries (2026-11-19)

A read-only survey of four open-source repositories, to judge whether axibridge
could get a native (non-webview) frontend in Rust, and whether any Rust geometry
is worth adopting. **Nothing was built or run, and no code has been written.**
This note exists so the findings outlive the scratch clones they came from.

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

### C. Geometry: VectorCraft's `pathops`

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

## Not yet known

- Whether `next` builds outside its own workspace.
- How fast its canvas draws tens of thousands of polylines.
- Whether a `pathops`-based occlusion matches shapely on real projects, and
  whether it is faster. Shapely is already compiled code (GEOS), so profile
  the resolve pipeline before assuming occlusion is the slow part.

## If this goes ahead

Two independent throwaway spikes, each answering one unknown:

- **UI spike:** a window with dock and canvas on `next`, drawing a real
  project's resolved polylines fetched from the running server, with one
  inspector built from a module's JSON Schema.
- **Geometry spike:** bind `pathops` into Python, run occlusion on a real
  project, compare with shapely for equality and time.

Neither has been started.
