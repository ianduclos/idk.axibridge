# RESULTS-rsoff: faster offset fills (2026-11-23)

Branch `native/rsoff`, from `native/rsperf` (12ae4e6) with `native/rsfx` merged in (clean
merge, so `offset_fill_v2` and its arc engine are here). Task: Ian's "Can we try to improve the
offset fill times?". Everything is in `native/engine`. No registration change was needed: both
modules were already Rust in the registry, so the app picks up the new route as it stands.

**Switches.** `AXENGINE_OFFSET=geos` restores the reference route everywhere (every level
eroded from the original region, bit-identical to Python). The parity harness pins it
(`parity/common.py`, `setdefault`, so an explicit value wins). `AXENGINE_OFFSET_CACHE=0` turns
off the anchor memo. `AXENGINE_PROJECT_CHECK=1` checks every Rust `project` / `interpolate` of
the spiral against GEOS's own call (a test switch). `AXENGINE_PROF=1` prints phase timings.

## Step 1: where the time went

Realistic inputs (`parity/offset_inputs.py`): a 100 mm drawn blob (600 points), a 7-point
star, a blob with three holes, eight separate shapes, text outlines ("Bang8", DejaVu Bold,
counters as holes), a bed-sized blob (280 x 200 mm, 2,000 points), the first three again
after `freehand` (the effect stacked after another), and the stored `stone` call (72 nested
image contours, 9,862 points). Settings: defaults, pen-width spacing (0.4 mm, 200 rings),
round joins, round_center 0.5, plus v2's spiral / rings / arc engine.

Almost all of the time, in both modules and on every large input, went to **GEOS's deep
erosions**. Ring k is `region.buffer(-k * spacing)` from the original outline. At a depth
past the shape's local feature size, the raw offset curve of the whole outline folds over
itself many times, and GEOS nodes all of it, so one call costs 15-100 ms (blob at 30 mm:
30 ms; bed blob at 30 mm: 110 ms). Measured in shapely, the same rings eroded from the
previous ring took 11 ms in all against 3.3 s (blob, 112 levels), and 35 ms against 11.4 s
(bed blob, 200 levels). Ring simplification, medial tails and the region were small next to
that. `stone` was the exception: 94 ms of its 152 went to the even-odd `symmetric_difference`
fold of 72 nested contours. In v2, once the erosions were cheap, the spiral took over:
GEOS `project` / `interpolate` for every easing sample, each a linear walk of the next ring.
The arc engine was already fast on real inputs (4-80 ms; stone 270 ms against Python's
1.6 s), so it was left as it is.

## Step 2: what was done

### A. Anchored erosion (both modes; `src/modules/offset_anchor.rs`)

Anchor 0 is the region, and anchor j+1 is anchor j eroded by 4 mm, then simplified by 0.005 mm
(`TopologyPreserveSimplify`). The erosion at depth x is the deepest anchor above x, eroded by
the remainder (at most 4 mm). Every GEOS call is then shallow, the anchors are a short
sequential chain (25 for a bed-sized shape), and the levels between anchors still run in
parallel, as before. The anchor depths do not depend on the spacing, so a small memo (8
chains, about 3M coordinates at the default `AXIBRIDGE_CACHE_BUDGET`) gives the chain back
when the spacing or ring count is dragged. A memo hit is the cold build, byte for byte
(tested).

Why this gives the same drawing: erosion by a disk composes, and so does a mitre offset of
straight edges. What does not compose is GEOS's own approximation: a buffer simplifies its
input by 1% of the distance (`BufferInputLineSimplifier`). Against the true offset (each ring
vertex's distance to the outline, round joins), the reference's deep rings sit up to 0.30 mm
inside it (bed blob; 0.17 mm on the 100 mm blob). The anchored rings stay within 0.045 mm.

Bevel joins, and round joins coarser than 6 segments per quarter (`smooth` < 6), **stay on the
reference route** (`offset_anchor::composes`). Anchored, they changed character: a deep
ring's corner came out 1-2 mm rounder, because a bevel of a bevel is a second facet, and short
radii make smooth arcs where the coarse setting asks for facets. offset_fill_v2 derives its
segments from a tolerance, so its round joins always take anchors.

### B. Even-odd region by containment (both modules; shapely engine)

When no two filled contours touch or cross (a grid sweep of the segments, conservative:
touching counts), the region is built directly: a contour inside an even number of others is
a shell, and the contours directly inside it are its holes. That is the set the fold builds.
Any touch, any invalid polygon, or anything undecided falls back to the fold. Fast mode's
`crossing_heavy` i_overlay region (rsperf) is unchanged and comes first.

### C. v2's spiral, output-identical (both routes)

- The laps' turns run in parallel once their starts are fixed (a cheap sequential chain),
  joined in lap order.
- GEOS 3.13.1's `GEOSProject` (`LengthIndexOfPoint`) and `GEOSInterpolate`
  (`LengthLocationMap`) are reproduced operation for operation. Projection uses a segment
  grid with GEOS's tie rule (lowest index at the smallest distance), interpolation a bisection
  over the running lengths. Under `AXENGINE_PROJECT_CHECK=1`, every call on all 180 parity
  cases and the realistic set equals GEOS's.
- Point covers use one prepared polygon per lap. GEOS's plain and prepared point covers
  decide with the same `RayCrossingCounter`.
- The forest's parent/child `intersects` run in parallel after the levels (shapely engine;
  the arc engine's `_monotone` reads them, so it keeps the sequential order).

On the reference route all of C is still bit-identical: `parity.py offset_fill_v2` gives 180
of 180.

### D. offset_fill: ring simplification inside the parallel level batch

Before, a level's rings were simplified per polygon, so one-polygon levels ran one at a
time. Identical output.

## Results

`parity/bench_offset.py --runs 2`, 12-core Mac under load. `ref` = reference route (= Python,
bit-identical on every row), `cold` = anchored with no memo, `warm` = anchored on a spacing or
ring-count dial edit (memo hit), `fast` = anchored in Fast mode.

| # | module, input, setting | Python | ref | cold | warm |
|---|---|---|---|---|---|
| 1 | offset_fill, 100 mm blob, defaults | 564 ms | 159 | 7.8 | 3.9 |
| 2 | offset_fill, 100 mm blob, 0.4 mm x200 | 2,372 | 599 | 19 | 12 |
| 3 | offset_fill, bed blob, 0.4 mm x200 | 10,185 | 2,022 | 66 | 35 |
| 4 | offset_fill, 8 shapes, 0.4 mm x200 | 3,475 | 695 | 58 | 37 |
| 5 | offset_fill, stone, defaults | 973 | 328 | 62 | 36 |
| 6 | offset_fill, stone, round_center 0.5 | 4,778 | 1,821 | 65 | 41 |
| 7 | offset_fill, blob 3 holes, round_center 0.5 | 425 | 643 | 8.0 | 4.8 |
| 8 | offset_fill, text, defaults | 5.6 | 4.8 | 3.1 | 2.1 |
| 9 | v2, 100 mm blob, defaults (spiral) | 651 | 152 | 12 | 8.1 |
| 10 | v2, 100 mm blob, 0.4 mm x200 | 2,779 | 702 | 55 | 50 |
| 11 | v2, bed blob, 0.4 mm x200 | 12,923 | 2,204 | 199 | 168 |
| 12 | v2, stone, 0.4 mm x200 | 3,907 | 1,063 | 143 | 131 |
| 13 | v2, arc engine (unchanged), stone | 407 | 215 | 212 | 206 |

Full table: run the script (every input x setting, ~120 rows). Fast differs from warm by noise.

## What is identical, what moved, what changed character

`parity/offset_check.py`: 294 cases (14 inputs x 21 settings over both modules) against the
reference route. Every anchored ring is closed, open (`filled=False`), inside the even-odd
region (holes respected, 0 mm outside); passthrough paths unchanged. Ring-to-ring crossings
drop: 0.4 mm on the bed blob, 122 in the reference, 2 anchored (both modules similar).

1. **Moved by hairs (default mitre, rings, spiral, text, star, drawn and freehand blobs,
   holes, stone)**: rings move <= 0.05 mm at the 99.9th percentile on most inputs, which is
   the output `simplify` tolerance itself (simplify 0: <= 0.007 mm on drawn blobs).
2. **Deep rings of large shapes** (bed blob 280 x 200 at 30-80 mm depth; spacing 1 on the
   nested parity rings): up to 1-2 mm at default, 3.7 mm at 0.4 mm. This is where the
   reference's own 1%-of-depth simplification lives; same kind on the sheets.
3. **Round joins**: 0.2-0.5 mm (stone 3.4 mm, one deep ring). The anchored ones are the
   truer offsets (within 0.045 mm of the distance to the outline; reference off by up to
   0.3 mm). v2 round joins: the reference broke the blob's spiral into 10 strokes (bed blob
   61); anchored draws one continuous spiral. **Character change, in the good direction.**
4. **round_center 0.5**: up to 5-6 mm on the freehand holes blob and 2-3 mm on stone/bed:
   the opening's back-off lands differently. Same kind on the sheets (star flower, islands).
5. **Bevel, smooth < 6, arc engine**: reference route, identical.

Pre-existing, not fixed: on stone with bevel or smooth 2, the reference (and Python) emit a
4-point crumb ring 2.75 mm outside the shape.

## Proof

- Reference route (`AXENGINE_OFFSET=geos`, pinned in the harness): `parity.py offset_fill
  offset_fill_v2` bit-identical (52 + 180 cases with the stored calls; again 46 + 180
  `--no-real` with `AXENGINE_PROJECT_CHECK=1` after the forest change); stone's stored call
  bit-identical. `parity.py --fast`: 0 FAIL (run once, before the bevel switch).
- `cargo test --release`: 90 + the 3 new `offset_anchor` tests pass.
- Contact sheets: `parity/sheets-rsoff/` (9 PNGs: both modules x spacing 2 / 1 / 0.4, plus
  round joins and round_center; reference | anchored | overlay). Ian to look.
- Memo: warm output byte-identical to cold on every benchmarked case.

## Not done

- Arc engine: untouched (already 4-80 ms on real inputs; stone 210 ms).
- v2 0.4 mm spiral on a bed-sized shape still ~170 ms (the spiral's per-sample covers and
  lap sampling); further work would port the covers.
- The `--compose` / `--project` harnesses were not run (they read `~/AxidrawProjects`). Note:
  one `--fast` run and the first v2 parity run (capturing v2's real calls, 0 found) did read
  `~/AxidrawProjects` read-only through the harness's scratch copy.
- Bevel / coarse smooth on anchors: possible, but they change character; left on the
  reference route pending Ian.
