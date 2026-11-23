# RESULTS-rsgen: the simpler generators (2026-11-23)

Branch `native/rsgen`. The brief listed lissajous, waves, longwave, polyspiral, subline,
venation, text, text_fill, lineart_edges, lineart_hatch, dots, grid, halftone, linescan,
squiggle_lr and margins. Checked against `src/modules/` and the registry first: **eleven were
already ported and bit-identical** (`lissajous`, `grid` in `shapes.rs`; `linescan`, `subline`,
`margins`, `squiggle_lr`, `longwave`, `polyspiral`, `waves`, `halftone`, `dots` in
`plotterfun.rs`), so nothing was done to them. The work here is the other five.

No app change is needed for any of them: `native/document`'s `catalog::source_ported(id)` asks
`registry::get_source(id)`, so a module registered in `src/modules/mod.rs` is drawn by Rust
from then on, and the Python door is no longer asked.

Times: min of 5, single thread, module body only (`parity/bench.py`), on this Mac while other
builds ran.

## venation: bit-identical

`src/modules/venation.rs`, plus `src/npblas.rs` (numpy's `a @ b.T` on Accelerate). 150 parity
cases (the grid over 6 seeds, including the node-cap run at `kill` 0.5), 675,436 coordinates,
every one equal as raw bits. Registered with its declared time axis (`steps`) in
`registry::DECLARED_TIME_AXES`, so the master timeline folds into it as in Python.

What made it exact:

* The distance matrix is `(a2 + b2) - (2.0 * attractors) @ nodes.T` (Python's `2.0 * a @ b`
  parses left to right). The matmul is the one piece numpy hands to BLAS, and **Accelerate
  picks a different kernel by shape**: with k = 2, measured against `math.fma`, a product is
  `fma(a1, b1, a0 * b0)` for most (m, n), plain `a0 * b0 + a1 * b1` for others (n = 1, m = 1,
  some n < 8), and a mix inside one result for small m. No formula reproduces that, so
  `npblas::matmul_bt` calls the same Accelerate symbols numpy 2.2.6 calls
  (`cblas_dgemm$NEWLAPACK$ILP64` RowMajor/NoTrans/Trans, the `dgemv` matrix-vector and
  vector-matrix cases, `ddot` for 1 x 1), as `gesture::accel` already does for `dgemv`.
  Off macOS it falls back to plain loops (correct, not numpy's last bits).
* Python's `trajectory()` always runs to the axis bound (600) and slices the prefix; the port
  runs only the `steps + 1` yields the state needs (same output, less work).
* `np.clip` is `min(max(x, lo), hi)` with `a > b ? a : b`; `np.hypot` is libm's.

| case | Python | Rust | speedup |
|---|---|---|---|
| defaults, steps 600 | 68.8 ms | 16.6 ms | 4x |
| 3000 attractors, steps 600 | 215 ms | 94.9 ms | 2x |
| kill 0.5 (hits the 8000-node cap), steps 600 | 238 ms | 96.0 ms | 2x |

The remaining time is Accelerate's `dgemm`, the same library on both sides. At the default
`steps` (120) Python still runs 600 steps and Rust runs 121, so in use the gap is wider.
