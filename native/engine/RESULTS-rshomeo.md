# RESULTS: the homeostat in Rust (branch `native/rshomeo`, 2026-11-23)

One module group: `homeostat` (`axibridge/sources/homeostat.py` with `_homeostasis.py`), now
`native/engine/src/modules/homeostat.rs`. Python is unchanged and stays the reference.

## The outcome

**Identical, not just close.** The drawing is the same as Python's, bit for bit, on every case
tried, and so is the process report the bench's trace chart reads. That came cheaply. The
module is a pure loop over numpy's `default_rng` (already ported in `gesture::nprandom`) and a
handful of CPython float operations (`pyfloat`: `dist`, builtin `sum`, `round`, `min`/`max`
argument order). No last-bit hunt was needed: the first build passed.

| check | result |
|---|---|
| `parity.py homeostat` (the standard grid: defaults, every bound, every Literal, bool flips, all-lo/all-hi, 6 random settings, plus field declarations and rejected params) | **39 of 39 bit-identical**, 35,282 coordinates, schema ok |
| `parity/homeostat.py` (b): 4 parameter sets × 8 seeds | **32 of 32 bit-identical**: stroke count, total length and bounding box equal, point distance 0 mm in every case |
| `parity/homeostat.py` (d): the step report (`turn`, `telemetry`, `trace`) against `door.py`'s own computation | **32 of 32 equal value for value**, every trace series compared as raw bits |
| `native/document/parity/door.py door-seeded` (a homeostat layer added through the document, seed rolled, regenerate, undo) | PASS with the port, PASS with `AXENGINE_RSHOMEO=0` |
| `cargo test --release` (engine) | 89 passed (4 new homeostat tests) |

Nothing differs, so there is no difference to report beyond the zeros above. No Python
behaviour was simplified away: escalation, memory (with `integers` choosing a held hand), lift
on reroll, all four measures, up to six pens with their own streams (`seed + 7919 n`), `unit`
and the stitch all match.

## Speed (a)

Min of N, single thread, module body only, on this Mac with other work running.
**Python cold** is `generate()` with the trajectory cache cleared, which is what a new try, a reseed
or any non-`steps` edit costs. Python always runs the time axis to its upper bound (1201 steps),
whatever `steps` is, so one cached run can serve every scrub position. **Python warm** is a scrub
along `steps` served from that cache. **Rust** keeps no cache and runs `steps + 1` steps on every
call (the run is causal, so the state at N needs nothing after N).

| case | Python cold | Python warm | Rust | cold / Rust |
|---|---|---|---|---|
| defaults (300 steps) | 32.1 ms | 0.109 ms | 0.057 ms | 563x |
| steps 1200 | 31.6 ms | 0.281 ms | 0.233 ms | **136x** (the like-for-like row) |
| steps 50 | 31.9 ms | 0.048 ms | 0.011 ms | 2978x |
| coverage, 1200 | 27.3 ms | 0.274 ms | 0.148 ms | 184x |
| tangle, 1200 | 28.0 ms | 0.268 ms | 0.243 ms | 115x |
| surprise, 1200 | 28.2 ms | 0.269 ms | 0.199 ms | 142x |
| 6 pens, 1200 | 205.7 ms | 1.760 ms | 1.437 ms | 143x |
| step 8 mm, 1200 | 31.2 ms | 0.262 ms | 0.321 ms | 97x |
| step 0.3 mm, 1200 | 31.1 ms | 0.278 ms | 0.191 ms | 163x |
| lift + memory + escalation, 1200 | 30.1 ms | 0.266 ms | 0.227 ms | 133x |
| small sheet 20×20, 1200 | 34.4 ms | 0.253 ms | 0.234 ms | 147x |

The step report at 1200 steps with 3 pens: Python 100.6 ms cold (the run plus building the
trace), Rust 1.28 ms. A Rust scrub without a cache costs about what Python's cached scrub costs,
so the engine needs no trajectory cache. The bench gains more than this table shows, because
the door round trip (IPC, JSON, a worker that may need starting) is gone too.

## Contact sheets (c)

`native/engine/parity/sheets-rshomeo/`: four PNGs, seeds 0, 1, 7, 42, 123, 999, 4242 and 99999,
each pair Python left and Rust right, labelled "bit-identical" or, in red, "DIFFERS" (no cell
says DIFFERS).

1. `A-defaults.png`: crowding, 300 steps
2. `B-three-pens-coverage.png`: 3 pens, coverage 0.05, 1200 steps
3. `C-surprise-escalation.png`: surprise 0.30, variety 0.35, escalation 0.6, 800 steps
4. `D-tangle-lift-memory.png`: tangle 0.27, lift on reroll, memory 0.5, step 3 mm, 1200 steps

Regenerate all of (a) to (d) with `.venv/bin/python native/engine/parity/homeostat.py` (~25 s).

## Registration and the opt-out

- Registered under the existing id `homeostat` in `modules::sources()`. `catalog::source_ported`
  reads that registry, so documents (`add_generator_layer`, regenerate, resolve, project load)
  and the bench draw it in Rust with no change of their own.
- `registry::DECLARED_TIME_AXES` gains `("homeostat", "steps")`, as Python's `time_axis` declares.
  Without it the engine's `fold_time_axis` would ignore a layer's `frame_offset` and the master
  timeline would not drive `steps` once the layer resolves in Rust.
- **`AXENGINE_RSHOMEO=0`** leaves the module out of the registry, so `source_ported("homeostat")`
  is false and every caller goes back to the Python door; `process_report` answers `None`
  too. The variable is read once per process (`OnceLock`), so set it before the app starts.
  Checked: `AXENGINE_RSHOMEO=0 axengine list` has no homeostat, and door parity passes both ways.
- New: `registry::process_report(id, params) -> Option<Result<Value, String>>` gives the door's
  `extra.process` (`{turn, telemetry, trace}`; Homeostat has no metadata) for an engine-drawn
  time-axis source. Only `homeostat` answers so far. CLI: `axengine process ID PARAMS_FILE [ITERS]`.

## What native/app needs (made in the main-branch integration, 2026-11-23)

Done with Second Reading's in one place (`bench_engine::generate` attaches `registry::process_report`;
the test points at `venation`; check.py's Homeostat step expects Rust and its trace). See
`RESULTS-rs2r.md`, "Integration on main". The original notes:

Without change 1 the bench still draws Homeostat (now in Rust), but the trace chart and the
"This step" lines disappear, because the bench asks only the door for a process report.

1. **`native/app/src/bench_engine.rs`, `generate`, the `if source_ported(module)` branch:** pass the
   report instead of `None`:
   ```rust
   let process = axibridge_engine::registry::process_report(module, params).and_then(Result::ok);
   return Ok(finish(&paths, inks, place, None, process, doc.layers.len(), "rust"));
   ```
   This costs a second run per preview (about 0.2 ms at 1200 steps with one pen, about 1.4 ms with six).
   Folding it into one call is possible later but is not worth it at these times.
2. **`bench_engine.rs` test `a_ported_generator_draws_in_rust`:** `assert_eq!(engine_of("homeostat"),
   "python")` now fails. Point it at a module still in Python (e.g. `venation`) or assert `"rust"`.
3. **`native/app/tools/check.py` step around line 3196** ("Homeostat through Python"): it expects
   `engine == "python"`. Expect `"rust"`, or run that step with `AXENGINE_RSHOMEO=0` if its point
   is to exercise a time axis through the door (Venation still goes through the door).

Nothing else should need changing. The bench's axis (`steps`, 0 to 1200) and Homeostat's field groups
come from the catalog, which Python still builds; the trace chart only reads `process.trace`.

## Not done

- No native/app changes (above), and native/app was not built or run. The bench in Rust is unverified
  in the app itself, so it is ready for you to check once change 1 is in.
- No trajectory cache in Rust. It is not needed at these speeds (above).
- Generate and report run the process separately (two runs per bench preview).
