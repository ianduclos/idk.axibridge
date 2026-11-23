# Second Reading in Rust (rs2r), 2026-11-23

The brief: port `second_reading` (`axibridge/sources/second_reading.py` and the six
`_second_reading*.py` files) so the native app's Second Reading instrument (Continue, Your turn,
Try another, branches) runs on Rust instead of the Python door, with `AXENGINE_RS2R=0` falling
back to the door. Ian asked for a drawing he cannot tell apart, not absolute parity.

**Outcome: it is bit-identical.** Every coordinate of every recipe tried matches Python as raw
IEEE-754 bits, across all five readings, all three boundaries, strokes at every smoothing, control
changes, reading switches, branches and 64-turn sessions. The bench's step report (metadata,
telemetry, trace) is equal too. Like for like it is about 10x faster; at the bench's usual turn
count it is about 55x faster, because Python replays all 64 turns whatever `turns` is.

## Per module

| Python | Rust (`src/modules/second_reading/`) | Result |
|---|---|---|
| `second_reading.py` (params, events, `validate_recipe`, `run`, `document`) | `mod.rs` | identical; same validation (20 of 20 accept/reject cases agree) |
| `_second_reading.py` (helpers, `Passage`, `describe`, encounters engine: `opening`, `choose`, `action_for`, `assign_pair`, `reconsider`, `make_action`) | `core.rs` | identical |
| `_second_reading_first.py` (the first engine) | `first.rs` (helpers shared with `core.rs`: the two files define them with the same code, except `traverse`'s 4 mm vs 0.5 mm separation, which is a parameter) | identical |
| `_second_reading_experiment.py` (responsive / shapes / relations, `contain`, `fit_transform`) | `experiment.rs` | identical |
| `_second_reading_gestures.py` (`sampled`, `smooth_capture`, `follow`, `opening_gesture`, `articulated`) | `gestures.rs`; shapely's `simplify(preserve_topology=False)` is GEOS's `GEOSSimplify`, as shapely calls it | identical |
| `_second_reading_responses.py` (`through`, `transfer`, `depart`, `surround`, `bridge`, `insist`) | `responses.rs` | identical |
| `_second_reading_encounters.py` (`encounters`, `yield_at`) | `encounters.rs`: `intersection`, `project`, `distance` through GEOS; `shapely.ops.substring` (pure Python in shapely) ported line for line; `poly.rs` gains `interpolate` | identical |

Supporting pieces: `src/blake2b.rs` (BLAKE2b for `turn_rng`, checked against hashlib), and in
`pyrandom.rs` `choices(weights=)` and `sample` in CPython's order (checked against CPython 3.13).
The "unseeded `random.Random()`" PORTING.md worried about is `setstate(rng.getstate())`, a copy:
deterministic, ported as `rng.clone()`.

What made exactness cheap: the code is plain float arithmetic, so the existing rules covered it
(`pyfloat::hypot` / `dist` / `sum` / `pow` / `fmod`, first-wins `min` / `max`, `round` ties to
even, out-of-line `sin` / `cos`), plus one new one: `contain`'s shift by the int `-0` gives `+0.0`
where Rust's `-0.0` would keep a negative zero (`0.0 - x` reproduces it).

## How different: (b)

`parity/rs2r.py compare`: **125 of 125 recipes identical bit for bit** (stroke count, vertex
counts, every coordinate). So stroke count, total length, bounding box and point distance are all
exactly equal (point distance 0 mm); `results.json` keeps the per-case numbers. The spread: each
reading x each boundary x seeds 0 / 5 at 12 turns and seed 11 at 64; historical stacks; every dial
at 0 and at 1; a 60 x 45 mm sheet; turns 0; and bench sessions per reading and boundary: 3 strokes
(smoothing 0, 0.6, 1), 2 branches, four control changes, a reading switch and back with a stroke
and a branch, and a 64-turn session with 3 strokes, 2 reading switches and 2 branches. Every
response path was exercised (counted on the Python side): yield at crossing 183 turns, accent
encounter 2, wandering guide 122, open interval 153, human 85.

`parity.py second_reading --no-real` (the main harness, `cases.bases` adds a bench session):
**108 of 108 bit-identical, schema ok** (44 of them raise on both sides, by design).

`parity/rs2r.py process`: the bench's step report (`extra.process`: metadata, telemetry and
trace, as `axibridge/door.py` builds it) **equal on 125 of 125**.

## Time: (a)

`parity/rs2r.py bench`, min of 5, module body only, on this Mac while other builds ran. Python is
`generate()` with the trajectory cache cleared; it always replays 64 turns (the trajectory runs
to the time axis's bound) and slices. Rust stops at `turns`.

| Case | Python | Rust | Rust, 64 turns | Speedup | Like for like |
|---|---|---|---|---|---|
| defaults, 12 turns | 18.0 ms | 0.30 ms | 1.45 ms | 60x | 12x |
| defaults, 64 turns | 18.9 ms | 1.49 ms | 1.44 ms | 13x | 13x |
| first, 64 turns | 12.4 ms | 1.03 ms | 1.06 ms | 12x | 12x |
| shapes, contain, 64 turns | 9.6 ms | 1.06 ms | 1.05 ms | 9x | 9x |
| relations, fit, 64 turns | 20.3 ms | 1.81 ms | 1.83 ms | 11x | 11x |
| encounters, 12 turns | 34.6 ms | 0.62 ms | 3.07 ms | 56x | 11x |
| encounters, 64 turns | 37.0 ms | 3.06 ms | 3.05 ms | 12x | 12x |
| encounters, contain, 64 turns | 36.7 ms | 3.45 ms | 3.07 ms | 11x | 12x |
| bench session, 3 strokes, controls, 2 branches, 64 turns | 17.6 ms | 1.73 ms | 1.91 ms | 10x | 9x |
| bench session, 3 strokes, encounters, 24 turns | 33.6 ms | 0.59 ms | 2.67 ms | 57x | 13x |

The ceiling is CPython's own RNG: each turn seeds two Mersenne Twisters (624-word, serial
`init_by_array`), which a profile showed at 60% of the Rust time. Two exact savings went in: a
turn's stream is seeded only when first drawn from (the first and encounters readings never touch
the shape stream), and `init_genrand(19650218)`, the same for every seed, is computed once. The
rest is libm `pow` and CPython's compensated `hypot`, both required for identical output.

In the app the gap is wider than these numbers: the door adds a process round trip and JSON per
preview. Python's door does keep the trajectory cached across a scrub or a plain Continue (the
cache key leaves `turns` out); Rust has no cache and does not need one at 1-3 ms.

## Contact sheets: (c)

`native/engine/parity/sheets-rs2r/{A,B,C,D}.png`, 8 seeds each (0..7), each pair Python left,
Rust right, with times and stroke / ink counts. **32 of 32 pairs identical.**

| Set | Params | Python (median) | Rust (median) |
|---|---|---|---|
| A | defaults: responsive, clip, 12 turns | 16.7 ms | 0.27 ms |
| B | encounters, 24 turns, reach .8, recurrence .7 | 38.0 ms | 1.24 ms |
| C | first, contain, 20 turns, persistence .2, a stroke at turn 6 | 8.9 ms | 0.31 ms |
| D | relations, fit, 30 turns, departure .9, scale .8, a branch at turn 10 | 28.7 ms | 0.77 ms |

## Registration and the app

`second_reading` is registered under its Python id in `modules::sources()` unless
`AXENGINE_RS2R=0` (`second_reading::enabled()`, read once per process). Checked: `axengine list`
shows it, and with `AXENGINE_RS2R=0` does not.

The app: `axibridge_document::catalog::source_ported(id)` reads that registry, and
`native/app/src/bench_engine.rs` `generate` draws every ported source in Rust, so every preview of
the Second Reading instrument (Continue, Your turn, Try another, a branch switch, the scrub) is
Rust's. Placement comes from `modules.json` (`placement_frame: true`).

**Integration on main (with `native/rshomeo`, 2026-11-23).** One step-report mechanism serves
both time-axis ports: `registry::process_report(id, params)` (homeostat and second_reading) and
`axengine process ID PARAMS_FILE [ITERS]` printing `{"report", "min_s"}`; `parity/rs2r.py` uses
it and checks that `AXENGINE_RS2R=0` gives no report. Made in the same merge:

1. `native/app/src/bench_engine.rs` `generate`: a ported source's drawing carries
   `registry::process_report(module, params)`, so the bench's "This step" lines and trace chart
   read Rust's report for Homeostat and Second Reading. With a switch off the source is not
   ported, and the door draws and reports it as before. App tests: `a_ported_process_reports_its_step`.
2. `native/document/src/gesture_route.rs` `placement_frame`: Second Reading's frame
   (`width`, `height`, as Python's `placement_frame`) while the engine draws it. Without it the
   document refused to add a Second Reading layer once the port was registered ("placed by
   Python"), which `door.py door-seeded` caught. Test: `second_reading_frame_is_its_sheet`.
3. `native/app/tools/check.py`: Homeostat's bench expects Rust with the engine's report, "This
   step" and the Trace chart, and the report following Step −; the Second Reading instrument
   checks a Rust drawing and its step report at turns 12, 13, 14 (the stroke reads "human") and 15.

## Not done / not verified

1. (Done in the integration: the app built and `tools/check.py` exercises the instrument.)
2. The parity runs used the release build, not `AXENGINE_BUILD=app` (`preserve_order` + the app
   profile). The port reads JSON by key and never iterates a map into the output, so key order
   cannot reach it; not run.
3. `--no-real` throughout: no stored params from `~/AxidrawProjects` were read (survey: 1 real use).
4. One edge left as is: Python replays to turn 64 even when `turns` is lower, so a recipe whose
   turn after `turns` would raise (a fully clipped opening is the only raising path found, and it
   raises at turn 0 for both) fails in Python and draws in Rust. Not reachable by any recipe tried.
5. Parity holds on this Mac's libm; on the Pi it must be re-run (PORTING.md rule 13).

## Commands

```bash
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
(cd native/engine && cargo test --release --lib)                       # incl. second_reading, blake2b
.venv/bin/python native/engine/parity/rs2r.py                          # reject, compare, process, bench, sheets
.venv/bin/python native/engine/parity/parity.py second_reading --no-real
```
