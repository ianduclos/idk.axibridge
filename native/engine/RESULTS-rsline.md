# rsline: the line-art pair in Rust (2026-11-23)

`lineart_edges` and `lineart_hatch`, with their engine `axibridge/sources/_lineart.py` (numpy +
scipy.ndimage), are ported to `src/modules/lineart.rs`. **Both are bit-identical to Python** on
every parity case, and 24-66x faster (multi-threaded, as the app runs them). No contact sheets:
Ian asked for them only where a result is not exact, and nothing differs.

## Parity

`parity.py lineart_hatch` / `parity.py lineart_edges` (both are in `cases.IMAGE_SOURCES` now):

| module | cases | identical | raised (both sides) | coordinates compared |
|---|---|---|---|---|
| lineart_hatch | 158 | 158 | 4 | 8,185,272 |
| lineart_edges | 166 | 166 | 4 | 4,647,696 |

The cases are the harness's usual grid: schema and bounds; every bounded field alone at its low and
high bound; every bool flipped and every Literal (`edge_mode` xdog/sobel, `direction` flow/fixed);
all-low, all-high, six random settings; two synthetic bases (RGBA PNG, rotated 4:2:0 JPEG) and the
extras (grey, palette, sequence, every channel plate, missing / non-image assets that must raise).
`lineart_hatch` also ran on the owner's one real use (`mudra1`, stored params plus two variations, on
a copy of its assets). `lineart_edges` has no stored layer in the owner's projects.

The check ran three times: after the first port, after the speed work, and after the exact-EDT
change. All three were bit-identical.

## How it stays exact (what was not obvious)

* **numpy's `np.convolve` here is FMA-contracted.** `_smooth_line` convolves with a box kernel of
  at most 11 taps, which goes through numpy's `small_correlate` (`s += d * k` from 0). The shipped
  wheel fuses that: on 5 window sizes x 5,000 points, 0 outputs differ from a fused loop and
  7,671 from an unfused one. Ported fused.
* **`distance_transform_edt` of a mask with no zero** (an edge probe that found no edge, then
  `hand` asks for `edt(~edge_map)`) is not an error in scipy. Its feature transform stays at
  (-1, 0), so the result is `sqrt((y + 1)^2 + x^2)`. Measured on 5 shapes and reproduced.
* `np.tanh` uses numpy's own kernel (`gesture::npmath::np_tanh`), as the rsgen helper found.
  `np.mod` is `npy_divmod`'s remainder. `raw @ prev_dir` and `np.linalg.norm` are Accelerate's
  `cblas_ddot` (`gesture::accel`), as numpy calls them. The Gaussians are `gesture::scipy`'s model
  (reflect, truncate 4). The RNG is `gesture::nprandom`.

## Speed

`bench.py lineart_hatch lineart_edges --runs 5` (min of 5, the module body on both sides; the
machine was at load 9-10 during every run, so absolute times are noisy):

| module | case | Python | Rust | x | Rust, 1 thread | x |
|---|---|---|---|---|---|---|
| lineart_edges | jpeg, defaults | 140 ms | 5.7 ms | 25 | 8.9 ms | 16 |
| lineart_edges | jpeg, mass 0.7 + ink fill | 946 ms | 22 ms | 43 | 41 ms | 22 |
| lineart_edges | rgba png, sobel, resolution 2 | 688 ms | 26 ms | 27 | 31 ms | 22 |
| lineart_hatch | mudra1, stored | 398 ms | 16 ms | 25 | 55 ms | 7 |
| lineart_hatch | jpeg, defaults | 262 ms | 11 ms | 24 | 34 ms | 8 |
| lineart_hatch | jpeg, cross-hatch + dash, spacing 4 | 2678 ms | 41 ms | 66 | 70 ms | 37 |

What made it fast. Each step keeps every output bit; the ones marked (tested) have a unit test that
compares them with the reference model bit for bit:

* **The 2-D Gaussian** (`gauss_fast`): scipy's per-element operations (centre tap, then tap pairs
  from the outside in, unfused for the vectorised block and fused after). It runs row by row over
  contiguous memory, so it vectorises, and in parallel. Tested: 45 shapes x sigmas against
  `gesture::scipy::gaussian_filter2d`. The structure tensor's three blurs went from ~37 ms to ~8 ms.
* **The exact EDT** (`edt_par`): a binary column pass (two scans), then `scipy::edt_1d` per row in
  parallel. Tested against `gesture::scipy::distance_transform_edt`. `_dedupe_v_against_h` needs no
  transform at all: `dist <= 1.5` on integer squared distances means 0, 1 or 2, so it is an
  occupied pixel in the 3 x 3 neighbourhood.
* **The occupancy grid** of the streamline integrator answers only `near(x, y, r) < r`, which does
  not depend on how points are bucketed. The key is `floor(x / cell)` (Python's float `//` is a
  `fmod` plus a fix-up, four per query, and was the larger cost). Only buckets that meet the box
  `x -+ r` are visited, a point `r` or more away on an axis is skipped before its `hypot`, and the
  scan stops at the first hit.
* `_join_ends` skips any candidate more than `tol` away on an axis before its `hypot`, because
  `hypot` is at least the larger leg, so such a candidate can never pass `d <= best_d`. Zhang-Suen's
  tests run in parallel over a padded grid; numpy evaluates a whole subpass against the image as it
  was, so this is the same thing. `hand` draws its normals in order, then filters lines in parallel.
  `flow_field`'s `atan2` map is parallel. The edge probe and the flow field run beside the
  streamlines or the trace.

What is left is serial by nature: the streamline integrator (each accepted line changes the
occupancy for the next seed). It is ~35 ms of the cross-hatch case on one thread.

## The switch

Both ids are registered by default (`modules::sources()`), so documents use the Rust version:
`native/document`'s `catalog::source_ported(id)` is `registry::get_source(id).is_some()`.
**`AXENGINE_RSLINE=0`** (also `false` / `off` / `no`) leaves both ids unregistered, so they go to
the Python door. Checked with `axengine list`: both listed by default, neither with the switch off.
`parity/common.py` pins `AXENGINE_RSLINE=1` for the harnesses, which prove the Rust route bit for
bit (with it off, `parity.py` would find no Rust module to compare).

## The app and the document

No change is needed in `native/app` or `native/document`: both find sources through the registry.
One stale label: `native/app/tools/check_images.py` (around line 140) adds `lineart_hatch` as one of
"the image generators only Python has, through the door". The check still passes (it counts drawn
points), but `lineart_hatch` is now drawn by Rust, as `fast_marching_contours` there already was.
To keep a door-only generator in that check, swap in one that is still unported. Not edited here
(app code).

## Not done / notes

* PORTING.md's tables and Commands are not updated, to avoid merge conflicts with other helpers (as
  in rsgen). The port adds `lineart_edges` and `lineart_hatch` to "Ported modules"; the survey count
  goes up by two.
* `gesture/scipy.rs`: `kernel` and `edt_1d` became `pub(crate)` (visibility only, no behaviour change).
* The parity was run with the release profile only, not `AXENGINE_BUILD=app` (`preserve_order`).
  These modules emit no JSON, so that build should not matter here.
* Like every port, the exactness rests on macOS libm and Accelerate. Re-run parity on the Pi before
  trusting it there (PORTING.md rule 13).
