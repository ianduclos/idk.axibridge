# Fast marching in Rust, not trying to be exact (2026-11-23, branch native/rsfm)

Ian asked: *"curious if you try fast marching without trying to be exact, if we get
improvements and how different it ends up."* This is the answer for `fast_marching_topo` and
`fast_marching_contours`.

**Short answer:** about **15 times faster** than the app's Python today (which already uses
scikit-fmm), **40 to 65 times faster** than the pure-Python solver. The drawings come out with
the same stroke counts (±1 typical), the same ink length (within 0.6 %), the same bounding box
(within 0.44 mm) and a density map that correlates 0.996 to 1.000 with Python's. In fact the
Rust solver is closer to the Python reference solver than scikit-fmm is. The 8 contact
sheets are in `parity/sheets-rsfm/`, one per module and parameter set, each with 8 seeds,
Python on the left and Rust on the right.

## How to switch

Nothing changes until it is switched on. The Rust versions register under the Python ids
(`fast_marching_topo`, `fast_marching_contours`) **only when `AXENGINE_RSFM=1`** is in the
environment of the process that links the engine:

- the CLI: `AXENGINE_RSFM=1 native/engine/target/release/axengine list` lists them;
- the native app: `native/document`'s `catalog::source_ported` already asks
  `registry::get_source(id)`, so no app or document code changed. With the variable set, the
  app resolves both modules in Rust instead of opening the Python door. If the app is launched
  from Finder, run `launchctl setenv AXENGINE_RSFM 1`, then relaunch the app. To switch back,
  run `launchctl unsetenv AXENGINE_RSFM` and relaunch. The app has to be built from a tree
  that contains this branch. I did not build or run the app.

Without the variable, `axengine list` shows neither id, so `parity.py` and the app behave
exactly as before. Code: `src/fm/` (solver, blur, contours, clip, threading) and
`src/modules/fast_marching.rs` (the two modules), plus a 6-line switch in
`src/modules/mod.rs`, `pub mod fm` in `lib.rs`, and an `axengine fmfield` subcommand for the
harness. Nothing outside `native/engine` changed.

## What was built

The same params, with the same names, defaults, bounds and meaning, read in Python's field
order. The pipeline is also the same: luma, alpha over white, a blur in millimetres, the
256-entry tone LUT, invert, speed (`toned + offset` for topo; `1 / max(1 - toned, 1/ratio)`
for contours), edge or point seeds, travel time, optional field blur, evenly spaced levels,
alpha clip, boundary threading and minimum length. Where it is not exact:

| Stage | Python | Rust | Same? |
|---|---|---|---|
| luma, alpha, tone LUT | PIL / numpy | the ported image foundation | identical inputs |
| Gaussian blur | `scipy.ndimage.gaussian_filter` | same kernel (truncate 4, mode nearest), separable, rows in parallel | within float rounding |
| Eikonal solve | scikit-fmm order 1 (+0.5 shift) in the app; pure-Python heap = tested reference | the pure-Python update, two queues (below) | see "Field" |
| iso-lines | contourpy `serial`, 200 levels one by one | own marching squares, saddles split by the cell centre, a tile index to find crossing cells, levels in parallel | same geometry rule; line order and direction can differ |
| clip, threading, min length | Python | the same algorithm line by line (only the walk distance is computed before its points) | same choices |

**The queue is where "not exact" pays.** `Queue::Heap` pops `(time, index)` exactly as
Python's `heapq` does. Its field is bit-identical to the pure-Python solver on 18 of 32
cases, and within 1.7e-13 on the others. `Queue::Untidy` is the default: an O(N) circular
bucket queue (Yatziv, Bartesaghi & Sapiro 2006) that may pop anything in the current bucket.
With Yatziv's own bucket width (the smallest step), topo contours moved 0.38 contour
spacings on average, up to 1.3 at the 99th percentile. That is visible. With buckets a
sixteenth of that width they move **1e-4 spacings on average, 0.0014 at the 99th percentile
(worst |dT| 0.034)**, and it is still 1.8 to 3.3 times faster than the heap. The heap stays
reachable for comparison through `"_queue": "heap"` in the params; that key is not a Python
field and is not in the schema.

## Speed

All timings were taken on a shared, loaded Mac (load average 6 to 8 on 12 cores), so they
are relative, not absolute. Each figure is the minimum of N runs, module body only, with
assets already decoded.

Whole module, seed 0, defaults, over working size (`resolution`):

| # | Module | Size px | Python, pure solver | Python + scikit-fmm (app today) | Rust, 12 threads | Rust, 1 thread | Speedup vs app |
|---|---|---|---|---|---|---|---|
| 1 | topo | 200x267 | 0.17 s | 86 ms | 3.8 ms | 11.7 ms | 23x |
| 2 | topo | 400x534 | 0.66 s | 236 ms | 11.7 ms | 27.8 ms | 20x |
| 3 | topo | 800x1067 | 2.55 s | 773 ms | 38 ms | 74 ms | 20x |
| 4 | topo | 1600x2134 | 9.72 s | 2.76 s | 147 ms | 224 ms | 19x |
| 5 | contours | 200x267 | 0.30 s | 212 ms | 6.3 ms | 12.9 ms | 34x |
| 6 | contours | 400x534 | 0.76 s | 375 ms | 17.6 ms | 35.8 ms | 21x |
| 7 | contours | 800x1067 | 2.68 s | 909 ms | 61 ms | 133 ms | 15x |
| 8 | contours | 1600x2134 | 10.03 s | 2.95 s | 250 ms | 607 ms | 12x |

Over the 64 contact-sheet cases (8 seeds × 4 sets × 2 modules), Python with scikit-fmm
against Rust had a median speedup of **16x for topo and 15x for contours** (range 9 to 28).
On one thread the medians were 9.5x and 7.2x.

The solver alone, on Python's exact speed field: at 800x1067 the pure-Python solver takes
about 1.9 s, scikit-fmm about 130 ms, the Rust heap about 95 ms and the Rust untidy queue
about 30 to 44 ms. At 1200x1600 the same solvers take 4.2 s, 290 ms, 220 ms and 95 to
120 ms.

## How different

**Field** (`fields` part, 32 cases, same speed field into each solver; "lines" means |dT| in
units of the contour spacing, range / (line_count + 1)):

- Rust untidy against pure Python: mean at most 0.0001 lines, 99th percentile at most 0.0014.
- Rust heap against pure Python: identical, or within 2e-13.
- scikit-fmm (what the app runs) against pure Python: mean 0.001 to **0.95** lines. Most of
  that is a near-constant offset. Python adds a fixed 0.5 to scikit-fmm's output, which is
  right only where the speed at the seed is 1. On a bright seed edge (contours, speed up to
  100) the offset is about 0.49 time units, close to one whole contour spacing. With the
  offset removed, what is left is 0.04 lines or less. **So switching the app from scikit-fmm
  to Rust shifts some contour sets by up to one line as a whole** (a contour appears or
  disappears at the seeded edge). It does not change their shape.

**Strokes** (`sheets` part, 64 cases, Python as the app runs it against Rust):

| # | Module | Set | Strokes Python / Rust (8 seeds) | Worst ink-length difference | Lowest density r | Median field difference vs scikit-fmm, offset removed |
|---|---|---|---|---|---|---|
| 1 | topo | A defaults | 3439 / 3429 | 0.12 % | 0.9999 | 0.000 lines |
| 2 | topo | B seed (0.2, 0.75), 120 lines, smoothing 1.5 | 1887 / 1893 | 0.06 % | 0.9999 | 0.000 |
| 3 | topo | C invert, offset 0.5, 300 lines | 3591 / 3591 | 0.05 % | 0.9997 | 0.001 |
| 4 | topo | D resolution 0.5, 80 lines, contrast 40 | 1487 / 1487 | 0.59 % | 0.9964 | 0.000 |
| 5 | contours | A defaults (top, threaded) | 1077 / 1080 | 0.49 % | 0.9983 | 0.016 |
| 6 | contours | B left, ratio 20, unthreaded | 2656 / 2672 | 0.45 % | 0.9991 | 0.025 |
| 7 | contours | C bottom, field smoothing 2, 120 lines, join 10 | 665 / 660 | 0.28 % | 0.9966 | 0.011 |
| 8 | contours | D right, resolution 1.5, ratio 200, no smoothing | 1288 / 1281 | 0.25 % | 0.9988 | 0.012 |

Per case, the stroke counts differ by -13 to +9 (median |d| = 1). The largest gaps are on the
two alpha-clipped seeds (3 and 6), where a contour shifted by a fraction of a pixel crosses
the 50 % alpha edge at a different sample. Bounding boxes agree within 0.08 mm (topo) and
0.44 mm (contours). Density r is the correlation of ink length per 5 mm cell. Per-case
numbers are in `parity/sheets-rsfm/results.json`.

Python's contourpy and the Rust tracer can start the same closed ring at a different vertex,
or run an open line the other way. Threading reorients every fragment by nearest end, so
this changes plot order at most, not the drawing.

## What was not done

1. No `parity.py` cases. These modules are deliberately not bit-identical, and `parity.py`
   only passes bit-identical output. They are absent from its list because, without the
   switch, they are not registered.
2. No real images. The 8 inputs are procedural, made from seeds 0 to 7: noise, dark discs,
   a bright band and a gradient; seeds 3 and 6 have soft alpha. `~/AxidrawProjects` was
   off limits, so this harness never sees the owner's two fast-marching projects.
   `rsfm.py` takes any asset folder if Ian wants to point it at copies.
3. No progress reporting. Python reports progress per stage; the Rust modules report
   nothing, as no ported module does yet.
4. The native app was not built or run with the switch on, and nothing in it was touched.
5. No quality experiments beyond speed. Examples would be an 8-neighbour or second-order
   stencil to soften the 4-neighbour grid look; that would change the character, which
   this round was meant to keep.

Rerun: `.venv/bin/python native/engine/parity/rsfm.py [sheets|fields|bench] [--no-pure]`
(about 7 minutes for all three on the loaded machine).
