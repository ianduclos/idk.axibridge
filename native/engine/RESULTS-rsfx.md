# RESULTS-rsfx: the five missing effects (2026-11-23, branch native/rsfx)

Task: port `bitmap`, `contract_expand`, `eigen_fill` (+ `_eigenmode`), `hand`, `offset_fill_v2`
(axibridge/effects/) to the Rust engine, proven by the parity harness. First check: none of the
five existed in Rust (`src/modules/`, `registry.rs`). **Done: 3 of 5, all bit-identical.**
`hand` and `eigen_fill` were not started (see "Not done"); I stopped at about 60% of my context,
as the brief asks.

## What landed

| # | id | parity cases (raising) | coords compared | result | Python | Rust 1 thread | Rust parallel |
|---|---|---|---|---|---|---|---|
| 1 | `contract_expand` | 39 (0) | 92,460 | bit-identical | 406-430 ms | 256 ms (1.6x) | 35 ms (12x) |
| 2 | `offset_fill_v2` | 180 (0) | 643,076 | bit-identical | 1,157-1,257 ms | 734-793 ms (1.6x) | 696-785 ms (1.6x) |
| | `offset_fill_v2` engine=arc | (in the 180) | | bit-identical | 9,356 ms | 2,413 ms (3.9x) | 1,485 ms (6x) |
| 3 | `bitmap` lines | 76 (0) | 227,060 | bit-identical | 158 ms | | 8.3 ms (19x) |
| | `bitmap` blocks | (in the 76) | | bit-identical | 425 ms | | 198 ms (2x) |
| | `bitmap` blocks, cell 0.5 | | | bit-identical | 5,321 ms | | 2,818 ms (2x) |

Times: `bench.py`, min of 3, synthetic 200k-vertex input (`cases.synthetic(200_000)`), on this
Mac with other builds running; "1 thread" is `RAYON_NUM_THREADS=1`. Every bench row re-checks
bit identity. Nothing is loosened: "identical" means same path count, `filled` flags, vertex
counts and every coordinate equal as raw IEEE-754 bits, on every case.

The polygon ports are GEOS-bound, as the other shapely ports are (PORTING.md "C"): the same C++
on both sides, so Rust only removes shapely's Python around it. `contract_expand` runs its paths
in parallel (one buffer / offset curve each, results in path order, first error first: rule 32);
`offset_fill_v2`'s time is the region's sequential `symmetric_difference` chain and the union,
so parallel levels barely help; its arc engine is pure-Python loops in the reference, hence 4-6x.

### Per module

1. **`contract_expand`** (`src/modules/contract_expand.rs`). Filled closed paths: `Polygon`,
   `make_valid` when invalid, `buffer(offset, quad_segs=smooth, join_style=round)`; open (and
   unfilled closed) paths: `offset_curve` (new in `poly`: `GEOSOffsetCurve`, with the method's
   two `ValueError` guards), a single-part curve from a closed path re-closed. Cases: the generic
   grid on synthetic ~3k + edges, edges at zero ctx, and the nested / concave / bow-tie rings.
2. **`offset_fill_v2`** (`src/modules/offset_fill_v2.rs`, `src/modules/arcpoly.rs`). Everything:
   tolerance-derived `quad_segs`, the level forest (children by plain `intersects`), `_monotone`,
   rings mode (v1's emission order), the spiral (orient, seed by first `(y, x)` minimum, nearest
   points by `project` / `interpolate`, `_blend_steps` with CPython's compensated `sum`,
   `_ring_samples` with Python / numpy `%`, the easing with plain `covers` then the prepared
   back-off), `_clean`, medial tails, and the whole arc engine (`fit_contour`, raw offset with
   mitres and bridges, `polygonize(unary_union(line))` faces, the distance test, `orient`).
   `poly` gained `orient_polygons` (`GEOSOrientPolygons`, what shapely 2.1's `orient` calls) and
   non-normalised `interpolate`. Extra cases added for it: `cases.spiral_shapes()` (120 mm square,
   a C, a 96-gon circle, an annulus, a dumbbell that splits) and 12 settings in
   `cases.EXTRA_GRID` (arc engine x joins / round_center / rings / tolerances / 60 rings; 1 mm and
   0.5 mm spirals that hit the 20,000-point budget; blend 0.9 / 1.0; coarse epsilons).
   Checked by hand that these cases draw (spiral shapes: 20-44 paths, up to 3,431-point spirals).
3. **`bitmap`** (`src/modules/bitmap.rs`). `lines` is pure loops (ties-to-even `round`,
   `math.dist`, `ceil`). `blocks` needed one new exactness rule (PORTING.md rule 43): the lit cells
   reach `unary_union` in CPython `set` order, so `PyTupleSet` reproduces 3.13's `tuplehash` and
   `setobject.c` probing for `(int, int)` keys; a unit test (`set_order_is_cpythons`, fed a JSON of
   CPython-built sets of 40 / 300 / 2,000 keys via `AXENGINE_SETORDER_JSON`) matches CPython's own
   iteration order through resizes. Cases add blocks at cells 0.5 / 1.3 (hollow) / 3.7 / 25, and a
   bed-sized filled rectangle that trips the 150k interior-cell cap.

### Harness changes

- `cases.py`: `EXTRA_GRID` (per-module settings appended to the generic grid), `spiral_shapes()`,
  the nested-rings input for the three ports, the bitmap fill-cap input.
- `bench.py`: rows for the three.
- Run as `.venv/bin/python native/engine/parity/parity.py contract_expand offset_fill_v2 bitmap --no-real`
  with `AXENGINE_SCRATCH` pointed at a private folder. `--no-real` because none of the five has
  a stored use in the owner's projects (PORTING survey: 0 uses each), so there is nothing to
  capture, and it keeps the run away from `~/AxidrawProjects`.

### App registration

None needed beyond the engine: a port registered in `src/modules/mod.rs` is what the registry
(`registry::effects()`) and the compositor use, so the app gets the Rust version wherever it
resolves through the engine. No file outside `native/engine` was changed.

## Not done

4. **`hand`** (not started; mapped). Its closure is the kit grammar (`_research/grammar.py`:
   `generate_tokens`, `tokens_to_points`, `integrate_kappa`) on a library hand, numpy's
   `default_rng([base_seed, idx])`, scipy's `gaussian_filter1d` (wrap / nearest), cKDTree nearest
   query, shapely STRtree segment crossings, and `np.tanh`. Findings that decide the route:
   - the kit's `_feat`, `_ctx`, `_continuity`, `_tok_*`, `_pool`, `integrate_kappa` and the
     default-argument path of `draw` / `generate_tokens` are the same code as Hand Drift's frozen
     copy, which `src/gesture/handdrift.rs` already ports bit-identically; only `max_tokens=400`
     differs. But those Rust items (`Grammar::draw`, the pools, `generate_tokens`,
     `tokens_to_points`) are **private** to `handdrift.rs`, and `src/gesture` was off limits, so a
     port would either duplicate ~250 lines plus the table decoding (`library.rs`'s `library_hand`,
     also private) or make a handful of items `pub` there. The second is the right call; it needs
     the gesture helper's (or your) OK.
   - `np.tanh` is numpy's own SIMD routine (rule 35: 51,116 of 300,000 differ from libm) and is not
     ported anywhere in the crate. Without its source it is likely the one place `hand` would part
     from Python (by about an ulp of the offset, ~1e-15 mm), which is where the brief's
     contact-sheet route would apply.
   - The STRtree crossing pairs are order-free where they are used (`lexsort` / boolean masks),
     so a box-prefiltered GEOS `intersects` reproduces them; cKDTree's nearest query needs its
     `fma(dy, dy, dx * dx)` metric (rule 35) and its tie choice (rare: equidistant samples).
5. **`eigen_fill`** (not started). `_eigenmode` solves with `scipy.sparse.linalg.eigsh(a, k,
   M, sigma=0.0, which="LM", v0=...)`: ARPACK shift-invert, i.e. SuperLU's factorisation plus
   implicitly restarted Lanczos. Bit-identical output would mean reproducing both; that is far
   past the hour's hunt, so this one is a contact-sheet port from the start (own sparse solver,
   compare drawings), plus `distance_transform_edt` and `ndimage.gaussian_filter`.

No contact sheets were made: every module that was ported is bit-identical, so there was nothing
to judge. `native/engine/parity/sheets-rsfx/` does not exist yet.
