# Benches for every generator: results (branch `native/benches`, 2026-11-22)

The brief: make the native bench workspace serve every generator. First a generic bench from the module's schema
(Rust engine when ported, the Python door otherwise), then the benches that need an instrument of their own, in the
order Synthesis, Magnetic field, Homeostat and Venation, Hand Drift, Second Reading, Mosca, Linedraw.

**State:** `check.py` (document mode) 24 of 24, twice; `cargo test --release` native/document 52 of 52 (twice),
native/app 24 of 24; `door.py` 12 of 12 identical to Python; `docops.py` (synthetic fixtures) identical; MCP pytest 126
passed. Not tried by hand. Built: the generic bench (every generator, with a
time-axis transport, so Homeostat, Venation and every `frame` generator play, scrub and keep at the step shown), the
Synthesis bench (gallery, layers with lock / hand / pen, Ripple, Recompose, Measure, Keep as group, Replace group),
and the Magnetic field instrument (magnets on the sheet, four corners with an X/Y blend). Not built: dedicated
instruments for Hand Drift, Second Reading, Mosca and Linedraw (they open in the generic bench; see "Left").

## What was built, file by file

New files:

- `native/app/src/bench_engine.rs` — **the bench's one engine call**, `generate(module, params)`: the Rust engine
  (`registry::run_source`) when `catalog::source_ported(module)`, else `door::generate` without `keep`. It returns the
  strokes placed on the bed as a kept layer opens in landscape (placement frame fitted, image generators centred,
  everything else in its own coordinates), each stroke's ink (the source's `styles`, else its document layers'
  colours), the source's preview report (`extra`) and a time-axis process's step report (`process`). Gesture Studies,
  Synthesis and the generic bench all draw through it; Territory keeps its own Rust meander call. When a generator's
  Rust port lands (the Gesture Studies kit, on another branch), `source_ported` answers true and nothing else changes.
- `native/app/src/bench_generic.rs` — the generic instrument. Rows: the inspector's own schema form (`form::Form`,
  sliders stacked as every bench slider is) less the time axis. Seed − / + when the schema has an integer `seed`.
  Locks: the seed and every bounded number; `width`, `height`, `x`, `y`, `margin`, `frame` start locked. Surprise: a
  new seed, and each unlocked bounded number moved by up to a quarter of its range from where it is (choices,
  switches, text and images are left alone). A time axis (the catalogue's `time_axis` with bounds): the transport.
  The step's process report (Python's telemetry and metadata) is listed under "This step".
- `native/app/src/bench_synthesis.rs` — the Synthesis instrument (below).
- `native/app/src/bench_magnetic.rs` — the Magnetic field instrument (below).
- `native/document/src/door_synthesis.rs` — the document operation `keep_synthesis_group(params, replace)`, one undo
  step: Python makes the members through the door in a throwaway session; the document mints its own ids in Python's
  order (pens first, then the group unless replacing, then the members) and, with `replace`, swaps a kept synthesis
  group's members in place: same group (renamed to the score's label), the members where the old ones stood, on the
  old members' transform; refused, as the session refuses, for a missing group, a group with other layers in it, or a
  group a tween or animation uses.

Edits to shared files, kept small:

- `native/app/src/bench.rs` (the shell; not on the shared list): `Kind::Generic` and `Kind::Synthesis`; the bench
  holds its `module`; the worker draws generic and Synthesis jobs through `bench_engine`; the badge shows a score
  operation as it shows a drawing (title, seconds, Cancel); the transport under the drawing; Play advances one step
  once the step shown has landed; "Replace group"; `Scene::open_module_bench(module)`; `open_bench` reopens any
  generator layer in its bench (the generic one when it has no instrument); `listed_as_bench`; `ui.inspect`'s
  `workbench` reports `module`, `engine`, `axis`, `step`, `playing`, `seed`, `process` and `synthesis`.
- `native/app/src/browser.rs` (+8/−6): Benches lists every bench of the module library (ten: the web's) and each
  opens its bench here; a footer button **Open in Bench** opens the generator the list leads with in its bench.
- `native/app/src/main.rs` (+4/−1): `axibridge.open_bench` also takes `{"module": id}` (a new bench of that
  generator).
- `native/app/src/form.rs` (+8/−1): `Form.stacked` (off by default, so the inspector is unchanged).
- `native/document/src/ops.rs` (+2): the `#[path] mod door_synthesis` line. `door_layer.rs`: `refused` and
  `door_assets` are `pub(super)`.
- `native/document/src/door.rs` (+18/−1): `keep_synthesis`, `synthesis(op, body)`; `keep_group` shares their reply
  parser.
- `native/document/src/http.rs` (+1): `POST /api/synthesis/keep {params, replace?}` → `keep_synthesis_group`.
  `replay.rs` (+2): the op in the replay vocabulary.
- `native/document/parity/door.py` (+16): scenario `door-keep-synthesis`. `docops.py` (+2): its Python twin.
- `native/app/tools/check.py`: step **14h** (`step_benches_every_generator`, one function and one line in the step
  list); 14f's Benches assertion now expects the ten benches.

Python (additive only, `axibridge/door.py`):

- `generate` without `keep` adds `extra.process` (turn, telemetry, metadata) for a time-axis process, as
  `/api/generators/preview` answers `process`. Why: the generic bench's "This step" report for Homeostat and Venation.
- `synthesis {op, body}`: `synthesis_api`'s `catalogue`, `start`, `compose`, `recompose`, `lock`, `unlock`, `hold`,
  `validate`, called as the routes call them; an HTTP refusal comes back as the door's error. Nothing is saved (saved
  syntheses are only listed in the catalogue). Why: the Synthesis bench's score operations are Python's.
- `keep_synthesis`: `Session.keep_synthesis(params)` in a throwaway session with the pen library held in memory (as
  `keep_group` does), in `keep_group`'s reply shape. Why: Keep as group.

## The Synthesis bench

- **The score is the recipe** (`{score, show: "all", layer: null, library?, pins?}`), drawn through the door.
- **Start from** (the catalogue's gallery: the three writers, every kit study as one sealed layer): a pick asks
  Python's `start` at a new seed; the answer is a new try.
- **Seed − / +** step the score's seed (a jump: a new try); **Surprise** rolls it.
- **Recompose** asks the writer for a new structure around the locked layers (`recompose`, a new try); a sealed
  study has no writer, and the column says so.
- **A row per score layer**: its id, label and how many lines it drew in the sheet shown; **Locked** (`lock` /
  `unlock` through Python: the layer keeps its lines as grown); **Hand** (the library's hands) and **Pen** (the
  Flexoki inks). A layer the ripple setting holds reads "Locked (held by Ripple)".
- **Ripple** (Follow, Direct listeners only, Only the edited layer): a hand edit with Direct or Only first asks
  Python's `hold`, then lays the edit on the held score, as the web bench does.
- **Relations** as the sheet played them, one line each ("R1 · imitate 1 · L2→L4", or "never fired").
- **Measure**: the catalogue's devices as boxes, on the score's `devices`.
- **Keep as group** (`POST /api/synthesis/keep`): one layer per score layer that drew (and Measure), one undo step,
  missing pens stored as the Pens editor stores them. **Replace group** shows when the bench was reopened from a
  member of a kept synthesis group: the same keep with `replace`, one undo step.
- Every score operation runs on its own thread and shows in the badge ("Recomposing around the locks…", seconds,
  Cancel, which interrupts Python). Times through the door on this machine (load 25 to 50): catalogue 27 s cold,
  start with the listen writer 16 s, a keep of a ten-layer listen sheet 15 s.

## The Magnetic field instrument

- The magnets drawn on the sheet over the drawing (bars as their outline with "N→", poles as circles marked N or S),
  the frame's edge in grey. A press on a magnet selects it; a drag moves it (the drawing follows as each one is made,
  the newest winning); the move leaves the blend (`mix_active` off).
- The selected magnet's Kind, Rotation, Length, Thickness, Strength, Flipped, Locked; Add bar / north / south;
  Delete. While corners are stored, the count and kinds are fixed (as on the web).
- **Four corners** A to D: Store (Replace), Recall; Clear presets; with all four stored, **Mix X** and **Mix Y**
  blend them (`interpolated`, ported from `magnetic_arrangement.js` with `fit`, the angle unwrapped once for the
  square; unit-tested).
- The field's other params (density, style, seed...) are the generic rows.

## Commands run, with results

All from this worktree, `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config and projects folders (as
`check.py` and the parity harness make them), temporary ports, simulator only. The machine was shared with other
agents' builds (load 10 to 70): the cold release build took about 75 min, each relink 15 to 40 min.

| # | Command | Result |
|---|---|---|
| 1 | scratch probe of the new door commands (isolated config) | `synthesis catalogue` 27 s cold, `start writer:listen` 16 s (10 layers), `hold` direct, `lock` (134 kB score), `keep_synthesis` 15 s (10 members, 10 pens minted, kept in memory); config dir empty after |
| 2 | `door.py door-keep-synthesis` | **PASS**, 7 steps (keep, undo, redo, Replace group, undo, redo, a refused replace of a non-synthesis group), identical to Python's `Session` |
| 3 | `door.py` (all) | **12 of 12 PASS**, `door layers identical to Python's`, `door-stateless` still byte-identical |
| 4 | `docops.py pen-gestures shape-ops family-patch family-groups family-tween-placement family-delete` | `all scripts identical`. The scripts that copy real projects from `~/AxidrawProjects` were not run (the brief forbids touching it) |
| 5 | `cargo test --release` (native/document), first runs | 51 of 52: `door::tests::interrupt_stops_a_long_request` failed in the full suite ("an interrupt left the door down: Down(\"interrupted\")"), passed alone. Cause: an interrupt landing while the worker was still starting (its `hello` / `catalog`) left the door `Down`. Fixed (`door::down_or_off`): such a start leaves it `Off` |
| 6 | the same after the fix, twice | **52 of 52**, twice |
| 7 | `cargo test --release` (native/app) | **24 of 24** (the new `bench_engine`, `bench_generic`, `bench_magnetic` tests included) |
| 8 | `pytest -q tests/test_mcp_*.py` | **126 passed** |
| 9 | `cargo build --release` (native/app), first | 4 errors (a trait import, a stale document crate), fixed; then a borrow error, fixed; then clean, no warnings |
| 10 | `check.py` run 1 | 13 FAIL: the module browser's wait looked for the "Image-driven" heading, now below the fold behind ten benches; the check waits for "Procedural" |
| 11 | runs 2 to 5 | 14h failures, each a check defect, fixed in turn: Open in Bench clicked where the button stood before the list narrowed; the reopen compared status lines with their milliseconds; Play expected to start from 0 (it plays on from the step shown, 300 of 1200); the group keep selects the group, not its members (the app now reopens a selected kept group from its first member) |
| 12 | run 6 | **24 of 24 PASS** in 115 s, committed as `c3d0820` |
| 13 | run 7 (Magnetic field path added) | 14d FAIL: "timed out after 30 s waiting for the recovery offer" (kill -9 recovery; not touched by this work, green in runs 2 to 6) |
| 14 | runs 8 and 9 (with the door fix and the Magnetic field path) | **24 of 24 PASS, twice** (111 s, 109 s). 14d did not recur |

Step 14h in run 9: Flow field (Rust) opened from New Layer's Open in Bench, wavelength 60 → 141.3 in place (one try),
Surprise a second try with a new seed, kept (one step) with the seed shown, Cmd+B reopened it on the same drawing,
undone. Homeostat (Python): opened at step 300, Step − to 299, Play ran on by itself, Pause at step 377, kept at 377
(one step), undone. Magnetic field (Python): a magnet dragged on the sheet (70, 85) → (80.54, 91.59) in place, four
corners stored, Mix X 0 → 0.24 blended, kept with the blend, presets and `mix_active` (one step), undone. Synthesis:
the catalogue pending at once in the badge, the default score drawn, Seed + a new try, L0 locked through Python, Keep
as group (one step), Cmd+B on the kept group reopened it ("Replace group" shown), Seed +, Replace group swapped the
members in place (same group, one step), both undone.

Pictures I looked at (`/private/tmp/claude-501/-Users-ianduclos-worktrees-claude-benches-idk-axibridge/74f1b778-be4b-4f10-a2a2-d9d2bc5dc9ae/scratchpad/shots9/`, 42 to 50, and `shots5/`): the generic bench's column is the inspector's form with stacked sliders, the Seed row and a collapsed Locks; Homeostat's transport sits under the paper
(Play, Step −, Step +, the steps slider, its value); Synthesis's column reads Start from, Ripple, Recompose (dimmed with
its reason on a sealed score), the layer line and its Locked, Hand, Pen, Relations, Measure; the Magnetic field's
outlines sit exactly on the field's own magnet silhouettes, the selected one in the accent, the corners as
Replace / Recall pairs, then Mix X and Mix Y.

Seen in the pictures and left as is: a Surprise of Flow field walked Line separation to its 0.5 mm floor (a 160 m
black slab). The walk (a quarter of the range) is a guess; a smaller walk, or Surprise leaving density-like fields
locked, is Ian's call.

## Choices made

1. **One generic bench, not a bench per generator.** Every generator opens in it: Open in Bench in New Layer, the ten
   web benches under Benches, Cmd+B on any generator layer. Pen, freehand, shape and brush layers have no bench.
2. **Surprise in the generic bench walks** (a quarter of the range from the current value) instead of jumping anywhere
   in the schema's bounds: those bounds are safety limits, not good ranges. Frame-like fields start locked.
3. **Keep always makes a new layer**, as before; a time-axis generator keeps the step shown.
4. **Play waits for each step** (the next is asked once the last has landed), so a slow step never queues up; the
   transport's scrub edits the current try in place.
5. **The Synthesis score operations are Python's**, through one door command, not ported; the bench owns its history
   (the strip), Python owns validation, as the web bench does.
6. **Replace group is swapped by the document**, not by Python: the door's throwaway session holds no such group.
   Proved identical to Python's `Session.keep_synthesis(params, replace)` by `door.py door-keep-synthesis`.
7. **Magnetic field is the generic bench plus an instrument**, not a kind of its own: its other params are the form's.
8. **Placement**: the instruments' new UI lives in the bench's own column and stage (the workspace takeover is the
   first placement, as for the first two benches). Alternatives: the Synthesis layer rows as a list beside the drawing
   (the web's arc diagram), the corners as a 2×2 grid on the stage.

## What Ian should try by hand

1. New Layer, type "flow", **Open in Bench**: drag a dial, Surprise, lock a dial, Surprise again, Keep.
2. Cmd+B on any generator layer: it reopens in its bench.
3. New Layer › Benches › Homeostat: Step −, Play, Pause, Keep (the layer is at that step).
4. New Layer › Benches › Synthesis: wait for the catalogue (about 30 s the first time, shown in the badge), Start from
   "listen", lock a layer, Recompose, change a hand with Ripple on "Only the edited layer", Keep as group; Cmd+B on a
   member, Seed +, Replace group.
5. New Layer › Benches › Magnetic field: drag a magnet, Store A, move, Store B, C, D, then Mix X / Mix Y.

## Left, for a fresh agent

In everyday importance, each with where to start:

1. **Hand Drift** (`static/js/hand_drift_bench.js`, `sources/hand_drift.py`): opens today in the generic bench (it is
   unlisted, so only Cmd+B on a kept layer or `axibridge.open_bench {"module": "hand_drift"}` reach it). Its own
   instrument: the drift line's regimes and the frozen hands as pickers. Pattern: a `bench_hand_drift.rs` instrument
   like `bench_magnetic.rs` (state + `column()` returning a new recipe), hooked where `mag` is in `bench.rs`.
2. **Second Reading** (`static/js/second_reading_bench.js`, 945 lines; bench capabilities `intervene`, `branch`): its
   time axis (`turns`) already plays in the generic bench; missing are interventions at a turn and branches. Likely
   needs a door command over its own API (check `axibridge/api.py` for `second_reading`).
3. **Mosca / Mosca 2** (`mosca_bench.js`, `mosca2_bench.js`): listed under Benches and open in the generic bench, but
   a Mosca keep needs its recording carried back as an asset; `door.rs` / `door.py` would need a command that returns
   the recording's bytes and a document op that stores them as an asset (outside history, as `put_asset`). Mosca 2 is
   Rust (`frozen::Mosca2`) and replays kept strokes only.
4. **Linedraw v3** (`linedraw_bench.js`, `linedraw_regions.js`, `linedraw_detail_regions.js`): image in, analyse,
   face regions, styles; the generic bench shows its schema, but images through the door have not been exercised and
   the analysis jobs (`/api/linedraw/jobs`) have no door command.
5. **Synthesis, still missing**: the arc diagram (relations drawn, drag between layers to add one, click an arc to edit
   it), editing a relation's params with the `when` dimming, per-layer dice, per-control locks for Shuffle, saved
   syntheses (Save writes a machine store, so it must go through the engine, never the door), a device's placement
   and controls in Measure (only on/off with the catalogue's default), highlighting a selected layer's lines.
6. **Generic bench**: asset uploads from the bench (the select lists the project's images; the upload button does
   nothing there), image generators through the door (assets are not passed by `bench_engine::generate`), the web's
   field grouping for Homeostat (`homeostat_bench.js`), a trace chart of the process telemetry (the values are listed),
   module presets (`module_library`), Save to gallery.
7. **Magnetic field, still missing**: Scatter (`scattered`, with the locks), rotating a bar by a handle on the sheet,
   the web's preset (module library) controls.
8. **Keep in place**: Keep always adds; "update the kept layer" is Ian's call (Replace group exists for Synthesis).

## Unverified

- Nothing here was tried by hand; the check's input is synthetic. The Synthesis column with a ten-layer listen score
  (scrolling, the relation lines' length) was only seen through the probe, not on screen.
- Dragging a magnet while a slow drawing is pending (the drawings are fast here, 0.1 to 0.3 s).
- Engine mode (`--engine`): Keep and Replace group post the same routes the Python server has, not run.
- Ripple `direct` / `none` from the UI: the `hold` op was probed through the door; the check changes no hand.
- A Cancel during a Synthesis operation (the interrupt path is the drawing's, proved for Gesture Studies).
- The bundle (`bundle.sh`) was not rebuilt.
