# RESULTS-rsfx2: the last two effects, `hand` and `eigen_fill` (2026-11-23, branch native/rsfx2)

Both are registered under their Python ids (`src/modules/mod.rs`), so documents resolved through
the engine use them. One switch, `AXENGINE_RSFX2`: unset or anything else = both Rust;
`0` / `false` / `off` / `no` = both back to the Python door; `exact` = only the bit-identical
`hand` (what `parity/common.py` pins, so `parity.py`, `compose.py`, `bench.py` and the rest keep
proving bit identity; `parity/rsfx2.py` sets `1` for itself, as `rsfm.py` does for fast marching).

| # | id | result | Python | Rust 1 thread | Rust parallel |
|---|---|---|---|---|---|
| 1 | `hand` | bit-identical, 87 cases (6 raising both), 1,076,258 coords | 22.1-22.7 s | 6.4 s (3.5x) | 0.83 s (27x) |
| | `hand` wander, stray 8 | bit-identical | 24.9-26.0 s | 7.2 s (3.6x) | 0.91 s (28x) |
| 2 | `eigen_fill` | NOT bit-identical (own eigensolver): identical on 5 of 8 sheet cases, a sibling figure on degenerate shapes | 23-320 ms cold, 14-75 ms warm | | 13-239 ms cold (1.0-2.1x), 1.5-6 ms warm (5-20x) |
| | `eigen_fill` bed rect, mode 200, k 224 | sibling figure | 10.8 s cold, 208 ms warm | | 2.7 s cold (4x), 21 ms warm (10x) |

`hand` times: `bench.py hand`, synthetic 200k-vertex input (~1,000 paths), min of 2, Python's
stroke memo cleared before every timed call (the port has no memo, so a memo hit would time a
cache, not the work). Load average ~6.8 on 12 cores while measuring.

## 1. `hand` (`src/modules/hand.rs`)

Everything in `effects/hand.py` + `effects/_hand/engine.py`: the pin rules at apply (pin naming
the hand, a stale pin falls back to the current version, unknown hand = unchanged copies), the
`(seed * 31 + ctx.seed) & 0x7FFFFFFF` stream per path (`default_rng([base, idx])`), resampling,
the odd-reflection Gaussian, the chunked stroke (400-token chunks continued from the last two
tokens), heading high-pass, the closed seam cross-fade, numpy's `tanh` soft ceiling, the inward
fold soft limit, `_protected` / `_unfold` (crossings, outermost-first cuts, the closed-ring
shift), and the cKDTree ceiling clamp.

Reused, not duplicated: the Hand Drift chain (`gesture::handdrift`; the one change there is
`generate_with` taking its token cap, plus a public `generate_tokens_ctx` for a context +
`max_tokens` draw; the other callers pass the old 200), `library::load_library_hand` (the kit's
`ctx.use("hand")`), `nprandom`, `npmath` (pairwise mean, cumsum, interp, unwrap, gradient,
`np_tanh`), `scipy::gaussian_filter1d`.

Exactness notes:
- Segment crossings (shapely STRtree `query(predicate="intersects")`): an envelope sweep, then
  GEOS `intersects` on the two segments. The pair set is what shapely returns; order does not
  reach the output (`_protected` sets flags, `_unfold` lexsorts on unique keys).
- The ceiling's nearest sample: a small kd-tree with cKDTree's metric `sqrt(fma(dy, dy, dx*dx))`.
  On an exact distance tie between two DIFFERENT samples the port takes the lowest index, which
  may not be cKDTree's traversal choice. Not hit on any case (the closed ring's duplicated start
  sample ties with itself, harmlessly). Kept as the one known theoretical parting.
- Python's heading memo is a cache only, so it is not reproduced.

Speed: two thirds of the remaining single-thread time is numpy's `argpartition` introselect
inside the Hand Drift kNN draw (whose output ORDER the random pick indexes, so it cannot be
replaced by a cheaper selection without changing the drawing), the rest mostly the long-kernel
Gaussians. `scipy::gaussian_filter1d` now runs its symmetric branch eight outputs at a time
(`symmetric_lanes`: each output's taps in the same order, the eight accumulators interleaved);
that cut the single-thread time from 7.4 s to 6.4 s here, and it speeds every Gesture Studies
caller. Unit test `lanes_match_scalar` checks the bits against the old loop on all three modes,
including kernels longer than the line. `parity/gesture.py` (all Gesture Studies) was started after
the change but had not finished when this was written (over an hour on the loaded machine, still
computing in its Python reference); `hand`'s own parity run after the change is bit-identical.

## 2. `eigen_fill` (`src/modules/eigen_fill.rs`, `src/modules/eigensolve.rs`)

The eigensolve is the one step not reproduced: scipy's `eigsh(A, k, M, sigma=0)` (SuperLU +
ARPACK) is replaced by `eigensolve::lowest`, a solver of the same kind. The membrane operator is
ordered along the lattice's shorter side (bandwidth = that side), factored by Accelerate's banded
Cholesky (`dpbtrf`), and inverted by block Lanczos (block 8, so modes repeated up to eight times
are all found), with the three-term recurrence, one full reorthogonalisation pass (a second only
when the first removed most of a column), Cholesky-QR inside the block, and Rayleigh-Ritz through
`dsyevd` until every wanted Ritz pair's residual is under 1e-12 of the largest. The generalised
(image density) problem is solved as `D^-1/2 A D^-1/2`. Small lattices (n <= 400) go dense.
The start block is a fixed numpy stream, so a given shape always draws the same picture.
Unit tests: the 1-D Laplacian's known spectrum and residuals, and a square lattice's exactly
repeated eigenvalues.

Everything else is Python's arithmetic step for step: the even-odd region and `buffer(0)`, the
scanline raster (two passes AND-ed, the MAX_NODES coarsening), scipy's exact feature transform for
the held extension (`_VoronoiFT` ported, so ties fall as scipy's do), the mass sampler, the k bucket
and ceiling, sign / unit-peak pinning and float32 storage, the degeneracy groups (local median),
the least-ink `_settle` sweep and probe ranking, the blend (the chord partner's term in float32, as
numpy's weak Python scalar keeps it), the padded `gaussian_filter` (reflect), the levels,
marching squares and the GEOS clip. The basis is cached per process like Python's `_CACHE`.

### Where the results part (`parity/rsfx2.py`, `parity/sheets-rsfx2/eigen_fill.png` + `results.json`)

8 sheet cases plus 2 report-only, each Python call on a cleared basis cache:

| case | strokes py / rs | ink py / rs (mm) | max / p99 nearest-vertex distance |
|---|---|---|---|
| A circle r40, defaults | 17 / 17 | 1305.3 / 1305.3 | identical bits |
| B square, mode 7, mix 0.6 (degenerate pair) | 33 / 33 | 2297.2 / 2290.6 | 0.84 / 0.64 mm |
| C rect 200x120, mode 30, sand | 121 / 121 | 10158.2 / 10158.2 | 3e-12 mm |
| D annulus, mode 12, spread 4 | 21 / 22 | 2318.5 / 2321.1 | 5.8 / 3.5 mm |
| E star, mode 20, 15 levels | 106 / 106 | 866.9 / 866.9 | identical bits |
| F C shape, mode 60 | 76 / 76 | 2539.0 / 2539.0 | identical bits |
| G dumbbell, mode 120 | 122 / 122 | 3543.6 / 3543.6 | identical bits |
| H circle, image density 0.8 | 51 / 51 | 2595.6 / 2595.6 | identical bits |
| I rect at x 100 (minx != miny) | 29 / 29 | 1946.2 / 1905.3 | 4.5 / 2.6 mm |
| J bed rect, mode 200, spread 24, detail 0.5 | 329 / 335 | 27539 / 28357 | 6.0 / 4.3 mm |

Converged vectors agree with ARPACK's well past float32, so a shape with no repeated
frequencies near the drawn mode comes out bit-identical. Where a mode is degenerate (the square,
the annulus, a long rectangle's or the bed's crowded high spectrum) any rotation inside the group
is an equally valid eigenbasis; Python's `_settle` sweeps angles relative to the solver's own basis,
so the least-ink figure it lands on (and on ties, its mirror or a rotated lobe pattern) depends on
where ARPACK started. Rust lands on a sibling of the same family: in an earlier build B came out as
Python's figure mirrored, and D's lobes sit at a different angle round the ring. That is the only
kind of difference seen. These are the sheets to judge.

Speed: the cold first solve is 1-2x Python at default modes (the solve is small and Python's is
already C) and 4x on the largest case; Rust's warm path (cached basis, a Mode drag inside one k
bucket) is 5-20x. Solver time on the bed case: factor 0.03 s, solves 1.1 s, orthogonalisation
0.75 s (`AXENGINE_EIGEN_STATS=1` prints the split).

### Two findings in the Python reference (not edited; reproduced on purpose)

(2026-11-24: item 1 is **fixed in both engines** at Ian's call, in one commit; `parity/rsfx2.py` gained
off-origin cases I to M and fails unless K, the 100 x 50 rectangle at x 100, y 10, draws in both. Item 2
is left as it is.)

1. **The raster's scanlines use the wrong axis origin.** `_eigenmode._slices` places row r at
   `lo + r * pitch` with `lo` the scan direction's own minimum: horizontal scanlines sit at
   `y = minx + r * pitch` and vertical ones at `x = miny + r * pitch`. Only shapes with
   `minx == miny` rasterise correctly; any other is masked from a mis-registered pair of passes
   (a 100 x 50 rectangle at x 100, y 10 gets 0 interior nodes and draws nothing; case I draws a
   wrong partial membrane). The port reproduces it so documents look the same on both engines; the
   fix is one token in each place (`miny` / `minx` for `c`), `slices` in `eigen_fill.rs` marks it.
   Ian's call whether to fix it in both.
2. **Python's output depends on what the process drew before.** `_settle` canonicalises a
   degenerate group in place inside the cached basis, but the blend also reads the chord partner
   (when it is the next group) and the spread modes, which are settled only if an earlier call
   visited their group. The port always gives a fresh process's result (only the current mode's
   group settled), which is what `rsfx2.py` compares against.

## App / document changes

None needed. Both ports are registered in `src/modules/mod.rs` under the Python ids, so anything
that resolves through the engine (`registry::effects()`, the compositor) uses them. `hand` reads
the frozen library through `gesture::library::Data::locate()` (`AXENGINE_GESTURE_ROOT`, else this
checkout's `axibridge/sources`), exactly as the Gesture Studies already do; if the app ships the
engine without that folder, `hand` returns the layer unchanged (Python's unknown-hand behaviour).
No file outside `native/engine` was changed.

## Not done

- `parity/gesture.py` full re-run after the `gaussian_filter1d` interleave: started, not finished
  at the time of writing (see 1). The unit test proves the bits for every mode and kernel length.
- `hand`: cKDTree's choice on an exact distance tie between two different samples (never hit).
- `eigen_fill`: bit identity (by design); a faster cold solve (a nested-dissection sparse
  Cholesky would cut the solves on the largest lattices; not worth it while no project uses it).
- No `--real` captures: neither effect has a stored use in the owner's projects (PORTING survey).
