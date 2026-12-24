---
project: idk.axibridge
state: active
updated: 2026-12-24
machine: mac+pi
summary: The native app's Finishes bench has three finishes for Ian's own closed shapes (Grown in, Mould, Worn surface), merged and waiting for his hand test; Matter has 22 rounds reviewed and round 23 waiting for him; the UUNA TEK 3.0 preparation waits for the machine.
next:
  - Ian — try the rebuilt native app by hand, Layer > Finishes on his own closed shapes first (native/app/dist/AxiBridge Native.app; native/app/RESULTS-finishes.md last section, other areas in native/app/RESULTS-*.md and native/engine/RESULTS-*.md)
  - Ian — judge Matter round 23, twelve sheets on curve divisions and slits (.local/matter/out/r23/overview.jpg); then design the whole-sheet bench from what holds (docs/design/2026-12-24-matter-next-benches-ideas.md)
  - First plot from the native app on real hardware is Ian's, small, after an isolated simulator run
  - Timeline redesign with lanes and parameter diamonds (design note of 23 November, W4 and W12); the last unbuilt part of that note
  - When the UUNA TEK 3.0 arrives (about late January 2027) — the 11-step bring-up in docs/UUNATEK.md (step 4 now uses the pen-height ladder), before any real plot
handoff_for: ian
---

# idk.axibridge — status

**24 December, Mould and Worn surface** (native app, on `main`, not pushed):

- Two more finishes in Layer > Finishes: Mould (Damp, One drop; starting spots dragged on the drawing) and Worn surface
  (Scraped, Rose and olive; the surface slides under the shapes). Not tried by hand, nothing plotted.
- On the merged build: unit tests pass (139, 88, 71) and check steps 14f0 and 14f1 pass. The one full `check.py`, on the
  branch before its last change: 42 passed, 15d failed as before, 15e skipped (it needs 15d's document).
  Details: `native/app/RESULTS-finishes.md`, second half.

**24 December, Finishes bench** (native app, on `main`, `d1b6419`, not pushed):

- Layer > Finishes fills the selected layers' closed shapes with "Grown in", live, in Rust; Keep makes a group of one
  layer per ink. Not tried by hand, nothing plotted.
- Unit tests pass (133, 87, 67). No full `check.py` run was green; the steps that failed passed by themselves, except
  15d, which fails with the December 18 build too and was not run again. Details: `native/app/RESULTS-finishes.md`.

**22 to 23 December, Matter** (`tools/matter/`, on `main`, not pushed; no app code touched, app tests not run):

- Thirteen rounds of drawing research with Ian, each with a private review page; index in `tools/matter/PROCESS.md`.
- Synthesis: `SYNTHESIS.md`, `REMAKES.md`, `results/catalogue.json`. The old renderer flattered; `real_pen.py` replaces it for
  anything shown to Ian, at A2. Its ink figures are assumptions, nothing has been plotted.
- Ian prefers the uncorrected real-pen look to the remakes (`results/synthesis-review.md`).
- Still open from before, moved out of `next`: Ian's hand check of Plot > Document (`native/app/RESULTS-docbed.md`).

**11 December, UUNA TEK bring-up kit** (on `main`, `4992d77`..`1e5962a`, not pushed):

- Read the maker's software (Inkscape extension V7.0.2, their Drive) and the iDraw 2.0 API zip:
  the latter is a different line (DrawCore board), not ours. Notes in `docs/UUNATEK.md`.
- Mechanical home (`$H` or `G90 G28`) behind `home_command`, off by default; clears a custom
  origin. `POST /api/machine/mechanical_home`, blocked in the MCP.
- Auto-connect also finds the UUNA TEK when no AxiDraw is present and exactly one CH340 port
  answers a GRBL `?` (it opens and pings any CH340 device at startup).
- Pen-height ladder: one job of up to 20 strokes, each lower (`POST /api/calibration/zladder`,
  per-job `layer_pen_z_down`, never stored); refuses heights past 12 mm.
- MCP jog checks the active machine's bed. Native Pens list: Z down / Z up columns (dialog now
  ~1200 pt wide; merging the height columns is an option if it feels cramped).
- Tests: UUNA/MCP 114 passed; UI files rerun 436 passed (the full run had 109 UI fixture
  errors under load, all passing on rerun); native pens 6/6, `check.py` 42/42.
  `test_module_refinements_ui.py::test_effect_category_chips_describe_input_geometry` fails
  every time with a JS "Cannot access 'C' before initialization", on the previous commit too:
  pre-existing, not investigated.
- Ian: the native app is the main surface from now on; the web app stays as the lab.
- Homing: expected to be like the AxiDraw (power-on spot is home, no switches). Settled at
  bring-up step 2 (`$22`, a look at the corner). Clearing the origin after `G28` stays as is;
  specifics as we go. Open: whether auto-connect may ping unknown CH340 devices at startup.

**26 November, prepared for the UUNA TEK 3.0** (on `main` through `28bc931`,
pushed to GitHub 27 November; the machine arrives in about two months):

- New backend `uunatek` (GRBL/FluidNC G-code over serial): `axibridge/backends/uunatek.py`,
  `grbl_link.py`. Tested against a fake port only (`tests/fake_grbl.py`, 34 tests).
  What is built, what is not, and the bring-up checklist: `docs/UUNATEK.md`.
- Bed and soft envelope are per physical machine (`manager.machine_bed()`, `machine.bed`
  in `/api/state`); the simulator can stand in for either machine. The G-code backend
  drops points closer than 0.01 mm at send.
- A project carries its own bed (`Project.bed`, default 300 x 218, up to 1200 mm; both
  engines; `POST /api/project/bed`, undoable). The handover refuses a drawing that does
  not fit the active machine. Native app: Plot > Document has bed presets and an
  Optimisation section. Report: `native/app/RESULTS-docbed.md`.
- Plot optimisation: a 2-opt pass on the sorted order (on by default, up to 3000 paths
  per layer) and optional sorting across layers of one pen.
- Finer defaults in both engines: curve tolerance 0.05 mm for grammar, text, text_fill;
  simplify 0.02 mm for brush and shape. Saved layers keep their stored values.
- Verified on the merged tree: cargo engine 125 / document 83 / app 63, parity for the
  changed modules, docops, door, roundtrip, 151 touched Python tests. Full Python suite
  on `7e40401` (before the merge): 2722 passed, 1 failed, 2 skipped; the helper's full
  run on its branch: 2743 passed, 2 failed, 3 skipped. All three failures are web UI
  tests that pass alone; `tests/test_fill_tool_ui.py`'s `frontend_mode` fixture moves
  `axibridge/static_dist` aside while another fixture rebuilds it, which is a likely
  cause (not confirmed). The full suite was not rerun after the merge.
- Not built: UUNA auto-connect, pen heights in the native Pens list, a pen-height test
  stroke for this machine, Wi-Fi, a Rust-side optimiser; the web app's own drawing tools
  and the MCP jog bounds still assume 300 x 218.

**24 November, the UI wave and the engine ports:** all on `main` through
`b184e60`, each merge proven on the merged tree (release build, cargo tests,
parity scripts, door, MCP tests, `check.py` twice).

- UI wave: the look (buttons, bench colours, labels), the split window with
  the Layers switch, the title bar switcher, the options bar, pen and knife
  behaviour, the Plot workspace (connect, pass choice, Stop and Return home),
  the Pens list, Versions tab, one catalogue, Sheets tab. Not built: the
  timeline redesign with lanes and diamonds.
- Engine in Rust, default on, each with an opt-out switch (`AXENGINE_*`,
  listed in `native/engine/PORTING.md`): fast marching, magnetic field,
  homeostat, second reading, venation, text, the remaining effects
  (contract_expand, offset_fill_v2, bitmap, lineart edges and hatch, hand,
  eigen_fill), all 31 Gesture Studies, Synthesis with its measuring devices
  (901 identical, 0 FAIL of 950), and the Linedraw sketch. Fast routes
  without GEOS for the live preview; anchored offset fills; gesture fast mode
  by default with a drift guard. Plotting reads the Exact result only.
- Linedraw bench (`native/app/RESULTS-linedraw.md`): v3 goes through the door
  to Python. Not built: Keep separate layers, typed coordinates, exclusion
  polygons. Real models untested.
- Fixed on the way: `eigen_fill` raster origin in both engines (`413bda2`);
  a door race on reopen (`5e4d425`). Open: Python's eigen_fill output can
  depend on what the process drew before (`native/engine/RESULTS-rsfx2.md`,
  finding 2).
- After Ian's first hand test of this build (evening): a generator picker in
  the bench, a New layer menu in the Layers footer, Bench from the title bar
  opening the last generator or a catalogue (`73bdcdb`); a step's parameters
  unfold in the Inspector list by default, the palette is a setting
  (`fa865d4`, his ruling, recorded in the design note); pen, drawing, brush
  and shape tweens in Rust, the timeline's endless wait fixed, a working
  status bar carrying the timeline readout (`dfc8a93`). Mosca 2 tweens are
  still refused.
- Still Python: video import, Mosca, Linedraw v3, plotting, the MCP server.
- Last run by the main session on `dfc8a93`: `check.py` 41 of 41 (one earlier
  run failed step 14v once; the step was made stricter in `969819c`, cause
  unproven). Nothing
  hand-tested; nothing plotted on hardware. Two commits in history (the rsfx
  and rsperf merges) do not build alone; `2cab325` repairs them.

**23 November, the native app towards a full app:** Ian: "i wanna continue
implementing stuff", "and i want a full app". Built in two waves by Opus
helpers in their own worktrees; each branch was merged into `main` only after
the merged build passed the scripted check, with the helper finishing its own
conflicts in the main checkout.

- Wave one (merges `55cef60` to `bb6ffe3`): the pen library editor, Animate
  with keyframe chains and a timeline, the Sheets workspace with tray and
  exports, the module library with presets and the gallery, the Fill tool,
  occlusion controls, a Versions dialog, opening from Finder, a bench for
  every generator, Synthesis and Magnetic field.
- Wave two (merges `b0bf2b0` to `da042c9`): images, frame sequences and colour
  separation; subtract, sketch, brushes, real-size zoom; door progress in
  every bench, Mosca, Second Reading; Gesture Studies and Hand Drift drawn in
  Rust inside the app with the door as fallback; manual tweens, key dragging,
  the Animation dialog with GIF, MP4 and SVG-frame exports.
- Gesture Studies port (`native/gesture-port`): slices 1 to 4 are in `main`
  (`2cb7ece`); the branch has gone on to 27 of 31 studies, bit-identical to
  the Python kit by its parity script, one known tie-break divergence.
- UI review page answered by Ian; decisions in
  `docs/design/2026-11-23-native-ui-ideas.md`. Nothing of it is built except
  the zoom field.
- Research: the UUNA TEK 3.0 A2 looks compatible (GRBL-style G-code over
  serial), `docs/research/uunatek-3-a2-2026-11-23.md`.

Last runs on `main` at `da042c9`: `check.py` 33 of 33, document parity
identical, door parity identical, MCP tests 136. Not done by the helpers:
Linedraw bench, Mosca 2, Synthesis gaps and devices, tray relayout with A-B
interpolation, Fill on a sheet preview, hiding the Layers footer's unused
buttons. Known flakes: `check.py` step 14h can lose a typed field when window
focus changes (retries added); step 14s once stored two checkpoints for a
Hand Drift add (seen once, not explained); the web test
`test_the_pass_queue_holds_for_a_pen_swap_then_continue_fires_the_next_pass`
fails intermittently and it is not established whether that predates the
plotting refactor. Branches and worktrees of both waves are merged and not
deleted; about 110 commits on `main` are not pushed.

**22 November, new capability in the native app:** Ian: "tbh idc if old
projects are picture perfect. today is a new day", then asked for benches and
pen tools in Rust, drawing on the Craft libraries, and picked plotting and
effects through the door from a gap list. Built by Opus helpers (two in their
own worktrees, merged with his go), each part reviewed, rerun and committed by
the main session.

- Versions in the document (`559d0d9`): named snapshots, a dated list that
  thins out, restore as an undoable edit, a size cap, cleanup of unused pieces
  that cancels on any doubt. Library only: no Versions menu. Stage three
  stopped there by his ruling (no module revisions).
- Pen, freehand draw, shape and knife on the canvas (merge `2712872`), on the
  Craft pen, which behaves like Photoshop's, not the web pen.
- The Python door (`ec7c265`, `050209d`): generators and effects Rust lacks
  are made by a worker the app starts; results are frozen or kept in the file,
  so a document reopens without Python.
- Territory ported to Rust (`17ca273`): same strokes as the JS engine within
  4.45e-13 mm on 88 cases, three to four times faster.
- The bench workspace (`cfce69e`): Territory with live dials, Gesture Studies
  through the door.
- Plotting: Python routes that plot a handed-over drawing through the one
  plotting path (`c549c86`, the session's plot code moved to
  `axibridge/plotting.py`), and File > Plot… in the native app (merge
  `2ce3e4c`). Simulator only; never on hardware.

Last runs by the main session: `check.py` document mode 22 of 22, document
tests 44, app tests 15, door parity and effects parity identical. Full Python
suite (helper's run, before the bench): 2668 passed, 2 skipped, 2 browser UI
failures that pass alone. Nothing here was tried by hand. Not pushed (55 local
commits). 18 December: all merged helper worktrees and branches were removed
to free disk (see HANDOFF.md); only `main` and `codex/split-workspace` remain.

**21 November, the document's file (stage two of native/DOCUMENT.md):** built
by one Opus helper in three phases, each reviewed, rerun and committed by the
main session (`a1c07ab`, `a7f1431`, `19d41ff`; task list in DOCUMENT.md
section K).

- The format: a `.axibridge` package (readable `document.json`, binary
  geometry and assets as content-addressed pieces), written with an atomic
  save. All 26 real projects round-trip with every coordinate identical on
  scratch copies; 931 MB of old folders become 193 MB of packages (289 MB with
  the old undo history imported). 600 kills mid-save left no damaged package.
  Power loss itself is untested.
- The file life: Open, Save, Save As, the unsaved mark by content, a lock
  (a second window opens read-only), recovery points inside the file every
  30 s and on signals, an untitled store in the config folder, old projects
  opening as new documents with their stored undo history. The old folder is
  never written.
- The app: the File menu on documents, both recovery offers, the document type
  in the bundle, save/open/new for agents on the control channel and the MCP's
  `native` target. `check.py` document mode 19 of 19 (rerun by the main
  session), engine mode 16 of 16, MCP tests 126 passed.
- Not done or not verified: the bundle was built but never opened; opening
  from Finder does not work (the framework delivers no open-file event); no
  garbage collection yet, so packages only grow; `flat` and `sentinel` still
  open in engine mode. The helper's full report, its choices and the hand
  tests: `native/document/parity/RESULTS-stage2.md`.

Not pushed (27 local commits).

**20 November, native app basics, the Rust engine, the document design:** Ian
said to keep building through helpers while he plans with the main session, to
test one broad path per checkpoint, and that the engine moving to Rust is
"obvious" after a spike ported two effects bit-identically at 45 to 250 times
the speed. Python and the web app stay as the lab for fast prototyping.

- `native/app`: a scripted check that runs behind other windows
  (`tools/check.py`, 16 steps in about 30 s; `--deep`), the inspector as one-line
  rows with one open, layer operations with groups, New/Open/Save with the
  unkept-work dialogue and live sync, selection and transform on the canvas,
  lines drawn on the GPU (a million vertices at about 5 ms a frame), and an
  owned engine that stops when the app dies.
- `native/engine`: 40 of 64 modules bit-identical to Python (loops, images with
  an exact JPEG decoder, GEOS 3.13.1 built from source, tweens), the compositor,
  a loader that resolves a project folder with no Python, a caching `Resolver`,
  parallel resolve, and a fast polygon mode. 24 of 26 real projects resolve
  identically; `anand` loads and resolves in 0.14 s against 19 s. Fast mode is
  within 0.000003 mm of Python on every project (Ian's limit is 0.05 mm).
  `PORTING.md` is the map; `parity/parity.py` is the proof (needs the rustup
  toolchain on PATH).
- Decisions recorded: the window shape (a stack is a list; timeline only when
  animating; tray only when used) and the new project file direction in
  [native/BACKLOG.md](native/BACKLOG.md); the document design and his rulings
  (explicit Save with recovery inside the file, named snapshots plus a dated
  list, old projects open as a new document beside the original, agents kept in
  from the start) in [native/DOCUMENT.md](native/DOCUMENT.md).
- Found on the way: undo history folders are 611 MB of the 930 MB projects
  folder; the web app's save is not atomic; GEOS is LGPL-2.1 (matters only if
  the app is distributed).

Nothing from this day is pushed (23 local commits).

**19 November, later, the native app:** Ian chose to go on. `native/app` is the
real app ("AxiBridge Native.app" via `native/app/bundle.sh`): it follows the web
shell's engine contract (attach on 2942, else start and own an engine), opens
saved projects from File > Open Project, and has a scriptable control channel
(`--control-port`, `native/app/tools/ctl.py`) for clicks, drags, typing and
screenshots. Ian tried it: "super raw, doesnt really work", "but im digging
this project", and "theres a huge difference in feel between the web version
an a native app". He could not select anything; a scripted check found row
selection working, so the likely cause is that canvas selection is not built
(unconfirmed). He then asked for the basics to be automated:
[native/BACKLOG.md](native/BACKLOG.md) holds the loop, his batch size (two or
three items) and his item order. Also that day: the engine's no-pen fallback
line width went from 0.5 to 0.2 mm at his request, `main` and `web-v0.2.0`
were pushed (later commits are local).

**19 November, native frontend exploration:** Ian does not want a packaged web
app and asked what a Rust frontend would take; he is exploring, not committed.
The web app is the checkpoint: tag `web-v0.2.0` on `87f4a54` (local only) and a
frozen runnable copy at
`~/Applications/idk.axibridge-checkpoints/AxiBridge-2026-11-19-87f4a54/`. Rust
work lives in `native/` and develops in parallel; the Python engine stays the
single resolve path. The record is
[the survey note](docs/research/native-frontend-survey-2026-11-19.md): what the
storytold Craft libraries offer (branch `next` only), two spikes
(`native/spikes/ui`, `native/spikes/pathops-occlusion`) and their results. Ian
ran the UI spike against a temporary server: "this is absurdly faster", and
"very very rough". Undo and redo in the spike were not exercised. From the
geometry spike came one shipped change, the vectorised `clip_paths`
(`c2a66bd`; full suite 2622 passed, 2 skipped, 1 fill-tool UI failure that
passed on three reruns), a fix for a stale shaped cache after replacing an
asset (the asset version is now in the shaped-cache key), and one debt
recorded in ROADMAP.md: no memo on the region step. The 2 November session's
uncommitted docs were committed the same day.

**2 November planning handoff:** Ian found the sidebar studies “much better”
but is unsure how they translate to the real app, and requested documentation
for later. [Direction](docs/reviews/sidebar-2026-11-02/DIRECTION.md),
[focused handoff](docs/reviews/sidebar-2026-11-02/HANDOFF.md) and portable
working studies preserve the reasoning and uncertainties. Ian has now supplied
the notebook answers: **B Split workspace**, **A separate inspector views**,
YES to WS4–6 and WS8–10; WS2 and WS7 remain MAYBE. The
[round-one record](docs/reviews/sidebar-2026-11-02/ROUND-ONE.md) supersedes the
earlier One sidebar starting hypothesis. Ian then agreed to try inspector
creation controls with a live preview over the work and optional benches; final
WS2 acceptance remains open. Ian requires animation/tray compatibility; the
round-one record includes AT1–AT7 for the real prototype. No product layout
code changed.
Ian subsequently proposed his `brainstorm-artifact` workflow for reviewing
features and leaving comments/questions. A [page brief](docs/reviews/sidebar-2026-11-02/BRAINSTORM-BRIEF.md)
prepared Sidebar and Selection/retouching topics. The UI/UX-only notebook is
now built and locally checked, with ten interactive proposals and D1 autosave;
published owner-private after Ian authorized the source push: https://axibridge-ui-notebook.bright-toast-2286.chatgpt.site. See
[UI-NOTEBOOK.md](docs/reviews/sidebar-2026-11-02/UI-NOTEBOOK.md).
The [selection/eraser/scissor spec](docs/superpowers/specs/2026-11-02-selection-eraser-scissor.md)
and [task plan](docs/superpowers/plans/2026-11-02-selection-eraser-scissor.md)
are drafted. The proposed live scope, post-region retouch stage, object-following
masks, animation exclusions and Bake semantics need review before execution.

**2 November activation and sidebar review:** Ian authorized activation. The
old orphan backend (89048) held an empty, clean untitled project; state,
project ZIP (including retained undo states) and recovery metadata were backed
up before it was retired. Normal launcher now owns backend 25921 via shell
25712. Live OpenAPI exposes Fill style fields; a temporary Hatch-only face
committed and resolved, and two undos returned identical empty clean content.
Tagged generator progress was received from the live server. Native maximized
window and Fill controls inspected; app left in Select. No hardware motion.
Backup: `/var/folders/5m/fcghkvmx6zs4c2lmlgm4y3g00000gn/T/axibridge-activation-20261102-83fxm0rl`.
Full suite completed: **2,616 passed, two failed, three skipped** in 2101.13 s.
Failures: A/B collapse/scroll test finished its state assertions but recorded
an HTTP 409 resolved-response body that Chromium could not retrieve; its cause
cannot be established from the missing body (isolated probe: 1 passed, 14.26 s).
Knife Shift snap expected 15° increments within 0.001° but measured 0.123505°.
It also passed alone (1 passed, 5.93 s); this does not establish the full-run
cause. Durable full/probe logs are under
`docs/reviews/sidebar-2026-11-02/verification/`.
Typecheck passed. No product/test fixes were attempted in this documentation
session. Full log: `/tmp/axibridge-activation-20261102-pytest-XXXXXX.log`.

The latest planning/handoff files are left uncommitted: the project wrapup
skill requires stopping before commit when verification fails. The earlier
activation/review checkpoint is committed as 87f4a54. Document link/frontmatter,
mockup script syntax and diff checks passed; no new product code was built.

The [sidebar review](docs/reviews/sidebar-2026-11-02/REVIEW.md) records current
native inspection, isolated five-layer browser evidence, six findings and three
layout proposals. Recommendation for discussion: stable layers plus one selected
inspector, with creation opened explicitly. Inline mockups are simulations;
no layout implementation or selection/eraser/scissor build is approved here.

**1 November features (unpushed, 3d15ee3…ef64794):** `pi_ssh` now has `goto`
(axicli `walk_home` by EBB step counters), so Stop with return-home walks the
Pi carriage home — tested with a fake ssh, not on hardware. The app window opens
at the screen's visible frame. Fill takes `fill_effect` and `outline` before the
click (both off = 422; one undo step). Every bench has a bottom status bar with
a live timer and, for Gesture Studies, Synthesis, Hand Drift, Magnetic and
line-art previews, real server progress (`X-Axb-Task` header → tagged `gen`
SSE events); the standard for new benches is in docs/MODULES.md. Expanded
benches leave the native traffic-light corner clear (a72a528). Not live: Ian's
reopened window attached to the old orphan backend. Measurement-role layers
(one layer per kit `measure_role` on Keep) landed in 99982d7, also not live.

**1 November Draw repair:** Releasing a freehand stroke called the obsolete
`commitStroke` name after the shared committer had been renamed
`commitDrawStroke` for Shape lines. The regression reproduced the exact
ReferenceError before the one-line correction. **31 related checks passed**,
including real pointer releases into new and selected empty drawing layers,
second-stroke append, undo after leaving Draw, Pen/Shape completion and the
drawing source. Build/typecheck/diffcheck passed; the whole suite was not rerun
for this correction. A bounded Sol review found no blocking defects.

The normal app was reopened with `index-DI0oVDlk.js`; a native freehand stroke
saved and rendered, then was undone. Ian's current unsaved one-layer untitled
draft was recovered and matched against the pre-restart snapshot. Native
acceptance remains Ian's. Backup: `/var/folders/5m/fcghkvmx6zs4c2lmlgm4y3g00000gn/T/axibridge-draw-fix-dt807nb9/`.

**31 October Gesture Studies:** Keep with measurements now makes one named
layer per device that drew ink, within the study group. Devices can be hidden
or assigned pens independently; full-sheet placement, pins and one-step undo
are preserved. Older combined Measure layers remain valid. Relevant generator,
browser and MCP regression checks: 233 passed, two slow-control checks skipped;
build and typecheck passed. Activated with the current build on 31 October,
after Ian closed the app. Ian's native check remains pending; the saved
three-layer `gest-3-incomplete` project was restored.

**31 October Fill activation:** Full hardware-free suite: **2,587 passed,
three expected skips** in 1408.54 s; typecheck/build/diffcheck passed. Gallery's
async card-readiness race was reproduced and corrected; the Fill undo test
now waits for the actual server response. Browser-server logs use a file
instead of an unread pipe. One initial repaired-gap browser timeout did not
recur in 20 repetitions, all 68 source/built Fill cases or the fresh full run;
its cause remains unproven. Test corrections are committed as `d50eace`.

The normal app launcher owns its fresh backend. Fill is visible after Shape;
native capture, Hatch and Cmd-Z were exercised on a temporary drawing. All
test edits were undone, its recovery removed, and `gest-3-incomplete` restored
with matching recipes, transforms, pens, settings and byte-identical saved
geometry. Native/paper acceptance remains Ian's. Pi SSH is reachable, but no
USB plotter is currently enumerated; the earlier pen-lift fault is unresolved.

**28 October Fill wrap-up:** Fill is merged into `main` via [PR #1](https://github.com/ianduclos/idk.axibridge/pull/1)
(`87dd6a2`), explicitly authorized by Ian after publication, with task
reviews and a whole-branch review. The two production review findings are fixed:
Detail refits reject stale revisions atomically, and abandoned/superseded hover
searches cancel per client. Focused checks passed: 145 server/regression tests,
68 source/built Fill browser tests, typecheck/build, and independent review probes.

At that wrap-up, the latest completed suite was **2,584 passed, three skipped, one failed**
(24m25s). Its Gesture Studies setup failure was corrected and all eight bench
browser tests passed. The subsequent full rerun reported a Gallery browser
failure and stalled around 33%; its owned test processes were terminated at
wrap-up. That run is incomplete, and the Gallery traceback was not recovered.
At that wrap-up the verification gate was not green and activation was deferred.
The 31 October entry above supersedes those blockers. The initially published
draft was subsequently merged at Ian's explicit request.

[Fill guide](https://github.com/ianduclos/idk.axibridge/blob/main/docs/FILL-TOOL.md) · [results, decisions and recovery handoff](https://github.com/ianduclos/idk.axibridge/blob/main/docs/superpowers/plans/2026-10-27-fill-tool-RESULTS.md)

**27 October clarification:** Ian confirmed Pen v2 + Hand effect work and asked
to proceed with the fill tool. The Mac runs AxiBridge and sends resolved plot
jobs to the Pi's `axicli` runtime. The historical Pi development clone is outside
the active workflow; syncing it is not a feature-delivery task. Older entries
mentioning pending Pi sync describe the previous assumption, now superseded.

**27 October integration:** Ian authorized both merges; `main` now includes
Pen v2 and Hand through `8d62de5` (fast-forwards, no push). Pre-merge full suite:
2,444 passed, three skipped, two pre-existing browser-test failures; both failed
tests pass individually. One failure counted an uncaptured HTTP 409 as an error; its body was not
retained, so cancellation attribution is unproven. The other raced asynchronous
library-card loading. The Fill branch contains reviewed test-only corrections.

**Pen v2 + Hand effect, 22 October:** designed with Ian on a Pen Lab
brainstorm page, then built task by task with a review after each and a
final whole-branch review. Pen (`pen-v2`): round/square points at constant
screen size, insert/bend/J/delete/continue/join, Space and Shift aids,
curvature, sketch-then-fit with a Detail slider, knife, direct arm drag
(revertible), one ⌘Z per gesture (regenerate `coalesce` tokens), ⌘Z under
the pen, a server curve fitter (`/api/geometry/fit`), and moved layers now
edit where their ink is seen. Hand (`hand-effect`, on top of pen-v2): an
effect that redraws any line with one of the 44 frozen Gesture Studies hands
— stray (2×/5× ceiling, Ian-confirmed), bend size, wander; kept layers keep
their hand's hash. Earlier the same session, on main: synthesis pins store
each line once, relation params carry `when` and the bench dims inactive
ones, Bézier arms stretch to 400 mm. Rulings and deferred items:
`docs/superpowers/plans/2026-10-22-*-RESULTS.md`. Merged locally on 27 October; publishing requested on 28 October.

**Synthesis bench, 19 October (S4):** the app bench is built. Ian's answers at
the start: palettes around locked pens, a ripple setting (all / direct /
none), S0″ first (side wildcard filters, budget groups, a relation seed).
Testing holds found that a lock changed the sheet; a pin now holds a layer
as grown plus its final lines, so locking alone changes nothing and ripple
`none` moves only the edited layer. A separate frozen kit
(`tools/synthesis/freeze.py`, shared hand library), the `synthesis`
generator (param = the score), keep as a group / replace, `/api/synthesis/*`,
the `synthesis` MCP tool, and the bench UI (Codex Sol 6.1, lead-reviewed).
Ian's mid-session ask: the swell's line no longer runs through its middle
(`line: outside`); Ian approved it for every swell, so bold_swell, swell_answer, swell_sentence and arch are now version 2 (Gesture Studies refrozen; only those four studies' fixtures moved, kept layers unchanged). Full suite 2245
passed before the last fixes (4 failures, all fixed and rerun: 130 + 37
passed); goldens unchanged except arch 15045's swell. Contract:
`docs/SYNTHESIS.md`. Not pushed.

**Synthesis bench, 19 October (S0′ + S2):** the score contract's ten gaps
are closed, all opt-in (the 72 round-16 scores replay bit-identically,
`experiments/s0prime_golden.py`). Composers now write scores
(`kit/_writers.py`: compose / recompose; layers can be pinned or re-seeded):
listen (balance dial, follow, the void as a relation), ccolour and arch
(carry / ride / reverse distinct). Every kit study works as a sealed layer.
Record: `tools/gesture/results/s2-2026-10-19.md`; review page in HANDOFF.
Research suite green; app untouched.

**Gesture bank, 19 October (synthesis-bench design + round 16):** the
synthesis bench is designed with Ian's four decisions
(`docs/synthesis-bench/design-2026-10-19.md`) and its core exists: a score v2
executor and relation registry in the kit (`_synth.py`, `_relations.py`).
Round 16 built the first parts on it: awareness relations (varied crossings,
sympathy between any layers, accompany, make_room), distinct hands (each at
its own scale; d′ 0.40 → 0.90), process documents (staff, unheard,
provenance). Reviewed: awareness and distinct hands kept, archaeology dropped.
listen now runs with distinct-hand voices and all awareness, with a balance
dial (none/one/speakers/all). river_zoom has a relay-of-hands line source.
Records: `tools/gesture/results/round16-*.md`, `integ16-2026-10-19.md`.

**Gesture bank, 19 October (round 15 + study bench v3):** round 15 (listening
relations between layers, the zoom on any line + style transfer, past keeps in
new roles, measuring devices) is reviewed: arch, listen and the devices are
keepers, awareness is the axis. The Gesture Studies bench is v3: every control
alive or dimmed with its reason, dice/Shuffle/locks, a history strip, a
thumbnail gallery, pen-colour previews, three new studies (arch, listen,
river_zoom) and an optional Measure layer of 13 devices kept on its own pen.
The synthesis bench (Ian composes and edits the substructure) is next; its
technique inventory is in `docs/synthesis-bench/`. Records:
`tools/gesture/results/round15-*.md`, `docs/superpowers/specs/2026-10-19-*`.

**Gesture bank, 18 October (round 13 closed):** seven approaches on two axes
(interlocking regimes; a line that changes hands), then two studies built as
kit techniques — `found_play` (rules over found ground with catches and
answers) and `passage` (one line through six real hands, features whole,
opening with accrue's free hand) — by Sol 6.1 agents. Ian: they work but are
not dynamic enough; not frozen into the app. Next is round 14 (Oehlen
composition study → full compositions different every time; a line that
zooms in and out — the Amazon river line itself, to freshen it). Records: `tools/gesture/results/round13-*.md`.

**Gesture bank, 18 October (round 12, new pathways):** keeps from round 11 are
24 built-in Gesture Studies; six threads broke calcified defaults (sources as
drivers, a seven-sheet series, mass from stains, a Codex outsider, round 7
revisited) and Ian's seed ran deep (Oehlen works on paper: research, 30
approved references, found ground / conduction / intuition). Summary:
`tools/gesture/results/round12-2026-10-18.md`. Ian's review: found ground is
"absolute gold" — interlocking regimes is the direction (round 13 plan);
drivers and stains rejected. Studies now 28 (found_ground, limb_signs,
morphing_belt added).

**Gesture bank, 17 October:** the research became a workflow, documented in
`docs/GESTURE-BANK-PROCESS.md`. In the app: the Hand Drift bench, then
**Gesture Studies** (one generator with its own study dropdown; 8 built-in
studies with their own controls; forks saved machine-level; new library hands
appear in every study after `tools/gesture_studies/freeze.py`). Research side:
the gesture kit (`tools/gesture/gesture/kit/`: saved library of 24 hands,
tempos, dance trails; combinable voices/modulators/renderers/arrangers; JSON
recipes beside every image) and rounds 8–10 (`tools/gesture/results/round*-*.md`,
each with a review record of Ian's notes vs the lead's reads). App suite 1780
passed / 235 skipped; research suite 553 passed.

**Gesture bank, 16 October (overnight research run):** `tools/gesture/`
(research code, own venv in `.local/gesture/.venv`, never imported by the
app). Corpus: 31 Matisse (SMK) + 27 Hokusai + 34 Ingres (Met), all public
domain, scans gitignored, manifests in `docs/research/gesture-corpus/`.
A six-way extraction bake-off picked `extract_hybrid` (curvature error on
synthetic ground truth 0.72 → 0.09). Stage-2: nulls separate from a
pipeline-matched control (AUC 0.92–0.999), but Matisse's own etchings vs
lithographs separate at 0.78–0.80; σ ≥ 7w plus nullspace projection takes
that control to chance while artists still separate (0.83/0.79) — gate met
for printmaking medium, open for brush/graphite. A grammar preview generates and juxtaposes strokes but has no
composition. An independent review caught a fair-test bug and the confounds;
read `tools/gesture/results/review-2026-10-16.md` before the other results.
Suite: 160 passed (`.local/gesture/.venv/bin/python -m pytest -q tools/gesture/tests`).

**MCP server + live sync, 12–13 October:** `axibridge_mcp/` lets an agent see,
compose, tune and diagnose through the HTTP API, with `live`/`sandbox` targets;
plot, pen, jog and go_home are live-only and always prompted, and `plot` refuses
if the project changed since `estimate`. The app gained `edit_rev` and a
`project` SSE event so an open window follows external edits. Built by
subagent-driven execution (12 tasks, per-task reviews, final Fable review +
fix wave), merged as 069e11b: 1,954 passed on the merged result. The live app
was relaunched on it 2026-10-13. Freshness tests fail the normal suite when the
app drifts from what the MCP calls. Usage: `docs/MCP.md`; decisions and
deferred findings: `docs/reviews/mcp-server-2026-10-12.md`.

**Housekeeping, 13–16 October:** local MCP allow-list written (19 tools; `project`, `save_project`, `call_api` and motion stay prompted — `docs/MCP.md` Safety); 20 merged local branches deleted, old graphify snapshots pruned; `main` pushed to origin 2026-10-16.

**Cleanup integration, 8 October:** locally integrated `codex/mosca2-bench`,
`codex/recovery-groups-usability` and all eleven `codex/territory02` commits.
Territory02 remains an independent study under `tools/territory02/`; its
mechanisms do not replace the production Territory renderer. Both Mosca 2 job
cleanup and recovery checkpointing are preserved. Branches remain available.

Final isolated verification: **1,819 passed, one native-launch skip** (376 s),
with existing Starlette and NumPy deprecation warnings; typecheck/build passed.
Twelve Territory02 edited states replayed byte for byte. Integration testing
caught narrow-header wrapping and a Gallery test that checked before its save
completed; the header now stays stable through 900 px and that check waits for
the saved card. An initial bench preview timeout passed on rerun. No app restart,
push, plotting or Pi sync. Native and paper acceptance remain with Ian.

All old AxiBridge worktree folders in `01_Projects` were removed safely.
Full archives remain outside the vault under
`/Users/ianduclos/worktrees/codex-archives/2026-10-08-01-projects-cleanup`:
local study output, notes and two changed comparison images are not all in Git.
Do not retire those archives until this content is separately preserved or Ian
approves its disposal; `axibridge-backup-retirement-preview.json` inventories it.

**Mosca 2 bench, 5 October:** native source and bench implemented on
`codex/mosca2-bench`. It combines six starting pieces, seven earlier flowing
drawings, fresh Territory generation, editable parts, isolated full-brain
responses and recorded before/added/combined views. Keep/Resume and saved
projects preserve exact geometry without the neural runtime. Every Run starts
a fresh bout; there is no neural checkpoint or learning claim. Real matched
contact-on/off runs changed motor output and pen lifts with identical weights.
Astra reviewed the physical/sensory contract and caught a historical-view Run
mismatch, now corrected. [Usage and limits](docs/MOSCA2.md).
The normal app and original Mosca bench have not been restarted or modified;
main integration and native/paper acceptance remain pending.

Verification: full hardware-free run **1,730 passed, one skipped**, with one
outdated bench-picker inventory expectation failing; it was updated for Mosca 2
and passed in the **57-test final regression run**. That run also covers the
corrected portrait/landscape Keep placement and new UI/history checks.
Typecheck/build passed. Actual Run → SVG → Keep → Resume, Territory generation
and part transformation were exercised against the isolated backend. Removing
a single 6 mm cue changed motor output at the same seed/contact settings and
identical source/weight hashes. No hardware was used.

**Mosca × Territory, 5 October:** six compositions and seven original flowing
source drawings are preserved in an isolated Codex lab, with SVG/PNG downloads,
a six-page vector portfolio and visible source layers. Ian called this “good
progress.” The page arrangements are authored using recorded fixed-weight model
outputs; the brain has not encountered the new composites. Astra reviewed neutral
contacts and close views. [Making more, sources and limits](docs/MOSCA-TERRITORY-STUDIES.md).
The old Mosca K-series bench now has Flowing and Fine bundle options (mosca-draw
commit `7d465dc`); the native AxiBridge Mosca bench is unchanged. No hardware used.

Wrap-up verification: **1,698 passed, one skipped** (307 s); NumPy and Starlette
deprecation warnings remain. The final artifact passed geometry,
source-hash, export, PDF and desktop/mobile checks. Mosca: 10 Node checks and
three snapshot tests passed. An earlier project-aware `uv run` changed this
repository's environment; NumPy compatibility was repaired, but exact original
dependency versions cannot be recovered and the depth-pro NumPy metadata conflict
remains. Details and audit follow-up are in the guide and HANDOFF.md.

**Recovery, groups and everyday usability, 1 October:** Implemented in
`codex/recovery-groups-usability` from settled baseline `92ed5cf`. Recovery
protects kept project content with detached atomic archives and replacement,
close and restart guards. Nested affine groups preserve flat plotting order
and live interpolation references. Assets is a separate tab; Compose retains
generators first, with a taller layer dock, atomic editing shortcuts, seed dice
and folded preset management. Full hardware-free suite: **1,786 passed**, one existing Starlette deprecation
warning; typecheck/build passed. Recovery crash/race and multi-frame group
regressions pass, with integrated screenshots inspected at both required sizes. Native/paper
acceptance remains with Ian; no feature merge, push, live deployment or Pi sync.


**Report format:** Ian prefers HTML. The Territory02 report history and
independent critiques are available through the
[HTML report index](docs/reviews/territory02-reports.html); galleries link to HTML.

**Agent loop, 5 October:** Ian adopted a [revised workflow](docs/reviews/territory02-agent-loop-2026-10-05.html): three makers edit two shared drawing states, independent Sol reads whole sheets before mechanisms, and an eight-cell HTML sheet reaches Ian before round two. The [first checkpoint](tools/territory02/editor-loop/index.html) now preserves twelve edits from two shared inputs, six chosen candidates and two older controls. Independent image-first review and histories accompany the HTML sheet. Geometry replay/bounds verified; screen only. Await Ian before round two; no convergence selected. The later scaffold replacements were also rejected as boring.

**Brainstorm, 5 October:** [A multidimensional exploration map](docs/reviews/territory02-brainstorm-2026-10-05.html) now separates curve character, connectivity, line roles, material, space, overlap, history and authorship. Six possible probes and combinations remain proposals; no further generator implementation or convergence selected.

**Scaffold replacement, 5 October:** Ian rejected coexistence as barely changed,
still starry and repetitive. [New constructions](tools/territory02/takeover/rupture/index.html)
replace every main course and reuse only cropped d-grow grain. Open paths and
partly enclosed bodies stay separate. Moving-normal texture collapse was removed
after a development probe; sources frozen before fresh 1151/1213/1277. The
[report](docs/reviews/territory02-rupture-2026-10-05.html) records remaining repeated
comb-like material and weak cases. No production change or convergence.

**Rough/smooth coexistence, 5 October:** Ian prefers the rough three-material
foundation with occasional substantial smooth passages. The new
[comparison](tools/territory02/takeover/coexist/index.html) keeps continuity,
interference and independent coexistence separate, beside rough and smooth-only
references. Twelve base cases / sixty drawings passed geometry checks; 120
in-memory viewer images passed. Source was frozen before fresh 1009/1061.
Continuity can make strained angular bridges; interference can be visually
slight; independent paths sometimes remain overlays. The
[report](docs/reviews/territory02-coexist-2026-10-05.html) retains these limits and
independent critique. No convergence or production/paper acceptance.

**Material and grammar studies, 5 October:** Three independent makers tested opening,
pressure and unravelling against curves-only/course-led references. Ian identified
their limited inherited grammar. A separate [grammar comparison](tools/territory02/takeover/grammar/index.html)
removes explicit thorn/chord ornaments and constructs different paths. Both
comparisons retain fresh frozen-source populations and mechanical checks; the
[report](docs/reviews/territory02-material-2026-10-05.html) records weak cases and
independent critique. New paths remain loop-heavy; no selected replacement or
convergence, and no production or paper acceptance.

**Texture recovery, 5 October:** Ian rejected the panel fills as worse than
the earlier textural baseline. The [new comparison](tools/territory02/takeover/texture/index.html)
restores the original full recipe and density generator, applying it to the
unchanged new curves with inherited or rebuilt guidance. Original baseline
parity and 40 geometry cases passed; 80 in-memory viewer images passed.
Source was frozen before four fresh seeds. Texture returns, but material can
still grow away from principal new courses. The [report](docs/reviews/territory02-texture-2026-10-05.html)
retains this limitation. Panel trials are archived as rejected; no convergence.

**Course-bound fills, 5 October:** Ian found stronger curve character but less
coherence and pointed out the untouched fills. Two physical constructions now
bind material between actual rewritten courses, alongside curves-alone and
ordinary filled Territory. The [comparison](tools/territory02/takeover/fill/index.html)
and [report](docs/reviews/territory02-fill-2026-10-05.html) retain gains and losses:
the initial machine reading found local binding in some cases, but Ian later
rejected the shading as a regression from the baseline. These trials are archived.
Frozen source preceded four fresh seeds. Eighty geometry cases and 160
in-memory viewer images passed mechanical checks. No convergence or production
integration selected; paper and actual in-app file navigation remain unverified.

**Territory02 study, 5 October:** Three independent Sol makers completed three
rounds of curve experiments, including tighter turns and unequal Bézier handles.
Matched six-seed sparse/full evidence uses 0.1 mm lines. Independent aesthetic
reviews and the [report](docs/reviews/territory02-2026-10-05.html) preserve gains,
losses and possible convergence strategies. Ian explicitly deferred integration;
the experiments stay separate on `codex/territory02`. Production and original
Territory remain unchanged. Screen study only; no app restart, plotting or Pi sync.

**Takeover probe, 5 October:** Ian rejected literal curve recipes and insufficient
bulbs/corners. A second regime now changes actual course continuations and
locally inflates bends, compresses returns and permits tangent breaks. The
[comparison](tools/territory02/takeover/index.html), failed trials and
[follow-up report](docs/reviews/territory02-takeover-2026-10-05.html) retain gains
and losses. Current source was frozen before four new seeds; all 30 stage/seed
geometry cases and 60 whole/detail viewer images passed mechanical checks.
Aesthetic and paper acceptance remain open. No convergence, production change,
app/hardware action, push or merge.

**Integration checkpoint, 30 September:** `main` now contains Territory and the
stable Compose sidebar, including the Gallery accessibility correction. Full
hardware-free suite: **1,698 passed, one native-launch skip**, one existing
Starlette warning; typecheck/build passed. Native and paper acceptance remain
pending. Recovery/groups/usability proceeds in an isolated worktree from
this settled baseline. No push or Pi sync.

**Territory bench, 29 September (evening):** The meander rounds 3–5 on the web prototype
reached Version 10:
- deliberate lines with accents and bridges;
- a Density group whose ground grows out of the lines as echo trains with inherited mutations, drawn with a brushed finish;
- the Version 8 planes, kept as a path of their own.

That was then ported into the app as a bench:
- the generated ES-module engine runs in a worker;
- `sources/territory.py` replays the kept strokes and stores their recipe;
- the bench UI (`territory_bench.js`) has live dials with locks, Surprise and Back, a next-seeds strip, Keep as layer and resume;
- a Fill switch chooses Grown or Version 8 planes.

Parity with the prototype is pinned by `tests/test_territory_engine_js.py`. The new territory tests pass, and the full suite had 1695 passed and 1 stale-list failure, since fixed. This checkpoint is now integrated on `main`; no subsequent push. Evidence is in `shots/meander{3,4,5}-0929/` and `shots/territory-bench-0929/`; reviews are in `docs/reviews/meander-sonnet.md`. Nothing has been plotted.

**Territory bench prototype, 29 September:** An AARON-adjacent drawing bench is
being prototyped as private web artifacts, with no `axibridge/` changes. *Cores and Skins*
(v1) led to *Territory*: rival camps with log-sum-exp fields, borders and fading
edges, voids, and history-aware redraw (v2); a lit-landscape volume pass (v3); soft
bodies with wrap, wound and growth renderers and a smooth two-handed line (v4, "too
concrete"); and searching lines, where borders restate their own history with an
economy of weight (v5). Seeds 3, 13 and 21 were "going somewhere". Ian wants the illusion of
line width from lines, a more unified sheet and less territory scaffold, so the
meander round comes next ([plan](docs/plans/territory-meander-round.md)). Sources are in
`tools/territory-prototype/`. Evidence is in `shots/territory-v2-0929` through
`shots/territory-v5-0929`. Blind Sonnet reviews are in `docs/reviews/territory-v2-0929-sonnet.md`, and
the research and briefs are in `docs/research/territory-v5/`. Roles on this track: Fable designs,
Sonnet critiques. Everything was judged on screen; nothing has been plotted. Earlier the same day, local
`main` was fast-forwarded to `codex/linedraw-v3`, which contains the plot-estimate
commits. The full suite passed (1,688) before the merge. Main was then merged with `feat/territory-bench` and pushed on 29 September.

**Components and bench, 28 September:** Contours/form/cores can be independently
included in the recipe or kept as aligned frozen layers in one undo step. Tonal
coverage, normal-tangent flow, bounded regional hair steering and Smoothen are
opt-in; original defaults retain the same drawing geometry. The bench now groups
Image/Guides/Drawing controls, hides irrelevant options, shows white paper, and
keeps automatic redraw optional/off during guide creation. 44 focused backend and
12 UI checks plus two private cached-photo comparisons cover this extension; no
full-suite rerun or hardware activity. Independent review found tonal gains in
one case and preference for original shading in the other, so new treatments
remain optional. User and paper acceptance remain pending.

**Reference choices, 28 September:** Light form support and Regional face + form
are now separate choices, with saved editable ownership/detail regions, category
switches, automatic debounced redraw and shared drawing status. Verified with
55 focused tests, typecheck/build and private real-model runs; no full-suite
rerun requested. Light rendering closely matches the frozen evidence; regional
hatching and faces are preserved with small legacy base-contour differences.
All source-specific evidence remains outside Git. Component separation and optional tonal treatments are now implemented above;
linked multi-layer regeneration remains a design idea in ROADMAP.md.

**Linedraw v3 integration, 28 September:** Four styles, automatic editable face
regions, local model workers, cancellation, real shadow-fill pen strokes and a
source/drawing bench are implemented. Keep creates a normal layer; Open drawing
bench → Apply updates its recipe with undo. Saved geometry opens without models.
Models are configured locally, outside Git. Private study material remains out
of the repository. [Usage and limits](docs/LINEDRAW.md).

The normal app launcher is running from the isolated `codex/linedraw-v3` worktree
with its own backend and hardware auto-connect disabled. Native backend flow
verified Analyze → Keep → reopen → Redraw → Apply → undo; original empty project
restored. Bundled public portrait: first analysis/drawing 13.52 s, warm redraw
1.06 s on MPS. Final suite: **1,649 passed**, one existing Starlette warning.
Typecheck/build passed. Screen results are ready for Ian's check; no paper test.
The original checkout and main are unchanged; no push or merge.

**Linedraw research checkpoint, 28 September:** Reusable array/geometry kernels
for shadow shapes, form hatching, regional allocation and optional facial
guidance are preserved under `tools/linedraw_research/`, with synthetic tests.
The registered application generators remain unchanged. Reference photographs,
annotations, model evidence, rendered geometry and comparison artifacts stay
outside Git; an ignored local handoff locates the complete private studies.
Verification: **1,596 hardware-free tests passed**, with one existing Starlette
deprecation warning. No application restart, push or hardware action.
[Findings and continuation](docs/research/linedraw-v3.md) distinguish manual
attention from automatic evidence and retain negative results.

**Plot optimization and timing, 16 September:** All normal, sheet and tray
passes now simplify each trajectory at a minimum 0.01 mm tolerance, including
older projects. Optional simplification can increase that tolerance. Native
estimates use the installed driver's isolated preview planner with the same
optimized geometry and effective pen settings. Motion time includes motor-step
and millisecond quantization plus pen timing; USB/host overhead is excluded.
The current physical plot was left untouched; backend activation is pending.
Verification covers **1,576 passing tests and one native-launch skip** across
runs: the full run passed 1,475 but its first browser server missed the 30 s
startup deadline under load; all 101 affected browser tests plus 16 focused
checks passed on rerun with a 120 s startup allowance. Typecheck, build and
isolated native-estimate browser smoke passed. One existing Starlette warning.
Committed on `codex/plot-optimization-estimates`; not merged or pushed.

**Mosca recording bench, 16 September:** Read-only experiment browser, playback,
fractional prefix cutoffs, recorded pen lifts and fixed-frame placement are
implemented. Keep stays open and creates independent layers; recording assets
travel through project save/load/ZIP and support Resume without mosca-draw.
The largest 2.4M-sample history was previewed and kept at 55% in an isolated
browser. Full suite: **1,561 passed**, one existing Starlette warning;
typecheck and build passed. The normal native app was opened with hardware
auto-connect disabled; its owned backend advertises Mosca, lists 108 recordings
and previews the masked retracing run at 50%. The project remains empty.
Native interaction and paper output remain Ian's acceptance.
Wrapup verification after the finer 0.07-unit preview stroke: **1,560 passed,
1 native-launch skip** (the app was running), one existing Starlette warning.
Typecheck, build and isolated large-history browser smoke passed. Integrated
on `main`; no Pi deployment.
See [behavior and file contract](docs/MOSCA-BENCH.md).


**Browser refinements, 10 September:** Identifier SVGs now persist on disk
across backend restarts and invalidate when renderer dependencies change. The
selected tool gets a larger copy of that same SVG. Visible category chips,
optional personal 1–5 ratings, usage/recency sorting and Enter-to-box tags with
frequent suggestions make both browsers easier to search. Working benches share
the same catalogue classification with Compose. Usage counts successful tool
actions, excludes previews and effect reorder/removal, and leaves undo intact.
Activated after diagnosing an orphaned backend: the app was closed, but an old
server remained attached to PID 1. Saved recovery copy
`before-browser-activation-20260910-040525-31f4a4`, retired the idle orphan and
opened the normal app launcher with auto-connect disabled. The new backend is
owned by the app shell; the drawing was restored. Live generator/effect category
filters passed a browser smoke without changing project state. CLAUDE.md now
requires live backend verification and explicit process-ownership checks.
Verification: 1538 hardware-free tests passed, 1 skipped, one existing Starlette
deprecation warning. Typecheck/build passed. Both browsers were inspected with
loaded identifiers at 1024×768; the generator browser was also checked at
1440×900. Added cancellation coverage ensures usage accounting still interrupts
slow previews before waiting for the project lock. Ready for Ian's native check.

**Module browsers and presets, 10 September:** Generators and effects have
separate selection browsers, small fixed identifiers, stars, personal tags
and named starting-settings presets. Browser Use prepares existing controls;
Apply preset changes an existing generator/effect in one undo step. Editable
benches load drafts and reset interaction histories; Watch stays read-only.
Source inputs and captured arrangements are excluded; compatible current image
inputs are retained and saved seeds are restored. No preset thumbnails.

Identifiers render actual modules against fixed examples in isolated workers
(two active, eight queued); all 52 registered source/effect identifiers were
verified. Expected failures fall back to a tool name. Twenty-seven focused
module/browser/bench checks passed, including stale replies, metadata failures,
missing modules, stars and one-step undo. The full hardware-free suite passed: 1517 passed, 1 skipped, with one existing
Starlette deprecation warning. Typecheck and build passed.

The running backend has been updated after preserving/restoring the empty
project in `before-module-library-20260910-030127-18912f`. Simulator remains
disconnected/idle; no browser reload or hardware operation. Native appearance
and interaction remain for Ian. Contract: `docs/MODULE-LIBRARY.md`.


**Gallery geometry and canvas comparison, 10 September:** Automatic Line-based,
Shape-based and Mixed metadata now derives from filled/closed path flags, also
for existing records. A geometry filter helps recall. Preview on canvas folds
the gallery into a compact panel with a blue original-size centered overlay,
opacity and hide/show controls. It shares insertion placement and never enters
project geometry or undo history. Close/back/late-request cleanup is covered;
small-asset preview padding contains the full stroke.

The running backend includes these endpoints. The empty project was preserved
and restored from `before-gallery-overlay-20260910-011636-831727`; simulator
remains disconnected/idle. No browser reload or hardware action. Verification
completed: full suite **1,489 passed, one intentional skip**, one existing
Starlette warning. The final stroke-padding correction was then verified by
**18 focused gallery tests**; typecheck and frontend build passed. Isolated
browser appearance inspected. Ian still owns native acceptance.

**Gallery follow-up, 10 September:** The reported preview/405 error came
from a detached September-8 backend serving new frontend files without gallery
routes. Replaced it with current code and verified live prepare HTTP 200 after
the helper exited. The empty untitled project was recovered from
`before-gallery-reload-20260910-005643-00dcc8`; simulator/disconnected state
was retained without hardware auto-connect. No browser page was reloaded.

Save and detail tag inputs now create removable boxes on Enter, support comma
input and unfinished drafts, and offer up to eight Most used tags by asset
count. Duplicate capitalization is ignored. The 405 dialog now explains the
backend mismatch. **1,483 tests passed, one intentional native lifecycle skip**,
one existing warning; typecheck and frontend build passed. Isolated browser
appearance checked; reload the page for Ian's interaction check.

**Asset gallery, 10 September:** Local frozen line assets can be saved from
layers and all working benches, browsed with thumbnails/search/tag/generator
filters, edited and inserted as independent baked copies centered at original
size. Layer capture preserves its own effects and animation frame before
external clipping; preparing a save never mutates the source or undo history.
Atomic JSON records preserve full paths; project SVG snapshots now serialize
17 significant digits to avoid six-decimal rounding on save/load.

Full hardware-free suite: **1,477 passed, one intentional native lifecycle
skip**, one existing Starlette warning. Typecheck and the suite's frontend
build passed. Browser coverage includes all bench adapters, save failures,
stale captures, nested Escape, deletion, independent insertion and refresh-only
retry after a committed insert. Corrected preview containment inspected in an
isolated browser; native appearance/feel remain Ian's acceptance. The running
app/backend were not restarted; no push, Pi deployment or hardware action.
[Workflow and storage contract](docs/ASSET-GALLERY.md).



**Animation families and drawing tools, 9 September:** Explicit persisted
ownership replaces name/visibility inference for live animation families.
Child deletion preserves siblings, one remaining restores an ordinary drawing,
and master Delete removes the family. Un-animate explicitly retains A. Ordering,
duplication, consolidation, capture interpolation and save/load preserve ownership;
master-only occlusion controls apply to materialized output. Pen and Shape return
to Select after successful drawing unless Repeat is enabled; Enter commits,
Escape cancels/exits, and failed writes retain drafts without duplicating successful
writes after preview failures.

Full hardware-free suite: **1,455 passed, one intentional native lifecycle skip**,
one existing Starlette warning. Typecheck and build passed. An earlier suite run
had a browser startup timeout; the full rerun passed. Final focused backend/browser checks: **28 passed**,
covering late integration details. The running app was not restarted; native input
and appearance remain Ian's acceptance. Nested layer groups are design-only in
ROADMAP.md. No push, Pi deployment or hardware action. The pre-existing untracked
Pi skill remains outside this work.

**Session wrap-up, 9 September:** Full suite **1,428 passed**, one intentional
native-app lifecycle skip, one existing Starlette warning. Typecheck and the
suite's rebuilt browser acceptance checks passed. Animation continuity, preview
cancellation, Ribbon curve sampling and fine Pen defaults are committed. Native
appearance and paper review remain with Ian; D3 and the expanded effect editor
remain in ROADMAP.md. The pre-existing untracked Pi skill is outside this work.

**Curve defaults, 9 September:** New Pen paths default to 0.05 mm, the
smoothest supported tolerance, including Pen silhouettes inside Shape. Pen,
Grammar, Text/Text Fill and SVG import now say “Curve tolerance” and explain
that lower values produce smoother geometry. The
module-authoring contract records fine curve defaults and explicit quality
trade-offs. Existing explicit recipe tolerances remain unchanged. Relevant
Pen/Shape/Grammar/Text/Ribbon and browser tests passed, with typecheck/build;
the live backend advertises both Pen defaults as 0.05 mm. Refresh the window.

**Ribbon curve sampling, 9 September:** Gentle curve directions are blended
before offsetting, reducing kinks inherited from flattened source segments.
Source geometry, crest profiles and sample counts stay unchanged; sharp-corner
and hidden fractured treatments are preserved. Full suite: 1,428 passed, one
lifecycle skip. Backend reloaded with the current empty project preserved;
native acceptance remains with Ian.
[Comparison and limits](docs/reviews/ribbon-curve-sampling-2026-09-09/README.md).

**Render cancellation, 9 September:** Superseded read-only drawing work is
cancelled cooperatively before edits/deletion wait on the project lock. Browser
requests are guarded against stale responses, layer edits coalesce, and the
elapsed timer follows the newest edit. Full suite: 1,423 passed, one lifecycle
skip; typecheck/build and final focused browser checks passed. The bar stays indeterminate; a native
geometry operation must return before cancellation takes effect. Backend reloaded
and the current three-layer animation restored; its full live render exceeded
the 30-second verification timeout. Refresh the window for new JS.
[Behavior and verification](docs/reviews/render-cancellation-2026-09-09/README.md).

**Animation identity correction, 9 September:** Animate and appended keyframes
share the original effect field; equal generator seeds including zero stay
fixed. Schema-typed interpolation covers effects and generators. Full suite
1,399 passed; final copy/capture safeguards passed 105 focused tests. Backend
is loaded; the current Homeostat drawing is retained. Prior Ribbon is saved as
`ribbon-midpoint-repaired-20260909-015259`.
[Contract and verification](docs/reviews/animation-random-identity-2026-09-09.md).

**Ribbon animation correction, 9 September:** Effect endpoint values are now
typed through their parameter models before blending. Whole-number JSON values
for Seed blend no longer round the intermediate frames. 116 related tests pass;
three distinct live intermediate frames verified after backend reload, with
the A/B drawing preserved. [Evidence](docs/reviews/ribbon-animation-2026-09-09.md).

**Magnetic corners extension, 9 September:** Ian approved position, rotation
and strength interpolation between four stored arrangements, implemented on
main with two X/Y sliders. Scatter strength ranges, per-magnet scatter locks,
canonical sizes, full recipe persistence and optional whole-route pole thinning
are included. [Behavior, review and evidence](docs/reviews/magnetic-corners-2026-09-09/README.md).
Full suite: **1,387 passed, one intentional lifecycle skip**, one existing
Starlette warning. Typecheck and isolated unbundled UI smoke passed. The final
Scatter-count display correction has a separate rebuilt browser regression run.
Main app/backend were not restarted at that checkpoint. The backend was
subsequently reloaded for the Ribbon animation correction; native and paper
acceptance remain with Ian.

**Ribbon session closed, 9 September:** Ian accepted the effect and requested
commit/push. Corner and edge interpolation repairs, the hidden fractured
experiment, loading activity and exact-preserving optimization are complete.
Latest verification: 1,371 tests passed, one lifecycle skip; typecheck and
built browser smoke passed. Paper output has not been tested. D3 and the
expanded editor remain deferred in ROADMAP.md.

**Magnetic field bench, 9 September:** Continuous curves are the default in the
new arrangement bench. Bars and independent poles are editable; seeded scatter,
whole-route escape removal, visibility, optional empty silhouettes, local undo
and Keep/Resume are implemented. Ian's later filings reference informed the
no-silhouette option. [Evidence and verification](docs/reviews/magnetic-bench-2026-09-09/README.md).
Full suite: **1,360 passed, one intentional lifecycle skip**; typecheck and
isolated source-only smoke passed. Native app restart and paper acceptance
remain with Ian; no hardware action.

**Native launch follow-up, 9 September:** At Ian's request, saved a separate
`before-magnetic-bench-20260909-002530` recovery project, restarted the backend
and reopened the native app. The saved Ribbon layer manifest matches the
restored project. Magnetic field is open with continuous curves, magnet bodies
hidden and empty silhouettes off. User judgement and paper output remain pending.

**Magnetic field study, 8 September:** Nine standalone drawings compare three
magnet arrangements with continuous curves, irregular chains and loose filings.
[SVG, image and review](docs/reviews/magnetic-field-2026-09-08/README.md).
The same field is preserved across each row; finite/bounded geometry is checked.
This is a visual study only: no generator or bench is registered, and paper
appearance remains untested. Ian's treatment selection precedes bench design.

**Ribbon update feedback and speed, 9 September:** A persistent animated
activity bar and elapsed time now cover effect edits, live previews and drawing
refreshes, including overlapping requests and failures. The silhouette lookup
reuses and indexes its spine: the actual corner fixture improved from 4.147 s
to 2.953 s (28.8%) with exact coordinate equality.
[Benchmark and UI evidence](docs/reviews/ribbon-performance-2026-09-09/README.md).
Full suite: 1,371 passed, one lifecycle skip; typecheck passed. Backend reloaded
with drawing restored and exact live geometry verified. Refresh the window for
the new status strip; native acceptance remains with Ian.

**Ribbon edge joins, 9 September:** Edge interpolation now stabilizes the
left/right width allocation through acute corner joins while preserving total
width modulation. The captured drawing retains 20 distinct, non-crossing
strands. Local asymmetry changes around severe corners; spine mode is unchanged.
The polygon-cutout trial is preserved as hidden `fractured_edges` (default off).
[Evidence and limits](docs/reviews/ribbon-edge-joins-2026-09-09/README.md).
Full suite: 1,363 passed, one lifecycle skip. Backend reloaded with the current
drawing restored; live output matches the reviewed candidate. Visual acceptance
remains with Ian.

**Ribbon hard corners, 8 September:** The live pen-path regression now retains
21 strands with zero self-intersecting strands or crossing strand pairs (previously
20 and 53). Overlapping corner supports are swept together; miter-capped radii
are recovered correctly. The six accepted study fixtures remain unchanged.
Full suite: 1,326 passed, one intentional lifecycle skip. See
[comparison and evidence](docs/reviews/ribbon-hard-corners-2026-09-08/README.md).

**Ribbon effect shipping pass, 8 September:** The accepted study is now a
registered Python effect with paper-space parameters, optional crest softening,
seeded per-flank softening, a shared outer-pair cutoff, and grouped controls.
Automatic density uses the actual assigned pen through normal, region, tween,
preview and consolidation contexts. See
[production status](docs/reviews/open-path-ribbon-2026-09-08/PRODUCTION-STATUS.md).
D3 and a popup effect editor are deferred in ROADMAP.md. The Mac backend was restarted with Ian’s authorization and its live effect
list includes Ribbon. The Settings restart action now uses a visible confirmation
dialog; its previous timed second click was hidden when the menu closed. User visual
and paper acceptance remain outstanding. Final suite: 1,322 passed, one native
app lifecycle skip; typecheck and built UI acceptance passed. No push or hardware
action.

**Final wrap-up verification, 8 September:** 1,289 passed, one intentional skip
(the app lifecycle test leaves the running Mac app alone), one existing Starlette
deprecation warning. Typecheck and isolated source smoke passed, including four
tabs, Second Reading and the chosen favicon. Earlier 1,290-pass results below
precede opening the native app. All session work is committed locally; no push.

**Favicon:** Ian selected the geometric scaffold in sheet white on black.
Installed as the web favicon and touch icon; frontend rebuilt. The separate
Mac application icon was also regenerated from the selected mark. The app was
opened at Ian’s request, and its running server was verified to serve the chosen
favicon. Preview reports were approved; native icon appearance is not yet confirmed.

**Cosmetic follow-up:** Ian approved all five finishing touches: paper edge/depth,
optical alignment, faint surface lift, readout spacing and quieter inactive borders.
[Sheen comparison](docs/reviews/ui-sheen-2026-09-08/index.html); 28 stable drawing
fixtures match the precision pass. Mac-only acceptance remains Ian’s.

**Session 2026-09-08: whole-app visual precision pass.**

Implemented Ian's approved precision-instrument direction across Compose, all
three benches, Plot, Pens, Settings, menus and shared controls. Shared type/spacing,
paired values, quieter structure, action priority and focus states retain Flexoki
and offline mono. Compact boolean labels and zoomed popup reachability are fixed;
the calibration ruler retains its physical length in a local scroll container.

[Matched before/after evidence](docs/reviews/ui-precision-2026-09-08/report.html)
and [implementation record](docs/plans/ui-precision-IMPLEMENTATION.md).
Full suite **1,290 passed**, including 112 browser regressions, after the final
dialog fit correction.
Typecheck/build and source-only evidence checks passed. Zoom evidence explicitly
uses CSS approximation and reduced viewport/DPR emulation. UI acceptance is
Mac-only: the Pi does not run the UI. Native Mac feel and physical output remain
for Ian. No push, hardware use or running-app restart.

**Session 2026-09-08: approved Compose and benches implementation.**

Ian approved the mockups and architecture direction (“ok i like it. go”).
Follow-up: visible working benches are only Venation, Homeostat and Second Reading;
other generators retain normal forms and time-axis layer Watch. This correction
passed 17 relevant browser tests and typecheck (full suite not repeated).
Implemented popup default with expansion, compact control shelves, explicit
selected-source scope, persistent expandable layers, versioned bench descriptors,
local error/focus lifecycle, Second Reading comparison, and Homeostat grouped
controls with observed telemetry. Same-page drafts and explicit Keep/Create remain.

[Implementation evidence and limits](shots/ui-benches-0908/README.md).
Full hardware-free suite: **1,285 passed**, including 107 browser tests;
build/typecheck and isolated source-only smoke passed.
Native feel and physical output remain for Ian to check. No push, hardware action
or running-app restart. Recovery and richer application services remain deferred.

**Session 2026-09-07: design interview complete; fresh-session handoff saved.**

[Next-session brief](docs/plans/ui-benches-next-session.md) records the agreed
layout direction and Ian's request for an open bench architecture. Compose and
benches are to be designed together, preserving specialised bench interactions
and allowing richer exchanges with the application in future. Next deliverables
are mockups and an architecture proposal, not implementation. Broader
reorganisation is welcome, with radical changes reviewed with Ian first.

This wrap-up changes documentation only. Existing verification is recorded below
and was not rerun; native-app judgement remains pending. No push.

**Session 2026-09-07: approved cosmetics pass, ready for Ian to check.**

Flexoki surfaces and contrast, clearer mono labels, consistent controls and SVG
action icons, stronger focus, and visible pending slider states. Second Reading
now fits the complete working frame inside its stage, including when help grows;
small windows scroll once the stage reaches its minimum. No generator policy,
workflow architecture, hardware or saved-project changes.

[Implementation and captures](docs/reviews/ui-review-2026-09-07/cosmetics/README.md).
The full hardware-free suite passed **1,267 tests**; build/typecheck and isolated
built/source browser checks passed. All **96 UI tests** passed again after the
final label/hover polish.
Native macOS and Pi appearance/input feel remain for Ian to judge. No push or
running-app restart.

**Session 2026-09-07: holistic UI review, documentation only.**

The [illustrated report](docs/reviews/ui-review-2026-09-07/index.html) and
[editable source](docs/reviews/ui-review-2026-09-07/REVIEW.md) contain about
11,000 words, 18 UI findings, five architectural proposals, three structural
sketches, source/visual evidence and a phased roadmap. The review preserves
bench-and-bed and the mono voice while proposing explicit editing scope,
recovery and visual comparison of alternatives. Implementation is not approved
by this review alone.

Live inspection used an isolated built copy, temporary config/projects and
simulator only. Reproduced: Second Reading stage clipping at smaller windows,
volatile unkept alternatives, modal focus escape and preview errors behind the
modal. A separate hardware-free API check confirmed guide edits bypass undo.
Concurrency and rendering proposals retain their source-only/measurement limits.
The full isolated baseline finished **1,263 passed**, with one dependency
warning. The report reader was checked at desktop and narrow sizes, with local
links and navigation verified. No hardware, running user app or user project
was touched. No application source changed.


**Session 2026-09-06: Second Reading recovery and agreed experiment.**

First was recovered from prior tool history. After Ian’s follow-up, Responsive is the default; ordinary readings no longer make thick reinforcement stacks. All 30
original study cells match saved geometry precision and decisions. Shape and
Relation experiments are selectable, with separate Attention/Departure/Scale
meanings, occasional guided wandering, and clip / containment / whole-element-fit
boundaries. Reading changes are recorded next-turn events. The existing bench,
branches, capture smoothing and Keep/Resume remain.

A bounded Sol image-first review included neutral populations and altered
variants, followed by isolated sequences and a provenance correction. The lead
then changed only the sampling-dependent echo deformation. Iteration sheets,
weak cases and actual lead-driven alternating captures are preserved under
`shots/second-reading-recovery{,-final}-0906/`. The final placement fix fits the
whole source frame through portrait/landscape creation and view changes, preserving
physical bed bounds. No hardware or Ian's running app was used.

Read `docs/reviews/second-reading-0906-lead.md` for judgement and limitations.
The latest cleanup adds visible Pen smoothing (including during capture), Randomize for the next seed, persistent pending new-drawing settings, active/pending boundary labels and a dashed nominal sheet in overshoot mode. Turn inside now actually returns inward instead of squeezing against the edge. Historical geometry remains reproducible with the internal historical_stacks recipe flag. Final verification: **1,262 passed, 1 skipped**; frontend build/typecheck and a separate exact-recipe Resume/placed-canvas check passed.

**Session 2026-09-04 (Opus 5): pass 4's A2 — the homeostat — designed, built,
reviewed, extended twice, and pushed.**

Nine commits, suite **1121 → 1182**, all on `main` at `67824b1`.

**What shipped.** `sources/homeostat.py` + `sources/_homeostasis.py`: Ashby's
homeostat as a generator. A pen wanders; an essential variable is measured
against a viable range; when it sits outside for `patience` consecutive steps
the pen's handwriting is **rerolled blindly** — no gradient, no search, no
memory of what failed. Oehlen's regime collision with a motive: the seam lands
where the system was in trouble.

Then two rounds on top of it:

- **Coupled pens** (1–6 units, one shared occupancy grid, no concept of each
  other — they meet only in the ink). This also closes **A4, the seam**:
  independent fronts with identical local rules and no awareness of each other.
  Each unit gets its own RNG stream, without which "coupled" cannot be told
  apart from "the random numbers moved".
- **Self-surprise and ultrastability.** A fourth variable that is not a
  property of the ink at all: the pen's own prediction error about its own next
  turn, from two exponentially-weighted timescales, normalised by the hand's own
  spread — so a passage that has become *predictable* is itself a crisis. And
  `escalation`, Ashby's second loop: a reroll that **failed** widens the space
  the next hand is drawn from, a long viable passage narrows it. The drawing
  gets an arc instead of a texture.

Also this session: **⤓ Consolidate & merge** in the layers dock (bake several
selected layers and join them into one, one undo step), and
`docs/BRIEF-new-generator.md` — a self-contained brief for handing the next
generator to another model, whose section 6 is an honest critique of what this
module cannot do.

**What it looks like.** `shots/homeostat-bench-0904/` (Ian's own four runs, and
what they showed that the renders did not), `shots/homeostat-coupled-pens.png`,
`shots/homeostat-surprise-arc.png`.

**What is unverified.** Everything on paper. No sheet from pass 4 exists —
homeostat, venation and the eigenfunction fill are all unplotted. The bench
half is done (Ian drove it on 2026-09-04); the pen half is not.

**Where the ceiling is,** in one line, from the brief's critique: every variable
this module can measure is a first-order statistic of ink, so it has no
vocabulary of *relations between marks* — and relations are what make a drawing
read as drawn rather than deposited.

Ledgers: `docs/plans/homeostat.md`, `-IMPLEMENTATION.md`, `-RESULTS.md`.
