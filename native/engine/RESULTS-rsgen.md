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

## text: bit-identical

`src/modules/text.rs`, `src/modules/fontglyph.rs` (`_fontglyph._pen_contours` and the stick
fonts), `src/modules/hershey.rs` (vpype's Hershey fonts and `_text_line`, moved out of
`glyphgram.rs` and given `spacing`; glyphgram re-proven after the move, 715/715). 354 parity
cases (the grid, all 42 fonts, over six texts including blank lines, characters outside every
font, whitespace-only text and one glyph), 2,676,928 coordinates, all equal as raw bits.

* **Fonts are data, not a font parser.** The ten CamBam stick fonts are all-integer quadratic
  TrueType outlines with no composites, so `parity/export_fonts.py` now writes fontTools' own
  `DecomposingRecordingPen` recording of every mapped glyph (plus `unitsPerEm`, the best cmap
  and the advances) to `data/stick/<id>.bin` (180 KB), and exports all 32 vpype fonts, not just
  glyphgram's ten (the ten existing files came out byte-identical). Rust replays the ops
  through the ported `_pen_contours` / `_flatten_quad` / `pen.rs`'s `_flatten_cubic`. A real
  TrueType parser would compute TrueType's implied midpoints itself; `ttf-parser` does that in
  `f32`, which would not have been exact.
* Python passes `flatten_tol` (labelled mm) to the flattener in font units (1000 per em); the
  port keeps that.
* The dedupe keys are `round(v, 3)`. `pyfloat::round_ndigits` formats exact decimals and
  made the stick path only 5x; `text.rs` has an exact fast path (`v * 1000`, clearly away
  from a half, then one correctly rounded division) with the formatter as the fallback, tested
  against it on 400k values including constructed halves.

| case | Python | Rust | speedup |
|---|---|---|---|
| 300 characters, stick3 | 145 ms | 7.0 ms | 21x |
| 300 characters, stick9, tolerance 0.02 | 322 ms | 14.5 ms | 22x |
| 300 characters, Hershey timesrb | 14.4 ms | 0.15 ms | 99x |

## text_fill: the same drawing, not bit-identical (judge on the sheets)

`src/modules/text_fill.rs`, one new dependency (`skrifa` =0.47.0, the version `native/app`
already locks). Evidence: `parity/sheets-rsgen/text_fill.png` and `text_fill.md` (Recursive, 8
settings across the four axes, tolerance, tracking, accents), `text_fill-system.png` / `.md`
(8 system faces: Arial, Times New Roman, Georgia Bold Italic, Courier New, Helvetica faces 0
and 1, Avenir Next, Menlo). Regenerate with `rsgen_sheets.py text_fill`.

Why not exact: Python instances the variable font with fontTools' `instantiateVariableFont`
(gvar / HVAR in doubles) and merges overlapping contours with skia-pathops' non-zero
`simplify()`. Bit parity means reimplementing fontTools' instancer arithmetic and Skia's path
ops; the brief's hour went into closing the gap instead:

* skrifa draws outlines (glyf, CFF, CFF2; gvar / HVAR at the axis location) into the ported
  `_pen_contours`; i_overlay's non-zero simplify stands in for pathops.
* **skrifa's unscaled mode rounds instanced points to whole font units** (FreeType's
  behaviour); fontTools keeps doubles. Drawing at ppem = unitsPerEm uses skrifa's 1/64-unit
  fixed point instead, which cut the error 10-100x. Advances are `otRound`ed, as the instancer
  writes hmtx.

Where it parts (`text_fill.md`): ring count equal on every row; at axis masters (weight 300 /
1000, static fonts) the geometry is identical (Hausdorff 0.0000 mm, area 0.000%) and only the
ring start points, orientation and order differ (Skia vs i_overlay); between masters the
Hausdorff distance is at most 0.0094 mm and the even-odd area covered by one side only is
0.01-0.02% of the ink, 0.69% on the accent row (composite glyphs: component offsets under
variation). Vertex counts differ by 0-5 per line (the simplifiers drop collinear points
differently). `parity.py text_fill` checks schema, invalid params and that both sides raise
on the same cases, and prints "same kind (sheet)" instead of claiming bits
(`cases.APPROXIMATE`).

Fonts resolve as Python's `_resolve_font` does: `recursive` (embedded from
`axibridge/fonts/variable/`, read at compile time, not copied), a `sys:<path>#<face>` id in one
of `system_fonts._SEARCH_DIRS`, an uploaded font asset from the asset store, else Recursive.

| case | Python | Rust | speedup |
|---|---|---|---|
| 300 characters, Recursive at 400 | 35.9 ms | 3.0 ms | 12x |
| 300 characters, Arial | 19.5 ms | 1.5 ms | 13x |

## Not done: lineart_edges, lineart_hatch (with `_lineart.py`)

I stopped here on context budget, not because I hit a blocker. Scoping for whoever picks it up:

* Size: `_lineart.py` 721 lines + `lineart_edges.py` 186 + `lineart_hatch.py` 138, all numpy /
  scipy.ndimage. Already in the crate and reusable: `pixelgen::luma_grid` / `working_dims` /
  the tone LUT, `gesture::scipy::gaussian_filter1d` / `gaussian_filter2d` (check that their
  `truncate` and `mode` match `scipy.ndimage.gaussian_filter`'s defaults, 4.0 and `reflect`),
  `gesture::nprandom` for `default_rng(seed)`.
* **`np.tanh` is not libm's here**: measured 205,894 of 1M arguments in [-3, 0] differ from
  `math.tanh` (numpy 2.2.6 has its own ASIMD float64 kernel, `loops_hyperbolic`). `xdog` only
  compares `1 + tanh(sharpness * d)` against a cutoff, so a libm `tanh` flips rare pixels; exact
  means porting numpy's kernel. `np.arctan2` matched libm on 1M pairs.
* Still to write: `distance_transform_edt` (exact Euclidean, integer squared distances, so
  reproducible), Zhang-Suen `thin_mask` (boolean, exact), the run-midpoint tracer (`_dots`,
  `_connect`, `_dedupe_v_against_h`, `_join_ends`, `_smooth_line`), `streamlines` / `_integrate`
  (`np.linalg.norm` of a 2-vector is `sqrt(dot)` via BLAS: `gesture::accel::norm`) and `hand`.
* Uses: `lineart_hatch` 2 layers in the owner's projects, `lineart_edges` none (survey).

## Summary

| module | status | parity | speed vs Python |
|---|---|---|---|
| lissajous, grid, linescan, subline, margins, squiggle_lr, longwave, polyspiral, waves, halftone, dots | already ported before this branch | bit-identical (PORTING.md) | 21-173x |
| venation | ported | bit-identical, 150 cases | 2-4x (Accelerate-bound; more in use, see above) |
| text | ported | bit-identical, 354 cases | 21-99x |
| text_fill | ported, same kind | sheets: identical at masters / static fonts, <= 0.0094 mm between | 12-13x |
| lineart_edges, lineart_hatch | not done | | |

Other changes: `parity.py` knows `cases.APPROXIMATE` (prints "same kind (sheet)"); `bench.py`
clears the trajectory cache before timing a `ProcessModule`; `export_fonts.py` exports all 32
Hershey fonts and the stick fonts; `parity/rsgen_sheets.py` is new. PORTING.md's tables are
not updated (left for the merge, to avoid conflicts with other helpers editing it).
The first `export_fonts.py` run imported `axibridge.sources.text` before the script used
`common`'s config isolation (fixed in the same commit); an import only, nothing was written.
