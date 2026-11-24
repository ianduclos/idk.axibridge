# Porting Gesture Studies and Synthesis to Rust: survey and plan

Written 2026-11-22 on branch `native/gesture-port`. Part 1 of the brief: what the two benches
really are, what a port would take, and in what order. Every number here comes from the code
or from a run on this Mac (app venv: numpy 2.2.6 with Accelerate as BLAS/LAPACK, scipy 1.18.1,
shapely 2.1.2 on GEOS 3.13.1, Python 3.13.11), not from line counts alone. In table (c),
"ported" means the facility is in the crate since slice 1 (see "Slice 1" at the end).

## Summary

1. **True size.** The two frozen kits hold 90k lines. A port needs about **12,100 executed
   Python lines** of them: every built-in study at its defaults plus 5 random control settings
   each, 16 Sampler seeds, the 13 measuring devices and a Synthesis play of each writer. In
   whole functions that is 15,800 lines, which bounds the port from above. Synthesis adds about
   **2,700 executed lines of its own**, since its kit is otherwise the Gesture Studies kit,
   copied. Numpy code roughly doubles in Rust, as Territory and ribbon did, so the port is
   **about 30,000 lines of Rust**. On top of that comes a numerical foundation: numpy's random
   generator and reductions, parts of scipy, a Pillow line rasterizer, and small LAPACK
   problems. At Territory's pace (6,300 checked lines in one session) that is **8 to 12 agent
   sessions** for Gesture Studies with its devices, plus 2 to 3 for Synthesis's player.
   With Ian reviewing each slice, it is **several weeks** of calendar time.
2. **Most of the value.** Slices 1 to 4 port about 40 % of the code and cover the slow,
   common machinery. That is the Hand Drift engine with its regimes, the kit core, and the
   nib and regime renderers with their tempo, field and prosody modulators. Those slices make
   these studies redraw live: Hand Drift (0.24 to 3.5 s today), Danced chain (3.6 to 5.2 s),
   Two voices (2 to 9 s), Annotated page (2.6 to 3.7 s), Conversation, Chorus, Three voices
   and the swell studies. The long tail is 7,100 lines that only one study reaches; each of
   those studies can keep drawing through the door until its slice lands.
3. **Slice 1 is done and bit-identical.** It is the default study, Hand Drift, with Regimes off,
   and covers every control that is live in that setting: the four hands from the engine's set
   or the library, plateau, blend, joins, length, 1 to 8 lines, route per line, pen, frame and
   seed. All 143 drawing cases are identical to Python bit for bit, the 28 raising cases raise in
   both, and numpy's random streams match draw for draw. It is 21× faster at the median: about
   20 ms for one line, against 0.24 s. See "Slice 1" at the end.
4. **Biggest risk.** These are seeded stochastic drawings. If one value that feeds a decision
   differs in its last bit, a branch can flip, the random stream shifts, and the result is a
   different drawing, not a nearby one. Three things make that a real risk: numpy and scipy
   wheels are compiled with FMA contraction (measured on `np.interp` and cKDTree, see (c)),
   `np.linalg` goes through Apple's closed Accelerate, and the eigenvector sign of a 2×2
   `eigh` decides whether a part is turned 180°. The first measurement for each new facility
   is its bits against numpy's, before any module uses it.

## Where things stand (read this first; updated 2026-11-23 after slice 6 part 2d: all 31 studies)

| slice | state | check |
|---|---|---|
| 1. Hand Drift, Regimes off | **done**, bit-identical | `parity/gesture.py` |
| 2. Hand Drift regimes (timing, field, inks a / b+ / c / e / c+e) | **done**; bit-identical except a rare `cKDTree` tie (one known case, with a contact sheet) | `parity/gesture.py`, `parity/gesture_sheets.py` |
| 3. kit core + `hand` / `drift` / `belt` / `trail_brood` voices + `wire` / `trail_gallery` renderers (morphing_belt, leaf_miner, brood_gallery) | **done**, bit-identical (177 drawings) | `parity/gesture.py` (`--kit` for these alone) |
| 4a. the `nib` renderer (every style), Pillow's raster, the `wire` / `constant` / `timing` / `field` modulators, Mark channels (danced_chain, two_voices) | **done**, bit-identical (106 drawings) | `parity/gesture.py` (`--nib` for these alone, `--pildraw` for the raster) |
| 4b, part 1. `poly_converse` / `poly_page` arrangers with every annotation mode, the `dance` voice and `own_tempo` (conversation, annotated_page, three_voices); numpy's linear algebra through Accelerate (`accel.rs`) | **done**, bit-identical (SVD included) | `parity/gesture.py --nib`, `--linalg` |
| 4c. the prosody family: `prosody` modulator, `swell` / `swell_dots` / `restate` / `dev_beads` renderers, `dev_chorus` and the voices glue (bold_swell, swell_sentence, swell_answer, chorus) | **done**, bit-identical | `parity/gesture.py --pros` |
| 5, parts 1 and 2. `measure_pair` (every chart but drawn_by, layouts but wrap), `measure_shadow`, `measure_next` (every cut, plate, hist, page, rechain order; not drawn_by), `measure_next_rechain`, `measure_wire`, the measurement roles; numpy's `tanh`, `np.cov` + `eigh`, scipy's Ward linkage + `fcluster` (numbered_atlas, margin_chart, dance_atlas, merged_shadow, specimen_plate, river_taxonomy, dance_triptych, rechain) | **done**, bit-identical (444 cases) | `parity/gesture.py --measure`, `--tanh`, `--eigh` |
| 5, part 3a. `handover` (all six machine grammars: compass, ruler, stair, koch, lsys, codebook; every `at`) + `annotate` (every chart, `chart_tempo` included, x below / right / shadow; not `drawn_by`) (drawing_and_measure); numpy's `det` / `solve` through Accelerate, `choice(replace=False)` and list `shuffle` | **done**, bit-identical (169 cases) | `parity/gesture.py --machine`, `--det` |
| 5, part 3b. `grammar.restyle` + the clothoid fitting (`clothoid.rs`), so `drawn_by` on `measure_pair`, `measure_next` and `annotate` (ledger_straight); the `grid` arranger and the `diagram` voice (shape_atlas); scipy's `erfc`, numpy's `einsum` column sums, `A.T @ A` / `A.T @ y`, n x n `solve` | **done**, bit-identical (fits 1,002 of 1,002; studies in `--machine`) | `parity/gesture.py --machine`, `--fit` |
| 6, part 1. river_zoom (`voices_rzoom`: every schedule, free / steer, linear / step headings, the window mode; the `river_stems` library kind; a study's first `modes` choice), limb_signs and limb_signs_levitation (`revisit_glyph`, `revisit_nib`, a voices study with its own `inks`) | **done**, bit-identical (168 cases) | `parity/gesture.py --slice6` |
| 6, part 2a. found_ground (`oehlen_found` arranger: found parts pasted and cut, `negotiate` with grow / ride / ride_gap, explicit and searched covers, cut / tint / text words, late borrowing; the `oehlen_found_river` voice, the `oehlen_found_ink` renderer, the Flexoki 400 accents) | **done**, bit-identical (90 cases) | `parity/gesture.py --slice6` |
| 6, part 2b. listen (`listen` arranger: speakers, the four spliced relations, echo / calm / nest / bind, the void, weave / yield); scipy's `distance_transform_edt`, `binary_dilation(iterations=)` | **done**, bit-identical (117 cases) | `parity/gesture.py --slice6 --only listen`, `--listenf` |
| 6, part 2c. arch (ccolour's composer, the found_play core with rules and contagion, the danced traverse, the swell intruder and its duet, limb-sign flicker, the passer, `arch_ink`); scipy's cKDTree order, `eigvalsh`, `multivariate_normal`, numpy's `convolve` end windows | **done**, bit-identical (109 cases; 9 raise in both, as Python) | `parity/gesture.py --slice6 --only arch`, `--kdtree` |
| 6, part 2d. the sampler (with `poly_scatter`, `coil`, field `bands` / `radial`); river_zoom's relay mode (`hdist_zoom`, `lcorp_ink`) | **done**, bit-identical: all 31 built-in studies draw in Rust | `parity/gesture.py --slice6`, `--sampler` |
| 7 to 10 | not started | see (e) |
| 9. Synthesis play (branch native/rssyn): the executor, pins, every relation the listen / arch / ccolour writers write, the ccolour writer's voices (`gmorph`, `morph_handover`, `passage`), the device layer and the six general measuring devices | **slices A, B, C, C2, D1 done**, bit-identical; process devices (D2) next. See "Synthesis (slice 9)" at the end and RESULTS-rssyn.md | `parity/rssyn.py`, `parity/rssyn_gfast.py` |
| fast mode (branch native/gspeed) | **the default since 2026-11-23** (Ian approved the contact sheets); `AXENGINE_GFAST=0` restores the exact path. Hairs on nib / union studies (p95 <= 0.11 mm), identical elsewhere; 3 to 10x on the slow studies. See `RESULTS-gspeed.md` | `parity/gspeed_check.py` (drift limits), `parity/gspeed_sheets.py` (sheets) |

**Two paths since 2026-11-23.** Gesture Studies draw in the fast mode by default (`src/gesture/gfast.rs`,
`clothoid_fast.rs`; RESULTS-gspeed.md); everything below about bit-identity is the exact path, which
`AXENGINE_GFAST=0` selects and which every parity harness pins (`parity/common.py`). A port of a new
study ports the exact path first, as before; a fast variant is optional, lives in a `*fast*` file behind
one `gfast::on()` line, and must keep `parity/gspeed_check.py` green.

**How a fresh agent picks this up:**

1. Read this file, then PORTING.md rules 1 to 53.
2. Run `.venv/bin/python native/engine/parity/gesture.py`: about an hour under load (Python is most
   of it). It should end `NO FAILURES (1 known divergent, listed above)`; the counts are in "Slice
   6, part 2d" below. `--kit` runs the kit cases (slices 3 to 5), `--nib` the slice-4 cases (4c's included),
   `--pros` slice 4c's alone, `--measure` slice 5's alone, `--machine` slice 5 part 3's alone (slow: ledger_straight and shape_atlas take 10-40 s each in Python), `--det` the det / solve check, `--fit` the clothoid fit on its own, `--tanh` / `--eigh` the numpy checks,
   `--pildraw` the Pillow raster check, `--linalg` the Accelerate check, `--only TEXT` filters labels.
3. Continue from "What is left after slice 6" at the end (slice 7, the devices, is next in (e)).

The code is in `native/engine/src/gesture/`, one file per Python file or facility. The
headers name the Python each file ports.

## (a) The kit's real shape

### Where the code is reached from

The traces ran every built-in study through `GestureStudiesSource.generate`, as the bench does
(script: see "How the survey was measured"). Each line of a function body counts once; lines
that only run at import (`def`, decorators) do not count.

| | executed lines | lines of touched functions | file lines |
|---|---|---|---|
| everything the 31 studies, their variants and the 13 devices reach | 12,103 | 15,800 | 33,242 in 72 files |
| of which app glue (`gesture_studies.py`, `studies.py`, `engine.py`, `devices.py`, `frozen_library.py`) | ~800 | 1,136 | 2,706 |

Function lines grouped by how many of the 31 studies reach them:

| reached by | lines |
|---|---|
| 20 or more studies (core) | 1,796 |
| 6 to 19 | 1,305 |
| 2 to 5 | 4,609 |
| 1 study only | 7,089 |
| devices only | 1,653 |

**Never reached:** 4,083 lines in 11 files. None of the traced runs reaches
`_research/signs.py` (2,208), `broadnib.py` (505), `voices_handover.py` (360, which owns no
registration the studies use), `voices_gmorph.py` (358), `modulators_lcorp.py` (280),
`modulators_revisit.py` (230), `renderers_rzoom.py` (76) or `calligraphy.py` (a policy stub).
Inside reached files, roughly half the lines are research-only and also never run: learning
and fitting in `grammar.py` (2,325 lines, 314 run), `regime_field.py` (1,610, 79 run) and
`gesture_timing.py` (775, 52 run). Those are what `freeze.py` copies for import closure.

### The layers

- **The line engine (core).** `_research/grammar.py` provides `Grammar.draw`,
  `generate_tokens`, `tokens_to_points` and `_jitter`. `_research/hybrid.py` provides
  `HybridGrammar`, `merge_data` and `drift_line`. Together they make an order-2 k-NN chain over
  clothoid tokens: one `np.argpartition` per token, and best-of-8 chunk proposals scored by
  crowding through a cKDTree nearest distance. `_research/curvature.py` integrates curvature
  into points.
  - The Hand Drift study does not use these files. It runs its own older frozen copy of the
    same engine in `sources/_hand_drift/` (`grammar.py` and `hybrid.py`, frozen at research
    commit c897f28, against the kit's c712045).
  - The two copies differ in ways that change the drawing. The kit's `HybridGrammar` merges
    the parents' data with its own generator (`_mix_dict`, `_resample_list`), and the kit's
    `draw` has the kmatch, weights and dscale branches. So the shared engine has to be ported
    twice: slice 1 ports the copy in `_hand_drift/`, slice 3 the one in the kit.
- **The kit pipeline** is `kit/core.py`: Mark, Ink, Sheet, Ctx, recipe validation and fitting,
  arranger then voices then modulators then renderer, and part seeds. Every random stream other
  than a voice's own is `np.random.default_rng([crc32(seed), crc32(stage), crc32(module),
  *tags])`. The `hand` and `drift` voices use `np.random.default_rng(part seed)`.
- **Hands, tempos and trails** come from the content-addressed library:
  `library/<kind>/<id>/<hash12>/`, with `entry.json`, `tables.npz` and `sheet.json.gz` for a
  hand. The Hand Drift engine also has its own 8 hands and 6 tempos in `_hand_drift/hands/`
  (npz files of integers scaled by 10^7). Library decoding is `kit/library.py`:
  `decode_hand_json`, `_unpack`, `_derive_trans`, `decode_tempo`, and the policy gate `check`.
- **The rest is per study.** Arrangers are listen, arch, ccolour, contagion, oehlen_found,
  found_play and rules; they hold 5,700 lines and each is reached by one or two studies. The
  measure family is `measure_next`, `measure_pairs` and `voices_machine_diagram`. Renderers
  are nib/regime (`_research/regime.py` and `penrender.py`), swell, trails and beads. Voices
  include machine, corpus/dance, rzoom, revisit, accrue and belt.

### Call graph: study → kit files (executed lines, defaults plus 5 random settings)

| study | Python s (first / warm) | arranger · voices · modulators · renderer | kit files beyond the core (executed lines) |
|---|---|---|---|
| hand_drift | 0.35 / 0.24 (8 lines 1.8; timing 1.8; field 1.4) | own engine | `_hand_drift/` grammar 171, hybrid 110, regime 239, penrender 209, prosody 53, hands 50; `hand_drift.py` 101 |
| leaf_miner | 0.15 / 0.21 | single · hand · trail_gallery | voices_trails 119, dev_beads 29 |
| morphing_belt | 0.17 / 0.16 | single · belt · wire | voices_belt 28 |
| brood_gallery | 0.38 / 0.34 | single · trail_brood | voices_trails |
| bold_swell, swell_sentence, swell_answer | 0.11–0.16 | single/dev_chorus · hand/drift_tokens · prosody · swell/wire | swell_ink 405, prosody_modulators 124, prosody_voices |
| danced_chain | 3.6 / 5.2 | single · drift · timing · nib | `_research/regime` 317, `penrender` 229 (Pillow raster), gesture_timing, modulators_base, renderers_base |
| two_voices | 9.1 / 2.2 | single · drift+hand · constant, field, wire · nib, wire | + regime_field (gaussian_filter, map_coordinates) |
| three_voices | 0.65 / 0.63 | single · dance+hand · own_tempo · nib, wire | voices_corpus 97 |
| conversation, annotated_page | 1.6 / 1.2; 3.7 / 2.6 | poly_converse / poly_page · hand, drift · timing · nib | poly_sheets 351, poly_converse 142 |
| chorus | 0.81 / 0.68 | dev_chorus · drift_tokens, hand · prosody · nib, restate, dev_beads | dev_chorus, dev_beads, prosody_renderers |
| merged_shadow | 0.93 / 0.79 | single · drift · measure_shadow | measure_pairs |
| drawing_and_measure, numbered_atlas, margin_chart, dance_atlas, specimen_plate, rechain, river_taxonomy, dance_triptych | 0.02–0.31 | single · drift/hand/dance · measure_pair / measure_next / annotate | measure_next 710, measure_pairs 149, voices_machine_diagram 247 |
| ledger_straight | 13.2 / 4.7 | single · hand · measure_pair (machine-drawn ledger) | + voices_machine 309, `_research/clothoid` 646 (clothoid FITTING: solve, svd, det) |
| shape_atlas | 44 / 31 | grid · diagram ×2 | clothoid fitting 1,087 function lines, voices_machine_diagram |

Profiles (cProfile, one warm run):

- **Shape atlas and Ledger straight.** They spend 95 % of their time (37 of 39 s, 6.2 of 6.5 s)
  drawing their charts by hand. The path is `voices_machine_diagram.hand_drawn` →
  `grammar.restyle` → `clothoid.fit_stroke` → `_greedy`, a greedy knot search that compares the
  squared error of one `np.linalg.solve` per candidate move, so LAPACK sits inside a decision
  loop.
- **Two voices and Danced chain.** Their time is the nib renderer: `regime.render`,
  `penrender.chain` (about 950,000 `linalg.norm` calls on 2-vectors in Danced chain),
  `_coverage_mask` (Pillow lines and ellipses), `_fill_paths` and `_densify`.
- **Hand Drift.** Its 0.24 s is the drift line itself: about 1,800 `draw` calls, each with an
  `argpartition`, plus small numpy calls.
| listen | 0.70 / 0.62 | listen · 11 hands | arrangers_listen 706 (distance_transform_edt, binary_dilation, eigh) |
| arch | 2.1 / 0.9 | arch / ccolour · 12 hands | arrangers_arch 494, ccolour 433, contagion 328 (multivariate_normal) |
| found_ground | 0.44 / 0.29 | oehlen_found · hand, oehlen_found_river | arrangers_oehlen_found 419, found_play 259, rules 258 |
| river_zoom (river / relay) | 0.035 | single · river_zoom | voices_rzoom 217 |
| limb_signs, limb_signs_levitation | 1.1 / 0.8 | single · revisit_glyph | voices_revisit, renderers_revisit |
| sampler | 0.7 / 2.3 | samples a whole recipe (machine, chart, dance, drift voices; every renderer) | 3,261 executed lines over 30 files in 16 seeds; its sample space is the union of the above |

The times are single-process, one study at a time, default values; "warm" is the best of the
next two seeds. The machine was shared, with load around 3.

**Measuring devices.** Each device adds 290 to 520 executed lines of its own on top of its
study. Everything they share is `kit/_devices.py`, the app side `devices.py`, and
`devices_meas_read.py` for the seven process devices.

| device | own executed lines | Python s on its fixture study |
|---|---|---|
| heading_rose, scale_ruler, survey_marks, density_isoline | 289–381 | 0.001–0.06 |
| arc_ticks, misfit_grid | 358, 404 | 0.07, **3.3** |
| meas_air, meas_arcs, meas_inventory, meas_roll, meas_turning, meas_stations | 428–521 | 0.006–0.03 |
| meas_ledger | 446 | **3.8** (rules drawn by a hand) |

Their numerics: `gaussian_filter`, `map_coordinates`, `meshgrid`, Pillow `resize`, `eigh` of a
2×2 covariance, `np.round`, `ufunc.at`.

### Bugs found by the random-settings runs (Python, not part of the port)

1. **Arch study.** With `{'arranger.density': 0.195, 'arranger.pens': 2, 'arranger.mode':
   'auto', 'arranger.duet': 0.49, 'seed': 1818698728}` it raises `unknown voice 'river_loops'`.
   The ccolour arranger in the gesture kit (`kit/arrangers_ccolour.py:405`) names a voice that
   only the Synthesis kit registers (`_synthesis/kit/voices_rivers.py`).
2. **Synthesis, `writer:arch`.** At seeds 11 and 3333 it raises `unknown voice 'mutual'`, in
   the Synthesis kit's ccolour arranger (`_synthesis/kit/arrangers_ccolour.py:205/403`).

Both are reported here only; the frozen kits are not edited.

## (b) Synthesis against the Gesture Studies kit

Diffing `_synthesis/kit/` against `_gesture_studies/kit/` with the two FROZEN header lines
removed:

| | files | lines |
|---|---|---|
| identical to the Gesture Studies kit | 53 | 31,570 |
| near-identical: `core.py` (a `Param.when` field: advice only, nothing drawn depends on it), `library.py` (`ROOT` points at Gesture Studies' library) | 2 | 1,547 |
| Synthesis only | 37 | 21,818 |

What really belongs to Synthesis, out of the 21,818 lines:

- **The executor and relations: about 2,100 executed lines in a play.** These are `_synth.py`
  (572), `relations_ccolour` (742), `relations_aware` (294), `relations_aware_more` (157),
  `_relations` (103) and the app's `engine.py` and `synthesis.py` (230).
- **The writers, run only on compose and recompose: about 850 lines.** These are
  `writers_listen` (417), `writers_ccolour` (333), `_writers` (96) and `relations_listen`
  (489, used by the listen writer's own plays).
- **Never executed: about 13,000 lines,** although they are imported. The copied research
  modules `grammar_v3/v4/v6_frozen`, `extract*`, `tremor`, `topology`, `lognormal`, `panel`,
  `restyle`, `subpixel`, `earth_lines` and `medium` do not run in any traced play or compose.
  Neither do the round-16 process-document devices (`devices_mdoc_*`, 1,700 lines), because no
  writer turns them on by default.

**Consequence.** One Rust kit serves both benches: Synthesis is the same kit with a score
executor on top. What has to redraw as dials move is the **play**, the executor and its
relations. Writers run on a click (compose, recompose), so they can stay in Python behind the
door for a long time. Synthesis play times today:

| play | Python s |
|---|---|
| ccolour writer | 2.4–7.3 |
| arch writer, seed 222 | 1.8 |
| a sealed `danced_chain` | 5.1 |
| a sealed `listen` | 0.94 |
| a sealed `leaf_miner` | 0.29 |

Compose for the listen writer takes 1.1 to 1.7 s, and that includes a play.

## (c) numpy, scipy, shapely and Pillow facilities

These are the facilities the reached code calls, recorded at each call site. "In crate" means
`native/engine` already has it. Measured facts are marked **(measured)**; each was checked
against the installed wheels on 50,000 to 300,000 inputs.

### Random numbers (every study)

| facility | status | notes |
|---|---|---|
| `np.random.default_rng(int or [ints])`: SeedSequence (entropy as uint32 words, the hash-mix pool of 4) → PCG64 (`generate_state(4, uint64)`, 128-bit LCG, XSL-RR) | ported (`src/gesture/nprandom.rs`) | integer-exact |
| `Generator.random` (`(next64 >> 11) * 2^-53`), `uniform(lo, hi[, n])` | ported | **(measured)** `uniform` is `fma(hi - lo, u, lo)`: the plain form differed in the last bit on most streams |
| `Generator.integers(n)` | ported | Lemire's bounded method on **32-bit** draws when the range < 2^32: PCG64's `next_uint32` keeps the high half of a 64-bit draw for the next call, so `integers` and `random` interleave through that buffer |
| `Generator.choice(k, p=w)` | ported | one `random()` then `cdf.searchsorted(u, 'right')` on `cumsum(p) / cdf[-1]`; without `p`, `integers` |
| `Generator.normal(loc, scale)` | ported | `fma(scale, z, loc)` **(measured)**; z is the 256-region ziggurat. Its `ki/wi/fi` tables are **read out of the installed `_generator` binary** (`parity/export_ziggurat.py` → `data/ziggurat.bin`) and checked against draws. The tails use libm `log1p`/`exp`. One draw is consumed even when `scale == 0` |
| `permutation`, `shuffle` | ported (`permutation`) | Fisher–Yates from the end, each index by `random_interval` (masked rejection on 32-bit draws) |
| `standard_normal`, `lognormal` (exp of normal), `gamma` (Marsaglia–Tsang) | easy | one call site each |
| `multivariate_normal` | **hard** | default method `svd` goes through LAPACK; a single call site (arrangers_contagion) |
| CRC-32 string tags (`zlib.crc32`) | easy | 20 lines |

### Reductions and array maths

| facility | status | notes |
|---|---|---|
| `np.sum`, `.sum()`, `np.mean` on float64 | ported | **(measured)** pairwise: n < 8 is a left fold from -0.0; up to 128 uses 8 accumulators combined ((r0+r1)+(r2+r3))+((r4+r5)+(r6+r7)) plus the tail; above that, split at n/2 rounded to 8; chunks of 8,192 added left to right. `sum(axis=1)` of an (N, 3) or (N, 8) array is the same per row (0 mismatches of 100,000 rows). A left fold or `a0 + pairwise(rest)` disagrees on 30–60 % of rows |
| `np.cumsum`, `np.diff`, `np.linspace` | ported | `linspace` is `i * step + start` with the last value set to `stop` (measured on 400 sizes) |
| `np.interp` | ported | **(measured)** `fma(slope, x - xp[j], fp[j])`: the wheel's C is FMA-contracted (0 mismatches as fma, 63,131 of 200,000 as plain `a*b+c`). Rust uses `mul_add` |
| `np.argpartition` | ported | **(measured)** numpy's generic introselect (median of 3, median of medians of 5, unguarded partition, `dumb_select` for small kth). Not SIMD on arm64: the Python transcription reproduced the full index order on 1,230 arrays with ties. The ORDER of the first k matters (`near[rng.integers(k)]`) |
| `np.argsort(kind="stable")`, `np.lexsort`, `np.unique`, `np.sort` (values only) | easy | stable everywhere except one call: `arrangers_listen.py:409`, a default (quicksort) `argsort` whose tie order would need measuring |
| `np.percentile`, `median`, `quantile` (linear) | percentile, median ported | **(measured)** linear: virtual index `(n - 1) * q`, `_lerp` (`a + d * g`, or `b - d * (1 - g)` when g >= 0.5), no fma; median of an even count = pairwise sum of the middle two / 2 |
| `np.gradient`, `np.unwrap`, `np.convolve` (short kernels), `np.round` (ties to even, then `* 10^d` scaling) | gradient, unwrap, round ported | `np.mod` is Python's `%`; mean / std of a strided view = a contiguous copy, pairwise (**measured**); convolve not yet |
| element-wise `sin cos exp log log2 sqrt arctan arctan2 arcsinh hypot` | in crate (libm) | **(measured)** numpy forwards to libm on this Mac: 0 mismatches of 300,000 each. Rust's own `asinh` is NOT libm's: call libm |
| `(n, 2) @ (2, 2)` (a rotation, `voices_trails._rot`) | ported (`kitmods::rot`) | **(measured, slice 3)** Accelerate's dgemm: every row `fma(b, R[1][j], a * R[0][j])`, except the last row of an odd n below 1600, which is plain `a * R[0][j] + b * R[1][j]` (1599 plain, 1601 fused); one row `(1, 2) @ (2, 2)` is plain. 0 of 3M values differ with this rule. Other shapes are unmeasured: measure before reusing it |
| `array ** e` (Python float e) | ported (`kitmods::np_pow`) | **(measured, slice 3)** numpy's fast scalar powers: `** 2.0` is `x * x`, `** 0.5` is `sqrt` (both differ from libm `pow` on ~0.13 %), `** 1.0` a copy, anything else libm `pow` |
| `np.tanh` | ported (`npmath::np_tanh`, slice 5) | **(measured)** numpy's own SIMD tanh (differs from libm on 51,116 of 300,000), reproduced from the wheel's own table: 0 of 450,013 differ |
| `np.linalg.norm(v)` of a 2-vector, `x.dot(x)` | ported | **(measured)** `sqrt(a*a + b*b)` (no FMA, 0 of 50,000); with `axis=1` the same |
| `np.dot`, `np.cov`, `np.outer`, `np.einsum` | `np.cov` ported (`accel::cov2`, slice 5) | `cov` is `cblas_dsyrk` (a matrix times its own transpose), 1,500 of 1,500 identical |
| `np.linalg.eigh` / `eigvalsh` (2×2 covariance), `svd` (N×2), `solve`, `det` (small) | `svd` ported (`accel.rs`, bit-identical by calling Accelerate itself, slice 4b); `eigh` of a 2 x 2 (`accel::eigh2`, `dsyevd`, slice 5, 1,500 of 1,500); `solve` and `det` the same way, still to be measured | Accelerate's LAPACK is closed, but callable: see slice 4b trap 1. Before that finding: 2×2 cases can use closed forms only if LAPACK's **eigenvector sign** and bits can be matched; otherwise these stay within tolerance and risk branch flips. 9 call sites in 8 files |

### scipy

| facility | status | notes |
|---|---|---|
| `cKDTree.query(k=1)` distances | ported for the crowding test (exact, on a grid) | **(measured)** the wheel computes `sqrt(fma(dy, dy, dx*dx))`: 0 mismatches as fma, 1,610 of 20,000 as plain. Any exact nearest search gives the same minimum |
| `cKDTree.query(k=64)` order, `query_ball_point` (result order) | k-NN ported (exact k-d tree, `regime::Knn`); **tie order not** | **(measured, slice 2)** on an exact distance tie cKDTree returns the point its tree reaches first (seen: the higher of two indices), the port the lower index; reproducing it needs cKDTree's sliding-midpoint build and traversal (scipy's C++). Found once in 70 regime cases: `penrender.chain` |
| `ndimage.gaussian_filter1d` (41 runs), `gaussian_filter` | ported (`gesture::scipy`) | **(measured, disassembled)** `NI_Correlate1D`'s symmetric loop: `centre * w0`, then taps outside-in, FMA-fused; from half-width 10 on the loop is vectorised: blocks of 8 taps multiplied unfused and added in order, the remainder fused (0 mismatches in nearest / wrap / reflect, σ 0.7 to 20). 2-D = axis 0 then axis 1 |
| `ndimage.map_coordinates` | `order=1, mode=nearest` ported | **(measured)** floor/fraction of the unclamped coordinate, indices clamped, `(v * wy) * wx` summed in C order, unfused. `order=3` (prefilter + cubic) not yet |
| `binary_erosion`, `binary_dilation`, `distance_transform_edt`, `maximum_filter1d` | erosion / dilation ported (disc structures, border 0) | exact boolean maths; EDT and `maximum_filter1d` not yet |
| `signal.find_peaks` | medium | plateaus and prominence rules |
| `cluster.hierarchy.linkage` / `fcluster` | ward + maxclust ported (`kitnext`, slice 5) | **(measured)** pdist plain, the Ward update fused one way (PORTING rule 45); 0 of 300 / 0 of 6,400 differ |

### Geometry and raster

| facility | status | notes |
|---|---|---|
| shapely `simplify` (DP), `buffer`, `union_all`, `difference`, `intersection`, `intersects`, `contains` (prepared), `project`, `distance`, `convex_hull`, points, lines, polygons | in crate (`geom::poly`, GEOS 3.13.1 = the wheel's) | `convex_hull` added in slice 2; `contains_xy` not yet |
| Pillow `ImageDraw.line(width)` / `ellipse` (penrender's pen-lift coverage mask), `Image.resize` | **medium** | integer rasterizer: exact if ported from Pillow's C (`draw.c`), as the image foundation did for resampling |

## (d) Where bit-identity is realistic

The drawings are seeded and stochastic. If one random draw is added or dropped, every later draw
shifts, and from then on the line is a different line, not a slightly moved one. Bits matter in
three ways:

1. **Every random stream must match draw for draw.** Rust has to consume the same stream, in the
   same order, with the same method. That includes conditional draws (`rng.random() < p_follow`
   draws only when there is a previous record), multiple draws inside one expression (Python
   evaluates left to right), the 32-bit buffer of `integers`, and `normal`'s ziggurat, whose
   rejection loop consumes a varying number of 64-bit draws.
2. **Every value that feeds a decision must match bit for bit.** Decisions are comparisons,
   `argpartition` and `argmin`, sort keys, `int()`, `floor` and thresholds. One value one ulp
   off can flip a branch and shift the stream, as above. Territory measured it: a 1-ulp change
   in 5 % of transcendental calls changed a dense sheet's stroke count from 803 to 768.
3. Values that only move ink continuously, such as a final rotation or a fitted scale, may
   differ in the last bits and still pass "same strokes within 0.05 mm".

So the target is: **bit-identical wherever every facility on the path can be matched; within
0.05 mm with the same strokes otherwise; and a facility is never shipped as "close" unless its
measured error cannot reach a decision.**

| path | expected |
|---|---|
| slice 1 (Hand Drift, regimes off) and slice 3 (kit core, hand/drift/belt voices, wire and trail renderers) | **bit-identical**: random streams, pairwise sums, interp with fma, introselect, libm and GEOS are all reproducible. Slice 1 measured: bit-identical |
| nib / regime renderers (slices 2 and 4) | bit-identical is realistic, provided Pillow's rasterizer, `gaussian_filter1d` and the KD attribution query are ported operation by operation |
| anything through `eigh`, `svd`, `solve`, `det`, `cov` or `multivariate_normal` (arch, listen, measure_next, oehlen_found, voices_machine, clothoid fitting, devices_measg2) | **within 0.05 mm at best**. Accelerate's LAPACK and BLAS bits are not reproducible from source. Where they feed a decision (an eigenvector's sign, a `det < 1e-6` test, a fitted break), a flip is possible; the parity runs would show it as different stroke counts |
| `np.tanh` (one site), the default `argsort` (one site) | measure first; reproducible if numpy's algorithm is reproduced |

### Ian's ruling on divergences (2026-11-22)

Ian: "in the end if they are different drawings but following the same principles and
aesthetics i could be able to compromise, lets see."

So every slice still aims at bit-identity, or the same strokes within 0.05 mm, wherever that
comes cheaply, because parity is the only automatic proof that a port is right. But no session
goes into a last-bit hunt (FMA contraction, Accelerate's LAPACK in a decision loop). When a
divergence turns out to be a last-bit branch flip, and tracing it would take more than about an
hour, do this:

1. Stop tracing.
2. Record exactly where and why the streams part.
3. Verify the port up to that point: identical until the flip, with every intermediate quantity
   equal before it.
4. Produce evidence Ian can judge by eye, for that study:
   - a contact sheet of the same 8 seeds drawn by Python and by Rust side by side (PNG, thin
     black lines on the paper colour, same framing);
   - over 50 seeds, statistics that should agree in distribution: stroke count, total ink
     length, bounding box, a curvature histogram.

The sheets go under `parity/gesture-sheets/`, which is git-ignored if they are large.

Slice 1 needed none of this, because it is bit-identical.

## (e) Port order: slices that each end usable and checked

Each slice ends with a parity run against Python, `cargo test` and `parity.py` green, and a
commit. Sizes are executed Python lines new to the slice (Rust is about 2 to 2.5 lines per
line).

| # | slice | Python lines new | parity check | what the bench gains |
|---|---|---|---|---|
| 1 | **Hand Drift study, Regimes off.** The `_hand_drift` engine (grammar, hybrid, the hand files), library hands, `studies.resolve` for the hand_drift engine, simplify, fit-inside, and the numpy foundation (RNG, reductions, interp, introselect, nearest distance, npz/json.gz reader) | ~600 + foundation | `parity/gesture.py`: every case through `GestureStudiesSource().generate` vs Rust, raw bits | the default study redraws in milliseconds once the app calls `gesture::generate` (a native/app change, not in this branch) |
| 2 | **Hand Drift regimes** (timing, field, the five ink styles): `_hand_drift/regime.py`, `penrender.py`, `prosody.py`, `gaussian_filter1d`, binary morphology, the KD attribution query (`k=64`), convex hull, buffers and unions | ~400 + scipy pieces | same script, the regime controls added; then register `hand_drift` in the registry (now complete), so `parity.py` covers the standalone generator too | Hand Drift complete: its slowest settings (1.4 to 3.5 s) go live |
| 3 | **The kit core + simple studies:** `kit/core.py` (Mark/Ink/Sheet/Ctx, validate, fit, CRC-32 seeds), the kit's own grammar and hybrid copy, library tempos and trails, `hand`, `drift`, `belt` voices, `single` arranger, `wire` and `trail_gallery` renderers, `voices_trails`, `dev_beads` | ~760 | the same script on morphing_belt, leaf_miner and brood_gallery with their control grids | first kit studies live; the base every other kit slice builds on |
| 4 | **Nib and regime renderers and their modulators:** `_research/regime.py`, `penrender.py` (Pillow line/ellipse rasterizer), `gesture_timing`, `regime_field` (gaussian_filter, map_coordinates), `modulators_base`, prosody voices, modulators and renderers, `swell_ink`, `poly_sheets`, `poly_converse`, `dev_chorus`, `voices_corpus` | ~2,350 | danced_chain, two_voices, three_voices, annotated_page, conversation, chorus, the swell trio and merged_shadow, each with a control grid | **the slow, common studies go live** (the 2 to 9 s ones) |
| 5 | **The measure family:** `measure_pairs`, `measure_next` (linkage, fcluster, eigh), `voices_machine_diagram`, `voices_machine`, the clothoid fitting for ledger_straight and shape_atlas (solve, svd, det) | ~2,150 | specimen_plate, numbered_atlas, dance_atlas, margin_chart, rechain, river_taxonomy, dance_triptych, drawing_and_measure, ledger_straight; **within tolerance** where LAPACK feeds them | measured studies live, ledger_straight (4.7 to 13 s) and shape_atlas (31 to 44 s) above all |
| 6 | **The remaining arrangers and voices:** listen (EDT, dilation), arch, ccolour, contagion (multivariate_normal), oehlen_found, found_play, rules, rzoom with its relay mode, revisit, accrue, and the sampler's sample space | ~4,000 | every remaining study, each with a grid; the sampler over 50 seeds | all 31 built-in studies in Rust |
| 7 | **Measuring devices:** `_devices.py`, `devices.py` (`check_specs`, `apply`, `grown_frame`), `devices_measg1/2`, `meas_read` and the seven process devices | ~1,000 | each device on its fixture study (`tests/fixtures/gesture_studies/devices/`) and on two more | Measure on and off, live |
| 8 | **Voices, chorus and measure roles:** `engine.render_voices_styled`, `render_measured`, `role_of`, `split_roles`, the `voice` / `show` / `measure_device` / `measure_role` params, and preview styles | ~300 (app glue) | every combination for chorus, swell_answer, and the role-splitting studies | keep as group and per-voice layers drawn in Rust |
| 9 | **Synthesis play:** `_synth.py` (score validation, the play loop, pins and locks), relations (`_relations`, ccolour, aware, aware_more), `engine.layer_paths`, `clip_to_frame`, `played_summary`, `show` modes. Writers stay in Python | ~2,100 | plays of saved and fixture scores (`tests/fixtures/synthesis/`), sealed studies, locked and pinned layers | Synthesis dials and locks redraw live |
| 10 | (optional) writers and recompose; the process-document devices | ~2,500 | compose outputs equal | compose without Python |

**Most of the value for the least work: slices 1 to 4**, about 4,100 executed lines (≈ 10,000
lines of Rust plus the foundation). They cover the machinery 20 of the 31 studies share and the
studies that are slow today, except ledger_straight and shape_atlas, which need slice 5's
clothoid fitting.

## (f) Controls and the frozen library come across as data

Nothing is re-encoded. The Rust side reads the same files the Python side reads, at run time.

- **The study and its values come in the params.** The bench sends `{study, values, library?,
  pins?}`, the whole study snapshot included, exactly the `gesture_studies` source params. Rust
  reproduces `studies.resolve`: the mode, the defaults, each control's `path` or `paths`
  written in, coercion and bounds. A kept layer therefore never depends on a built-in study file.
- **The frozen library** (`axibridge/sources/_gesture_studies/library/`) is read in place:
  - `index.json` (current, withdrawn) and `snapshots/<id>.json`; an id resolves through the
    pins first, then the snapshot (`FrozenLibrary.hash_of`);
  - `<kind>/<id>/<hash12>/entry.json` for the policy gate (`Library.check`: generative,
    measure-only with `generative_items`, the corpus rule);
  - `tables.npz` (a zip of `.npy` files, deflated) and `sheet.json.gz`.

  The Rust reader is about 150 lines over `miniz_oxide`, which is already in the lock file
  through `png`, so the new direct dependency downloads nothing. A kept layer's pins choose the
  hash folder, so a refreeze never changes it, exactly as in Python.
- **The Hand Drift engine's own data** (`_hand_drift/hands/*.npz`, `hands.json`,
  `timing.npz`) is read the same way.
- **The kit's module parameter specs** (defaults filled in by `kit.validate`) live in Python
  code, not data. `parity/export_kit_specs.py` (slice 3) writes `kit.describe()` for every
  registered module (69 of them) to `data/kit_specs.json`, which the engine compiles in
  (`include_str!`). `parity/gesture.py` runs its `--check` first and fails if the committed copy
  has drifted from the frozen kit, so a refreeze cannot silently diverge from Rust: re-run the
  export and commit it.
- **Where the data lives.** The engine is given the axibridge source root:
  `gesture::Data::open(root)`, found from `AXENGINE_GESTURE_ROOT` or from the crate's own
  location (`native/engine/../../axibridge/sources`). The app will need to ship or point at
  the same folder. That is a packaging decision for native/app, flagged rather than settled.

**Integration (slice 1's choice).** `gesture::generate(params) -> Result<Outcome, String>`
returns `Outcome::Drawn(PathDocument)` or `Outcome::NotPorted(reason)`, so a caller can fall
back to the door, the way `compose` returns `Unsupported`.

It is deliberately **not** in the generic registry (`modules::sources()`) yet, for two reasons:

- The registry has no "not ported" answer: a partly ported `gesture_studies` would raise where
  Python draws.
- `parity.py` checks every module `axengine list` prints on its whole schema grid and the stored
  layers of real projects, so the 7 stored layers of other studies would fail it.

`hand_drift` joins the registry when slice 2 completes it, and `gesture_studies` when every
study is ported (slice 6). Until then the checking is `parity/gesture.py`, the way Territory
is checked by `parity/territory.py`.

## (g) Risks and unknowns, ranked

| # | risk | what I would measure first |
|---|---|---|
| 1 | **Branch flips from last-bit differences** shift the random stream and change the drawing | Measure every new facility's bits against numpy's on 10^5 inputs before porting a module on it (as done in (c)). Every parity case compares stroke and point counts first, so a flip shows as a structure failure, never as a small distance |
| 2 | **FMA contraction in numpy and scipy wheels** (seen in `np.interp` and cKDTree) | For each C routine (correlate1d, map_coordinates, percentile's lerp, convolve), test plain against fused on random data, as done for interp |
| 3 | **Accelerate LAPACK and BLAS**: `eigh` sign and bits, `svd`, `solve`, `det`, `cov`'s dgemm. Worst case: the clothoid fitting behind Shape atlas and Ledger straight, whose greedy search branches on residuals of `np.linalg.solve` | 2×2 `eigh` against a closed form plus a sign rule on 10^5 random covariances. If the signs always match and the bits are off by at most a few ulps, accept within-tolerance and measure flips on the real studies |
| 4 | **Pillow's line and ellipse rasterizer** (pen-lift coverage in the kit's penrender) | port `draw.c` for wide lines and ellipses and compare masks pixel for pixel on 10^4 random strokes |
| 5 | **Size**: 30,000 lines is a long port, and the frozen kits move on every refreeze | port against a frozen commit. Re-run parity after each refreeze: the new fixtures show what moved. Port by slice so the bench gains at every step |
| 6 | **Library data access from the app** (where the frozen folder lives once the app is packaged) | decide with native/app; the engine takes a root path, so either way works |
| 7 | **The Pi**: libm differs there (PORTING rule 13) | parity re-run on the Pi before trusting it there; the app runs on the Mac, so this is low |
| 8 | **Timing**: Python's cost is numpy calls on small arrays (e.g. 948,000 `linalg.norm` calls in danced_chain's pen-lift chaining), so Rust's gain will be large but uneven; GEOS-bound pieces stay 1 to 5× | profile each slice's Rust; the target is Territory's, under 100 ms for a redraw |

## How the survey was measured

These scripts are scratch, not part of the repo; they are described here so the numbers can be
reproduced.

- **Tracing.** Each run is a fresh process with `sys.monitoring` LINE and CALL events. LINE
  events cover the five app files and the kits; CALL events record, at each call site, the
  callee's qualified name when it belongs to numpy, scipy, shapely, Pillow or math. Each run
  calls `GestureStudiesSource().generate(GestureStudiesParams(...))`.
- **The runs:**
  - each built-in study at its defaults, plus 5 random control settings (random values
    within each control's bounds, choices and library ids; modes included);
  - 16 Sampler seeds;
  - each device on its fixture study;
  - `synthesis_api.start` for each writer (3 seeds each, compose and play traced separately),
    and three sealed studies.
- **Line counts.** Only lines inside function bodies count. "Function lines" are the spans of
  functions with at least one executed body line.
- **Times.** One process, studies run in sequence, caches cleared before each run.

## Slice 1: the Hand Drift study, Regimes off (done 2026-11-22)

### What was built

All new files under `native/engine/` except two lines in `src/lib.rs` and one dependency.
Nothing in `axibridge/`, `native/app` or `native/document` changed.

| file | what it ports | lines |
|---|---|---|
| `src/gesture/nprandom.rs` | numpy's `default_rng`: `SeedSequence` (`hashmix`, `mix`, `generate_state`), PCG64 with its 32-bit buffer, `random`, `uniform`, `integers` (Lemire, 32- and 64-bit), `choice(p=)`, `normal` (ziggurat, numpy's tables), `permutation` | 360 |
| `src/gesture/npmath.rs` | `np.sum` / `mean` (pairwise, 8,192-element chunks), `cumsum`, `linspace`, `interp` (fma), `argpartition` (numpy's introselect, value and index moved together), libm `asinh` and `hypot` | 360 |
| `src/gesture/npz.rs` | `.npz` (zip and zip64, stored or deflated; `.npy` v1–3, little-endian ints, floats and bools) and `.json.gz`, read in place; a per-process memo for files that never change under the app | 245 |
| `src/gesture/library.rs` | `FrozenLibrary` (snapshot, pins, `hash_of`, `entry`, the policy gate with the corpus rule, `library_ids`); the engine's own hands (`hands._grammar_from_arrays`); library hands (`engine._hd_grammar`: `decode_hand_json`, `_derive_trans`, the training strokes' token pools) | 330 |
| `src/gesture/study.rs` | `studies.py` for the `hand_drift` engine: the Study and Control shapes, `hand_drift_spec`, `_check_control`, `coerce`, `when` conditions, `check_study`, `resolve`, `validate_recipe` (`HandDriftParams` through `params.rs`'s Pydantic rules) | 640 |
| `src/gesture/handdrift.rs` | `_hand_drift/grammar.py` (`_feat`, `_ctx`, the pools, `draw`, `_jitter`, `_continuity`, `generate_tokens`, `integrate_kappa`, `tokens_to_points`, `_nearest`), `hybrid.py` (`HybridGrammar`, `interp_params`, `route_weights`, `drift_line`), `hand_drift.py` (`line_routes`, `_grid`, `drift_centrelines`, `_simplified`, `_fit_inside`) | 830 |
| `src/gesture/mod.rs` | `gesture::generate(params, data) -> Outcome::{Drawn, NotPorted}`: `GestureStudiesParams` validated in Python's order, `GestureStudiesSource._generate` for engine `hand_drift` (layer, frame, source tag, measure roles) | 230 |
| `src/bin/gesture-run.rs` | the cases runner for the parity script, plus `--rng` streams | 100 |
| `parity/gesture.py` | the check (below) | 400 |
| `parity/export_ziggurat.py`, `data/ziggurat.bin` | numpy's ziggurat tables read out of the installed `_generator` binary (6,144 bytes) | 70 |

The new dependency is `miniz_oxide` 0.9, for inflate. It was already in the lock file through
`png`'s `flate2`, so nothing was downloaded. PORTING.md gained the layout row, the commands,
exactness rules 35 and 36, and the RNG inventory row.

### Checks run

| # | command | result |
|---|---|---|
| 1 | `.venv/bin/python native/engine/parity/gesture.py --rng` | 51 of 51 numpy streams identical: 341,600 values, including a 300,000-draw normal stream and `normal` with `loc != 0` |
| 2 | `.venv/bin/python native/engine/parity/gesture.py` | **143 drawings identical bit for bit, 28 raise in both, 3 not ported as expected, 0 FAIL, of 174 cases**. Python 60.9 s, Rust 2.56 s |
| 3 | `cargo test --release` (native/engine) | 75 passed, 1 ignored (the V8 comparison, as before) |
| 4 | `.venv/bin/python native/engine/parity/parity.py` | `ALL BIT-IDENTICAL`, exit 0 (every ported module as before; `gesture` is not registered, so it adds nothing there) |

The 174 cases:

- The defaults, and no study given (the default study).
- 8 seeds, including 0 and 2^31 − 1.
- plateau, length, pen, width and height at their bounds and in between.
- Both blends × both joins.
- 1 to 8 lines.
- Every route per line × 1, 3 and 5 lines.
- Each engine hand as hand 1.
- **Each of the 44 library hands** (decoded from the frozen library).
- Four hands.
- Ints given for floats, and floats for ints.
- 30 random settings over every control.
- Library state:
  - the current snapshot given by id;
  - the three older snapshots, each with a hand only it holds;
  - a pinned hand;
  - `measure_role` drawing, and chart (empty);
  - `sampled` ignored.
- A fork with another recipe and fewer controls, and a fork with a two-path control.
- 28 raising cases:
  - out-of-range, mistyped and unknown values;
  - unknown hands, `hand_1 = none`;
  - voice, show and measure_device on a non-voices, non-device study;
  - bad and missing snapshots, a pin to a missing hash, a bad measure role, too many values,
    an extra param;
  - a control wider than its param, duplicate control keys, a recipe out of range, a control
    on no param.
- 3 not-ported cases: Regimes timing, Regimes field, and devices. Rust must answer
  `NotPorted` for these and never draw.

### Speed

All times are on this Mac, which another build was sharing. Python times are
`GestureStudiesSource().generate` in one process, so its library and hand caches are warm, as
in the app. Rust times are `gesture::generate` in one process, also warm. Lines are grown in
parallel, one per thread, and each line's own random stream keeps the output identical.

| setting | Python | Rust | speedup |
|---|---|---|---|
| defaults (1 line, length 6) | 0.24–0.39 s | 18–27 ms | 13–15× |
| 3 lines, rotate | 0.66–0.76 s | 33 ms | 23× |
| 8 lines | 1.95 s | 32 ms | 61× |
| the slowest random setting (9,992 points) | 2.47 s | 47 ms | 52× |
| all 143 drawings | 60.9 s | 2.56 s | median 21×, max 82× |

The floor for one line is numpy's own `argpartition`, which runs once per token over thousands
of training records. It is half of Rust's time, and it cannot be skipped: its exact index
order picks the next token. Rust runs it at about numpy's speed. The rest is integration and
the crowding test.

### Choices made

1. **Not in the module registry**, for the reasons in (f). A partly ported `gesture_studies` in
   `modules::sources()` would raise where Python draws, and `parity.py` would fail on the stored
   layers of other studies. `gesture::generate` is the entry point, with `NotPorted` as the
   fall-back signal, the way Territory has `territory::run`.
2. **The Hand Drift engine's own copy was ported first, not the kit's.** The built-in study
   runs it, and the standalone `hand_drift` generator is the same code. The kit's copy (slice 3)
   differs where it matters (merged data, more `draw` branches), so it will be ported as well,
   not shared.
3. **Data is read at run time from the axibridge checkout** (`AXENGINE_GESTURE_ROOT`, default
   `../../axibridge/sources` from the crate). Content-addressed entries, snapshots and the files
   Python caches for the process are read once per process.
4. **Study validation covers what can change a drawing or make Python raise for a hand_drift
   study.** The recipe's 64 kB limit and the text patterns of labels and help are not checked.

### What the bench gains, and what it does not yet

Once native/app calls `gesture::generate` before the door, the default study redraws in about
20 ms instead of 0.24 to 2.5 s, and it no longer needs Python. That wiring is a native/app
change, outside this branch. Any other study, Regimes on, or devices answer `NotPorted`, so the
app keeps the door for those.

### Unverified

- Other machines: libm and the wheels' FMA choices are this Mac's (PORTING.md rules 13 and 35).
- Settings outside the 174 cases. Every value that decides a branch is computed with Python's
  exact operations, so a flip would need a mismatch these cases did not hit. A failure would
  show as a structure difference in `gesture.py`, not as a small distance.
- Malformed study snapshots that break only the unchecked shape rules in choice 4.

## Slice 2: the Hand Drift regimes (done 2026-11-22)

The whole Hand Drift study is now in Rust, with every control. Regimes timing and field, the five
ink styles, the wrist nib, amount, nib and mass widths, nib angle, every tempo, and library hands
and tempos are all covered. Only measuring devices still answer `NotPorted`.

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/scipy.rs` | `gaussian_filter1d` (nearest / wrap / reflect), 2-D `gaussian_filter`, `map_coordinates(order=1, nearest)`, `binary_dilation` / `binary_erosion` with discs | 190 |
| `src/gesture/regime.rs` | `_hand_drift/regime.py`: `RegimeStroke`, `make`, `resample`, `footprint`, `_prep`, `_hulls` (multipoint convex hulls), `_geom_parts`, `_polygonal` / `_polys` / `_lines`, `_outline_rings`, `_densify`, `_fill_paths`, `_attribute`, `render_parts`, `from_field`; `Knn`, an exact k-d tree with cKDTree's FMA distance | 680 |
| `src/gesture/penrender.rs` | `_hand_drift/penrender.py`: the five styles, `_mass_fill`, `ideal_ink`, `_centre_frame`, `_runs`, `_clip`, `_coverage_mask`, `chain`, `_lanes_c`, `_lanes_e`, `touch_up` | 420 |
| `src/gesture/prosody.rs` | `_hand_drift/prosody.py` (`ink_profile`, `line_profiles`, `danced`, `_noise_grid`, `noise_fronts`, `field_sampler`) and `hand_drift._strokes` | 245 |
| `npmath.rs` (+) | `percentile` (linear), `median`, `unwrap`, `gradient`, `linspace_open`, Python's `%` | +80 |
| `library.rs` (+) | `load_timing`: the engine's `timing.npz`, or a library tempo (`fps = 1 / (t[1] - t[0])`) | +45 |
| `handdrift.rs` (+) | `_ink_reach` (the frame inset with regimes on), `render` (each line inked in parallel, results in line order), `_closed` | +60 |
| `geom/poly.rs` (+) | `convex_hull` (`GEOSConvexHull`) | +5 |
| `parity/gesture.py` (+) | 47 regime cases; `KNOWN_DIVERGENT` (a recorded divergence is listed, not failed) | |
| `parity/gesture_sheets.py` | Ian's evidence: Python and Rust side by side for 8 seeds (PNG) and statistics over 50 seeds | 150 |

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py` | rng 51 of 51 streams identical. Studies: **191 identical bit for bit, 28 raise in both, 1 not ported (devices), 1 known divergent, 0 FAIL, of 221 cases** |
| 2 | `parity/gesture_sheets.py timing-mass30 '{"regimes": "timing", "mass_width": 30.0}'` | 44 of 50 seeds bit-identical. Over 50 seeds: strokes 65.86 ± 13.27 (Python) and 65.92 ± 13.25 (Rust); ink 13,372.6 and 13,372.4 mm; bounding box and curvature histogram equal to the shown digits. Sheet: `parity/gesture-sheets/timing-mass30.png`, git-ignored; regenerate with the command |
| 3 | `cargo test --release` | 75 passed, 1 ignored |
| 4 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 (`poly.rs` gained `convex_hull`; every ported module unchanged) |

### Traps found (each measured against the installed wheels)

1. **scipy's `correlate1d` is vectorised from half-width 10 on.** I found this by disassembly:
   `cmp x26, #0xa` in `NI_Correlate1D`. Blocks of 8 taps are multiplied unfused and added in
   order; the remaining taps go through the fused scalar loop. Below 10 taps, every tap is fused.
   With the plain or the all-fused model, 15 to 50 % of outputs miss in the last bit.
2. **`map_coordinates(order=1, mode="nearest")` clamps the indices, not the coordinate.** A
   coordinate-clamp model misses 111 of 5,100 values, all of them outside the grid.
3. **numpy's linear percentile uses `(n - 1) * q`, not Hyndman–Fan's `_compute_virtual_index`.**
4. **The mean of a strided 2-D view is a contiguous copy, pairwise in chunks.** Summing row by
   row misses.
5. **cKDTree's answer on an exact distance tie follows its tree.** On a tie it returns the
   point its traversal reaches first; the port takes the lower index. It is the one divergence
   in this slice:
   - **Where:** in `penrender.chain`, the pen end is exactly equidistant from two vertices of a
     closed ring (vertices 2738 and 2739 of one ring, 148 and 172 of another). Python starts
     the ring at the higher index, Rust at the lower. The pen-up test `ok()` then differs, so
     one more or one fewer join happens.
   - **Verified up to there:** the 21 outline rings and the first 8 chains are identical bit
     for bit; path 29 is the first that differs.
   - **Effect:** the same ink is drawn; only how the pen strings it together differs. Bounding
     boxes are equal, and the ink length differs by 0.2 mm in 13,372 mm.
   - **Fix:** port cKDTree's sliding-midpoint build and its query order (scipy C++). That is
     more than Ian's hour, so per his rule it is recorded here instead.
6. **Performance, k-NN:** the first grid k-NN was 4× slower than Python, because rings of empty
   cells were scanned for far queries. An exact k-d tree with a pruning margin fixed it.

### Speed

| setting | Python | Rust |
|---|---|---|
| timing, ink e, 1 line (defaults) | 1.83–2.0 s | 0.66 s |
| field, ink c+e, 1 line | 1.4–1.6 s | 0.68–0.81 s |
| field, pen 0.1, tall frame (42,019 points) | 25.1 s | 14.8 s |
| every regime case together | 176.9 s for all 191 identical cases | 57.4 s |

**The honest ceiling here is GEOS.** What is left in Rust's time is the same GEOS C++ that
Python calls: the union of thousands of stadium hulls, `touch_up`'s union of buffered passes, and
the inward buffers of the fill rings. As with the polygon modules in PORTING.md, a regime line
is about 2–3× faster, not 20×. Wire drawings are still about 20 ms. Going faster means less
GEOS work (Fast-mode style routes within 0.05 mm), which is a choice for Ian.

## Slice 3: the kit core and its simple studies (done 2026-11-22)

Three kit studies now draw in Rust, every control included: **morphing_belt** (voice `belt`,
renderer `wire`), **leaf_miner** (voice `hand`, renderer `trail_gallery`) and **brood_gallery**
(voice `trail_brood`, renderer `trail_gallery`). The kit core is general: any kit recipe whose
modules are all among `kit::PORTED` (arranger `single`; voices `hand`, `drift`, `belt`,
`trail_brood`; renderers `wire`, `trail_gallery`; no modulators) is validated and drawn, so forks
of these studies and new recipes on these modules work too. Any other module, a voices study
(`keep: voices`), a sampler study, modes or devices answer `NotPorted` before anything is drawn.

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/kit.rs` | `kit/core.py`: `Param.validate` / `Module.validate` from `data/kit_specs.json`, `_module_spec` (library refs checked), `validate` (shorthand, frame, seed, margin, parts), `unported`, CRC-32 seed tags and `Ctx.rng`, part seeds, `Part.reach` and the inset, `run` (arranger `single`, then each part's renderer), `fit` / `fitted` | 560 |
| `src/gesture/kitmods.rs` | `voices_base` (`hand`, `drift`, `grow`), `voices_belt` (`kappa_of`, `belt_line`, `belt`), `voices_trails` (`_resample`, `_rot`, `trail_brood`, `gallery_radius`, `trail_gallery` with fill chamber / late / none and frass line / wander / none), `dev_beads.solid`, `renderers_base.wire` | 470 |
| `src/gesture/study.rs` (+) | `studies.py` for engine `kit`: `kit_spec` (dotted paths into `arranger`, `renderer`, `parts.N.voice`, `parts.N.modulators.M`, `parts.N.renderer`), `get_at` / `set_at`, `_kit_recipe` (the app's 20-400 mm frame), `options_for`; `coerce` and `_check_control` now one implementation for both engines, with `toggles` and `hands` controls | +330 |
| `src/gesture/mod.rs` (+) | engine `kit` in `_generate` (`render_styled`), `engine._simplify` + `_tagged` | +60 |
| `src/gesture/library.rs` (+) | `load_library_hand` (the kit's `ctx.use("hand", id)`: always the library entry, even for an id the Hand Drift engine also has) | +15 |
| `parity/export_kit_specs.py`, `data/kit_specs.json` | the kit's param specs as data (above) | 50 |
| `parity/gesture.py` (+) | `kit_cases`: 209 cases; `--kit`, `--only TEXT` | +190 |

**The kit's drift line is `handdrift::drift_line`.** Diffing the two research copies function by
function: `_feat`, `_ctx`, `_jitter`, `_continuity`, `route_weights`, `interp_params`, `_nearest`,
`stroke_length`, `end_heading` are identical. `Grammar.draw` and `generate_tokens` differ only in
branches the kit's voices never take (kmatch, weights, dscale, budget, seg_scale, gB). The kit's
`HybridGrammar` merges its parents' tables with its own generator, but its `draw` delegates to the
parents and the merged tables are never read; both copies draw the one `integers(1 << 30)`. So the
slice reuses slice 1's engine on library hands, and it is bit-identical.

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py` | kit specs match; rng 51 of 51 streams identical. Studies: **368 identical bit for bit, 52 raise in both, 9 not ported (expected), 1 known divergent (slice 2's), 0 FAIL, of 430 cases** |
| 2 | `parity/gesture.py --kit` (after parallelising) | 177 identical, 24 raise in both, 8 not ported, 0 FAIL, of 209 |
| 3 | `cargo test --release` | 76 passed, 1 ignored (`kit::tests::crc32_matches_zlib` added) |
| 4 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 (no registered module changed) |

The 209 kit cases: each study's defaults and 5 seeds (0 and 2^31 - 1 included); every numeric
control at its low and high bound and the middle; every frass choice; leaf_miner with each of the
44 library hands; 12 hands for the belt; 10 hand pairs for the brood; 10 random settings per
study; ints for floats and a float for an int. Forks: fill late (solid_from 0.6 and 1.0), fill
none with no chamber, grow 2.0 / 0.5 / 1.0 / 3.3 (numpy's fast powers), w0 0 with a 2.5 mm pen,
a fine pitch (the spiral fill), frass wander on the brood, straighten 0 and fan 85, 60 long larvae,
one larva, a long mother, gain_end null, the belt's step / drift_mm / read_box / chain joins, pull 0
and gain 0, a hand voice with chain joins and with `wire`, a `drift` voice (mixture, interp, one
hand) behind a `hands` control, two parts with a part-level renderer, margin 12 and 0, a 20 x 400
frame, the top-level `voice` shorthand, a module given as a bare id; a pinned hand, the snapshot
given, measure_role drawing and chart. 24 raising cases (control bounds, bad choices, unknown and
engine-only hands, a voice on a layer study, recipe params out of range or unknown, the app's
frame limit, margin, a float seed, an unknown recipe key, a control wider than its param, on no
param, on a voice id, a joined hands control on a list param, a degenerate read_box). 8 not
ported: danced_chain, two_voices (modulators), chorus (voices), sampler, river_zoom (modes),
shape_atlas (grid), numbered_atlas (measure_wire), leaf_miner with a device.

### Traps found

1. **Accelerate's small matmul.** `voices_trails._rot` is `v @ R` with R 2 x 2. numpy hands it to
   Accelerate's dgemm, which fuses each row as `fma(b, R[1][j], a * R[0][j])`, except the last row
   of an odd row count below 1600, which comes out plain. A single row is plain. A plain model
   misses 43 % of values; the fused model without the tail rule misses the last row of odd n.
   With the rule: 0 of 3M (n from 1 to 9,000). Ported as `kitmods::rot`; any other matmul shape
   must be measured before it is reused (rule 37).
2. **numpy's fast scalar powers.** `array ** 2.0` is `x * x` and `** 0.5` is `sqrt`; libm `pow`
   differs from both on about 0.13 % of inputs. `trail_gallery`'s `grow` control reaches both
   (its range is 0.3 to 5). Ported as `kitmods::np_pow` (rule 38).
3. **The kit's hands are always the library's.** An id the Hand Drift engine also has (its 8
   own hands) must load from the library in a kit recipe: `load_hand` prefers the engine's copy,
   so the kit uses `load_library_hand`.
4. **`sin` and `cos` of one angle** appear together in `belt_line`, `_rot` and the mother's
   re-integration: all through `pyfloat::sin` / `cos` so LLVM cannot merge them into
   `__sincos_stret` (PORTING rule 3).
5. **Python's sheet cache** (`engine.run_kit` keeps the last 4 sheets) makes a repeated recipe
   look 10x faster in Python in the timing lines; it changes nothing drawn.

### Speed (warm, this Mac)

| setting | Python | Rust |
|---|---|---|
| morphing_belt defaults | 165-180 ms | 13-15 ms |
| brood_gallery defaults | 390 ms | 50 ms (larvae grown and marks inked in parallel) |
| brood_gallery, 30 larvae / long larvae | 650-840 ms | 67-86 ms |
| leaf_miner defaults | 155-165 ms | 88-93 ms |
| a `drift` voice fork | 110-220 ms | 8-23 ms |
| all 177 kit drawings | 43-46 s | 15.4 s |

leaf_miner is GEOS-bound: one mark is the union of several hundred disc buffers, then two
buffers, exactly the calls Python makes, on one thread. Going faster needs a Fast-mode route (a
union within 0.05 mm), which is Ian's call, as for the slice 2 regimes.

### What the bench gains

Once native/app calls `gesture::generate` before the door, these three studies (and kit recipes
on the same modules) redraw in 15 to 90 ms without Python. The wiring is a native/app change,
outside this branch.

### Unverified

- Matmul shapes other than `(n, 2) @ (2, 2)`; settings outside the 209 cases (a flip would show
  as a structure failure in `gesture.py`, not as a small distance); other machines (rules 13, 35).

## Slice 4a: the nib renderer and the seed modulators (done 2026-11-22)

Two more kit studies draw in Rust with every control: **danced_chain** (drift voice, `timing`
modulator, `nib` renderer style e) and **two_voices** (drift voice under `constant` + `field`,
nib c, beside a hand voice under `wire`, wire renderer). Any kit recipe on the ported modules
works, so the `nib` renderer runs every style it offers (a, b, b+, c, e, c+e, b++c+e) and the
four seed modulators run in any order. `field` presets other than `noise` answer `NotPorted`
(`kitnib::unported_params`).

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/pildraw.rs` | Pillow 12.3.0's `Draw.c` and `ImageDraw.line` on an `L` image: `polygon_generic` (the scanline fill with its corner fix-ups), `ImagingDrawWideLine`, Bresenham `line8`, `ellipseNew` (the quarter iterator), `pieNew` with its clip tree and `normalize_angles`, and `ImageDraw.line(..., joint="curve")` (pie slices at the joints, gap lines past width 8) | 560 |
| `src/gesture/kitpen.rs` | the kit's `penrender.py` as the `nib` renderer's hook: `_coverage_mask` (Pillow), `chain` (argmin ring entry, stable sort), `inset` (b, b+), `combined` / the lane strategies (c, e, c+e, b++c+e), `renderers_base._on_outline` | 330 |
| `src/gesture/kitnib.rs` | `core.Mark.remap` / `resampled` / `interp_channel` (linear, axial, nearest), `_median_channel`, `modulators_base` (`wire`, `constant`, `timing`, `field` with `noise`), `renderers_base.nib` (marks inked in parallel, in order) | 290 |
| `regime.rs` (+) | the kit's `regime.render`: `raw_parts`, `_splice`, `_merge_open`, `render_kit`, `ink_width`, `argmin_dist` | +150 |
| `penrender.rs`, `prosody.rs`, `library.rs` (+) | the shared helpers made public; `line_profiles` with `q_mass` and `jitter_gain`; `noise_fronts` with `scale`; `load_library_tempo` (the kit's `ctx.use("tempo")`) | +40 |
| `kit.rs` (+) | Mark channels (`ch`, `chan` with `DEFAULT_CHANNELS`), `Ctx.frame` / `sheet_seed`, modulators run per part (`Part.modulate`), reaches of `nib`, `constant`, `timing`, `field` | +70 |
| `parity/gesture.py` (+) | `nib_cases` (111 cases), `--nib`, `--pildraw` (Pillow against `pildraw.rs` on 560 canvases) | +190 |

**What the diff against slice 2 showed.** The kit's `regime.py` differs from the Hand Drift copy
almost only in comments: `_densify` is the per-segment loop the app vectorised (same points),
`_geom_parts` gained an `edge_fn` (None unless a stroke carries wet or edge meta, which no ported
voice writes) and more per-sample fields (only `P`, `f`, `H` reach the fill), and the kit's
`render` splices line runs into the rings they touch. So `geom_parts`, `outline_rings` and
`fill_paths` are shared; `render_kit` adds the splice. `penrender.py` really differs (the bullets
at the top of `kitpen.rs`); `_centre_frame`, `_lanes_c`, `_lanes_e`, `touch_up`, `ideal_ink` and
`_mass_fill` are shared.

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --pildraw --both` | Pillow vs `pildraw.rs`: **560 of 560 canvases identical** (130,591,576 pixels) with the edge x fused; the plain form misses 51 canvases |
| 2 | `parity/gesture.py --nib` | **106 identical bit for bit, 4 raise in both, 1 not ported (expected: field preset radial), 0 FAIL, of 111 cases** (105 in the full run plus the corrected `timing after constant W 1` fork, re-run alone) |
| 3 | `parity/gesture.py` | kit specs match; rng 51 of 51. **474 identical bit for bit, 56 raise in both, 9 not ported (expected), 1 known divergent (slice 2's), 0 FAIL, of 540 cases**; Python 1,288 s, Rust 360 s over the identical cases, under load |
| 4 | `cargo test --release` | 76 passed, 1 ignored |
| 5 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 (no registered module changed) |

The 111 slice-4 cases: each study's defaults and 4 seeds (0 and 2^31 - 1 included); every numeric
control at its bounds and middle; 12 library tempos; 6 sampled routes for each `hands` control and
6 dry-voice hands; 8 random settings per study over every control; every nib style on both studies;
nib pens 0.05, 0.2, 0.55 and 1.2 mm (Pillow widths 1, 4, 11 and 24 px, so every joint branch);
timing with wrist_nib off, amount 0, jitter 0 / 4, q_mass 1.5 / 30, after a `constant`, on a hand
voice; field smooth 0 / 12, seed_offset, amount 0, a tall frame; `constant` with every channel;
constant without field; a `wire` modulator before the nib; margin 5; field preset radial (not
ported); 4 raising cases (unknown tempo, amount out of range, a bad style, W 0).

### Traps found

1. **Pillow's polygon fill is FMA-contracted.** `polygon_generic`'s scanline x,
   `(y - e->y0) * e->dx + e->x0` in `float`, is an `fmaf` in the wheel: the plain form misses
   pixels on 51 of 560 canvases, the fused one none (measured with long oblique wide lines; short
   dense pen paths do not show it). The other float expressions (`ROUND_UP`'s `f + 0.5F` in
   float, the clip tree in double) match as written. `FUSED_EDGE_X` is a switch only so
   `--pildraw --both` can show the difference.
2. **Pillow takes `(int)` of every coordinate and `float` angles.** `draw_lines` truncates each
   vertex; the joint pie slices get `start - 90` as a C `float`, normalised in mixed float /
   double exactly as `normalize_angles` writes it.
3. **`_on_outline` is O(points x boundary) in GEOS.** `shapely.distance(points(p), G.boundary)`
   for each closed path took 9 s of a 14 s drawing. `kitpen::Outline` indexes the boundary
   segments once per mark and evaluates GEOS's own `pointToSegment` (GEOS builds with
   `-ffp-contract=off`, so plain arithmetic) only on segments whose box comes within the
   tolerance, which gives GEOS's decision. 35 ms.
4. **`chain` is O(paths x ring vertices) per join.** A ring is now measured only when its box
   could hold one of the six nearest candidates; the stable sort of the measured ones gives
   Python's six in Python's order (the box bound carries a 1e-12 relative margin).
5. **The kit's channels default lazily.** A Mark carries only the channels a stage wrote; a
   required one (r, phi, W, M) reads as `DEFAULT_CHANNELS`. Python fills them as constant arrays,
   and `np.interp` / the axial interpolation of a constant are that constant exactly, so the
   two agree under every `remap`. `tremor` and `dance_t` are not carried: no ported module reads
   them.

### Speed

The machine was shared with several other agents' builds through this slice (load average 20 to
150), so only CPU-bound stage times are worth quoting. two_voices defaults: Rust about 4 s wall
under load (regime.render 1.3 s, ideal ink + touch_up 1.7 s, the coverage mask 0.7 s, chain
joins 23 ms, outline tests 35 ms); Python took 57 s wall in the same conditions (9.1 / 2.2 s on a
quiet machine in the survey). Over the 105 identical cases of the `--nib` run, under the same load: Python 1,640 s, Rust 606 s (median 3x per case, max 19x); the slowest, nib pen 0.05 (81,532 points, a 1-px Pillow line), 358 s against 116 s. What is left is GEOS, the same calls Python makes (the
union of the stadium hulls, touch_up's union of buffered passes), and the 13 M-pixel coverage
mask; as in slice 2, going much faster needs Fast-mode unions, which is Ian's call. Re-time
on a quiet machine.

### What the bench gains

Once native/app calls `gesture::generate`, danced_chain and two_voices (the 2 to 9 s studies)
and nib recipes on these modules draw without Python.

## Slice 4b, part 1: the polyphonic arrangers and the dance (done 2026-11-23)

Three more kit studies draw in Rust with every control: **conversation** (`poly_converse`: turns
whose reply hand, length, weight and start derive from the previous unit), **annotated_page**
(`poly_page`: body words in rows and columns, ltr / rtl, justified, glosses in the margin, and
annotation by a staccato-danced nib) and **three_voices** (the `dance` voice under `own_tempo`, nib
e, beside two dry hands). Both arrangers run every annotation mode (`underline`, `bracket`,
`encircle`, `tether`, `point`, `echo`, `mixed`), with targets drawn by size (`choice` without
replacement) or by the page's rules. `poly_scatter` is not ported (no built-in study uses it).

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/accel.rs` | numpy's `x.dot(y)`, `a @ x` and `np.linalg.svd(full_matrices=False)`, made on Accelerate with numpy's arguments (below) | 150 |
| `src/gesture/kitpoly.rs` | `poly_sheets.py` (`_variant`, `_bbox`, `native_bbox`, `_native_size`, `_at_native`, `_rotate`, `clip_marks` with `_cross`, `cut_marks`, `band_warp`, `_overlap`, `Unit`, `_annot_route` in every mode, `_bow`, `annotate_units`, `_page_targets`, `poly_page`) and `poly_converse.py` (`line_stats`, `_ends`, `_reply_spec`, the arranger) | 900 |
| `src/gesture/kitcorpus.rs` | `voices_corpus.py`: the `dance_trail` loader, `phrase_cuts`, `_dedupe`, the `dance` voice, `own_tempo` (`maximum_filter1d` nearest) | 300 |
| `kit.rs` (+) | `Part` (`voice`, `modulate`, `run`, a seed per variant), arranger dispatch, `Mark.fit` (meta "fit": `fitted`, `transformed`, dropped by `_rotate` / `clip_marks`), the `own_tempo` reach | +90 |
| `handdrift.rs` (+) | `drift_line_full`: the line with its tokens, hand log and reference length | +25 |
| `kitmods.rs` (+) | the `voice` channel on `hand` / `drift` (`_voice_channel`), the `drift_tokens` voice (`token`, `tok_turn` channels, nearest interpolation) | +70 |
| `nprandom.rs` (+) | `gamma` (Marsaglia and Tsang), `integers(low, high)`, `choice(n, size=k, replace=False, p=)` | +80 |
| `npmath.rs` (+) | `quantile` | +5 |
| `parity/gesture.py` (+) | conversation, annotated_page, three_voices in `NIB_STUDIES`; 47 forks; `--linalg` | +110 |

The `voice`, `token` and `tok_turn` channels are written but no ported module reads them yet
(slice 4c's `prosody` does), so the parity run cannot see them; check them first in 4c.

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --linalg` | **600 of 600** (m, 2) / (m, 3) matrices: SVD u, s, vt, `a @ x` and `x.dot(x)` identical bit for bit |
| 2 | `parity/gesture.py` | kit specs match; rng 51 of 51; linalg 600 of 600. **641 identical bit for bit, 62 raise in both, 8 not ported (expected), 1 known divergent (slice 2's), 0 FAIL, of 712 cases**; Python 1,604 s, Rust 322 s over the identical cases, under load |
| 3 | `cargo test --release` | 76 passed, 1 ignored |
| 4 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 (the axengine binary now links Accelerate; no registered module changed) |

The new cases: each study's defaults and 4 seeds; every numeric control at its bounds and middle,
every choice, 6 sampled hands / hand lists / trails per control (the pool control up to every
library hand), 8 random settings per study; forks: each annotation mode on the converse (targets by
size) and on the page (12 annotations), annotator 0 of three parts, an empty pool (every generative
hand), memory 0 and weight keep, length_follow 0 and gap 0, 40 turns of big units, drift voices as
speakers (routes), a two-hand pool; the page not interlinear and ragged with a right margin, outer
margin rtl with bleed 1, no gloss, default roles over 4 columns of 40 rows, two body voices, gloss
share 1, words 2 on one row; own_tempo beads dwell, norm absolute, bead 0, amount 0 and 2, the
pause thresholds at both ends; the dance cut none, t0 at the window's end, 60 s, every frozen trail
with hands+head; own_tempo on a hand voice (unchanged), a dance under timing and wire; 4 raising
cases (an unknown pool hand, bad roles, no body part, annotator out of range).

### Traps found

1. **numpy's linear algebra is Accelerate's, and Accelerate can simply be called** (PORTING rule
   40). The wheel imports `cblas_ddot$NEWLAPACK$ILP64`, `cblas_dgemv…`, `cblas_dgemm…`,
   `dgesdd…`, `dsyevd…`, `dgesv…`, `dgetrf…` from the system framework. Linking it and calling the
   same symbols with numpy's arguments gives numpy's bits: `matmul`'s matrix-vector case is
   `dgemv(ColMajor, Trans, n, m, 1, a, n, x, 1, 0, y, 1)`, a 1-row matmul and every 1-D `@` / `dot`
   / `norm` is `0.0 + ddot`, `svd` copies to Fortran order and calls `dgesdd('S')` with the queried
   workspace and 8k iwork. **This changes the plan's risk 3**: `eigh` (`dsyevd`), `solve`
   (`dgesv`), `det` (`dgetrf`) and `(n, 2) @ (2, 2)` (`dgemm`) can be made the same way, so slice
   5's clothoid fitting and `measure_next`'s `eigh` should be bit-identical, not "within
   tolerance". Measure each with `--linalg`-style specs before use (argument order, `uplo`, the
   workspace query). `kitmods::rot` (slice 3's measured dgemm rule) was left as it is.
2. **Reductions along axis 0 are left folds**, not pairwise: `a.mean(axis=0)` of an (N, 2) array is
   `a[0] + a[1] + ...` per column, / N (0 misses of 6,000 columns; the pairwise model misses 7,060).
   `np.std(axis=0)` is that mean, the squared deviations folded the same way, / N, `sqrt`.
3. **`Generator.gamma` fuses `V = 1 + c * X`** (`fma(c, X, 1.0)`; the plain form misses 589 of 600
   streams). The two acceptance tests never decided differently fused or plain in 180,000 draws.
4. **Builtin `sum()` over numpy scalars is a plain left fold.** CPython's compensated float path
   runs only while the items are exact Python floats; the first `np.float64` drops it to
   `PyNumber_Add` (`poly_converse`'s overlap cost).
5. **The default `argsort` (quicksort) is not stable on ties** (2,878 of 3,000 tie-heavy arrays
   differ from `kind="stable"`). None of this slice's sorts reach it; `find_peaks`'s distance rule
   (slice 4c) does, but only for peaks of exactly equal height within the distance.
6. **The dance trails are float32**; numpy converts each slice to float64 (exactly) before any
   arithmetic, so the Rust reader's f64 values are the same numbers.

### Speed (warm, this Mac, under load)

| setting | Python | Rust |
|---|---|---|
| conversation defaults | 1.7 s | 0.17 s |
| annotated_page defaults | 4.1 s | 0.37 s |
| three_voices, the slowest random setting | 2.6 s | 0.30 s |
| the 44 three_voices cases | 40 s | 4.8 s |

### What the bench gains

Once native/app calls `gesture::generate`, conversation, annotated_page and three_voices (1 to 4 s
today) draw in 0.2 to 0.4 s without Python.

## Slice 4c: the prosody family and the voices glue (done 2026-11-23)

Four more kit studies draw in Rust with every control, and so does any kit recipe on their
modules: **bold_swell** (hand + `prosody`, renderer `swell`, with its occasional dots),
**swell_sentence** (`drift_tokens` + `prosody`, renderer `swell_dots`: full stops, phrases, the line
swelling), **swell_answer** and **chorus** (the `dev_chorus` arranger, `keep: voices`: each voice
re-decides its stresses where the earlier voices are silent; renderers `wire`, `swell`, `nib`,
`restate`, `dev_beads`). A voices study now draws as Python does: one layer per sung voice (id
index + 1, named `<label> · <ink>`, in the arranger's Flexoki ink, uppercase hex as `dev_chorus`
writes it), or only voice N for `voice: N`, with " voice N" on the source. A voices study whose
study file lists its own `inks` (the Oehlen found ground, slice 6) still answers `NotPorted`.
merged_shadow stays with slice 5 (`measure_shadow`, `measure_wire`).

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/kitpros.rs` | `prosody_modulators.py` (`line_events` with every kind: switch, corner, kappa, inflection, token, tempo; `merge_events`, `relative`, `_greedy`, `_beats`, `select_stresses` in every rhythm, `with_ends`, `stress_profile`, `apply_stress`, the modulator), `prosody_arrangers.answer_mark` (time and space), `scipy.signal.find_peaks` (height, distance), numpy's default `argsort`, float `np.arange` | 820 |
| `src/gesture/kitswell.rs` | `swell_ink.py`: `swell` (every profile: bell, lens, drop, press, turn, momentum, sag, necklace; line wire / none / outside; dots count / turns in every shape), `swell_dots` (every rule, size pattern, shape, line wire / none / swell, swell through / outside), `sweep`, `line_fill`, `_inset_paths`, `spiral_disc`, `wound_path`, `dot_shapes`, `dot_plan`, `_phrases`, `shape_events`; `dev_beads`' `bead_emphasis`, `runs`, `bead_diameter` | 800 |
| `src/gesture/kitchorus.rs` | `dev_chorus.py` (the arranger, `parse_inks`, `FLEXOKI`), `prosody_renderers.restate` (with `restated`, `_wobble`, `bound_ring` hull / contour), `dev_beads` (string, gather, pool, cluster, knot; at event / peak / end / low; line wire / nib / none) | 470 |
| `kit.rs`, `kitnib.rs`, `kitmods.rs` (+) | `Mark.prosody` (meta "prosody", rounded as Python writes it), the new modules registered with their reaches; the `timing` modulator now writes `dance_t` (prosody's tempo events and `own_tempo` read it) | +40 |
| `prosody.rs` (+) | `line_profiles` returns the tempo time `t` | +5 |
| `mod.rs` (+) | the voices glue (`voices_of`, `render_voices_styled`, the `voice` param's checks in Python's order); `tagged` keeps each ink's part | +60 |
| `parity/gesture.py` (+) | `pros_cases` (`--pros`), appended to the nib cases | +150 |

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --pros` | kit specs match; rng 51 of 51; linalg 600 of 600. **271 identical bit for bit, 6 raise in both, 0 FAIL, of 277 cases**; Python 85.8 s, Rust 26.5 s over the identical cases, under load |
| 2 | `parity/gesture.py` (every slice) | kit specs, rng and linalg as above. **912 identical bit for bit, 68 raise in both, 8 not ported (expected), 1 known divergent (slice 2's), 0 FAIL, of 989 cases** (one FAIL on the first run was the parity list itself: `kit_cases` still expected chorus to be not ported; it is now merged_shadow, re-checked with `--only "not ported"`, 8 of 8); Python 1,342 s, Rust 304 s over the identical cases, under load |
| 3 | `cargo test --release` | 78 passed, 1 ignored (`kitpros::tests`: `argsort_quick` with ties, `find_peaks` plateaus / height / distance) |
| 4 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 (no registered module changed) |

The 277 cases: `prosody` alone first, through the ported `nib` renderer on bold_swell's recipe (every
rhythm x both units, contrast 0 and 2, lead -6 and 9, span 20, metre 3, phrase_min 20, r_max 1,
each event kind alone, none, a pair; on `drift_tokens` for switch and token events; after `timing`
for tempo events; an unknown kind raises). Then each study's defaults and 4 seeds, every numeric
control at its bounds and middle, every choice, 6 sampled hands or routes per hand control, 8
random settings per study; the swell's dots (count and turns x disc, ring, comma, wound; turns on
swell_answer's swelling voice); swell forks (every profile, at event / end / centre, line wire and
none, necklace with 6 lobes and no tail, bell length 4, sag 1.5 with pitch 3, momentum carry 1.5
with pen 1.5, thr 0.9 with size 40, size 1 with length_gain 0, a swell after `timing` so emphasis
comes from r - 1); swell_dots forks (every rule, every shape, line wire and none, the swell through
its line, size patterns with rests on turns and count, decel 14 with q 0.2, pauses thr 0.5 gap 5,
wound dots on a ghost line, fullstop on a hand so the phrases come from events); chorus forks
(answer_to previous / all / leader / none x listen_by space / time, rows, time with delay 0.3 and
window 0.1 and answer 5, voices null and 1, cycled inks, restate bound none / hull, copies 1 and 20
with gamma 3 and trim 0, every bead shape x every `at`, bead line wire / nib / none, nib c capped
at 1, a knot ghost, a dense string, a voice without prosody heard as r / 2); swell_answer answering
the previous voice by time; every voice of the chorus and of swell_answer, voice 1 of 2, measure
roles drawing and chart; 6 raising cases (voice 3 of 3, a voice with a measurement role, a voice on
a non-voices study, an unknown ink, an unknown profile, an unknown event kind).

### Speed (warm, this Mac, under load)

| setting | Python | Rust |
|---|---|---|
| bold_swell defaults | 125 ms | 80 ms |
| swell_sentence defaults | 280 ms | 61 ms |
| swell_answer defaults | 183 ms | 72 ms |
| chorus defaults (4 voices) | 955 ms | 211 ms |
| the 271 identical cases | 85.8 s | 26.5 s |

What is left is GEOS, as before: the swell's sweep is one disc buffer per 0.25 mm of a stressed
stretch, the pairwise unions and hulls, then their union, and the line-built fills are inward
buffers; Python makes the same calls. A `voice: N` layer looks faster in Python only because
`engine.run_kit` keeps the last 4 sheets (the same recipe was just drawn for the whole group).

### Traps found

1. **numpy's default `argsort` is its introsort with SMALL_QUICKSORT 15**, not 16: arrays of 17
   values are already partitioned (median of 3, unguarded Hoare loops), so ties come out unstable.
   A Python transcription matched `np.argsort` on 4,000 tie-heavy arrays (0 misses; with 16, every
   17-value array missed). `find_peaks`' distance rule sorts the peak heights with it
   (`kitpros::argsort_quick`).
2. **Float `np.arange` is FMA-contracted**: element 0 is `start`, element 1 `start + step`, and the
   rest `fma(i, (start + step) - start, start)` (0 of 20,000 random arrays differ; plain
   `start + i * delta` and `start + i * step` miss most of them). `kitpros::arange`; slice 3's
   `kitmods::arange0` (start 0) is the same values.
3. **`meta["prosody"]` is rounded**: events, saliences and the length are written with
   `round(x, 3)`, and `answer_mark` re-decides from those rounded numbers (`pyfloat::round_ndigits`).
4. **`restate`'s `(p - c) @ Rm.T`** with `Rm` the usual rotation is slice 3's measured dgemm rule
   exactly (`kitmods::rot`, 0 of 3,000 random cases differ, the odd-row tail included).
5. **`answer_mark`'s space branch** needs only the SET of lead points within the radius (it takes
   their maximum emphasis), so a grid with scipy's squared-distance test `fma(dy, dy, dx*dx) <= r*r`
   replaces `cKDTree.query_ball_point`; no tie order is involved.
6. `_harm` draws its two phases and two amplitudes before the dot's shape is looked at, so a wound
   or split dot still consumes them; `blob` draws normal then uniform per harmonic; `_wobble` draws
   lambda, then the normal, then the phase.

### What the bench gains

Once native/app calls `gesture::generate`, the swell trio and the chorus (0.1 to 1 s in Python)
draw without Python, as one layer per voice when kept.

## Slice 5, parts 1 and 2: the measure family without the hands (done 2026-11-23)

Eight more kit studies draw in Rust with every control: **numbered_atlas**, **margin_chart** and
**dance_atlas** (`measure_pair`), **merged_shadow** (`measure_shadow`), **specimen_plate**,
**river_taxonomy** and **dance_triptych** (`measure_next`) and **rechain** (`measure_next_rechain`), all
through the `measure_wire` renderer. With a `measure_role` a measurement study draws as Python does:
`drawing` keeps the drawing's inks, `chart` / `index` / `shadow` / `rechain` that kind alone, on a layer
named `Measure · <label>` in the colour `measure_colour` gives (`#100F0F`).

Still answering `NotPorted` (`kitmeasure::unported_params`, `kitnext::unported_params`, `kit::PORTED`):
`drawn_by` on either modulator (it needs `grammar.restyle`), `measure_pair` layout `wrap`, and the modules
`measure_atlas`, `measure_answer`, `measure_next_rehand`, `measure_next_duet`, `handover`, `annotate`,
`diagram` and the `grid` arranger.

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/kitmeasure.rs` | `voices_machine_diagram.py`: the stroke font (`text`, `text_width`, `short`, `num`), `measure`, `runs`, `_nice`, `chart_kappa`, `chart_route`, `chart_phase`, `chart_ledger` (numpy's `convolve` of ones: `_pyarray_correlate`, `DOUBLE_dot` at the ends, `small_correlate` up to 8), `chart_atlas`; `measure_pairs.py`: `anchors`, `_at`, `index_on_drawing`, `kappa/route/phase_with_index`, `specimens`, `order_specimens`, `_chord_frame`, `atlas_layout` (grid, frieze, exploded), `_template`, `_new_marks` (with `src`), `refit`, `measure_pair`, `_law`, `shadow_lines`, `merged_rings`, `measure_shadow`, `measure_wire` | 1,250 |
| `src/gesture/kitnext.rs` | `measure_next.py`: `measure_plus`, `_select`, `_cover`, `self_crossings` (GEOS `intersects` on envelope candidates), `closest_approaches` (k = 96), `cut_specimens` (all seven cuts), `norm_geom`, `_turning_fn`, `families` (Ward `linkage` + `fcluster`), the plates (`_trace`, `_cell`, grid, frieze, exploded, taxonomy), `plate_hist` (steps, tally), `plate_strip`, `place_labels` (avoid), `rechain_order` (all eight), `_ext`, `_tangent`, `rechain`, `_chain_mark`, `measure_next`, `measure_next_rechain` | 1,100 |
| `npmath.rs` (+) | `np_tanh`: numpy's own SIMD tanh, its 16 x 18 coefficient table read out of the wheel | +45 |
| `accel.rs` (+) | `cov2` (`np.cov` through `cblas_dsyrk`), `eigh2` (`dsyevd`) | +80 |
| `kit.rs` (+) | `Mark.meta` (`voices`, `machines`, `mrole` = meta measure_role, `vrole` = the role meta voice_id names), `Ink.role`, the new modules and their reaches | +40 |
| `kitmods.rs`, `kitcorpus.rs`, `kitnib.rs` (+) | the `voices` meta on hand / drift / dance marks; `wire` and `nib` inks carry the mark's role; the `nearest` channels (`machine`, `mn_specimen`, ...) | +15 |
| `mod.rs` (+) | `_role_keeps` on kit inks, the Measure layer's name and colour | +15 |
| `parity/gesture.py` (+) | `measure_cases` (`--measure`), `study_grid` (seeds, bounds, choices, library samples and random settings of any study, reusable), `--tanh`, `--eigh` | +200 |

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --measure` | kit specs match; rng 51 of 51; linalg 600 of 600; tanh 450,013 of 450,013; eigh 1,500 of 1,500. **440 identical bit for bit, 4 raise in both, 0 FAIL, of 444 cases**; Python 371 s, Rust 183 s over the identical cases, under load |
| 2 | `parity/gesture.py` (every slice) | 1,352 identical, 72 raise in both, 7 not ported, 1 known divergent (timing mass_width 30), 0 FAIL of 1,432; rng 51/51, linalg 600/600, tanh 450,013/450,013, eigh 1,500/1,500. Python 1,771 s, Rust 627 s under load |
| 3 | `cargo test --release` | 82 passed, 0 failed, 1 ignored |
| 4 | `parity.py` | 40 of 40 modules bit-identical (ALL BIT-IDENTICAL) |

The 444 cases: each study's defaults and 4 seeds; every numeric control at its bounds and middle, every
choice, 6 sampled hands / routes / trails per library control, 8 random settings per study; the
measurement roles as layers; forks: every chart (kappa, route, phase, atlas, ledger) x every layout but
wrap, index 0 / 1 / 3 / 40 by even / seams / peaks, every atlas order, cells 4 and 80, rows 12 with label 8,
split 0.1 and 0.8, route and ledger on a dance, kappa on a hand, pens 0.05 / 3, margin null (the reaches),
`wire` as renderer; `measure_shadow` every law x every side, beads / strip x close 0 / 1 / 4, merge none,
keep_drawing, gap and gain at both ends, speed and time on a dance, after `timing`; `measure_next` every cut
on a drift and on a dance, every plate x trace, every norm, every hist x style, a tally on few specimens,
every page, every rechain order (triptych and the rechain modulator), mirror and blend, every `numbers`,
both shadows, avoid off, group hand, families 2 and 10 with 120 cells, cells 2, grain at both ends, exploded
cap 0, frieze without degrees, the rechain modulator on a dance; 4 raising cases.

### Traps found

1. **`np.tanh` is numpy's own, and its coefficients sit in the wheel**: `_DOUBLE_tanh` addresses a 16 x 18
   table of doubles, one row per interval (`b, c0..c16`). From the disassembly: `idx = clamp(((bits &
   0x7ff8...) - 0x3fc0...) >> 32, 0, 0x780000) >> 19`, `y = |x| - b`, fused Horner from c16 down to c0,
   1.0 where `bits & 0x7ff8... >= 0x7fe0...01`, the sign or-ed back (PORTING rule 43).
2. **`np.cov(q.T)` takes `dsyrk`, not `dgemm`**: `X.T.conj()` of a real array is the same view, so `dot`
   sees a matrix times its own transpose (rule 44). The `+ 1e-12 * np.eye(2)` adds `+ 0.0` off the diagonal.
3. **scipy's Ward update is FMA-contracted in one particular way** (rule 45); `pdist` is plain.
4. **`fcluster(maxclust)` with k >= n numbers the points in index order**, not by the tree. With n = 2
   the Cython reads one element past `max_dists` (uninitialised); in practice that gives [1, 2] too.
5. **CPython's `sum()` over a mix of floats and numpy floats** (the frieze's row width: `max(np_ptp * si,
   label_width)` is a numpy or an exact float by which wins): compensated while the items are exact floats,
   plain from the first numpy float on (`kitnext::py_sum_mixed`).
6. **A Measure layer's colour is `#100F0F`** (uppercase, through `ink_style`); the drawing layer's is
   `#100f0f`.
7. **`np.linspace(p, q, 7)` with array endpoints** switches to `(i / div) * delta + start` for every
   coordinate when any step is exactly zero (`place_labels`' leader samples, `kitnext::seg_points`).
8. Not hit, recorded: `closest_approaches` takes the first of the k = 96 neighbours at the minimum far
   distance; on an exact distance tie cKDTree's order is its tree's, the port's the lower index (slice 2,
   trap 5). `_new_marks(src=...)` picks the nearest sample's `voice` / `r` the same way; no coordinate
   reads them.

### Speed (warm, this Mac, under load)

| setting | Python | Rust |
|---|---|---|
| numbered_atlas defaults | 350 ms | 26 ms |
| margin_chart defaults | 150 ms | 10 ms |
| specimen_plate defaults | 0.87 s | 99 ms |
| dance_triptych / river_taxonomy / rechain defaults | 112 / 226 / 420 ms | 26 / 23 / 27 ms |
| merged_shadow defaults | 1.3-2.2 s | 1.0-2.8 s |

merged_shadow is GEOS: the union of a few thousand strip triangles and bead discs, each buffered by
0.02 mm, then closed; Python makes the same calls through vectorised shapely. Rust measured slower than
Python on some runs under load: profile it on a quiet machine before trusting either number.

## Slice 5, part 3a: drawing_and_measure (done 2026-11-23)

**drawing_and_measure** draws in Rust with every control and as its measurement roles: a drift line whose
stretches are handed to machine grammars at its seams (`handover`), with its own measurement drawn beside or
along it (`annotate`). The chart's marks carry voice id "annotate", so a `wire` ink has role `chart`, and
`measure_role: chart` / `drawing` split it as Python does. Still `NotPorted`: `annotate` with `drawn_by` (it
needs `grammar.restyle`, part 3b), the `machine` voice (no built-in study uses it) and `diagram` / `grid`
(shape_atlas).

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/kitmachine.rs` | `voices_machine.py`: `resample`, `rdp`, `_rot`, `land`, `_dedupe`, the six grammars (`g_compass`, `g_ruler`, `g_stair`, `_motif` + `g_koch`, `_symbols` + `_rules` + `g_lsys`, `g_codebook` with its k-means), `speak`, `_kappa`, `choose_stretches` (seams, even, random, straight), `hand_over`, the `handover` modulator; `voices_machine_diagram.py`: `chart_tempo`, `draw_chart`, `shadow`, `_chart_marks`, the `annotate` modulator and its reach | 640 |
| `accel.rs` (+) | `det2` (`dgetrf`, then numpy's slogdet form), `solve2` (`dgesv`) | +65 |
| `nprandom.rs` (+) | `choice_noreplace` (Floyd's algorithm, the tail-shuffle branch for big populations), `shuffle` (a list) | +60 |
| `kit.rs`, `kitnib.rs`, `kitnext.rs`, `mod.rs` (+) | the two modulators registered, dispatched and given their reach | +10 |
| `src/bin/gesture-run.rs`, `parity/gesture.py` (+) | `--det`; the `choice_nr` and `shuffle` rng ops; `machine_cases` (`--machine`) | +160 |

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --machine` | kit specs match; rng 51 of 51 (now with `choice(replace=False)` and list `shuffle` ops); linalg 600 of 600; tanh 450,013 of 450,013; eigh 1,500 of 1,500; det 30,000 of 30,000. **169 identical bit for bit, 1 not ported (expected: `drawn_by`), 0 FAIL, of 170 cases**; Python 45.5 s, Rust 3.5 s over the identical cases, under load |
| 2 | `parity/gesture.py` (every slice) | rng, linalg, tanh, eigh, det as above. **1,521 identical bit for bit, 72 raise in both, 7 not ported (expected), 1 known divergent (slice 2's timing mass_width 30), 0 FAIL, of 1,601 cases**: `NO FAILURES (1 known divergent)`. Python 1,780 s, Rust 357 s over the identical cases, under load |
| 3 | `cargo test --release` | 82 passed, 0 failed, 1 ignored |

The 170 cases: the study's defaults and 4 seeds, the share at its bounds and middle, every first and second
machine, the chart's three choices, rows at bounds and middle, 6 sampled routes, 12 random settings, both
measurement roles; then forks on the recipe: each grammar alone at 3 seeds, at even / random / straight,
with unit 0.3 and 40 (stretch 400), stretch 2 at share 0.95; 10 grammar pairs; compass k 2 / 3 / 16; lsys
angle 5 / 90 / 175, five rule strings (empty, empty right-hand sides, a 9-symbol rule that hits the 900 cap,
nonsense, spaces and unknown keys) x depth 0 / 2 / 4; ruler overshoot 0 and 1.5; share 0 / 0.05 / 0.95; a
handover on a plain hand (no seams: the evenly spaced fallback), on a dance, a codebook on a 12-length line;
`annotate` with every chart x below / right / shadow, rows 1 and 12, split 0.1 and 0.8, the shadow's gap and
gain at their ends, label_h 8, a tempo chart after `timing`, annotate without the handover and twice, a pen
of 2 mm; `drawn_by` answers not ported.

### Traps found

1. **`np.linalg.det` is not the product of the LU diagonal**: numpy computes `sign * exp(log|u00| + log|u11|)`
   from `dgetrf` (PORTING rule 47). `g_ruler` compares it with 1e-6 to decide between a corner's
   intersection and its midpoint, so the product form would flip corners.
2. **`rng.choice(n, k, replace=False)` without `p`** (the codebook's seeds) is Floyd's algorithm then a
   bounded shuffle; `rng.shuffle` of a Python list (the random stretches) is `random_interval`, as
   `permutation` (rule 48).
3. `g_compass` and `g_stair` draw their `phase` even though `o.get("phase", rng.uniform(...))` never uses
   it when given: Python evaluates the default first. `handover`'s options never carry a phase anyway.
4. `np.cos` / `np.sin` of a float64 array are libm's on this Mac (0 of 200,000 differ), so the compass's
   headings need no SIMD port.

### Speed (warm, this Mac, under load)

| setting | Python | Rust |
|---|---|---|
| drawing_and_measure defaults (ruler + stair), fresh seeds | 0.29-0.55 s | 19-31 ms |
| codebook + compass, fresh seeds | 0.29-0.33 s | 20-25 ms |
| slowest grid cases (compass k 2, a long codebook line, lsys with 2 mm stretches) | 0.45-0.70 s | 24-57 ms |

## Slice 5, part 3b: ledger_straight and shape_atlas (done 2026-11-23)

**ledger_straight** (a hand drawing beside its ledger, the ledger redrawn by a second hand) and **shape_atlas**
(two charts of one line in a `grid`, drawn by a hand) draw in Rust with every control. `drawn_by` now works on
`measure_pair` (with `straight` and `straight_share`), `measure_next` (its `straight` roles) and `annotate`; the
`diagram` voice and the `grid` arranger are ported whole (cols 0 = the best common scale, common / cell, gap).
Still `NotPorted` in the measure family: `measure_pair` layout `wrap`, `measure_atlas`, `measure_answer`,
`measure_next_rehand`, `measure_next_duet`, the `machine` voice.

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/clothoid.rs` | `_research/clothoid.py` for open strokes at the default thresholds: `fit_stroke` with its memo, `_detect_corners`, `_mad_std`, `_diff_noise`, `_dp_breaks`, `_cumtrapz`, `_zone_weights`, `_true_arclength_grid`, the stage-2 `_Model` (Gaussian-smoothed ramp tables through scipy's `erfc`, the whitened least squares), `_greedy` (hill-climb, removal, insertion), `_segments_from`, `_classify`, `_abs_mean`, `_resolve_conflicts`, `_constraint_map`, `_polish`, `_verify_labels`, the corner angles, `_tiny_fit`, `_integrate_segments`, `_runs`, `reconstruct`, `_position_error` (with a k = 1 KD query); `curvature.py`'s `resample`, `smooth`, `curvature`, `kappa_s`, `integrate_kappa`; restyle's base path | 1,250 |
| `src/gesture/kitdrawn.rs` | `grammar.restyle`, `voices_machine_diagram.hand_drawn`, `chart_roles`, `straight_flags`, and the `drawn_by` step the modulators share | 190 |
| `accel.rs` (+) | `gram` (`A.T @ A`: `dsyrk`, upper copied down), `matvec_t` (`A.T @ y`: row-major `dgemv`), `gemm_tn2` (`dgemm`), `svd2_full` (`dgesdd('A')`), `solve_n` (`dgesv`) | +190 |
| `handdrift.rs` (+) | `generate_tokens` on one plain `Grammar` (restyle's call), the chain loop shared with the hybrid; `tokens_to_points` public | +15 |
| `kitmachine.rs`, `kitmods.rs`, `kit.rs`, `kitnext.rs`, `kitmeasure.rs` (+) | the `diagram` voice, `raw_drift`, the `grid` arranger with `native_bbox` / `refit(scale=)`, `drawn_by` wired into the three modulators | +210 |
| `study.rs` (+) | a hand control with `allow_none` and a null `none_value` takes null (`v == c.none_value`) | +2 |
| `parity/gesture.py` (+) | `--fit` (fits of the lines ledger_straight's hands redraw, plus random strokes), ledger_straight / specimen_plate `drawn_by` / shape_atlas cases in `machine_cases` | +150 |

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --fit` | **1,002 of 1,002 identical**: `fit_stroke`'s rms position error, length, step, corners, corner angles and every segment, `reconstruct`, restyle's base path (942 lines captured from 6 ledger_straight runs, 60 random strokes) |
| 2 | `parity/gesture.py --machine` | **all identical**: 217 of 217 before shape_atlas, then shape_atlas 36 of 36 (after the `allow_none` fix) |
| 3 | `parity/gesture.py` (every slice) | rng 51 / 51, linalg, tanh, eigh, det as before. **1,605 identical bit for bit, 72 raise in both, 5 not ported (expected), 1 known divergent (slice 2's), 0 FAIL, of 1,683 cases**; Python 2,297 s, Rust 765 s over the identical cases, under load |
| 4 | `cargo test --release --lib` | 82 passed, 0 failed, 1 ignored |

The new cases: ledger_straight's defaults, 2 seeds, every `straight` choice, `straight_share` and `amount` at their
bounds and middle, 6 sampled drawing hands and ledger hands (none = the machine included), 6 random settings;
forks: the chart drawn as kappa / route / phase / atlas, `straight` rules / rules+text / frame with share 0.3,
keep 0.04, the margin layout; `annotate` drawn by three hands (amount 0 to 3, keep 0.01 to 0.2) and in the shadow
layout; specimen_plate drawn by a hand with every `straight`; shape_atlas's defaults, drawn by the machine, a seed,
every control's bounds and samples, 3 random settings, the grid at cols 0 / 1 / 3, common and cell, gap 0 / 10 / 40,
the diagram as every other chart, with machines, without `aspect`, and a grid of drift voices.

### Traps found

1. **scipy's `erfc` is Cephes' with fused polynomial steps** (`polevl` / `p1evl` as `fma(a, x, c)`): 60,801 of 60,801
   match; the plain form misses 22 %. `np.exp` and `x ** 3` of float64 arrays are libm's `exp` / `pow`.
2. **`np.einsum("ij,ij->j", H, H)` has two kernels**: with 2+ columns a fused fold down the rows from 0; with one
   column numpy's NEON `sum_of_products_contig_contig_outstride0_two`: two lanes, blocks of 8 accumulated last pair
   first (`fma(a3, b3, acc)`, then a2, a1, a0), the tail in pairs with zero fill, then lane 0 + lane 1, added to 0
   (2,000 of 2,000). `einsum("ij,ij->i", d, d)` with 2 columns is plain `x * x + y * y`.
3. **`A.T @ A` is `dsyrk`** (numpy's matmul sees one buffer and its transpose), the upper triangle copied down so the
   matrix is exactly symmetric; `A.T @ y` is a row-major `dgemv`, `A @ c` the column-major one; a matrix with one
   column times a vector is numpy's no-BLAS inner loop (`0 + a * b`).
4. **Rust's `f64::cos` and `f64::sin` of one argument can be merged into `__sincos_stret`** (PORTING rule 2):
   `integrate_kappa` with `mid.cos()` / `mid.sin()` missed 22 of 1,002 fits in the last bit; `pyfloat::cos` /
   `sin` (never merged) fixed them. `kitmachine`'s compass headings now use them too.
5. A numpy float64 scalar `** 2` is libm `pow(x, 2.0)`, not `x * x` (as Python's float; 266 of 200,000 differ).
6. Python's `_FIT_MEMO` keeps 4,096 fits per process, so a recipe redrawn with another hand or `amount` refits
   nothing; Rust keeps the same memo (`clothoid::fit_stroke`), so the two are timed alike.

### Speed (warm, this Mac, under load)

| setting | Python | Rust |
|---|---|---|
| ledger_straight cases | 10-18 s | 6-11 s |
| shape_atlas defaults | 41 s | 23 s |
| `--fit`'s 1,002 fits, no memo | 77 s | about 47 s |

The fit is BLAS-bound: every greedy step solves the whitened least squares (`dsyrk` of an n x k matrix, n up to
4,000 samples, then `dgesv`), and Rust makes the same calls numpy makes. A faster fit would have to change the
numbers (an incremental Cholesky, say), which parity forbids; the memo is what makes a redraw with another hand fast.

## Slice 6, part 1: river_zoom and limb_signs (done 2026-11-23)

**river_zoom** (the far Amazon stem, zooming in and out along itself) and **limb_signs** /
**limb_signs_levitation** (one limb's dance line writing, where it holds still, what another limb did) draw in
Rust with every control. 27 of the 31 built-in studies now draw in Rust. Still `NotPorted`: river_zoom's second
mode (`line_source: relay`: the `hdist_zoom` voice and `lcorp_ink` renderer), `revisit_glyph` with `pick:
turning` (a complex `exp` sort key), a river stem that is not frozen (Python reads the local GRWL corpus, which
the app never has: both raise).

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/kitrzoom.rs` | `voices_rzoom.py`: `zoom_shape` (push, pulses, drift, dive, steps, ramp_in, ramp_out, swell, breath), `heading_profile`, `_theta_at`, `_sigma_index`, `pace_warp`, `magnify`, `_steer`, `_thin`, `shrink_fit`, `window_frames`, the voice; `arrangers_oehlen_found.rotate`, `stem` | 470 |
| `src/gesture/kitrevisit.rs` | `voices_revisit.py`: `holds`, `excursion`, `_dedupe`, `host_line`, the `revisit_glyph` voice; `renderers_revisit.revisit_nib` | 330 |
| `library.rs` (+) | the `river_stems` loader (through the policy gate, memoised) | +40 |
| `npmath.rs` (+) | `percentile_f32`: `np.percentile` of a float32 array | +20 |
| `kit.rs`, `mod.rs`, `kitmods.rs` (+) | `Ink.name` (the Flexoki pen an ink names); a voices study with its own `inks` layers each ink by its pen's index; `studies.active` for a study's first mode; the new modules registered | +60 |
| `parity/gesture.py` (+) | `slice6_cases` (`--slice6`) | +70 |

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --slice6` | **168 identical bit for bit, 5 raise in both, 1 not ported (expected), 0 FAIL, of 174 cases** |
| 2 | `parity/gesture.py` (every slice) | **1,775 identical, 75 raise in both, 5 not ported (expected), 1 known divergent, 0 FAIL, of 1,856 cases**; Python 2,927 s, Rust 879 s over the identical cases (median 8×) |
| 3 | `cargo test --release --lib` | 82 passed, 0 failed, 1 ignored |

One earlier full run stopped with `gesture-run` exiting 101 (a Rust panic; stderr was not kept). It did not come back in two direct reruns of the same 1,856 cases or in the full run above. The likeliest cause is a rayon thread-spawn failure on the shared, loaded machine, but that is not proven. If it comes back, rerun `target/release/gesture-run` on the saved cases with `RUST_BACKTRACE=1` and keep stderr.

The cases: each study's defaults, 4 seeds (river_zoom), every control at its bounds and middle, every choice,
6 sampled trails, 8 random settings; river_zoom forks: every schedule x free / steer, step headings,
smooth_w 4 and 12 (zoom 80), steer with angle 75, turn 10 mm, valley 20 and 400, the far scale at 3 with
100 mm, zoom 1, start 0.95 with river 0.02, pace 1, steps with one level, 8 pulses, the window mode at
2 / 5 / 12 frames, pan +-1, spans 100 and 8,000, two river_zoom parts in a grid, rank 3 and tile SB18 (raise
in both); limb_signs forks: with others / none, rows, draw stops, close carry, true size, all limbs, no ramp,
12 glyphs, spread 0, a 5 s window, merge 0, short figures, r_glyph 2, a 3 mm nib at -60, every nib style, the
inks swapped, voice 1 alone, a pen the study lacks (raises in both), pick turning (not ported).

### Traps found

1. **`np.percentile` of a float32 array is float32 arithmetic throughout**: `q = 90 / float32(100)`, the
   virtual index `(n - 1) * q`, gamma and the lerp are float32 (3,000 of 3,000; the float64 form matches 13 %).
   The dance trails are float32 in their npz; `host_line` converts the host's speed with `np.asarray(..,
   float)` but takes the other limbs' `vref` from the raw arrays (`npmath::percentile_f32`).
2. A study with `modes` in its first choice resolves exactly as the study without them (`studies.active`): the
   switch's value is dropped from the values.
3. A voices study's own `inks` tag every ink by the pen it names (`engine.render_voices_styled`); an ink naming
   another pen raises ("the drawing uses the pen ...").

## Slice 6, part 2a: found_ground (done 2026-11-23)

found_ground draws bit-identical in Rust: every control, its grid, and 50 forks of the arranger (made lines
that grow out of a found contour, rigid or bridged, flipped or not; searched covers in every shape and mode;
`ride_gap` 0; drawn cover edges; every `late_borrow`, `cover_cuts` and `cover_use`; extreme steps, stubs, crops
and boxes; other pens with the study's inks widened).

### What was built

- `kitfound.rs` (new): the kit helpers `arclen`, `resample`, `tangents`, `bridge`, `join`; `Ground` and
  `negotiate` (windows, grow, `best_contact`, the ride with its tangent exit and `disp` easing back);
  `cover_polygon` (cut / torn / sheet); `boundary_runs`, `split_by_covers` (as `Covers`, the unions built once
  per sheet: GEOS gives the same union every call), `clip_rect`, `rect_polygon`; the `oehlen_found_river`
  voice; the `oehlen_found` arranger (text words cut whole by union-find, tinted by their centre) and the
  `oehlen_found_ink` renderer. `FLEXOKI` is the arranger's 17-pen table, now the layer colour table for a
  study's own inks (`studies.flexoki()` is this table).
- `kit.rs`: `Meta` gains `plate_role`, `of_role`, `ink`, `pen`. `kitnext.rs` writes `plate_role` on
  measure_next's chart marks (the arranger never rides or cuts a label as a contour).
- `kitrzoom.rs`: `stem` and `principal_axis` shared with the river voice.

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --slice6 --only found_ground` | **90 identical bit for bit, 3 raise in both, 0 FAIL, of 93 cases** |
| 2 | `parity/gesture.py --slice6` | **260 identical, 6 raise in both, 1 not ported (expected), 0 FAIL, of 267 cases** (Python 326 s, Rust 39 s) |
| 3 | `cargo test --release --lib` | 82 passed, 0 failed, 1 ignored |

Python 28 s, Rust 4.5 s over the found_ground cases (median 7x).

### Traps found

1. `np.einsum("ij,ij->i")` with 2 columns is plain `a0 * b0 + a1 * b1` (measured on 200,000 rows: 0 differ;
   either fused form differs in about 2.4 %).
2. `cKDTree.query_ball_point` for one point returns tree order; `best_contact` keeps the first strict
   minimum of `dist - 2 |cos|`, so index order gives the same contact unless two candidates tie exactly. None
   did in 93 cases. If one ever does, the stream parts at that ride.
3. shapely's binary predicates use a prepared FIRST argument only: `intersects(segs, boundary)` with the
   boundary prepared is a plain intersects. `intersects_xy(g, x, y)` is a prepared intersects of a point.

## Slice 6, part 2b: listen (done 2026-11-23)

**listen** ("Lines that listen") draws bit-identical in Rust with every control: its grid (4 seeds, every
control at its bounds and middle, 8 random settings), each of the study's five `relations` choices and
every relation alone or in pairs at 3 seeds, the void and the river forced on and off, pens 1 to 4
(1 = mono, no mode draw), density 0.2 and 0.8, four other frames (landscape, tall, strip, small), three
hands, a part list with no hand (the pool fallback), and a voice alone. Every relation kind, all three
translate styles (ruled / meander / hand), the void cutting and being crossed, weave and yield all fire
in these cases (counted from Python's score).

### What was built

- `kitlisten.rs` (new, about 1,000 lines): the `Composer` (palette, modes, flow, bold), `hand_line` /
  `river_line` (internal parts 400 + k / 460 + k, voice specs validated as `_module_spec` does), the
  speaker and river acts, `pick_gesture` with the crowd test, `_borrow` (imitate, `amplify`, `ruled`,
  `meander`, `in_hand`), `listener` (splice, rotate, both sides, `fit_tails`, `_coverage_cost`),
  `refuser` with `detour` (buffer union halo, ring walks), `echo` / `echo_spot`, `calm` (`push`,
  `similar_to`), `nest` (EDT candidates, ray hits), `bind` (Hermite), `place_mask`, `apply_mask`,
  `overlaps` (GEOS intersections, project, weave / yield gaps), `_gapped`, the arranger.
- `scipy.rs`: `distance_transform_edt` (exact Felzenszwalb-Huttenlocher on integers) and
  `binary_dilation_cross` (default structure, iterations).
- `kitfound.rs`: `cover_polygon` shared. `kit.rs`: the arranger registered.
- `parity/gesture.py`: `listen` in `SLICE6_STUDIES` with its forks; `--listenf` (the facility check).

The score (`_score.Score`), `empty_spot` and `s_offset` never reach an ink and draw nothing from the
stream, so they are not built.

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --listenf` | `np.argsort` 240 of 240 (tie-heavy score grids; `empty_spot` turned out unreached), `distance_transform_edt` + `binary_dilation(iterations=2)` 120 of 120 |
| 2 | `parity/gesture.py --slice6 --only listen` | **117 identical bit for bit, 0 FAIL, of 117 cases**; Python 65.8 s, Rust 8.3 s (median 8x) |
| 3 | `cargo test --release --lib` | 82 passed, 0 failed, 1 ignored |
| 4 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 |

### Traps found

1. `distance_transform_edt` returns `sqrt(dy^2 + dx^2)` of integer offsets, so any exact EDT gives its
   bits; the indices (and their tie order) are never used here.
2. `np.searchsorted(sa, s1)` can return `len(out)`, and the Python slice `out[i0:i1 + 1]` clips (a refuse
   piece of one point, later dropped). The first Rust slice panicked there (exit 101, now fixed); it was
   this port's own bug, not the earlier unexplained exit 101.
3. `{"imitate": _u(..), "exaggerate": _u(..)}.get(kind, _u(..))` draws all three gaps, whatever the kind.
4. `shapely.contains_xy` is a prepared point test: any exact test gives its answer.

## Slice 6, part 2c: arch (done 2026-11-23)

arch is ccolour's whole composer (`decide`, `pen_plan`, the `found_play` core with `rules` and
`contagion`, the colour events) plus its four revived roles. Traced over 16 settings: about 2,000
executed Python lines new to the port (arrangers_arch 498, ccolour 444, contagion 328, rules 279,
found_play 259, voices_accrue 150, voices_machine's voice, voices_passage 9, renderers_arch 21). Its
found matter is only river and machine lines (every chart is converted), so contagion's plate / chart
branches are unreached. Python itself raises for some settings (`unknown voice 'mutual'` /
`'river_loops'`: the counterweight's kinds that only the Synthesis kit registers); Rust must raise there.

Done and checked so far (each bit-identical):

| piece | file | check |
|---|---|---|
| cKDTree's build permutation (libc++ `nth_element`, plain `<`, scipy's `< split` partition, the `nextafter` nudge, sliding midpoint) and single-point `query_ball_point` order (= `tree.indices` filtered: the traversal is in order) | `kdtree.rs` | `--kdtree`: 600 of 600 permutations, 12,000 of 12,000 queries |
| `Ground.near` now in cKDTree's order (was index order) | `kitfound.rs` | found_ground 90 of 90 again |
| `np.linalg.eigvalsh` = `dsyevd('N', 'L')` | `accel::eigvalsh2` | `--eigh` (now 12 values per case) 1,500 of 1,500 |
| the `machine` voice | `kitmachine::machine` | 19 forks (every grammar x 3 hands, `source_part`) |
| the `accrue_walk` voice and `free_opening` (its walk at the 3966 recipe) | `kitaccrue.rs` | 14 forks (habits, routes, recall off, exhaust, c_rate 0) |
| the `found_play` arranger: rules R1 to R5 (entry with the edge stair or grown from a found end, exit motif / `become`, weight with the carry break, the torn cover on the densest passage, `_emit` with cut tags), contagion's walk (listening windows, rides, river and caught-hand infections in whole bends, the carrier), `river_grammar` with its 3-round calibration, `gen_meander` (`multivariate_normal`), `hand_gen`, calls answered and refused | `kitplay.rs` (registered as a kit arranger for its own checks) | 27 forks: 46 river and 72 hand infections, 13 answers, covers cutting made lines, both R2 exits, both R3 kinds |

Measured, not yet used: `Generator.multivariate_normal(mean, cov)` (contagion's river bends) is
`z @ (u * sqrt(s)).T + mean` with `u, s = svd(cov)` (numpy's full `dgesdd`), z two standard normals, the
product plain (20,000 of 20,000; both fused forms miss).

| ccolour (`decide`, `pen_plan` in every mode, `act_core`, `act_counter`, `container_polygon`, `colour` with every event and `nearest_other` in tree order, `_settle`, `_split`) and arch (`plan_arch`, `steer` / `tokens` / `turns`, the danced chain under `timing`, the swell intruder with its duet through `answer_mark`, the passer from free3966 / meander69 / belt, `figures` / the flicker), the `arch_ink` renderer | `kitarch.rs` | arch: its grid, every family alone and in pairs, acts, duet forced, density 0 / 1, pen modes forced, 4 frames, 24 more seeds: **100 identical, 9 raise in both** (the counterweight's `mutual` / `river_loops`, unregistered in this kit, raise in Python too), 0 FAIL of 109 |

Counted from Python's log over these cases: every family (danced 78, swell 78, flicker 70, passer 59),
every pen mode, counters accrue / knot (and the two that raise), 32 duets, 178 flicker figures, every
colour event (carry 187, spill 107, ride 16, contact 14, reverse 6, answer 1), every passer source,
river and machine found matter.

### Traps found

1. **cKDTree's single-point `query_ball_point` is in tree order**, and its traversal is in order, so it
   is `tree.indices` filtered (PORTING rule 56). The build: libc++ `nth_element` at the middle with a
   plain `<`, then scipy's own `< split` partition; on a tie at the median the split is nudged to
   `nextafter(split, +inf)` and partitioned again, then the sliding-midpoint rule. ccolour's
   `nearest_other` takes the FIRST hit, so this order decides pens.
2. **Accelerate's `ddot` groups its sum by the pointers' alignment.** numpy's `np.convolve(x, k,
   "same")` end windows are `ddot` calls whose kernel pointer starts `n_left - i` into the kernel; the
   same values from offset 0 differ (560 of 900 end windows), numpy's offsets match 900 of 900. The full
   windows are `small_correlate`, a FUSED left fold, for kernels up to 11 taps (not 8), `ddot` past that
   (PORTING rule 55). Found as a one-step token shift in the passer (a straight line start: turning
   ~1e-14, so the last bits decided `a[i] <= quantile`). `kitmeasure::convolve_ones_same` (slice 5)
   now uses the same offsets and the fused fold up to 11 (its ones kernel made the fold the same).
3. `Generator.multivariate_normal` is `z @ (u * sqrt(s)).T + mean`, plain, with numpy's full svd.
4. `np.round(x, 4)` is `rint(x * 1e4) / 1e4`; `np.linalg.eigvalsh` is `dsyevd('N')`.
5. Python raises for some arch settings (`unknown voice 'mutual'` / `'river_loops'`: the counterweight's
   kinds only the Synthesis kit registers); Rust raises at the same point (`kit::module` of the voice).
6. Not hit, recorded: `cKDTree.query(x)` indices on an exact distance tie (accrue's paper memory,
   ccolour's contact event, found_play's emit under a cut cover) take the lowest index; cKDTree's own
   best-first order there is not reproduced. A steered source shorter than its smoothing window (numpy
   swaps the operands) raises "not ported" instead of guessing.

### Full run after arch

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py` (every slice) | rng 51 / 51, linalg 600 / 600, tanh, eigh (with eigvalsh) 1,500 / 1,500, det 30,000 / 30,000. **2,139 identical, 87 raise in both, 5 not ported (expected), 1 known divergent (slice 2's timing mass_width 30), 0 FAIL, of 2,232 cases**: `NO FAILURES`. Python 3,223 s, Rust 871 s (median 8x) |
| 2 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 |
| 3 | `cargo test --release --lib` | 82 passed, 0 failed, 1 ignored |

The run also re-checked slice 5 after `kitmeasure::convolve_ones_same` got numpy's offsets: still identical.

### Speed (warm, this Mac, under load)

| setting | Python | Rust |
|---|---|---|
| arch defaults (11,180 points) | 2.5 s | 0.6 s |
| the 100 identical arch cases | 183 s | 49 s (median 4x) |

What is left is mostly GEOS (nib and swell renderers, found_play's buffers) and the river grammar's
calibration (three generated rivers of 1,500 mm measured again), exactly the calls Python makes.

## Slice 6, part 2d: the sampler and river_zoom's relay mode (done 2026-11-23)

All 31 built-in studies now draw in Rust. **river_zoom** draws in both of its modes (the river, and the relay of
hands), and the **Sampler** draws every seed: the combination its seed samples from the library's pools, or, for a
kept layer, the combination the layer stored (`sampled`).

### What was built

| file | what it ports | lines |
|---|---|---|
| `src/gesture/kithdist.rs` (new) | `voices_hdist.py`: `ladder` / `_cross` / `scales`, `hand_zoom` (calib R and ladder, the valley straightening, fixed zoom / far scale), `fitted_zoom` (source hand: the drawn length and course set for the box), `relay_zoom` (hands in turn, seven starts tried per hand, turned to continue the heading), the `hdist_zoom` voice; from `voices_lcorp.py`: `hand_chain`, `resample`, `profile`, `turn_length`, `magnify_lod` (the level-of-detail camera: 15 smoothed headings blended by sigma), `_len`; `np.geomspace`; `renderers_lcorp.lcorp_ink` (by none / voice / part, runs merged under `min_run`) | 420 |
| `src/gesture/kitsampler.rs` (the draft, checked and finished) | `sampler.py`: `library_pools` (`_generative` = policy generative AND through the policy gate, so the corpus rule applies: the draft's `generative_ids` lacked it), every `sample_*` in Python's draw order, `repair`, `summarize`, `tidy`, `sample`; `studies.sample_key` | 380 |
| `src/gesture/kitpoly.rs` (+) | `poly_scatter` with `_unit_pieces` and `_fill` (cut / restate pieces, bleeders, pull to the edges, quarter / voice turns, annotation) | +150 |
| `src/gesture/kitchorus.rs` (+) | `prosody_renderers.coil`, `coil_rings`, `_ring_start` (spiral and rings) | +100 |
| `src/gesture/kitnib.rs` (+) | the field presets `bands` and `radial` (`regime_field.bands` / `radial` / `_noise_1d` / `_soft_levels`); `axis` and `margins` still answer `NotPorted` (no study or sampled recipe reaches them) | +90 |
| `src/gesture/study.rs`, `mod.rs` (+) | engine `sampler`: `sampler_spec`, `_sampler_recipe`, `run_recipe` (the stored combination when `sampled.of` is this recipe's `sample_key`, else a fresh sample; both through `_kit_recipe`); `studies.active` for every mode (a non-first mode draws its own recipe and controls; `check_study` checks every mode) | +90 |
| `src/pyfloat.rs` | `pow` hides its base from LLVM too (trap 1) | +3 |
| `src/bin/gesture-run.rs`, `parity/gesture.py` (+) | `--sample` / `--sampler` (sampled recipes compared as JSON before anything is drawn); relay, sampler, coil, poly_scatter and field preset cases | +190 |

### Checks run

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py --sampler` | **417 of 417 sampled recipes identical** (seeds 0-199 drawn and clean, four big seeds, three seeds on three other frames) |
| 2 | `parity/gesture.py --slice6 --only relay` | **60 identical bit for bit, 2 raise in both, 0 FAIL, of 62** (one case first differed by 5e-12 mm: trap 1) |
| 3 | `parity/gesture.py --slice6 --only sampler` | **66 identical, 7 raise in both, 0 FAIL, of 73** |
| 4 | `--only coil`, `--only poly_scatter`, `--nib --only "field preset"` | 17 of 17, 28 identical + 1 raise in both of 29, 4 identical + 1 not ported (axis) of 5 |
| 5 | `parity/gesture.py` (every slice) | rng 51 / 51, linalg, tanh, eigh, det as before. **2,314 identical bit for bit, 98 raise in both, 4 not ported (expected), 1 known divergent (slice 2's timing mass_width 30), 0 FAIL, of 2,417 cases**: `NO FAILURES`. Python 3,964 s, Rust 1,126 s (median 7x) |
| 6 | `parity.py` | `ALL BIT-IDENTICAL`, exit 0 (with the `pyfloat::pow` change) |
| 7 | `cargo test --release --lib` | 82 passed, 0 failed, 1 ignored |

The relay cases: defaults, 4 seeds, each relay control at its bounds and middle (hand size, zoom depth), 6 sampled
hand lists, 8 random settings; forks on the mode's recipe: calib ladder (with valley 0 and 40, far_min above far_max),
fixed zoom and far scale, reveal 0.4 and 0, res 0.1 and 2, pace 0 and 1, angle 45, drawn 600 and 6,000 mm, valley_R 0
and 8, one hand and six; `source: hand` (fitted_zoom) with schedules push / pulses / breath, span 0 and 1, fill 0 and
0.5, valley 0, calib ladder, 300 mm; the ink by none / part, min_run 0 and 50, one ink, an empty ink list, pen 1.5; an
unknown hand and an unknown line source raise. The sampler cases: seeds 0-23 and 13 seeds picked to reach every module
the sampler adds (poly_scatter, coil, bands, radial, restate, a handover, a machine wire, annotate with and without
`drawn_by`), half of them clean, three big seeds, three frames, a kept layer drawing its stored combination, two
whose `sampled` no longer matches (sampled afresh), and 6 raising recipes. Then coil on bold_swell (16 forks) and on
a nib voice, poly_scatter on three_voices (28 forks), bands and radial on two_voices.

Over 400 seeds, 115 sampled recipes (29 %) reach a module that was not ported before this part: poly_scatter 60,
bands 30, radial 25, coil 16.

### Traps found

1. **LLVM rewrites `pow(10.0, y)` into `exp10(y)`** (and `pow(2.0, y)` into `exp2(y)`) when the base is a constant,
   and those are not libm's `pow`. `geomspace(0.5, ...)`'s level 11 came out one ulp high, the stack row it picked
   differed in its last bits, and the whole relay line moved by 1e-14 (5e-12 mm after the fit). `pyfloat::pow`
   now passes the base through `black_box` as it already did the exponent (PORTING rule 57). Every other parity
   check is re-run on this change (rows 5 and 6).
2. `np.geomspace` = `10 ** linspace(log10(a), log10(b))` with both ends set back exactly (3,000 of 3,000).
3. The sampler's pools are not `studies.library_ids`: `_generative` also runs the policy gate (the corpus rule);
   `summarize` (the recipe's label) draws nothing and reaches no ink.
4. `relay_zoom` re-runs `hand_zoom`'s source analysis for each of its seven starts; it depends on the hand alone, so
   Rust does it once per hand (same numbers, a third of the work).
5. A non-first mode is its own study for validation: Python's `check_study` validates every mode's recipe and
   controls before resolving the chosen one; Rust now does the same (`mod.rs`).

### Speed (warm, this Mac, under load)

| setting | Python | Rust |
|---|---|---|
| river_zoom relay defaults (4 hands) | 8.1 s | 1.4 s |
| relay, six hands | 10.6-13.1 s | 1.9-2.3 s |
| relay, `source: hand` | 0.2-0.6 s | 0.2-0.6 s |
| the 66 sampler drawings | 253 s | 81 s (median 5x) |

The relay is magnify_lod's 15 smoothed headings per hand per start (wide gaussian filters over 20,000 samples) and
the eigen-axis; Rust makes the same calls. The sampler's slow seeds are its `drawn_by` annotations (the clothoid
fit, slice 5 part 3b) and nib inks, as in the studies they come from.

## What is left after slice 6

- **Not ported, answering `NotPorted`**: measuring devices (slice 7), field presets `axis` and `margins`,
  `revisit_glyph` with `pick: turning`, `measure_pair` layout `wrap`, `measure_atlas`, `measure_answer`,
  `measure_next_rehand`, `measure_next_duet`. No built-in study or sampled recipe reaches any of them except
  devices.
- **Registering `gesture_studies` in `modules::sources()`** ((f) said: when every study is ported). Every study
  is now ported, but `parity.py` would then check the stored layers of real projects, which may carry devices
  (still `NotPorted`) and older kept snapshots. That is a decision for Ian and the app side, not taken here.
- The one known divergence (slice 2, `cKDTree` tie order in `penrender.chain`) is unchanged.

### Notes for whoever continues

- The earlier unexplained `gesture-run` exit 101 was not seen again in this session's two full runs. The
  one panic this session hit was this port's own slicing bug (listen, trap 2), found by rerunning
  `target/release/gesture-run` on `~/Library/Caches/axengine-parity/gesture-cases.json` with
  `RUST_BACKTRACE=1` and stderr kept: `parity/gesture.py` captures stderr and does not print it, so do that
  first if it recurs.
- `cKDTree.query(x)` (k = 1) indices on an exact distance tie and the k = 64 query order are still not
  reproduced (slice 2's one known divergence); `kdtree.rs` has the build, so the k-NN traversal is the
  remaining piece if anyone wants that last divergence gone.

## Synthesis (slice 9, branch native/rssyn, 2026-11-23): handoff

**State (slice D2 done, 2026-11-24).** Every measuring device the Synthesis bench offers draws in Rust,
bit-identical: the six general devices (D1, `devices.rs`) and the process devices (D2): `meas_*` in `devmeas.rs`,
`mdoc_*` in `devmdoc.rs`, their readers in `devread.rs`. The one reading left to Python: `mdoc_provenance` on a
sealed `listen` / `arch` composer's hand-less lines ("not ported"). Every listen, arch and ccolour writer score
draws in Rust, as before. Last full run (after D2): `parity/rssyn.py` 901 identical, 47 raise in both, 2 not ported,
0 FAIL of 950; the full `parity/gesture.py` `NO FAILURES` (2,314 identical, 1 known divergent):

`src/gesture/synth.rs` plays a v2 score exactly as `SynthesisSource().generate(SynthesisParams(**p))`
does, with its preview styles and extra; `synrel.rs` and `synlisten.rs` hold the relations. Bit-identical on every
case drawn (227; 31 raise in both), the fast mode pinned off. Results, speed, the fast mode and the app change:
`RESULTS-rssyn.md`.

| slice | what | state |
|---|---|---|
| A | `_synth.validate` / `run` / pins / `_keep_meta` / own-pen jobs, sealed composer layers (`kit::run_sheet`), `engine.layer_paths` / `clip_to_frame` / `played_summary`, `relations_base`, `relations_aware`, `relations_aware_more`, `modulators_place` | **done**, bit-identical |
| B | `relations_listen` (all nine), on `kitlisten`'s helpers (made `pub(crate)`) | **done**, bit-identical, 20 listen-writer scores among the cases |
| C | `relations_ccolour` (all thirteen, `synccolour.rs`), `catch`'s walk with the chart's plate regime (`kitplay.rs`), cKDTree's `query` tie order (`synrel::Grid`) | **done**, bit-identical: every arch writer score, the ccolour writer's voice-free ones |
| C2 | the ccolour writer's voices `gmorph`, `morph_handover`, `passage` (`kitmorph.rs`; identical in both kits, so in `kit::PORTED`), `Grammar.draw`'s `knn` / `weights` path (`handdrift::Grammar::draw_knn`), each library hand's training strokes (`Grammar::strokes`), `catch` with `legend` | **done**, bit-identical: every ccolour writer seed (17) and ccolour-4545 draw in Rust. `voices_rivers` (no writer uses them) still "not ported" |
| D1 | the device layer: `devices.check_specs` (table-driven from `data/syn_specs.json` "devices", exported from the frozen registry and the bench's catalogue), `apply_devices` (over / under / margin / beside, each beside panel growing the frame in turn, seeds, under inks first), the app's note per device (`KitError` -> `error`, nothing drawn), `layer_paths`' Measure group (first when every device sits under), `measure_colour`, `show: measure`, the extra's `devices` / `measure_layer`; the general devices `scale_ruler`, `density_isoline` (Pillow wide lines + BOX by 8, `gaussian_filter` constant, `map_coordinates`, marching squares in dict order), `heading_rose`, `arc_ticks`, `survey_marks` (principal axis through `eigh`), `misfit_grid` | **done**, bit-identical, `--group devices` (114 cases) |
| D2 | the process devices: `devices_meas_read` (units by line / step, who spoke each line, families, the played score, `layer_marks`), `devices_mdoc_read` (layers in drawing order, crossings from the log or the geometry census), the seven `meas_*` and six `mdoc_*` (`mdoc_unheard` / `mdoc_sympathy` replay the written score: `synth::replay`) | **done**, bit-identical: `--group process` (316: 314 identical, 2 not ported by design), `--group events` (188 of 188: every earlier score's events' `at` / `s`). Left: `relations_dig`, `mdoc_outcomes`, `complete_params`, `mdoc_provenance` on a sealed listen / arch composer |

**How a fresh helper continues.**

1. `.venv/bin/python native/engine/parity/rssyn.py` (about 20 min under load, Python is most of it; `--group NAME`
   for one of fixtures, aware, score, pins, sealed, raise, listen, ccolour, morph, devices, process, events; `-v` per case; `--only TEXT`). It must
   end `NO FAILURES`. A label holding `[draw]` must draw in Rust ("not ported" is a FAIL there): when a ccolour
   voice lands, give the ccolour writer's `nocatch` cases the tag too (`ccolour_cases`, `tag = ...`).
   `--group morph` holds slice C2's cases (each voice with every dial forked, the legend colouring).
2. (D2 done.) What is left is small and no writer reaches it: `relations_dig` and `mdoc_outcomes` (relations),
   `complete_params` (Keep), and `mdoc_provenance` on a sealed `listen` / `arch` composer, which needs the inner
   score (`kitlisten` / `kitarch` would have to build `_score.Score` as Python's arrangers do and `synth::grow_layer`
   keep it, with the kit marks' own `layer` meta for `inner_layer`) or the arch plan (`marks[0].meta["arch"]`).
   A process device gets [`devread::Sheet`]: the marks, the inks with their part and colour, the played score
   (`Played`, rebuilt from the validated score and the log as `_synth.played_score` does), the library, the river
   stems the run used. Mark meta is `{**kit meta, **score tags}`: `devread::mstr` reads the score tags (`Meta::syn`)
   first, then the typed kit fields. `parity/rssyn_log.py GROUP` diffs the played log field by field (Rust writes it
   into the extra under `AXENGINE_SYNLOG=1`): run it after any relation change, since only the devices see `at`/`s`.
3. Speed: `morph_handover` is only about 4x (its proposals regrow two hands' chains each time: the chain's
   draw, a distance over the whole pool and numpy's introselect per token, shared by every hand voice).

**Traps found.**

1. scipy's multi-point `query_ball_point` (a 2-D array of points) returns each list **sorted by index**
   (`return_sorted=None` sorts multi-point queries); the single-point query is in tree order (rule 56). sympathy
   uses the multi-point form. `query(k=1, distance_upper_bound=r)` is strict: `d < r`, else (inf, n).
2. Python decides two things by object identity: a sealed layer whose marks no relation replaced keeps its
   composer's own inks, and `_keep_meta` keeps a mark whose tags already match. Marks travel as `Arc<Mark>` and
   `Arc::ptr_eq` is that test; every relation returns the input `Arc` for a mark it leaves alone, exactly where
   Python returns the same object.
3. `_tag` overwrites the kit's own `of_role` with the layer's role (`{**meta, **tags}`), and the kit's renderers
   read the typed `meta.of_role`: the executor sets both (`synth::tagged_mark`).
4. `_piece` (listen) builds marks with FRESH meta: the kit's typed meta is reset with it (`Meta::default()`).
5. engine.py rebinds `INK` to a tuple after reading it, so a layer whose pen is not a Flexoki name raises at
   `Layer(color=...)`; Rust raises there too.
6. Debug builds only: `nprandom::choice_noreplace` underflowed at `j - pop + size` (release wraps to the right
   index); now `j + size - pop`, same values.
7. (slice C) cKDTree's `query` (k = 1) on an EXACT distance tie keeps the first point its traversal meets. Points
   with identical coordinates always share a leaf (every split sends equal coordinates the same way) and a leaf is
   scanned in `tree.indices` order with a strict `<`, so the tie goes to the lower `tree.indices` position, not
   the lower index. `synrel::Grid::nearest` now breaks ties by that rank (`kdtree::KdOrder`). It mattered as soon
   as `catch` drew: its bold / hairline pieces share their boundary points, and `accompany` heard them
   (arch seeds 2 and 233 moved 0.28 mm and 8e-6 mm before the fix). Ties between distinct points at the same
   distance are still taken by that rank, which is only right when they share a leaf; never seen.
8. (slice C) `length_R` (the hand / drift voices' length, read by `answer` and `catch` from the mark's meta) is a
   typed field, `Meta::length_r`, set in `kitmods::drift_marks`. Another voice that writes `length_R` into its
   meta in Python would need the same.
9. (slice C) Events matter only through `played_summary` (outcome counts, and `budget` spending non-neutral
   ones), so `catch`'s rule log is ported as outcome names only (`R3_fire`, `R2_break`, `R1_fire` per run after the
   first, ...); exit_motif now also returns its R2 event and the found part it plays (`motif_from`, which `carry`
   reads for code 5).

10. (slice C2) `Grammar.draw(weights=)`: a followed record (p_follow) is accepted by one more `random() <
   weight`, and when every neighbour weighs under 0.2 the k-NN pool is widened ONCE to 4k (a second
   argpartition of the full distances) before the weighted `choice`. `gmorph` passes the weights callback on
   every draw, even with no dial set (all weights 1): the choice still goes through `choice(k, p=)`, not
   `integers(k)`, so it draws differently from the plain chain.
11. (slice C2) `hand_tables` and `character_distances` read `Grammar.strokes` (the training strokes as token
   lists): library hands now keep them (`_strokes` verbatim, else the even-sid records grouped by stroke).
12. (slice C2) passage's route goes box -> fractions -> `_dense` (fractions * w + x0 again): not an identity in
   floating point, reproduced as written; its `chunk_start` is `(arc_done + L) - L`, not the old `arc_done`.
13. (slice C2) the channels `src_corner`, `src_bend`, `src_turn`, `src_length`, `stage`, `section`, `n_sources`
   (and `thread`, voices_rivers) are "nearest" (`kitnib::interp_channel`); every kit registers them at import.
14. (slice C2) handover / passage query cKDTree for an INDEX twice (`near.query(pos)`, the recall's
   `memory.query`): `kitmorph::Nearest` scans exactly and, only on an exact distance tie, builds the tree's
   `indices` order (trap 7's rule).
15. (slice D1) `np.einsum("n,ni,nj->ij", L, c, c)` (survey_marks' second moments) is a fold from 0 of
   `fma(L * c_i, c_j, acc)`: `sum_of_products_three`'s `temp + out` is contracted by the compiler. Measured on 847
   segments: the unfused fold, pairwise, 8192-chunks and 2 / 4 / 8 accumulators all miss. `np.einsum("nm,nmk->nk")`
   (misfit_grid's gradient) is an FMA per term too (`stride0_contig_outcontig_two`, NEON `vfmaq`).
16. (slice D1) Pillow's `resize(BOX)` by an exact factor 8 on an `L` image is integer arithmetic: coefficients
   exactly 2^19 of 2^22, so each pass is `(sum + 4) >> 3`, rows first (`devices::box_reduce`).
17. (slice D1) the app's device memo (`devices._MEMO`) outlives `engine.clear()`; the harness clears it so Python's
   times are honest. It never changes a line.

18. (slice D2) CPython 3.12+'s built-in `sum()` of floats is Neumaier-compensated (`pyfloat::sum`), not a left
   fold: `Unit.length`, `meas_roll`'s total, the bar's lengths and `detour`'s `s0` all moved an ulp (and a
   stretched note 0.03 mm) until they used it. `np.sum` stays pairwise (`npmath::sum`), `+=` stays a fold.
19. (slice D2) The process devices are the first readers of the played log's `at` and `s`, which the extra never
   shows: `mask` (the mean of the dst points strictly inside the void, else of the polygon), `refuse` (each detour's
   midpoint, `kitlisten::detour` now returns it) and `catch` (the infections' `contact`, `np.round(p, 2)`; the rule
   log's points rounded to 0.1, the needle break's not) were missing them. `parity/rssyn_log.py` finds such gaps.
20. (slice D2) Python voices stamp meta `voices` where Rust's renderers never needed it: `hdist_zoom` (the relay's
   hands, else the hand), `accrue_walk`, `trail_brood` (and its `voice` channel, 0 the mother, 1 a larva).
   `Part.voice` stamps `voice_id` (`Meta::voice_id`, the readers' river_zoom test).
21. (slice D2) A replay the executor refuses (`RecipeError`, e.g. the unheard score leaves a relation-grown layer
   with nothing to grow it) is the device's note, not a failure; the note prints Python's `str(e)`, whose reprs
   quote with `'` (Rust's `{:?}` writes `"`).
22. (slice D2) The app's spec check lets a device's string params through only for inks, `kinds` / `exclude` and
   `drawn_by`: `drop`, `outcomes`, `dots`, `changed_ink` keep their defaults on the bench. Their other branches are
   ported but unreachable from a score.
23. (slice D2) `max(set(cs), key=cs.count)` (`meas_arcs`' layer colour with `ink: source`) breaks ties by the set's
   hash order, which varies per Python process; Rust takes the first seen. Only a layer whose lines are inked in
   two colours equally often can reach it; never seen.

**Not reproduced, recorded.** cKDTree's k = 1 index on an exact tie between DISTINCT points in different leaves
(taken by tree rank, trap 7); never seen.
