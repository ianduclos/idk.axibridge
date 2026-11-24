# Synthesis's player in Rust: results (branch `native/rssyn`, 2026-11-23)

**State (slice D2, 2026-11-24).** The process devices run in Rust, **bit-identical**: the seven round-15
`meas_*` (`meas_air`, `meas_ledger`, `meas_arcs`, `meas_inventory`, `meas_stations`, `meas_turning`, `meas_roll`;
`src/gesture/devmeas.rs`) and the six round-16 documents (`mdoc_staff`, `mdoc_unheard`, `mdoc_provenance`,
`mdoc_census`, `mdoc_ledger`, `mdoc_sympathy`; `src/gesture/devmdoc.rs`) on their shared readers
(`devices_meas_read` / `devices_mdoc_read`: `src/gesture/devread.rs`, with Python's played score rebuilt from the
validated score and the log). `mdoc_unheard` and `mdoc_sympathy` replay the written score through the executor
(`synth::replay`). Every device the Synthesis bench offers now draws in Rust. One reading stays Python's:
`mdoc_provenance` on a sealed `listen` or `arch` composer's hand-less lines (they name the inner score's layers or
the arch plan's objects, which Rust's sealed composers do not keep) answers "not ported" and keeps the door.
New groups: **`--group process` 314 identical, 2 not ported (those two), 0 FAIL of 316**; **`--group events`
188 of 188 identical** (every earlier score with its events' `at` and `s` drawn, which no earlier check could
see). The full run is in check 7k below. No result is inexact, so there are no new contact sheets.

**State (slice D1, 2026-11-23).** The measuring-device layer and the six general devices (`scale_ruler`,
`density_isoline`, `heading_rose`, `arc_ticks`, `survey_marks`, `misfit_grid`; `src/gesture/devices.rs`) run in Rust,
**bit-identical**: spec checking and normalising, every placement (over, under, margin on four sides, beside right /
bottom with the frame growing panel by panel), the note per device (a refusal becomes its `error`), the Measure layer
(colour, name, first when every device sits under), `show: measure`, the extra's `devices` / `measure_layer`. Full run:
**398 identical, 47 raise in both, 1 not ported (`listen-devices`: its `mdoc_staff` and `meas_arcs` are process
devices), 0 FAIL of 446** (Python 786 s, Rust 140 s; median 9x). A score naming any process device (`meas_*`,
`mdoc_*`) answers "not ported" and keeps the Python door (slice D2).

**State (slice C2, 2026-11-23).** The ccolour writer's own voices, `gmorph`, `morph_handover` and `passage`
(`src/gesture/kitmorph.rs`), and `catch` with `legend` now run in Rust, **bit-identical**: every score the listen,
arch and ccolour writers compose draws in Rust. Full run: **299 identical, 32 raise in both, 1 not ported (the
`listen-devices` fixture: devices), 0 FAIL of 332** (Python 487 s, Rust 114 s; median 7x). What is left is slice D,
the measuring devices. Earlier states:

**State (slice C, 2026-11-23).** The score executor, the relations of the **listen**, **arch** and **ccolour**
writers (every relation in `relations_ccolour` and `catch`'s walk with the chart's plate regime) run in Rust,
**bit-identical** to Python on every case drawn. Every **arch** writer score draws in Rust; a **ccolour** writer score
draws in Rust unless it speaks one of the three ccolour-only voices (`gmorph`, `passage`, `morph_handover`, about
two thirds of its seeds), which answer "not ported" and keep the Python door. Slices A and B, as before:

The score executor and the relations of the **listen writer** run in Rust, **bit-identical** to
`SynthesisSource().generate(SynthesisParams(**p))` on every case drawn: the document (layers, ids, names, colours,
frame, `source`, every coordinate's IEEE-754 bits), the preview's style runs, its extra (the bench's layer rows and
played relations, less the timing) and the normalised score. **227 identical, 0 differ, 31 raise in both** (as
Python), with the Gesture Studies fast mode pinned off. What the **ccolour and arch writers** write (their relations,
the `passage` voice), measuring devices, and the dig / mdoc relations answer "not ported", and the caller keeps the
Python door for that score. Like for like Rust is **about 8x faster** at the median (2 to 24x).

Code: `src/gesture/synth.rs` (the executor and the app side), `synrel.rs` (relation helpers, the aware relations),
`synlisten.rs` (listen's relations), `synccolour.rs` (the ccolour / arch relations, slice C), `data/syn_specs.json` (the Synthesis kit's relation and module specs), `devices.rs` (the device layer and the general devices, D1), `devread.rs` / `devmeas.rs` / `devmdoc.rs` (the process devices, D2). Proof:
`parity/rssyn.py` (exact path), `parity/rssyn_gfast.py` (the fast mode), `parity/rssyn_log.py` (the played log, field by field). Handoff: GESTURE-PORT.md, "Synthesis".

## Per module

| module (Python) | Rust | identical | differs | speed (median, like for like) |
|---|---|---|---|---|
| `_synth.validate` (every check: keys, frame, seed, margin, ids, regions, locks, layer seeds, pins with shared finals, relation params through the frozen specs, wildcard and side filters, budgets, budget groups, own seeds), `check_bounds`, `SynthesisParams` (show / layer / library / pins) | `synth::validate`, `check_bounds`, `generate_inner` | the normalised score equals Python's on every drawn case; 30 refusals raise in both | none | (part of the play) |
| `_synth.run`: layers as part / lines / sealed composer / relation-grown, grow relations after the layer's part, contact relations every step (`_pairs`), `p`, `budget`, `budget_group`, a relation's own seed, `_keep_meta`, the event log with stable refs, pins (grown marks, then final), `own_pen` render jobs, a sealed layer's own inks while no relation touched it (object identity, kept with `Arc`) | `synth::run`, `Play::apply` | yes | none | |
| `engine.layer_paths` (simplified at 0.01 mm, clipped at the frame path by path), `played_summary`, `_generate` (layers, Flexoki colours, the `source` tag, style runs, extra) | `synth::generate_inner`, `clip_to_frame`, `played_summary` | yes | none | |
| `relations_base`: `cross`, `yield` | `synrel` | yes | none | 9x |
| `relations_aware`: `crossing` (every outcome, streaks, tangles, stops, sympathy bends, pen from marks, budgets), `sympathy` (every `bends`) | `synrel` | yes | none | 9x |
| `relations_aware_more`: `hesitate`, `accompany`, `make_room` | `synrel` | yes | none | 9x |
| `modulators_place`: `place` | `synth::place` | yes | none | 8x |
| `relations_listen`: `imitate`, `exaggerate`, `translate` (every style), `refuse`, `echo`, `calm`, `nest`, `bind`, `mask` (flip) | `synlisten` | yes | none | 8x (writer scores 2 to 5x: their river voices) |
| a sealed composer layer (every built-in kit study the gallery offers) | the Rust kit (`kit::run_sheet`) | yes, 52 of 52 | none | 7x (1.3x to 24x) |
| `relations_ccolour` (slice C): `paste` (clip / whole / keep), `answer` (call, and stress: the chorus), `cover`, `cover_cut`, `carry`, `ride`, `reverse`, `contain`, `spill`, `touch`, `steer` (one source, the zone passer with its pen, a tempo), `flicker` | `synccolour` | yes | none | 7x |
| `relations_ccolour.catch`: found_play's entry (R3), contagion walk (river, chart plate: ruled runs, ticks, the linger; earlier lines' hands), `chart_grammar`, `chart_needles`, exit motif (R2), R1 weight and its breaks | `synccolour::catch` on `kitplay` (the walk opened `pub(crate)`, the plate regime added) | yes | none | (writer scores 3 to 8x) |
| the arch writer's scores (17 seeds) and the ccolour writer's that speak no ccolour-only voice (5 of 17) | all of the above | yes, 22 of 22 | none | 2 to 14x |
| `voices_gmorph` (slice C2): `morph_tokens` (every dial: span, turn, corners, sharp, sign with coils that let go, on `Grammar.draw`'s `knn` / `weights` path), `integrate` (gain, pull, hold), the `r` channel | `kitmorph::gmorph`, `handdrift::Grammar::draw_knn` | yes, 10 of 10 | none | 15x (3 to 61x) |
| `voices_handover.morph_handover` (slice C2): streams, `compose`, the staggered sticky switches, modes features / tokens / average, route-steered proposals (crowding, stray, the route target) | `kitmorph::morph_handover` | yes, 7 of 7 | none | 4x (the chain's draw is most of it) |
| `voices_passage.passage` (slice C2): character distances, the stream banks (morphed sections through `morph_tokens`), every section kind (hold, glide, jolt, split, many, recall), boundary search, rejected proposals, recall of old paper, the free opening | `kitmorph::passage` | yes, 9 of 9, 1 raises in both | none | 7x (3.4 to 10x) |
| `catch` with `legend` (the round-13 map: every code in its fixed pen) | `synccolour::catch` | yes, 5 of 5 writer scores | none | 3 to 8x |
| the ccolour writer's scores (all 17 seeds, with and without `catch`) and ccolour-4545 | all of the above | yes | none | 2 to 14x |
| the device layer (slice D1): `devices.check_specs` (ids, placement, sides, sizes, every param's type and bounds, closed choices, ink names, comma words, `drawn_by` a library hand), `apply_devices` (regions, the growing frame, seeds, under / over order), `devices.apply`'s notes, `layer_paths`' Measure group, `measure_colour`, `show: measure` | `devices::check_specs`, `devices::apply`, `synth::generate_inner` | yes; 14 refusals raise in both | none | |
| `devices_measg1`: `scale_ruler` (both anchors, the too-long refusal), `density_isoline` (Pillow wide lines and caps, BOX by 8, `gaussian_filter` constant, `map_coordinates`, marching squares), `heading_rose` (wrap smoothing, `interp`) | `devices` | yes | none | 9x (density 10 to 18x) |
| `devices_measg2`: `arc_ticks` (longest / all_over, clear-side search over ink capsules), `survey_marks` (corners, centroid, principal axis through `eigh`), `misfit_grid` (displacement, clearance, every sign of strength) | `devices` | yes | none | 9x (misfit_grid 10 to 13x) |
| `devices_meas_read` (slice D2): `units` by line / step (who spoke each line: the `voice` channel and `voices`, river_zoom's stems, the recipe part's voice; families from the library's provenance; the colours by ink laid), `drawing_marks`, `process_score` / `layer_marks` on the played score, `side_label`, `fit_into`, `chord_frame`, `nice`; `devices_mdoc_read`: `layers` in drawing order, `crossing_records` (the log, else the geometry census: gaps, crossings, stops), `under_ends`, `dashes`, `dashed_poly`, `note`, `free_corner`, `free_ink`; `_synth.played_score`, `_synth.replay` | `devread`, `synth::replay` | yes | none | |
| `devices_meas_*` (slice D2): `meas_air` (ink / line / step lifts, over and as a panel), `meas_ledger` (rows by step / line, the hand-drawn rules, bars, index), `meas_arcs` (arcs, vertical and horizontal, and places with their stretches), `meas_inventory`, `meas_stations` (river km, dance seconds, the straight bar), `meas_turning` (mm and share), `meas_roll` (stretched and whole) | `devmeas` | yes | none | 7x (`meas_ledger` with its hand 2 to 4x: the hand's chain) |
| `devices_mdoc_*` (slice D2): `mdoc_staff` (rests, nothing-met squares, grow arrowheads, sealed double staves), `mdoc_unheard` (the replay, cKDTree distances, changed runs), `mdoc_provenance` (the descent tree, source of each hand), `mdoc_census` (map and table, from the log or the geometry), `mdoc_ledger`, `mdoc_sympathy` (trace and specimens against a replay per relation) | `devmdoc` | yes; `mdoc_provenance` on a sealed listen / arch composer is "not ported" | none | 8x (`mdoc_ledger` with its hand 2x) |
| `voices_rivers` (river_loops, river_braid: no writer uses them), `relations_dig`, `relations_mdoc` (`mdoc_outcomes`), `complete_params` | not ported: "not ported", the door draws | | | |

## Checks run (this Mac, shared and loaded)

| # | command | result |
|---|---|---|
| 1 | `parity/rssyn.py --group fixtures` | 5 identical (base-lines, listen-15102, listen-15105-speakers, recompose-15106 with its pinned layer, sealed-leaf_miner), 3 not ported (arch-15045, ccolour-4545, listen-devices), 0 FAIL |
| 2 | `--group aware` | 46 of 46 identical: 12 random scores over the seven relations, every relation at its defaults, each param forked (bends, weights, streak, pen_from, tangle, min_sep, budget 0 / 3, p, own seed, gap, amp, reach, chance, room, join), budget groups with side filters, unseen layers, `show: layer` |
| 3 | `--group score` | 17 identical, 1 raises in both: base layer, regions, layer seeds, renderers (wire with pen, nib, swell, restate, dev_beads), the default params, five sheet seeds, `place` five ways |
| 4 | `--group pins` | 6 of 6 identical: scores locked by Python's own `pin` (one layer, another, two), and each with a new sheet seed |
| 5 | `--group sealed` | 53 of 53 identical: every gallery study (26) as one sealed layer at its seed and at 7, and a sealed layer cut by a line (its marks re-rendered by inner part) |
| 6 | `--group listen` | 47 of 47 identical: 20 scores the listen writer composes (seeds 1 to 99999), every listen relation with its params forked (heard src / a pen, gap, box, flow, gain, scale, the four styles, halo, len, dist, crook, bind's second pen), the void three ways, a listener of a source already cut, an unplaced listener |
| 7 | `--group raise` | 30 of 30 raise in both |
| 7a | `parity/rssyn.py` (every group, after slice C) | **242 identical, 31 raise in both, 27 not ported, 0 FAIL** of 300 (Python 444 s, Rust 107 s; median 8x). `gesture.py --quick` after the shared kitplay / kitarch / synrel edits: all identical |
| 7b | `--group ccolour` (slice C) | **67 identical, 25 not ported, 0 FAIL** of 92: the arch writer at 17 seeds (2 raise in Python's writer and are skipped) and the ccolour writer's 5 voice-free seeds, each also with `catch` dropped, the two fixtures, and one case per relation with its params forked (paste three modes, answer call / refuse / box / carry of the call, answer by stress in space and time, touch, contain, spill, cover with and without its break, steer plain / timed / zoned, flicker). Every targeted case fires its relation (checked on Python's played log). The 25 not ported are the ccolour writer's gmorph / passage / morph_handover seeds. The plate branch runs: seeds 2, 3, 5 and 99999 carry the chart 4 to 20 times (17 to 61 ruled runs, 10 to 158 ticks) |
| 7c | `parity/rssyn.py --group morph` (slice C2) | **31 identical, 1 raises in both, 0 FAIL** of 32: gmorph nine ways (each dial, coil loops, zigzag corners, one knot, pull with `r`, a nib renderer), morph_handover seven (order and windows, a route, rows 3, modes tokens / average), passage nine (writer settings, rows 2, erratic and many, specimen splits, malleable dials, recall, aware 0 with small K, three hands, the free opening in a 300 x 218 frame; too small a box raises in both), and the ccolour writer's `colouring: legend` at five seeds. Checked on Python's side that every passage section kind, 13 recalls, morph batches, rejected proposals and the no-in-box stop occur |
| 7d | `--group ccolour` (after C2) | **92 of 92 identical**: every ccolour writer seed with and without catch, ccolour-4545 |
| 7e | `parity/rssyn.py` (every group, after C2) | **299 identical, 32 raise in both, 1 not ported (listen-devices), 0 FAIL** of 332 |
| 7f | `parity/gesture.py --quick` (after the shared `Grammar.draw` change) | rng 51 / 51, 13 identical, 1 raise in both, 1 not ported (expected), 0 FAIL |
| 7g | `parity/rssyn.py --group devices` (slice D1) | **99 identical, 15 raise in both, 0 FAIL** of 114: each general device at the bench's default spec on six sheets (lines, listen-15102, arch-15045, sealed-leaf_miner, a ccolour writer score) and all six together; each device at seven placements; 20 param forks (ruler by region / at the panel's edge / too long, density at the bounds of cell / sigma / levels, rose 8 to 180 bins with and without smoothing, ticks every 1 to 100 mm, the principal axis three ways, the grid pulling and pushing, strength 0, clearance 0); four beside / margin panels growing the frame in turn; `show: measure`, `show: layer`, every device under; 14 refusals. The principal axis missed by 1e-14 mm until `einsum("n,ni,nj->ij")` was read as an FMA fold (trap 15) |
| 7h | `parity/rssyn.py` (every group, after D1) | **398 identical, 47 raise in both, 1 not ported (listen-devices), 0 FAIL** of 446 (Python 786 s, Rust 140 s; median 9x) |
| 7i | `parity/rssyn.py --group process` (slice D2) | **314 identical, 2 not ported, 0 FAIL** of 316: each of the 13 process devices at its default spec on eight sheets (lines, groups, sympathy, gaps, listen-15102, arch-15045, sealed-leaf_miner, the ccolour writer at seed 2), every device at three placements on groups, nine param forks on three sheets, all seven `meas_*` over listen-15102, `show: measure`. The 2 not ported are `mdoc_provenance` on the sealed listen and arch composers. `meas_roll` missed by 1e-14 to 0.03 mm until every Python `sum()` became `pyfloat::sum` (trap 18) |
| 7j | `parity/rssyn.py --group events` (slice D2) | **188 of 188 identical**: an `mdoc_ledger` dots probe and `meas_arcs` on every aware, listen, ccolour and morph score, so each event's `at` and `s` are drawn. It found `at` missing on mask, catch and refuse events and five unrounded catch extras (trap 19); `parity/rssyn_log.py` diffs the played log field by field |
| 7k | `parity/rssyn.py` (every group, after D2) | **901 identical, 47 raise in both, 2 not ported (`mdoc_provenance` on sealed listen / arch), 0 FAIL** of 950 (Python 3,098 s, Rust 1,072 s; median 7x, 1.3x to 93x). The slow cases are `meas_ledger` / `mdoc_ledger` over or beside a sheet, where the hand-drawn rules dominate in both (Python 180 s, Rust 80 s at most) |
| 7l | `parity/gesture.py` (full, after D2's shared kit edits) | rng 51 / 51, linalg, tanh, eigh, det all identical; **2,314 identical, 98 raise in both, 4 not ported (expected), 1 known divergent (timing mass_width 30), 0 FAIL** of 2,417: `NO FAILURES` (Python 4,097 s, Rust 1,151 s) |
| 8 | `cargo test --lib synthesis_members` (native/document) | passes (again after D2): a member draws in Rust, `show: all` goes to the door, `show: measure` with `heading_rose` beside draws in Rust (one Measure layer, the frame 60 mm wider), and `meas_arcs` with `show: layer` draws in Rust |
| 9 | `parity/rssyn_gfast.py --sheets` | 144 of 174 identical with the fast mode on, 30 sealed-study cases moved (see below), 16 sheets |
| 10 | `cargo test --release --lib` (engine) | 115 passed, 0 failed, 1 ignored (again after D2) |
| 10b | `parity/gesture.py --quick` (Gesture Studies, after the shared kit edits) | rng 51 / 51, 13 identical, 1 raise in both, 1 not ported (expected), 0 FAIL. The full `gesture.py` (about an hour) was not re-run: the kit edits act only while a score plays (`kit::SynthesisKit`), and the nprandom change gives the same values |
| 11 | `cargo test --lib gesture` (native/document) | the new test passes; 2 failures there predate this branch: `unported_studies_go_to_the_door` still expects shape_atlas to go to the door (it draws in Rust since slice 5), and `builtin_studies_route` hit a debug-only u64 underflow in `nprandom::choice_noreplace`, fixed here (`j + size - pop`, same values; trap 6 in GESTURE-PORT.md) |

Python times are `generate` with every cache cleared (the executor's per-layer cache changes `cache_hits`, never a
line); Rust is one `synth::generate` call.

| group | Python | Rust | median |
|---|---|---|---|
| aware (46) | 59.2 s | 6.3 s | 9x (4.8 to 17x) |
| score (17) | 11.9 s | 1.5 s | 8x |
| pins (6) | 12.7 s | 1.1 s | 11x |
| sealed (52) | 121 s | 42.7 s | 7x (shape_atlas 52 s to 24 s, ledger_straight 16 s to 7.2 s: the exact clothoid fit) |
| listen (47) | 40.7 s | 10.0 s | 8x; writer scores 0.5 to 2.1 s in Python, 0.17 to 0.76 s in Rust |

## With the fast mode on (the app's default)

Synthesis plays on the Rust kit, so it follows `AXENGINE_GFAST` like Gesture Studies: on by default, `=0` exact.
`parity/rssyn_gfast.py --sheets` drew all 174 drawable cases both ways in Rust (the exact drawing is Python's):

- **144 identical**: every score built from parts, lines and relations (aware, listen, pins, the listen writer's 20
  scores, the place cases, every fixture but sealed-leaf_miner). Their kit voices and renderers (hand, river_zoom,
  hdist_zoom, wire, place) have no fast variant, and no relation reads anything the fast mode changes.
- **30 moved**, all of them sealed composer layers (and the fixture that holds one) of the studies Gesture Studies'
  fast mode already moves: the same hairs RESULTS-gspeed.md shows (nib, swell, union inks), **p95 0.07 to 0.12 mm, max
  0.05 to 0.39 mm**, ink length within 0.5 %, stroke counts +-13 (danced_chain, two_voices: hairs split or join).
  Same drawings, so this is Ian's already-approved fast-mode drift, now inside a sealed layer.
- Time over the 174: exact 112.6 s, fast 34.8 s (3.2x), almost all of it the sealed nib and swell studies.
- Contact sheets, one per moved family, 8 sheet seeds each (Python = the exact path on the left, Rust fast on the
  right, red square = not identical): `parity/sheets-rssyn/*.png` (16 sheets).

Recommendation: keep Synthesis on the shared `AXENGINE_GFAST` switch (no separate one); with it off, every
Synthesis drawing is Python's bit for bit.

## Registration and what the app needs

- **Where.** Not `modules::sources()`: the registry has no "not ported" answer (a score with devices would raise
  where Python draws), and the bench needs the preview's extra beside the drawing, which a registry runner does not
  return. Synthesis registers where Gesture Studies does, in `native/document/src/gesture_route.rs` (`MODULES` gains
  `synthesis`, a `draw` arm, `synthesis_preview`), with `gesture_layer.rs` sending a new layer's `complete_params` to
  the door. `AXENGINE_RSSYN=0` sends everything to the door (`synth::enabled()`).
- **What draws in Rust today.** A kept group's members (`show: layer`) whenever their score is in reach: regenerating
  a member in document mode is Rust. The bench's preview (`show: all`) still goes to the door, because
  `bench_engine::generate` drops `extra` on the Rust path, and the Synthesis column reads its rows from it.
- **The app change (not made, about ten lines in `native/app/src/bench_engine.rs`):** for `module == "synthesis"`,
  call `axibridge_document::gesture_route::synthesis_preview(params)` first; on `Ok(d)`, build the `Drawing` from
  `d.doc` with `inks` from `d.styles` (the runs, as the door branch already expands them) and `extra: Some(d.extra)`,
  engine "rust"; on `Err`, fall through to the door. Then the `show == "all"` door rule in `gesture_route::draw` can go.
  Keep as group / Replace group stay Python (`keep_synthesis`); so do Lock, Hold, Recompose and Start (writers).
- **Data.** Same as Gesture Studies: the engine reads `axibridge/sources/` (the frozen kit's library and studies)
  through `Data::locate`.

## Not done

1. (done in C2: the ccolour writer's voices and `legend`.) The Synthesis-only river voices (`river_loops`,
   `river_braid`) are reached by no writer.
2. (done in D2: every process device.) Still Python's: `mdoc_provenance` on a sealed `listen` / `arch` composer's
   hand-less lines (Rust's sealed composers keep neither the inner score nor the arch plan). Gesture Studies' own
   device layer (a Measure layer per device, `measure_device` / `measure_role`) is not wired to `devices::apply` yet
   and still goes to the door.
2a. The played log is exact where any device reads it (`at`, `s`, outcomes, steps, ids). Not carried, because no
   device or extra reads them: `catch`'s `why` and `carried_mm`, the listen relations' `note` and a few scalar
   extras (`splice_at_mm`, `scale`, `gain`, `turn_deg`, `radius_mm`, `second_pen`, `heard_pen`, `style`),
   `answer`'s stress lists and `by` (Python's info overwrites it with "space").
3. `relations_dig`, `mdoc_outcomes`: no writer uses them.
4. `complete_params` (Keep) and the executor's per-layer cache (Rust plays the whole score each time; fast enough).
5. Contact sheets: none for the exact path (nothing differs, D2 included). For the fast mode see above.

## What native/app needs for the Synthesis bench (none of it made on this branch)

1. **The preview in Rust** (`native/app/src/bench_engine.rs`, about ten lines): for `module == "synthesis"` call
   `axibridge_document::gesture_route::synthesis_preview(params)` first; on `Ok(d)` build the `Drawing` from `d.doc`,
   its `inks` from `d.styles` (the runs, expanded as the door branch already does) and `extra: Some(d.extra)`, engine
   "rust"; on `Err` fall through to the door. Then the `show == "all"` door rule in `gesture_route::draw` can go
   (native/document; left in place because the app does not read the Rust extra yet).
2. **The device notes and the Measure layer from that extra**: `extra["devices"]` (one note per device:
   `{"id", "inks", "seconds", "error"?}`), `extra["measure_layer"]` (the Measure layer's index, or null) and
   `extra["synthesis"]["frame"]` (grown by beside panels) have the door's shape exactly; the Synthesis column and the
   device rows should read them from whichever engine drew. `seconds` is Rust's own timing.
3. **The device catalogue stays Python's** (labels, shown params, the empty / slow messages: `devices.catalogue()`
   through the API). Rust has the specs (`data/syn_specs.json` "devices") but no catalogue call; if the bench must
   list devices without the door, export the labels and messages too (one more field in `export_syn_specs.py`).
4. **No per-device fallback**: a score whose `mdoc_provenance` reaches a sealed listen / arch composer's hand-less
   lines goes to the door whole, so it plays at Python's speed. Nothing to do in the app; every other device draws in
   Rust (slice D2).
5. **Still Python**: Keep / Replace group (`keep_synthesis`, `complete_params`, which pins the hands the ledgers name),
   Lock, Hold, Recompose and Start (the writers).
