# Fast marching in Rust, not trying to be exact (2026-11-23, branch native/rsfm)

**Status: the default.** Ian looked at the sheets ("cant notice a difference") and said yes:
both modules now resolve in Rust under their own ids, so documents use it.
`AXENGINE_RSFM=0` falls back to the Python door. See "How to switch".

Ian asked: *"curious if you try fast marching without trying to be exact, if we get
improvements and how different it ends up."* This is the answer for `fast_marching_topo` and
`fast_marching_contours`.

**Short answer:** about **15 times faster** than the app's Python (which already used
scikit-fmm), **30 to 65 times faster** than the pure-Python solver. The drawings come out with
the same stroke counts (±1 typical), the same ink length (within 0.6 %), the same bounding box
(within 0.44 mm) and a density map that correlates 0.996 to 1.000 with Python's. In fact the
Rust solver is closer to the Python reference solver than scikit-fmm is. The 8 contact
sheets are in `parity/sheets-rsfm/`, one per module and parameter set, each with 8 seeds,
Python on the left and Rust on the right (redrawn after the stroke-direction fix below).

## How to switch

The Rust versions register under the Python ids (`fast_marching_topo`,
`fast_marching_contours`) **by default**. `AXENGINE_RSFM=0` (or `false` / `off` / `no`) in
the environment of the process that links the engine opts out:

- the CLI: `AXENGINE_RSFM=0 native/engine/target/release/axengine list` lists neither;
- the native app: `native/document`'s `catalog::source_ported` asks
  `registry::get_source(id)`, so no app or document code changed. Built from this branch, the
  app resolves both modules in Rust. To fall back to the Python door for an app launched from
  Finder, run `launchctl setenv AXENGINE_RSFM 0` and relaunch; `launchctl unsetenv
  AXENGINE_RSFM` and a relaunch return to Rust. I did not build or run the app.

The bit-identical harnesses (`parity.py` and its `--compose` / `--project` / bench modes) set
`AXENGINE_RSFM=0` for every engine they start, in `parity/common.py`. They keep proving only
the bit-identical ports, and a project with a fast marching layer stays "unsupported" there,
as before. `rsfm.py` sets `AXENGINE_RSFM=1` explicitly. Code: `src/fm/` (solver, blur, contours, clip, threading) and
`src/modules/fast_marching.rs` (the two modules), plus a 6-line registration in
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
| iso-lines | contourpy `serial`, 200 levels one by one | own marching squares, saddles split by the cell centre, a tile index to find crossing cells, levels in parallel | same segments; lines run contourpy's way; a ring may start at another vertex, and lines within a level may come in another order |
| clip, threading, min length | Python | the same algorithm line by line (only the walk distance is computed before its points) | same choices |

**The queue is where "not exact" pays.** `Queue::Heap` pops `(time, index)` exactly as
Python's `heapq` does. Its field is bit-identical to the pure-Python solver on 18 of 32
cases, and within 1.7e-13 on the others. `Queue::Untidy` is the default: an O(N) circular
bucket queue (Yatziv, Bartesaghi & Sapiro 2006) that may pop anything in the current bucket.
With Yatziv's own bucket width (the smallest step), topo contours moved 0.38 contour
spacings on average, up to 1.3 at the 99th percentile. That is visible. With buckets a
sixteenth of that width they move **1e-4 spacings on average, 0.0014 at the 99th percentile
(worst |dT| 0.034)**, and it is still 1.7 to 3.5 times faster than the heap, so it stays the default. The heap stays
reachable for comparison through `"_queue": "heap"` in the params; that key is not a Python
field and is not in the schema.

## Speed

All timings were taken on a shared, loaded Mac (load average 6 to 8 on 12 cores), so they
are relative, not absolute. Each figure is the minimum of N runs, module body only, with
assets already decoded.

Whole module, seed 0, defaults, over working size (`resolution`):

| # | Module | Size px | Python, pure solver | Python + scikit-fmm (app before today) | Rust, 12 threads | Rust, 1 thread | Speedup vs scikit-fmm |
|---|---|---|---|---|---|---|---|
| 1 | topo | 200x267 | 0.18 s | 91 ms | 4.3 ms | 12.6 ms | 21x |
| 2 | topo | 400x534 | 0.68 s | 256 ms | 12.9 ms | 29.0 ms | 20x |
| 3 | topo | 800x1067 | 2.53 s | 745 ms | 39 ms | 71 ms | 19x |
| 4 | topo | 1600x2134 | 10.2 s | 2.83 s | 158 ms | 236 ms | 18x |
| 5 | contours | 200x267 | 0.31 s | 224 ms | 9.9 ms | 14.5 ms | 23x |
| 6 | contours | 400x534 | 0.81 s | 403 ms | 18.6 ms | 38.9 ms | 22x |
| 7 | contours | 800x1067 | 2.74 s | 926 ms | 67 ms | 132 ms | 14x |
| 8 | contours | 1600x2134 | 10.9 s | 3.28 s | 259 ms | 653 ms | 13x |

Over the 64 contact-sheet cases (8 seeds × 4 sets × 2 modules), Python with scikit-fmm
against Rust had a median speedup of **17x for topo and 15x for contours** (range 9 to 28).
On one thread the medians were 9.0x and 7.2x.

The solver alone, on Python's exact speed field: at 800x1067 the pure-Python solver takes
1.6 to 2.0 s, scikit-fmm 114 to 141 ms, the Rust heap 93 to 101 ms and the Rust untidy queue
30 to 48 ms. At 1200x1600 the same solvers take 3.9 s, 298 ms, 217 ms and 117 ms.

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

### The faint hairlines (topo set A, seeds 2 and 7)

In the first sheets, a few Rust topo panels showed faint dark hairlines that Python's did not.
**They were never in the drawing.** On the same field, Rust's segments are the same as
contourpy's: all 365,678 segments on seed 2 agree once rounded to 1e-5 px. Ink per 1 mm cell
matched too. The difference was **stroke direction**. contourpy runs every line with the
higher values on its left (the `(-dy, dx)` side, y down); 599 of 609 lines on seed 2 measured
that way. The first Rust tracer ran about half of them the other way. Pillow's wide-line
rasteriser, which draws the sheets, covers slightly different pixels for a reversed polyline.
Where many neighbouring dense rings flipped together, those pixel differences lined up into a
visible hairline. Reversing Python's own lines produces a bigger difference still (pixel diff
10.5M against 3.2M for the old Rust).

The fix was cheap: the tracer now orients each line from its first segment, as contourpy does
(`Grid::backwards`, with a unit test). That brings the pixel difference against Python's pure
solver on seed 2 from 3.15M to 74k, and the hairline is gone. It also means the pen now
travels each contour in the same direction as Python. What still differs: a closed ring may
start at another vertex, and lines within one level may come in another order. Boundary
threading reorients fragments by nearest end anyway.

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
