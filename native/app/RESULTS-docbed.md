# The document's own bed (branch `native/docbed`)

Brief: `brief-docbed.md` (lead t16d), 2026-11-26, plus the lead's addition: merge `main`, mirror
`two_opt` / `sort_across_layers`, an Optimisation section in the Plot workspace. Ian's ruling: the bed
lives on the machine AND on the project. Default stays AxiDraw 300 × 218.

## What changed

**Model, both engines.** `Project.bed {width, height}` (mm, each 10..1200, default 300 × 218):
`axibridge/compose.py` (`Bed`, `project_bed()`), `native/document/src/model.rs` (`State::bed()`,
`complete_bed`, written in `document.json` after `staging`, Python's field order). A project or document
saved before the field loads on 300 × 218 and resolves as before. `BED_WIDTH/BED_HEIGHT` stay as the
default. `PlotOptions.crop_*` bounds rise to 1200 in both.

**Readers of "this drawing's bed"** now take the project's: the guide-page fallback, `flatten_to_document`,
the bed crop (`plotting.crop_rect`, `export.rs`), image-generator centring, the portrait turn and the
nudge onto the bed, frame placement (`_fit_frame_placement`, `door_layer.rs`), `set_view`, sheets and
their marks, sheet/staged documents, render size (`_render_animation_frame`), `/api/state.bed`, the
resolved payload's `bed`, the plot handover (new optional `bed` field; the native app sends it), the
app's canvas (`local.rs`), sheet stage, rasters (`output.rs`, `motion.rs`), the Draw, Shape and Sketch
clamps (`pen.rs`, `pen_sketch.rs`) and the face fill's pen check (`face.rs`, `fill.rs`).
`invert` keeps the default-bed fallback: `ctx.page` is always the guide page when a project resolves;
`None` only in a hand-built context. Benches, frozen kits and the generators with their own 300 × 218
frame are untouched (brief item 4).

**Hand-drawn sources (item 3).** `drawing`, `brush`, `pen`, `shape` gained hidden params
`bed_width`/`bed_height` (default 300/218, bounded 10..1200), in Python and Rust, appended last.
They are filled in at generate time, never stored: `gencache.generate_cached(src, params, bed=...)`
calls `registry.with_bed` (identity unless the source declares `uses_bed`); Rust
`registry::run_source_on` / `with_bed` (a source with a `bed_width` field). Since the bed is in the
validated params, the memo key carries it. Callers pass the project's bed: every session generate,
tween materialisation, the live preview, gallery capture; the document's `generate`, the engine's tween
`source_paths_at`, the face fill. Stored params and old files are unchanged. Consequence: `set_bed`
regenerates nothing; a hand-drawn layer clamps to the new bed when it next generates (a regenerate,
a tween frame).

**Changing the bed (item 5).** `Session.set_bed(w, h)` (one `_checkpoint()` under the lock, the same bed
is no step, out-of-bounds raises first, derived caches dropped as undo drops them) behind
`POST /api/project/bed`; Rust `Document::set_bed` (one undo step, same rules), op `set_bed` in
`replay.rs`, `POST /api/project/bed` in `http.rs`, replayed by `check.py`'s 14c table. Nothing moves or
scales. MCP: no tool change needed (`test_mcp_freshness.py` green; the route is not motion).

**Native UI (item 6, and the lead's addition).** No document-settings surface existed (the app has no
guide, view or palette panel and no paper presets of its own). The Plot workspace's column gains a
**Document** section below Stop/Close: **Bed** (select: AxiDraw V3 · 300 × 218, UUNA TEK A3 · 420 × 297,
UUNA TEK A2 · 594 × 420, Custom · W × H) with Bed width / Bed height fields; a warning in amber when the
document's bed is larger than the connected machine's; then **Optimisation**: Sort paths, Improve the
order (2-opt), Sort across layers, Merge near ends (+ tolerance), Coarser simplification
(+ tolerance), Reloop closed paths, Crop to (No crop / Paper guide / Whole bed / Custom rectangle)
+ margin (+ x, y, width, height when custom). Each change is one undoable document step
(`set_bed`, `update_project` with the whole `plot_options`), disabled while a pass runs, and the
estimate runs again once the change has landed. New documents are 300 × 218.

**Pens:** `complete_pen` now carries `pen_z_down`/`pen_z_up` (a gap from 5f067be that `door.py` found).

**`main` merged** (7e40401, 236af08): `complete_plot_options` mirrors `two_opt` (default true) and
`sort_across_layers` (default false) in Python's order, so the handover carries them.

**Web app (item 7):** no new UI. Its canvas follows `S.state.bed`; its own Draw/Brush/Shape/Pen tools
still clamp to a 300 × 218 constant in JS (`draw.js:16`, `brush.js:23`, `shapes.js:26`, `pen.js:41`).

## What was run

| # | Run | Result |
|---|---|---|
| 1 | `tests/test_project_bed.py` (new: model, old project, set_bed undo, API, hand-drawn clamps, memo key, A2 resolve/crop/export/sheets/plan/render, portrait turn, handover crop, plain simulator refuses, simulator standing in for the UUNA TEK plots) | 23 passed |
| 2 | Touched + required files after the merge: `test_project_bed`, `test_plot_handover`, `test_uunatek`, `test_mcp_freshness`, `test_plot_optimize_travel`, `test_sheets`, `test_app` | 151 passed |
| 3 | Wider subset before the merge (34 files: tween, time axis, sources, orientation, view, sheets, crop, MCP, door, fill…) | 555 passed, 2 failed: `test_uunatek` order-dependence that `main`'s 236af08 fixed (passed after the merge) |
| 4 | **Full Python suite**, once (`pytest -q tests`, no `-x`), with `check.py` running alongside | **2743 passed, 2 failed, 3 skipped** in 24 min. UI acceptance tests RAN (chromium present). The 2 failures: `test_fill_tool_ui.py::test_zoom_portrait_hover_uses_paper_coordinates[source]` (0.25 mm off a 0.2 tolerance) and `::test_quick_click_with_gap_requires_review_and_second_click[built]` (a 30 s wait). Re-run alone: pass 3/3 on this branch and 3/3 on an export of `main`; the whole file alone failed the `[source]` variant of the second once. Timing under load, not the bed: the web canvas's bed is still 300 × 218 there. Skips: two slow gesture studies, one other. |
| 5 | `cargo test --release` engine / document / app | 125 passed (1 ignored) / 83 passed + 1 integration (1 ignored) / 63 passed |
| 6 | `parity.py drawing pen brush shape --no-real`, with new A2 and custom-bed cases | ALL PASS, bit-identical, schema ok (pen 90, drawing 125, brush 171, shape 168 cases) |
| 7 | `docops.py` (every script, with the new `bed-a2`: set_bed, refusals, drawing/pen/brush/shape past 300 × 218, view toggles on H = 420, bed crop, undo/redo, back to 300 × 218 and a regenerate) | all 28 scripts identical |
| 8 | `parity.py --no-real`, `--compose`, `--tweens`; `sheets.py`, `roundtrip.py`, `door.py` | see "Parity, the rest" below |
| 9 | `native/app/tools/check.py` (document mode, background), with new step 15e (`check_docbed.py`) | **42 of 42**, three times (276 s, 279 s; the third, 282 s, after the pen fix, on its rebuilt binary; app tests 63 passed again). The first full runs failed only in 15e: my check counted layers, and in the full path the stroke is appended to a selected drawing layer and takes two steps (`add_generator_layer` + `patch_layer`); fixed in the check |

## Parity, the rest

| Run | Result |
|---|---|
| `parity.py --no-real` (every module) | ALL PASS (bit-identical; `text_fill` same-kind as before) |
| `parity.py --compose` | 16 real projects resolve fully in Rust, identical; 10 more identical given Python's sources; 0 differ, 0 failed |
| `parity.py --tweens` | 256 identical (224 with drawn tween geometry), 0 unsupported, 0 differ |
| `sheets.py` | all passed |
| `roundtrip.py` | 26/26 round trips equal |
| `door.py` | first run: 2 FAIL, `door-keep-group` and `door-keep-synthesis`: `pens_used/…/pen_z_up: missing on the rust side`. Not the bed: 5f067be (on `main`) added `Pen.pen_z_down`/`pen_z_up` and the Rust `complete_pen` never mirrored them. Fixed here (both optional, 0..12 mm, Python's order). After the fix: all 13 pass, "door layers identical to Python's"; `docops.py` again all identical; document tests 83 passed |

## Not done

- Web app: its own tools clamp at 300 × 218 (no new UI per the brief); its `/api/plot/start` still has
  no machine-bed refusal (only the soft envelope, as before). The handover route has it.
- No bed control in Compose: the bed is set in Plot > Document. View > Fit on Screen (or a double click
  on empty paper) after a change; the canvas does not refit by itself.
- `CaptureSnapshot` (tray recipes) does not record the bed.
- A Rust app attached to an engine older than this branch: the handover's new `bed` key is refused
  (422, `extra="forbid"`). Same-repo deployment, so both move together.
- Worktree setup: `.venv` is a symlink to the main checkout's interpreter (as earlier helpers did), and
  the Rust builds used `AXENGINE_GEOS_PREFIX` = the main checkout's GEOS install (read only).

## For Ian to check by hand

1. File > Plot…, scroll the column to **Document**: pick UUNA TEK A2. The stage and the canvas show
   594 × 420 (portrait: turned), the status bar reads 594 × 420 mm, the amber line names the AxiDraw's
   300 × 218. View > Fit on Screen in Compose, then draw with N into the far corner: the stroke is kept.
2. Cmd+Z undoes the bed; nothing on the canvas moves.
3. The Optimisation rows: labels, ticks, the tolerance fields (only when their box is on), Crop to with
   its margin; that the estimate updates after each change. Whether this section belongs in Plot or
   somewhere visible while composing is your call.
4. Simulator param "Stands in for: uunatek", then Plot an A2 drawing: accepted; back to axidraw: refused.
5. An old project and an old `.axibridge` open exactly as before (the parity runs say so; worth one look).

Screenshots of the step: `docbed-document-section`, `docbed-a2`, `docbed-optimisation`,
`docbed-a2-stroke` in the check's shots folder (scratch, not kept).
