# magnetic_field in Rust: results (2026-11-23)

`axibridge/sources/magnetic_field.py` (589 lines, numpy) is ported to
`native/engine/src/modules/magnetic_field.rs` and registered under its Python id, so the native
app's Magnetic field bench, Magnetic Scatter and every document layer draw it in Rust instead of
through the Python door.

## In one paragraph

**Identical, to the bit.** The port reproduces Python's output exactly on every case measured:
429 schema-grid cases (13 synthetic scenes: 1 to 16 magnets, free poles, rotated and flipped
bars, presets, hidden magnets, plus 8 invalid recipes that must raise and do) and all 32 contact
sheet cases: same stroke count, same ink length, same bounding box, every coordinate equal as
raw IEEE bits. **Speed:** 63-157x Python with the app's threads (12 cores, machine at load 6-7), 15-62x on one thread: the default two bars redraw in 1.4 ms against 113 ms, 16 magnets with chains in 9 ms against 1.34 s. Python's numbers below are the module body as the door runs it
(`generate` after validation); the door adds its own round trip on top.

## What is exact and how

Nothing was loosened. The pieces that make it exact, all reused or cheap:

| Python | Rust |
|---|---|
| `np.random.default_rng(seed)`, `.normal`, `.uniform`, `.random` | `gesture::nprandom::Rng` (numpy's SeedSequence, PCG64, ziggurat; FMA where the wheel has it) |
| `np.linspace(..., endpoint=False)`, `np.arange(2.0, w, 4.4)` | `gesture::npmath::linspace_open`, `gesture::kitpros::arange` (numpy's fill, FMA) |
| `math.hypot` (field normalisation, loop test) | `pyfloat::hypot` (CPython's `vector_norm`) |
| `(a - b) ** 2` in `_inside` and the pole thinning | libm `pow(d, 2.0)` (`pyfloat::pow`), only where `d * d` is within 1e-12 of the threshold; elsewhere the sign of the comparison cannot differ |
| `min(route.points, key=...)` (pole anchors) | `d * d` scan, near-ties re-ranked with the exact `pow` form, first minimum kept |
| `np.interp` (scalar), `np.cumsum`, `np.linalg.norm` (rows; a 1-D vector = Accelerate `cblas_ddot`) | the same arithmetic, no allocation; `gesture::accel::dot` |
| filings: `mark.mean(axis=0)`, `(mark - center) @ rotation.T` | a sequential column sum; `cblas_dgemm(RowMajor, NoTrans, Trans, ...)` on Accelerate, the call numpy's `matmul` makes |
| `np.clip`, `.sum()` | numpy's `a > b ? a : b` order; `npmath::sum` (pairwise) |

What is not Python's: **how** it runs. The route tracing is speculative and parallel: seeds are
taken in batches (128 on many threads, 1 on one thread), the ones whose occupancy cell is
already taken are skipped (occupancy only grows, so they would be skipped anyway), the rest are
traced in parallel (a trace depends only on its seed and the scene), then admitted in seed
order against the occupancy grid exactly as Python's loop admits them. A batch traces about
10-20 % more routes than are kept against the sequential loop; the output does not depend on the
batch size or thread count (unit test `batching_is_invisible`: batch 1, 7 and 128 give the same
routes). The pole thinning finds each route's anchors in parallel, then keeps Python's greedy
order. The mark treatments (chains, filings) stay sequential: one RNG stream runs through
every route.

## Numbers

All from `parity/rsmag.py` (`sheets-rsmag/results.json`), this Mac (12 cores) with other
builds running (load 6-7). Python: min of 3 (2 for the sheets); Rust: min of 10 (5), module
body; "1 thread" is `RAYON_NUM_THREADS=1`.

### (a) Time over magnet counts and parameters

| # | case | Python | Rust | 1 thread | speedup (1 thread) | strokes |
|---|---|---|---|---|---|---|
| 1 | 1 mixed magnet, continuous | 110 ms | 1.39 ms | 7.2 ms | 79x (15x) | 196 |
| 2 | 2 mixed magnets, continuous | 121 ms | 1.61 ms | 6.9 ms | 75x (18x) | 209 |
| 3 | 4 mixed magnets, continuous | 176 ms | 1.77 ms | 8.1 ms | 99x (22x) | 311 |
| 4 | 8 mixed magnets, continuous | 306 ms | 2.85 ms | 10.6 ms | 107x (29x) | 386 |
| 5 | 16 mixed magnets, continuous | 636 ms | 4.04 ms | 16.9 ms | 157x (38x) | 594 |
| 6 | 2 mixed magnets, chains | 532 ms | 4.52 ms | 9.6 ms | 118x (55x) | 10,806 |
| 7 | 8 mixed magnets, chains | 838 ms | 5.96 ms | 14.5 ms | 140x (58x) | 12,169 |
| 8 | 16 mixed magnets, chains | 1336 ms | 8.98 ms | 21.7 ms | 149x (62x) | 14,796 |
| 9 | 2 mixed magnets, filings | 527 ms | 4.82 ms | 10.0 ms | 109x (53x) | 9,372 |
| 10 | 8 mixed magnets, filings | 796 ms | 6.18 ms | 14.5 ms | 129x (55x) | 10,625 |
| 11 | 16 mixed magnets, filings | 1273 ms | 9.06 ms | 21.6 ms | 141x (59x) | 12,615 |
| 12 | defaults (2 bars) | 113 ms | 1.44 ms | 6.4 ms | 78x (18x) | 216 |
| 13 | defaults, density 24 | 94 ms | 1.14 ms | 5.5 ms | 83x (17x) | 176 |
| 14 | defaults, density 100 | 115 ms | 1.84 ms | 6.8 ms | 63x (17x) | 213 |
| 15 | defaults, 300 x 218 | 172 ms | 2.15 ms | 10.0 ms | 80x (17x) | 275 |
| 16 | defaults, pole spacing 1.0 | 127 ms | 1.53 ms | 6.7 ms | 83x (19x) | 26 |
| 17 | 16 magnets, pole spacing 3, density 100 | 859 ms | 5.51 ms | 21.0 ms | 156x (41x) | 86 |
| 18 | 8 poles, magnets hidden, no silhouettes | 281 ms | 2.16 ms | 10.2 ms | 130x (28x) | 372 |

Where the single-thread time goes (macOS `sample`, chains): the trace loop and CPython's
compensated `hypot` (about a third: it is what makes the field directions exact, and it was
kept). Two exact speedups landed after the first measurement: `_portion` found its vertex run by
binary search instead of a scan of the whole route, scalar `interp` without allocation, and the
circle test deciding by `d * d` away from the boundary. Between the first run and this table, two mixed magnets with chains on one thread went from 18.6 ms
to 9.6 ms, and 16 magnets continuous (threaded) from 13 ms to 4 ms. Batches of 128 instead of 48
were part of that (measured alone: 16.5 ms to 10.8 ms); a quieter machine was the rest.

### (b) How different

Not at all, on every case measured. Per contact-sheet case (32: 8 seeds x 4 sets) the
Magnetic field layer's stroke count, point count, total length and bounding box are equal, the
Magnets layer is equal, and the point-distance measure (max |delta| over corresponding vertices)
is 0 with 0 coordinates differing in their bits:

| set | what | Python median | Rust median | strokes (8 seeds) | identical |
|---|---|---|---|---|---|
| A | defaults: two bars, continuous, seed varies | 114 ms | 1.53 ms | 1,743 | 8 of 8, every bit |
| B | chains, 4 mixed magnets scattered per seed, density 90 | 637 ms | 4.97 ms | 95,003 | 8 of 8, every bit |
| C | filings, 6 free poles per seed, magnets hidden, no silhouettes | 770 ms | 6.57 ms | 92,988 | 8 of 8, every bit |
| D | continuous, 12 mixed magnets, pole spacing 1.5, escaping removed, 300 x 218 | 660 ms | 4.31 ms | 368 | 8 of 8, every bit |

Plus `parity.py magnetic_field --no-real`: 429 cases (312 of them raise on both sides: the
grid's narrow frames, which the default magnets do not fit, and 8 invalid recipes), 8,744,478
coordinates, all bit-identical, schema (names, defaults, bounds, options) equal. Real stored
layers were not run (`--no-real`: the brief keeps `~/AxidrawProjects` out of reach; the survey
counted 0 uses).

### (c) Contact sheets

`parity/sheets-rsmag/set-A.png` ... `set-D.png`: 8 seeds each, Python left, Rust right, magnets
in blue, each cell labelled with its time, strokes, ink and its distance from Python.

## How the app picks it up

- **Engine:** `modules::sources()` registers `magnetic_field::MagneticField` unless
  `AXENGINE_RSMAG=0` (or `false` / `off` / `no`) is set, read once per process. With it set, the
  engine does not claim the id and everything falls back to the Python door exactly as before
  (`rsmag.py switch` checks `axengine list` both ways).
- **The bench:** `native/app/src/bench_engine.rs::generate` already routes any id for which
  `catalog::source_ported` is true to `registry::run_source`; the Magnetic field bench (and
  Magnetic Scatter, which only changes the `magnets` list it sends) now draws in Rust with no app
  change. `engine_of` answers `"rust"`, so the bench's veil waits its 0.6 s grace instead of 0.15 s:
  redraws under a dragged magnet show without the veil. The `report_progress` frames the door
  sent ("Tracing magnetic field · 42 %") are gone with it: the registry has no progress channel,
  and a redraw takes milliseconds, so nothing was added.
- **The document needed one change (made, in `native/document`, not `native/app`):** a ported
  source that declares a placement frame was refused by `add_generator_layer` ("placed by
  Python; add it in engine mode"), so the bench's Keep (`/api/layers/generate`) and New Layer would
  have failed in document mode the moment the engine claimed the id. Now:
  - `gesture_route::placement_frame` knows the magnetic field's frame (`width`, `height`, the
    defaults 240 and 170, as `MagneticFieldSource.placement_frame` reads them), while the engine
    claims the id;
  - `ops.rs` `placement_transform` fits a frame Rust knows onto the bed
    (`door_layer::fit_frame_placement`, Python's `_fit_frame_placement`), so add, separations and
    the view toggle (`frame_view_delta`, which already asked `gesture_route` first) place it as
    Python does; `add_generator_layer` refuses only a frame-placed source whose frame Rust does
    not know.
  - `native/document/parity/door.py`: `door-seeded` and `door-portrait` now exercise the Rust
    magnetic field against Python's `Session` and pass bit for bit; the `no-python` fixture used
    magnetic_field as its "layer only Python makes" and now uses `venation` (still unported).
- **native/app:** no change needed. The engine is compiled into the app, so an app built
  before this branch keeps the door for magnetic_field until it is rebuilt from a tree with
  this branch; `launchctl setenv AXENGINE_RSMAG 0` (then relaunch) switches a built app back to
  the door, `launchctl unsetenv AXENGINE_RSMAG` undoes it.

## What was not done

- **Real stored layers** were not run through parity (`parity.py magnetic_field` without
  `--no-real` would read copies of `~/AxidrawProjects`, out of bounds for this brief). The
  survey counted 0 stored uses; the bench writes the same params the grid covers.
- **Progress reporting**: the Rust registry has no progress channel, so Python's
  `report_progress("Tracing magnetic field")` has no counterpart; the slowest case measured is
  9 ms, so the bench shows nothing.
- **The Pi**: not run there (libm and Accelerate differ off macOS; off macOS the filings
  rotation falls back to a plain loop, not numpy's bits). PORTING.md rule: re-run parity on the
  Pi before trusting a port there.
- **native/app** was not built (the brief: avoid it). `native/document` was built and its
  `cargo test` and the full `parity/door.py` pass.
- The bench's own redraw path (`bench_engine::generate` -> `run_source`) was not driven
  through the app UI; it is the same call `parity.py` and `rsmag.py` make through `axengine`.
  Ready for Ian to check by dragging a magnet.
