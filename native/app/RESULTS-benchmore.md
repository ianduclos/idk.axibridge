# The remaining benches and bench polish: results (branch `native/benchmore`, 2026-11-23)

The brief: Second Reading as an instrument, Mosca with its recording carried into the document, Homeostat and Venation
as proper time-axis instruments where play and scrub were not enough, Magnetic field and Synthesis gaps, a bench status
line with real stage progress from the door, and measuring devices for any bench that has them on the web. Not Hand
Drift, not anything in the Gesture Studies bench, not Linedraw (other agents).

**State:** `check.py` (document mode) **29 of 29**, twice (runs 7 and 8, the last on the committed source), with the new step **14u**; `cargo test --release` native/document
**67 of 67**, native/app **33 of 33**; `door.py` **13 of 13** identical to Python (`door-mosca` new), `docops.py` synthetic scripts identical; MCP and Mosca pytest **146 passed**. Not tried by hand.

Built, in everyday order: **(1)** stage progress from Python in every bench that waits on the door (the badge and the
status line), **(2)** the Mosca recording bench with its recording stored in the document at Keep, **(3)** Second
Reading as an instrument (Continue, Your turn with a stroke drawn on the paper, Try another, branches, its own undo,
New drawing), **(4)** a trace chart of the process telemetry for every time-axis generator (Homeostat's essential
variables, Venation's attractors and tips) and Homeostat's field groups, **(5)** Magnetic field's Scatter, Reshuffle and
Clear with locked magnets kept. Left: Mosca 2, the Synthesis gaps, devices outside Gesture Studies and Synthesis (see
"Left").

## What was built, file by file

New files:

- `native/document/src/door_mosca.rs` — `Document::add_mosca_layer(params, given)`: `Session.add_generated_layer("mosca",
  …)`, one undo step, the recording stored as a document asset outside history (`put_asset`, as Python's asset store
  holds it, so undo leaves it). The bytes come from `given` (name → file: the bench's copy), else the document's own
  asset, else the worker's cache (`door::mosca_bytes`); none: refused as Python refuses. Proved identical to Python's
  `Session` by `door.py door-mosca` (keep, undo, redo, a regenerate from the stored asset alone, a second keep from the
  document's asset, an unknown recording refused on both sides).
- `native/app/src/bench_instrument.rs` — the `Instrument` trait: what a generator needs inside the generic bench
  beyond its schema's rows (a column part, the paper's pointer, a band under the paper replacing the transport, a tick,
  Keep's body, a task of its own, Cancel, the status line, `ui.inspect`). `Asked::Edited` edits the current try in
  place, `Asked::Jump` makes a new try, as the bench's own controls do. `for_module` picks Mosca or Second Reading.
- `native/app/src/bench_mosca.rs` — the Mosca recording bench (below).
- `native/app/src/bench_second_reading.rs` — Second Reading as an instrument (below); three unit tests (staged controls
  recorded at the next turn; an edit of the past forks, Try another branches, undo restores; event order).
- `native/app/src/bench_status.rs` — the stage progress: `of(threads)` reads `door::progress`, `line` formats it
  ("step 2 of 5 · voice diagram · 23 %"), `paint` draws the line and a bar in the badge.
- `native/app/src/bench_trace.rs` — the trace chart under "This step": a metric select, the series from the first step
  to the one shown, the current step marked, the range at the edge.

Edits to shared files, kept small:

- `axibridge/door.py` (Python, additive; MCP and Mosca pytest green): **progress frames** (a request whose header has
  `"progress": true` may get `u8 2 | {frac, msg}` frames before its reply, from `registry.report_progress`, throttled as
  `events.progress_sink`; without the flag nothing changes); a **`mosca` command** (`recordings`, `prepare`, `info`,
  `bytes`: `mosca_api`'s reads, the bytes as payload; the mosca-draw folder is only read); `generate` of a time-axis step
  also answers `extra.process.trace` (every numeric telemetry value from step 0 to the step shown); the command table
  moved into `_dispatch`. Why: the brief's progress channel, the Mosca keep, the trace chart.
- `native/document/src/door.rs` (+~110): every request asks for progress; `exchange` reads progress frames until the
  reply and keeps the last per thread (`door::progress(thread)`, cleared at the reply); `mosca`, `mosca_bytes`; test
  `progress_frames_reach_the_caller`.
- `native/document/src/ops.rs` (+2, the `#[path] mod door_mosca` lines); `door_layer.rs` (±1: the old "add it in engine
  mode" refusal of `mosca` now calls `add_mosca_layer`); `replay.rs` (+3: `add_generator_layer` with `assets` for
  mosca); `http.rs` (+1: `POST /api/layers/generate` passes `assets`).
- `native/document/parity/door.py` (+~35: `mosca_recording()` fixture, scenario `door-mosca`); `docops.py` (+6: the
  Python twin puts the given recording in `mosca`'s prepared cache, as the bench's prepare does).
- `native/app/src/bench.rs` (the shell; Gesture Studies' agent edits it too: every change is a hook line): the four
  `#[path]` modules and `trace`; an `inst` field; `Bench::open` asks `instrument::for_module`; `send` asks nothing while
  the instrument is not `ready`; `at()`, `progress()`, `asked()`; the instrument's tick, stage, band, column, Keep body,
  keep block, task, Cancel/Escape, readout and report; Surprise and the seed buttons off where the instrument says;
  the badge taller with the stage line and bar; the status line with the stage; `ui.inspect`'s `workbench.instrument`
  and `workbench.progress`; the trace under "This step".
- `native/app/src/bench_engine.rs`: `hold_asset` / `held_asset` (files the bench's door previews pass as assets, so a
  restarted worker still draws a recording), `placement` public.
- `native/app/src/bench_generic.rs`: `trace_metric`; Homeostat's four field groups (`homeostatFormSchema`).
- `native/app/src/bench_magnetic.rs`: `scattered` (ported from `magnetic_arrangement.js`), the Scatter section; a
  unit test.
- `native/app/tools/check.py`: `AXIBRIDGE_MOSCA_DIR` inside the run's home in the app's environment (one line; the
  check never reads the real mosca-draw folder), `MOSCA_FIXTURE`, `step_benches_more` and its one line **14u**.

## The status line with stage progress

Python's `report_progress` (the web app's `X-Axb-Task` feed, docs/MODULES.md "Bench status bar") now reaches the native
bench: while a drawing, a Synthesis operation or an instrument's task waits on the door, the badge shows the stage and
its share under the seconds ("step 2 of 5 · voice diagram · 23 %", a bar when the share is known), and the status line
reads "drawing Shape atlas… 31 s · step 2 of 5 · voice diagram · 23 % · Cancel or Escape stops it". A request that
reports nothing looks as before. Measured: Shape atlas sends 12 frames in about 47 s, the Magnetic field 16 in its
first, cold 6 s.

## The Mosca bench

New Layer › Benches › Mosca (or Cmd+B on a kept Mosca layer). The column: the recording shown with its stopping point
(`e1 / walk · 5.00 % · 0.20 s`), Curve tolerance, a search, Refresh recordings, one section per experiment with its
recordings (the one shown marked "(shown)"), the attribution. Under the paper: Play / Pause, Sample − / Sample +, the
Progress scrub. Play rests 70 ms on each stopping point once drawn, as the web bench; from the end it starts again
blank. Keep is off until a recording is chosen and something is drawn. Keep posts `/api/layers/generate` with the
recording's file, so the document stores it (Save puts it in the package's assets). Reopened from a kept layer, the
recording is read from the document. Thumbnails are not drawn (the web loads an SVG per recording).

## Second Reading

The column: the branch and its turn; **Continue**, **Your turn** (the paper is armed and outlined; a stroke drawn on it
becomes a stroke event at the next turn, smoothed live as the web smooths it; Escape cancels), **Try another** (a new
branch with a branch event and a new random stream); **Undo / Redo** of these edits (the bench's own history, memory
only); the **Branch** select once there are two; the staged controls (Reading and the six dials, "control change
queued for turn N", Discard pending) and Pen smoothing; **New drawing** (boundary, width, height, seed, Random seed,
Start). Under the paper: Play (one more turn each time the last has drawn and rested 360 ms) and the turn scrub over
the turns played. An edit at a past turn forks a branch ("Revised controls", "Human revision"), so no branch's future
is rewritten. Continue and a stroke edit the current try in place; Try another, a branch switch, Undo and Redo jump. A
try picked in the strip is taken back into its branch. Keep keeps the branch shown, its events included.

## Commands run, with results

All from this worktree, `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config (the scratchpad or check.py's
own), temporary ports, simulator only. The machine was shared (load 10 to 40): the cold release build took about 75
min, each relink 26 to 47 min.

| # | Command | Result |
|---|---|---|
| 1 | scratch probe of `axibridge.door` (progress flag, magnetic field; a request without the flag; `mosca recordings`) | 16 frames then the reply; no frame without the flag; recordings listed |
| 2 | `cargo test --release door` (native/document), first | 3 of 4: the new progress test asked `density 1.0`, below the field's minimum 24; fixed the test |
| 3 | the same | **4 of 4** |
| 4 | `door.py door-mosca` | **PASS** (6 steps, 1 refused on both sides); `door-stateless` still byte-identical |
| 5 | `pytest -q tests/test_mcp_*.py tests/test_mosca.py tests/test_mosca_api.py` | **146 passed** |
| 6 | `cargo build --release` (native/app) | first: 16 errors (the `Props` trait not imported), then a closure moving a list; then clean (one old warning, `Drawing::engine`, not mine) |
| 7 | `cargo test --release` (native/document) | **67 of 67** |
| 8 | `check.py` run 1 | 14u FAIL: Mosca's Play from the start ran through 100 steps with no rest, too fast for the check to see (and unlike the web's 70 ms); and choosing the first recording left an empty first try. Both fixed in the app |
| 9 | runs 2 to 4 | 14u FAIL, each a check defect: the Magnetic field draws in 130 ms even at its densest (no time to see the badge; the check now uses Shape atlas), the status line lags `ui.inspect` by a pass (now waited for), Escape went to the focused select (now the badge's Cancel) |
| 10 | run 5 | 14u FAIL: `doc.state`'s `assets` lists decodable images only, so the stored recording is not there (correct for the pickers); the check now saves and reads the package's `document.json` |
| 11 | run 6 | 14g FAIL (pens: "waiting for the document reopened", 15 s; not touched by this work), 8 skipped after it |
| 12 | run 7 | **29 of 29 PASS** in 151 s |
| 13 | `cargo test --release` (native/app) | **33 of 33** (the new Second Reading, trace, status and Scatter tests included) |
| 14 | `door.py` (all) | **13 of 13 PASS**, `door layers identical to Python's`, start to hello 0.93 s |
| 16 | rebuild after the last edit (the band's "played to" text removed), `check.py` run 8 | **29 of 29 PASS** in 141 s: the committed source |
| 15 | `docops.py pen-gestures shape-ops family-patch family-groups family-tween-placement family-delete` | `all scripts identical` (the scripts copying real projects from `~/AxidrawProjects` not run, as the brief forbids) |

Step 14u in run 7: Gesture Studies' Shape atlas picked, the stage `step 1 of 5 · voice diagram · 5 %` in `ui.inspect`,
the badge and the status line, Cancel, the progress gone; Mosca: 3 recordings in 2 experiments from the fixture folder,
`e1 / walk` prepared and drawn at 100 %, Sample −, Play to the end, Play from blank, Pause at 5 %, kept (one step, the
progress as shown), the recording in the saved package's assets, reopened from the kept layer at 5 %, undone; Second
Reading: drawn at turn 12, Reach staged (nothing drawn or recorded), Continue → a controls event at 13, Your turn and a
drag on the paper → a stroke event at 14 (one branch), Try another → a second branch with a branch event at 15 and a
second try, kept (turns 15, events controls · stroke · branch, one step), undone.

Pictures I looked at (`/private/tmp/claude-501/-Users-ianduclos-worktrees-claude-benchmore-idk-axibridge/b84a6d57-e32b-4dba-a22d-22d1033973ca/scratchpad/shots7/`,
71 to 78, and `shots4/74`, `shots5/71`): the badge with the stage line and a thin bar above Cancel (the first cut put
the bar through Cancel: the badge now grows); Mosca's walk at 100 % and paused at 5 %, the experiments as sections with
counts, the transport under the paper (its readout first wrapped beside the scrub: moved to the column); Second
Reading's stroke as a straight line where the drag went and the reading's answer around it, the column's buttons,
staged dials and New drawing (the band's "played to 14" wrapped: removed). The Magnetic field's Scatter section
(`shots1/71`): Count, Type, Scatter / Reshuffle / Clear, the hint.

## Choices made

1. **Instruments inside the generic bench**, behind one trait (`bench_instrument.rs`), not new bench kinds: the shell
   keeps the drawing thread, the strip, the badge, Keep and Close; `bench.rs` gains hook lines only, which keeps the
   merge with the Gesture Studies agent's edits of the same file small. Magnetic field keeps its older direct hooks.
2. **Placement:** everything is in the bench's own column and stage (the workspace takeover, as every bench).
   Alternatives: Mosca's recordings as a list over the paper (the web's browser beside the drawing), Second Reading's
   turn controls on the band under the paper instead of the column.
3. **Progress frames are asked by every request** (`"progress": true`) and are additive: a client that does not ask
   gets none. Only the last frame per thread is kept; the bench reads it for whatever it waits on.
4. **Mosca's recording reaches the document through a file the bench holds** (`hold_asset`), passed with the Keep
   request (`assets`), and through the worker's cache as a fallback; the bench's door previews pass it too, so an
   interrupted (restarted) worker still draws it.
5. **A Mosca recording is not listed as an image** (`doc.state`'s `assets` decodes images): it does not appear in image
   pickers. It is in the package (`document.json` `assets`).
6. **Second Reading's branches and undo are the bench's**, in memory, as on the web; Keep keeps the active branch.
   Branch, Undo, Redo and New drawing are jumps (a new try, or the try already holding that recipe).
7. **The trace shows the whole run** up to the step shown (Python sends the series), not only visited samples as the
   web does; no viability band is drawn (nothing is inferred from the telemetry, as on the web).
8. **Surprise and the seed buttons are off** in Mosca and Second Reading (Mosca has no seed; Second Reading's seed is
   New drawing's).

## What Ian should try by hand

1. New Layer › Benches › Gesture Studies, pick Shape atlas: the badge names each stage with its share; Cancel.
2. New Layer › Benches › Mosca (your real mosca-draw folder): open an experiment, pick a recording, Play, Pause, a
   sample back and on, tolerance; Keep. Save, close, reopen the document, Cmd+B on the kept layer.
3. New Layer › Benches › Second Reading: Continue a few turns, move a dial and Continue, Your turn and draw on the paper,
   scrub back and draw again (a new branch), Try another, switch branches, Undo / Redo, Keep.
4. New Layer › Benches › Homeostat: Play; under "This step" the trace of the variable (pick strain, rerolls); the
   groups Viability (open), Hand and coupling, Frame and seed, Fine tuning.
5. New Layer › Benches › Magnetic field: lock a magnet, Scatter, Reshuffle, Clear.

## Left, for a fresh agent

In everyday importance:

1. **Mosca 2** (`mosca2_bench.js`, `docs/MOSCA2.md`, `axibridge/mosca2_api.py`, `mosca2/jobs.py`): opens in the generic
   bench. Its instrument needs the page composer (six starting pieces from `/api/mosca2/materials`, Territory parts,
   move / rotate / scale / hide / remove a part), the fly's arrow on the sheet, Run (a job of up to 8 minutes in its own
   process: a door command `mosca2 {op: status|materials|start|get|cancel}` over `manager`, polled by an instrument
   task, its progress shown through the same frames), the history (Before, Added only, Combined, Undo last response),
   Keep and Resume. It is Rust-drawn (`frozen::Mosca2`) once kept. Pattern: an `Instrument` like `bench_mosca.rs`.
2. **Measuring devices outside Gesture Studies**: the web has them in Gesture Studies (done by another agent) and
   Synthesis, where the native Measure is still on/off with the catalogue's default. The device rows (placement, side,
   controls) live in `bench.rs` (`rebuild_devices`, `read_devices`) for Gesture Studies; Synthesis needs the same over
   `score.devices` (`bench_synthesis.rs` `show_measure`). Move the device rows into a module of their own once the
   Gesture Studies agent's work has merged, then use it from both.
3. **Synthesis, still missing** (as `RESULTS-benches.md` lists): the arc diagram, relation params with the `when`
   dimming, per-layer dice, per-control locks, saved syntheses (through the engine, never the door), highlighting a
   layer's lines.
4. **Magnetic field**: rotating a bar by a handle on the sheet; the web's preset (module library) row. Pole spacing and
   the scatter strengths are the generic rows already.
5. **Mosca**: thumbnails per recording (the door could answer `mosca thumbnail` as strokes); the web's 60,000-point
   display thinning (the native bench draws every point: fine for the fixture, unmeasured on the largest real
   recordings).
6. **Second Reading**: the web's Pin reference / Compare and Save to gallery; preset controls.
7. **Progress elsewhere**: the document's own door requests (a resolve through an unported effect, a keep) report
   progress into `door::progress` too, but only the bench reads it; the status bar outside a bench does not.

## Unverified

- Nothing tried by hand; the check's input is synthetic.
- Mosca with the real mosca-draw folder (only the isolated fixture of 3 recordings × 400 samples was drawn; the real
  folder was only listed once by a probe). Large recordings' drawing speed on the bench's egui painter.
- Second Reading's `fit` boundary (strokes outside the frame), the 128-event and 20,000-point limits from the UI (unit
  tests cover the rules, not the buttons), Play to turn 64, New drawing.
- The trace chart and Homeostat's groups were not photographed in 14u (14k photographs Homeostat; look there).
- Scatter, Reshuffle and Clear were not driven by the check (a unit test covers `scattered`).
- Engine mode (`--engine`): a Mosca Keep there posts to the Python server, whose prepared cache never saw the
  recording (the door prepared it), so it would most likely be refused ("no Mosca recording asset named …"): not run.
  Document mode is the default and is what the check covers.
- The bundle (`bundle.sh`) was not rebuilt.
