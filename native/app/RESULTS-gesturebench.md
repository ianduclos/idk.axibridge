# Gesture Studies and Hand Drift on the Rust engine, in the bench: results (branch `native/gesturebench`, 2026-11-23)

The brief: make the app use the Rust port of the Gesture Studies kit (`native/engine/src/gesture/`, slices 1 to 4)
wherever the document generates, per request, with the Python door as the fallback; kept layers identical whichever
engine drew them, with `made_with`; the bench live for ported studies; then the instrument parts the first wave left out
(list controls, modes, `when` dimming, the chorus and voices) and Hand Drift's own instrument.

**State:** `check.py` (document mode) **29 of 29** in the last full run (150 s), step 14s included; `cargo test
--release` native/document 69 of 69, native/app 31 of 31; `parity/gesture_layers.py` 5 of 5 identical to Python with the
door off on the Rust side; `parity/docops.py` all scripts identical; `parity/door.py` 12 of 12 identical (no-Python
scenario updated, see below). Not tried by hand. Gesture Studies' 14 ported studies and every Hand Drift generator
setting the engine covers now draw, keep and regenerate in Rust with no Python; the rest fall back to the door per
request.

## What was built, file by file

New files:

- `native/document/src/gesture_route.rs`: **the one decision**, `draw(module, params) -> Route::{Drawn(doc, ms), Door(why)}`
  for `gesture_studies` and `hand_drift`. It calls only `gesture::generate` (and the frozen library's reader for pins);
  nothing under `native/engine/src/gesture/` was edited.
  - `NotPorted` → `Door`; a Rust refusal → `Door` too (Python is the reference: if Python refuses as well, the words are
    Python's).
  - A kit study naming a measurement module (`measure*`, `handover`, `annotate` as a module `id` anywhere in the study)
    goes to the door even if a later slice draws it, because the Rust outcome does not report `measure_roles`, which
    decide the bench's Keep as group. Today all those studies are NotPorted anyway.
  - `hand_drift` (the standalone generator) is drawn as a one-control `hand_drift`-engine study whose recipe is the
    layer's params (Python's `HandDriftSource` and the study's engine draw the same lines; parity proves it). Hands and
    tempos outside the generator's own eight and six go to the door, which refuses them as Python does.
  - `complete_gesture_params`: `GestureStudiesSource.complete_params` ported (library snapshot, pins of every library
    entry the controls name, existing pins kept; no study = the default study, not written into the params, as Python).
    Modes, the Sampler and devices complete in Python.
  - `placement_frame`: Hand Drift's width × height, or a ported study's frame (for `set_view`).
  - Tests: Hand Drift draws in Rust, unported studies go to the door, pins, and `builtin_studies_route` (prints which
    engine draws each built-in study, with timings, under `--nocapture`).
- `native/document/src/gesture_layer.rs` (child of `ops`, like `door_layer`): `add_gesture_layer` and
  `regenerate_gesture`. Seed rolled once by the document, params completed in Rust, drawn in Rust, placed by
  `fit_frame_placement`, frozen with `Block::generated` (`made_with = {engine: "rust", module, rev, build}`), one undo
  step, coalesce keys kept. Any step Rust cannot do hands the same params (seed already rolled) to `add_door_layer` /
  `regenerate_door`, so the document's seed sequence is rolled once either way.
- `native/document/parity/gesture_layers.py`: the parity proof (below). It runs the Rust side with
  `AXIBRIDGE_NO_DOOR=1`, so a step that fell back to Python would be refused and fail: every layer it compares was
  drawn, completed and placed in Rust.
- `native/app/src/bench_gesture.rs`: the Gesture Studies instrument (`Rows`): every control kind (numbers, a seed and
  wide ints as fields, booleans, choices, a library hand / tempo / trail picker, a **route of hands** as one picker per
  slot with "none" past `min_len`, a **pool of hands** as a folded section of boxes counting the chosen, **toggles** as
  boxes joined in the order turned on), **groups** under their headings, **modes** (a choice at the top swapping recipe
  and controls; a switch starts the mode's values afresh), **`when` dimming** (rows disabled through an `on:KEY` field
  set every frame; one faint line per reason under its group, "Tempo, Wrist holds the nib: acts when Regimes is
  timing"), **voices** (a voices study lists each voice in its ink, "Keep makes a group: one layer per voice"), and
  Surprise as the web's Shuffle (hands, routes, pools, choices, booleans too; locks respected). Values are written
  sparsely, only what changed from the study's own, as the web bench writes them. Three unit tests.
- `native/app/src/bench_hand_drift.rs`: Hand Drift's own instrument over the generic bench (as Magnetic field's
  magnets): the route named under the title ("Matisse → Shikasta → Lichtenberg", "|" for each), groups Route / Line /
  Regimes / Ink / Frame, the eight frozen hands and six tempos by their names, the switches with the web bench's hint for
  the choice made, tempo and wrist only on timing, amount / nib / mass only with a regime, nib angle only when the wrist
  does not hold the nib, ink style dimmed while regimes are off. One unit test.

Edits to shared files, kept small:

- `native/document/src/ops.rs` (+9): the `#[path] mod gesture_layer` line, and one `if gesture_route::handles(..)` each in
  `add_generator_layer` and `regenerate`.
- `native/document/src/lib.rs` (+1): `pub mod gesture_route`.
- `native/document/src/door_layer.rs` (+5/−2): `fit_frame_placement` is `pub(super)`; `frame_view_delta` asks
  `gesture_route::placement_frame` before the door.
- `native/app/src/bench_engine.rs`: the bench's engine call asks `gesture_route::draw` first for the two modules;
  `Drawing.voices` (each document layer's name and ink); `engine_of("hand_drift")` is `rust`.
- `native/app/src/bench.rs` (the shell): the Gesture arms of `rebuild`, `read`, `surprise` now call `bench_gesture`
  (the old inline rows code is gone); `Made` / `Drawn` carry `engine` and `voices`; **`veiled()`**: the veil and badge
  show at once for a drawing expected from Python, after 0.6 s for one expected from Rust (Territory, a Rust generic
  bench, a Gesture study whose last drawing of the same study was Rust's), so dials redraw under the hand with no veil;
  anything still out after the grace is shown as before. The status line ends with the engine ("… 23 ms · Rust" or
  "· Python") for every bench; the title's tooltip says "drawn by Rust in 23 ms". `ui.inspect`'s `workbench` adds
  `veiled`, `drawn_by`, `drawn_ms`, `voices`, `dimmed`. Hand Drift's instrument hooked where Magnetic field's is.
- `native/app/src/control.rs` (+3): `doc.state` reports `made_with` by layer id.
- `native/app/src/inspector.rs` (+2): no blanket "made in Python" on gesture layers.
- `native/app/tools/check.py`: `BENCH_READY` takes the engine suffix; step **14s** (`step_gesture_rust`, one function and
  one `DOCUMENT_STEPS` line).
- `native/document/parity/door.py`: the no-Python scenario's step "add the default study" now succeeds without Python
  (Hand Drift is Rust); a Shape atlas add keeps the "waits for Python" case.

Python: nothing changed in `axibridge/`.

## Which studies Rust draws today (`cargo test --release --lib builtin_studies_route -- --nocapture`, warm-ish, under load)

Rust (14): hand_drift 28 ms, danced_chain 0.8 s (cold first call), two_voices 2.0 s (cold), conversation 151 ms,
annotated_page 305 ms, three_voices 66 ms, chorus 186 ms (4 voices), leaf_miner 93 ms, brood_gallery 48 ms,
bold_swell 79 ms, swell_answer 67 ms, swell_sentence 47 ms, morphing_belt 12 ms. Door (17): drawing_and_measure and the
measure family (measurement modules), shape_atlas (kit arranger `grid`), sampler, limb_signs ×2 / arch / listen (voices
with their own inks), river_zoom (kit voice `river_zoom`). In the app's check: Hand Drift 26 to 32 ms.

## Commands run, with results

| # | Command | Result |
|---|---|---|
| 1 | `cargo test --release --lib gesture_route` (document) | first: did not compile (let chains in an edition-2021 crate), fixed; then 3 of 3 |
| 2 | `cargo test --release --lib builtin_studies_route -- --nocapture` | first FAIL: my measurement guard matched the substring `"annotate"`, sending conversation and annotated_page (ported) to the door; the guard now reads module ids only; then PASS (table above) |
| 3 | `.venv/bin/python native/document/parity/gesture_layers.py` | first: voices, hand-drift, mixed PASS; studies and portrait FAIL (a params-less add: Python completes the default study; a view change asked the door for the frame); both fixed in Rust; then **5 of 5 PASS**, "gesture layers drawn in Rust identical to Python's" |
| 4 | `cargo test --release` (document) | 69 passed |
| 5 | `.venv/bin/python native/document/parity/docops.py` | all scripts identical |
| 6 | `.venv/bin/python native/document/parity/door.py` | first: 11 PASS, `no-python` FAIL, because the default study now adds without Python (it is Hand Drift, ported): the scenario keeps a Shape atlas add as the "waits for Python" case and expects the default to succeed; then 12 of 12, start to hello median 1.12 s, catalogue 0.61 s |
| 7 | `cargo build --release` (app) | clean (one unused import, fixed) |
| 8 | `cargo test --release` (app) | first: 1 FAIL in my own test (wrong field key for a route), fixed; then 31 of 31 |
| 9 | `check.py` run 1 | 24 passed, **14k FAIL**: the column line "Drawn by Python in 64 ms" pushed Homeostat's "This step" below the fold. Moved to the title row (run 2: still wrapped, same FAIL), then to the status bar's end and the title's tooltip |
| 10 | `check.py` runs 3 to 5 | **14h FAIL** three times ("the preset name field never showed the typed name"), each run logging an input withdrawn after a focus change (other agents' checks on this machine); 14h's code and the Module Library are untouched by this branch. A scratch driver ran the same check without 14h to reach 14k and 14s |
| 11 | without 14h, runs 6 to 11 | 14k PASS from run 6; 14s failures were the check's own: the `when` reason lines below the fold (now read from `ui.inspect`'s `dimmed`, and the reasons merged one line per reason), `bench_select` taking the "Regimes" group heading for the row label and falling back to the Layers panel a bench hides (a helper `bench_select_row` waits for the popup entry and scrolls both ways); run 12: 28 of 28 |
| 12 | `check.py` (full, 14h included) | **29 of 29 PASS**, 150 s, no input re-sent |

Step 14s in the last run: Hand Drift in Rust (24 ms); the Plateau drag redrew 11 times mid-drag, no veil seen in 12
samples, every drawing Rust's; Tempo dimmed until Regimes is timing; Keep as layer one step, `made_with` rust, library
`982e5887bbc2` pinned; Danced chain's route as Route 1 to 4, Route 1 to Hokusai redrawn in Rust (968 ms); Drawing and
its measure through Python (444 ms); the chorus in Rust (210 ms), its four voices listed and kept as four voice layers
(one step, through Python's group keep); Hand Drift's instrument (20 ms, Rust), Hand 2 to Hokusai renames the route,
Timing brings Tempo and Wrist, kept in Rust; everything undone. Pictures, looked at:
`/private/tmp/claude-501/-Users-ianduclos-worktrees-claude-gesturebench-idk-axibridge/62a292ff-bb69-4cf7-959b-7ae536cbaeec/scratchpad/shots12/`
67 to 71 (Hand Drift with the dimmed regime rows, after the drag, the route pickers, the chorus with its voice
swatches, Hand Drift's instrument on Timing).

## Choices made

1. **The decision is per request, in one place** (`gesture_route::draw`), used by the document (add, regenerate,
   set_view) and the bench alike. A Rust refusal also goes to the door rather than refusing: if the port and Python ever
   disagree on validity, Python wins.
2. **`complete_params` is ported** (small, data-only), so Keep of a ported study needs no Python. Modes, Sampler and
   devices stay Python's.
3. **Hand Drift through a synthetic one-control study**, not by calling `handdrift::render` directly: the brief asks for
   the engine's public entry only.
4. **Measurement studies go to the door** even after the port lands, until the Rust outcome reports `measure_roles`
   (the bench's Keep as group depends on them). Remove the guard in `gesture_route::draws_its_own_measure` when it does.
5. **The veil is a grace, not a switch**: Rust-expected drawings get 0.6 s before the veil and badge, Python-expected
   ones 0.15 s. A slow Rust drawing still shows as pending, with its timer and Cancel.
6. **Engine and time in the status line and the title's tooltip**, not a line of the column: a line there pushed the
   generic bench's rows (Homeostat's "This step") below the fold and failed 14k.
7. **Keep as group (voices, devices) stays Python's** (`keep_gesture_study_group` through the door): it mints pens in
   the machine library and its group shape is Python's; a Rust port of it is listed below.
8. **The bench's catalogue (studies, library pickers, devices) still comes from the door**, so opening Gesture Studies
   still waits for Python's start (about 1.1 s to hello, 0.6 s for the catalogue here) before the first drawing;
   after that, ported studies never touch Python.
9. **Placement:** everything new lives in the bench's own column (the workspace takeover, as before); nothing in the
   main window moved. Alternatives for Ian: the voices as a legend on the paper, the `when` reasons as each row's
   tooltip only, Hand Drift's switches as segmented buttons (Craft's `ParamKind::radio`) instead of selects.
10. **Hand Drift stays unlisted** in New Layer (Python marks it superseded by the Gesture Studies bench); its instrument
    opens on Cmd+B over a `hand_drift` layer or `axibridge.open_bench {"module": "hand_drift"}`.

## What Ian should try by hand

1. New Layer › Benches › Gesture Studies. Once the studies are listed, drag Plateau, Length or Lines slowly: the line
   should follow the dial with no veil; the status bar ends "· Rust".
2. Regimes › timing: Tempo, Wrist and the widths come alive; the faint line under Regimes goes.
3. Danced chain: the Route has four pickers; change one. Conversation: "Hands that may reply" is a folded pool of boxes.
4. Chorus, several pens: the voices are listed in their inks under the controls; Keep as group makes one layer per voice.
5. Drawing and its measure, Shape atlas: these still go to Python (veil, timer, "· Python").
6. Keep a ported study, then Cmd+B on it; regenerate it from the inspector. Quit with Activity Monitor open: no Python
   needed for the ported studies after the catalogue (try with `AXIBRIDGE_NO_DOOR=1`: Hand Drift layers add and
   regenerate; the bench itself cannot list studies without Python yet, see Left 1).
7. A `hand_drift` layer, Cmd+B: the route named, hands by name, regimes rows appearing as they apply.

## Left, for a fresh agent (in everyday importance)

1. **The bench's catalogue without Python**: build studies (index order, `study.json`), each control's default
   (`get_at(recipe, target)`) and the library pickers (generative, not withdrawn, the snapshot's entries with their
   `label`) in Rust, so a ported study opens with no Python start at all. Devices can stay the door's.
2. **Keep as group in Rust** for voices studies (chorus, swell_answer): the group, one layer per voice with
   `voice = i`, each on a pen of its ink (minting missing pens as `door_layer::keep_gesture_study_group` does through the
   app's Pens path). Prove against `Session.keep_gesture_study_group` in `parity/gesture_layers.py`.
3. **Measurement roles from the Rust outcome** once slice 5 lands: then drop the guard in
   `gesture_route::draws_its_own_measure` and pass `measure_roles` in `Drawing.extra`.
4. **Per-mode memory** of values (the web bench remembers each mode's values; here a mode switch starts afresh).
5. **"Update to current library"** for a pinned layer reopened in the bench (the web's pinned notice and its button).
6. **Hand Drift instrument**: segmented switches instead of selects, Save to gallery and module presets as the web bench
   has, and New Layer listing if Ian wants it back.
7. **Inspector**: say which engine made a gesture layer (needs the block's `made_with` in the inspector's input).
8. The browser still labels Gesture Studies "(Python)" (the catalogue does need it today).

## Unverified

- Nothing was tried by hand; the check's input is synthetic.
- The bench with `AXIBRIDGE_NO_DOOR=1` (reasoned: no catalogue, the readout says it waits for Python).
- Toggles controls: no built-in study has one; covered by code only.
- River zoom's modes in the window (unit test only; it draws through Python).
- The bundle (`bundle.sh`) was not rebuilt.
