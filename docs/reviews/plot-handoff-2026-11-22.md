# Plotting handoff, Python side (2026-11-22)

Builds native/DOCUMENT.md section G, option 1 ("hand over the drawing"): the
native app sends what its canvas shows and Python plots it through the one
plotting path the web app's own ▶ Plot uses. Uncommitted, in the main
checkout, for the lead to review and commit. Nothing under `native/` was read
for editing, built or run.

## What was built, file by file

- **`axibridge/plotting.py` (new)**: the plotting path as plain functions of a
  `Project` and its resolved geometry, moved out of `Session` unchanged in
  behaviour: `merged_pens`, `pen_offsets`, `plot_document` (flatten → pen
  offsets → optimise), `crop_rect`, `optimize`, `params_for`,
  `apply_pen_overrides`, `effective_params`, `pass_order`. No function here
  resolves geometry, mutates its inputs or touches a session.
- **`axibridge/session.py`**: `pens`, `_pen_offsets`, `plot_document`,
  `_crop_rect`, `_optimize`, `params_for`, `_apply_pen_overrides`,
  `effective_params` and `_grouped_pass_ids` are now one-line delegations to
  `plotting` with `self.project` (−117/+14 lines). Their signatures are
  unchanged, so every existing caller (api.py, pi_ssh, the sheet and tray
  builders, tests that monkeypatch `session.plot_document` and
  `session.effective_params`) is untouched.
- **`axibridge/plot_handover.py` (new)**: the request models
  (`PlotHandover`, `HandoverLayer`), the strict geometry decoder
  (`decode_geometry`) and its inverse (`encode_geometry`, wrapping
  `door.encode_paths`), and `Handover`, which validates a drawing, builds a
  transient `Project` of `baked` layers plus its `resolved` map, and calls
  `plotting.plot_document`, `plotting.effective_params` and
  `plotting.pass_order` on them. The session's project is never read or
  written.
- **`axibridge/machine.py`**: `MachineManager.bed_problems(doc, w, h)` (a
  hard bed check: every point plus the machine origin offset inside
  `[0, w] x [0, h]` within `BED_TOL_MM = 1e-6`, NaN fails), and
  `start_plot(doc, params, bed=None)`: with `bed` given, that check runs as a
  refusal under the manager's lock, before the existing soft-envelope check.
  Existing callers pass no `bed` and behave as before.
- **`axibridge/api.py`**: `POST /api/plot/document` and
  `POST /api/plan/document` (below).
- **`axibridge_mcp/tools_api.py`**: `_MOTION` now blocks
  `^/api/plot/(start|resume|document)$` ("starts motion") on every target.
  No dedicated tool: `call_api` use of the route is not routine, and it is
  motion.
- **`docs/MCP.md`**: the `call_api` safety line names the new refusal and its
  reachable read-only twin.
- **`ARCHITECTURE.md`**: new section "Plotting path, and the native app's
  handoff (2026-11-22)" before "Module library".
- **`tests/test_plot_handover.py` (new, 38 tests)**: listed under commands.

## The wire format

Both routes take the same JSON body (`Content-Type: application/json`).
Unknown fields anywhere in the body are refused (422).

```text
POST /api/plot/document      starts a plot (motion)
POST /api/plan/document      the estimate for exactly that plot (read-only)

{
  "name":           string ≤512, default "untitled"   (only the plotted doc's `source` label)
  "layers":         [Layer], REQUIRED, drawing order, first = bottom
  "pens_used":      {pen_id: Pen}, default {}         (key must equal the pen's id)
  "plot_options":   PlotOptions, REQUIRED ({} = all defaults)
  "backend_params": {backend_id: {param: value}}, default {}
  "guide":          {x, y, width, height} (mm, finite) or null; REQUIRED when plot_options.crop == "guide"
  "view":           "portrait" | "landscape", default "portrait" (display-only, ignored by plotting)
  "target":         "all" | <a layer id of this drawing> | "pen:<pen id>" ("pen:" = the no-pen pass), default "all"
}

Layer = {
  "id":       string 1..128, unique in the drawing
  "name":     string ≤512, default "layer"
  "pen_id":   string ≤128 or null; must be in pens_used or this machine's pen library
  "visible":  bool, default true; false = skipped (still counts in the numbering)
  "geometry": base64 string or null; null = the layer resolved to nothing, skipped
}

Pen = {id, name, color, barrel_diameter_mm 1..30, line_diameter_mm 0.03..10,
       opacity 0.05..1, pen_pos_down 0..100|null, pen_pos_up 0..100|null}
       (axibridge/stores.py Pen; defaults apply to omitted fields)
PlotOptions = axibridge/compose.py PlotOptions (sort, merge, merge_tolerance_mm,
       simplify, simplify_tolerance_mm, reloop, crop off|guide|bed|custom,
       crop_margin_mm, crop_x, crop_y, crop_w, crop_h), every float finite
```

**`geometry`** is RFC 4648 standard base64 with padding and no whitespace, of
this little-endian byte string (exactly `door.encode_paths`; the per-layer
`paths` part of the parity harness's `AXEN0001` doc encoding):

```text
u64 path_count
repeat path_count times:
    u8  filled        0 or 1
    u64 n             number of points, >= 1
    n x { f64 x, f64 y }      raw IEEE-754 binary64, millimetres, machine frame
```

Decoding is strict, and any breach is a 400 naming it: not base64,
truncated, trailing bytes, a `filled` byte other than 0/1, a path with no
points, a non-finite coordinate. The coordinates are used bit for bit: no
rounding, no thinning.

What the server does with it (the session's own path, `plotting.py`):

1. Plotted layers: in `layers` order, skipping `visible: false` and
   `geometry: null`, filtered by `target`; each plotted layer is numbered by
   its 1-based position in `layers` (hidden ones included), named by its
   `name`.
2. Pens: this machine's pen library overlays `pens_used` (library wins, as
   for a web project).
3. Pen offset compensation from this machine's holder calibration and each
   layer's pen barrel diameter.
4. The plot-pass optimiser under `plot_options` (baseline + optional simplify,
   then vpype crop / linemerge / reloop / linesort).
5. Motion params: the machine-level store for the active backend, overlaid by
   `backend_params[<active backend>]`, validated by that backend's params
   model (a bad value is a 400); then pen heights: a `pen:<id>` target wears
   that pen's `pen_pos_down` / `pen_pos_up`, a layer target its layer's pen,
   `"all"` none.

**`POST /api/plot/document` replies**

- 200: `manager.status()` (`backend`, `connected`, `connect_info`,
  `job_state`, `position`, `limits`) plus `target`,
  `plotted: {layers, paths, points}` (the document sent), and `passes`.
- `passes` is the guided pass queue for the whole drawing, one per pen in
  pass order (project z-order of each pen's first visible layer with
  geometry): `[{pen_id, name, color, target}]`, where `target` is the
  `"pen:<id>"` value that plots that pass. The client runs the queue: post
  pass 1, wait for the job to go idle (SSE), ask for the pen swap, post
  pass 2, and so on.
- 400 `{"detail": str}`: a drawing that does not decode or validate
  (duplicate layer ids, unknown target, unknown pen, guide missing for a guide
  crop, `pens_used` key ≠ id, a non-finite option, bad backend params).
- 409 `{"detail": str}`: `machine is busy plotting`, `not connected`,
  `nothing to plot (no resolved geometry in target)`, `N point(s) outside the
  bed 0..300 x 0..218 mm … — nothing was sent to the machine`, or the soft
  envelope's `… exceed the soft envelope … — disable soft limits to plot
  anyway`.
- 422: FastAPI's validation error list for a malformed body.
- Progress: the usual `GET /api/events` SSE stream, `{"type": "job", "kind":
  "started" | "progress" | "finished" | "stopped" | "error", …}` and
  `{"type": "status", …}`. Pause, resume and stop are the existing
  `/api/plot/pause`, `/api/plot/resume`, `/api/plot/stop`.

**`POST /api/plan/document` replies**: 200 `{target, job (PlannedJob: moves,
durations), warnings: [str], estimator_note, estimator_kind, plotted,
passes}`. `warnings` holds the bed problems the plot route would refuse on,
then the soft-envelope warnings. 400 for a bad drawing or an estimator
failure, 422 for a malformed body. It takes no lock and touches neither the
machine nor the session.

## Commands run, real results

- `.venv/bin/python -m pytest -q tests/test_plot_handover.py`: **38 passed**
  (final run, after the last edit).
- `.venv/bin/python -m pytest -q tests/test_mcp_freshness.py
  tests/test_plot_estimates_api.py tests/test_plot_optimization.py
  tests/test_native_params.py tests/test_app.py tests/test_sheets.py
  tests/test_staging.py tests/test_mcp_api.py`: **129 passed**.
- `.venv/bin/python -m pytest -q tests/test_compose.py tests/test_crop.py
  tests/test_effect_pen_context.py tests/test_interrupt.py
  tests/test_separation.py tests/test_sheet_crop.py`: **114 passed**.
- `tests/test_mcp_freshness.py tests/test_plot_estimates_api.py
  tests/test_app.py` again after the bed-tolerance change: **38 passed**.
- Full suite, `.venv/bin/python -m pytest -q -p no:cacheprovider`:
  **2 failed, 2668 passed, 2 skipped in 1397 s (23 min 17 s)**, exit 1. The
  two failures are browser UI tests:
  `tests/test_fill_tool_ui.py::test_quick_click_with_gap_requires_review_and_second_click[built]`
  (a Playwright `wait_for_function` 30 s timeout) and
  `tests/test_module_refinements_ui.py::test_effect_category_chips_describe_input_geometry`
  (a page JS error, "Cannot access 'C' before initialization", in the built
  frontend). Rerun on their own right after: **3 passed** (the fill test with
  its parametrised variants). Neither touches the plotting path. My read:
  flakiness under full-suite load, or the built frontend changing under the
  run (another agent was working in the checkout). Not proven either way.
  Note: this run began before the last edit (the finite-number check on
  `guide` / `plot_options` in `plot_handover.py`, plus its test).
  `tests/test_plot_handover.py` was rerun after that edit: 38 passed.

What the handover tests cover:

- Parity, three projects built in the test (one layer with default options;
  three pens with a hidden layer, a rotated and scaled layer, holder
  calibration on, guide crop with margin, extra simplify; an occluder over a
  layer with a `freehand` effect, a no-pen layer, bed crop, sort off), every
  target each (`all`, each layer id, each `pen:` pass): the handed-over
  document equals `Session.plot_document(target)` exactly (layer ids, names,
  colours, `filled`, every coordinate by float equality), and the motion
  params equal the session's for the same target.
- `/api/plan/document`'s job equals `GET /api/plan`'s for the same project
  and target, for all three projects.
- f64 round trip bit for bit (0.1+0.2, 1/3, π, the smallest subnormal,
  299.99999999999994).
- A real simulator plot: the document `start_plot` receives equals the
  session's, `bed` is passed, SSE `job` events started / progress / finished
  and `status` events are emitted.
- The multi-pen pass queue: pass list and order, each pass plotted on the
  simulator through its `target`, each pass's document equal to the
  session's `pen:` document, each pass's params carrying its pen's heights.
- The session's project JSON, undo and redo depth, `edit_rev` and
  `source_geometry` identical after a plan and a plot of an unrelated drawing.
- Refusals: not connected, busy (a slow simulator plot), four empty-drawing
  shapes, nine malformed geometries (both routes), six invalid drawings, a NaN
  guide, three 422 body shapes.
- Bounds: five points outside the bed refused with soft limits off and a
  1200 mm envelope (the backend's `plot` never called, job idle, the plan
  warns); the four bed corners plot; a drawing cropped to the bed plots
  (vpype's float noise); a pen offset pushing a point past x 0 is refused; a
  machine origin offset counts; the soft envelope still refuses.
- `call_api` refuses `/api/plot/document` (three spellings, three targets)
  and allows `/api/plan/document`.

## Choices made

1. **One plotting path by moving code, not wrapping it.** The bodies of the
   session's plot methods moved into `plotting.py` and take the project as
   an argument; the session calls them with its own project, the handover
   with a transient `Project` of `baked` layers. The handover never calls a
   `Session` method, so it cannot read or disturb the open project.
2. **A transient `Project` as the carrier**, so `compose.flatten_to_document`
   runs unchanged (it already takes a project plus a resolved map).
3. **The bed check is tighter than the session route's.** It refuses any
   final point (after pen offsets, crop and optimisation) outside
   0..300 x 0..218 mm plus the machine origin offset, whatever the
   soft-limit toggle or a widened envelope says, with a 1e-6 mm tolerance.
   Zero tolerance was tried first and refused a legitimate drawing cropped
   to the bed: vpype's crop lands at 300.00000000000006 and −3.8e-14
   (`crop_margin_mm` defaults to 0). The soft-envelope check (0.1 mm,
   toggleable) still runs after it. The session's `/api/plot/start` is
   unchanged: adding the hard check there would change the web app's
   behaviour, which the brief did not ask for.
4. **A `pen:<id>` target wears its pen's heights**, as sheet and tray passes
   do (`effective_params(pen=…)`), since it is one pass of the guided queue.
   See unverified item 3 for how this differs from `/api/plot/start`.
5. **Library pens win over `pens_used`**, the same merge `Session.pens()`
   does, so a pen retuned on this machine plots with its current heights and
   barrel. A layer whose pen is in neither is refused (400) rather than
   plotted uncompensated with default ink, which the session would do.
6. **Stricter input than the session route**: an unknown layer-id target is
   a 400 (the session route gives 409 "nothing to plot"); `plot_options` is
   required rather than defaulted; extra fields are refused; `guide` is
   required for a guide crop; non-finite numbers are refused before they
   reach vpype (a NaN guide made vpype raise `click.BadParameter`, which
   would have been a 500).
7. **Base64 inside JSON** rather than a binary body: one request shape for
   both routes, inspectable, trivial in Rust (serde + base64), lossless. The
   cost is about 33% more bytes than raw.
8. **The plan route is not wrapped in `_preview_render`**: that decorator
   takes the session's lock and makes the request cancellable by web-UI
   edits, neither of which applies to a drawing that is not the session's.
9. **`view` is accepted and ignored**: plotted geometry is already in machine
   frame and the plotting path never reads it.
10. **No dedicated MCP tool**: the route is motion, and the rule is to add a
    tool only when `call_api` use becomes routine.

## Unverified, or worth the lead's eye

1. **Not run against a Rust client.** The wire format was exercised only by
   the Python tests (`encode_geometry` / `door.encode_paths`). A Rust
   encoder of the same bytes still has to be checked against
   `decode_geometry`.
2. **No hardware, no Pi, no live server**: simulator only, by the brief. The
   `pi_ssh` and native backends receive the same `(doc, params)` through
   `manager.start_plot`, but that was not exercised here.
3. **Existing inconsistency, left alone:** `/api/plot/start` with
   `target: "pen:<id>"` does not apply that pen's height overrides.
   `Session.effective_params` looks the target up as a layer id, fails, and
   falls back to plain params, while ARCHITECTURE.md says overrides apply
   "when that pen's layer is plotted singly". The handover route applies
   them (choice 4). If the web picker's pen targets should too, that is a
   one-line change in `plotting.effective_params`, and a behaviour change
   for the web app.
4. **Layer colours after optimisation come from vpype, not the pens**
   (pre-existing, in both routes): when any vpype command runs, the
   round trip replaces each layer's colour (for example `#0066cc`). Backends
   don't read colour, so no plot changes, but a client that reads colours
   from the plotted document will see vpype's.
5. **Parity is Python against Python.** The tests hand over geometry from
   the session's own resolve, so they prove the plotting path is shared and
   lossless. They do not prove the Rust resolve equals Python's: that is the
   stage-5 check in DOCUMENT.md ("on the same project loaded from its old
   folder"), on the native side.
6. **Large drawings**: decoding builds pydantic `Path`s point by point
   (like the door). It was not timed on a multi-million-point drawing.
