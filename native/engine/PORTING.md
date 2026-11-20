# Porting the engine to Rust: the map

The engine moves to Rust module by module. The Python engine (`axibridge/`) stays the
reference: a port counts only when the parity harness shows it reproduces the Python
output **bit for bit** on synthetic inputs, a params grid, and inputs captured from copies
of real projects. This file is the map: what is registered, how hard each module is to port,
what has been ported, and what the rest needs.

State on 2026-11-20: **32 of 64 registered modules ported, all bit-identical.** That is every
module in the pure-loop class, plus the image foundation (`src/image/`: PIL-exact decoding,
resampling, blur, plates, the asset store) and the 13 image modules it turned into loops,
including `image_threshold`, the most used generator.

## Commands

```bash
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
(cd native/engine && cargo test --release)              # Rust unit tests (51)
.venv/bin/python native/engine/parity/parity.py         # parity for every ported module (~12 min)
.venv/bin/python native/engine/parity/parity.py freehand -v   # one module, one line per case
.venv/bin/python native/engine/parity/parity.py --image       # the image foundation vs PIL (~70 s)
.venv/bin/python native/engine/parity/bench.py          # Python vs Rust, min of 5, single thread (~70 s)
.venv/bin/python native/engine/parity/survey.py --md    # regenerate the table below
.venv/bin/python native/engine/parity/capture.py ID...  # (re)capture real effect inputs
```

`parity.py` and `bench.py` build the release CLI (`target/release/axengine`) first. Both set
`AXIBRIDGE_CONFIG_DIR` to a fresh temp dir before importing axibridge, and only ever load
COPIES of `~/AxidrawProjects` (into `$TMPDIR/axengine-parity/`, override with
`AXENGINE_SCRATCH`). Captured effect inputs are cached there too; delete
`capture-<id>.pkl` to recapture.

## Layout

| Path | What |
|---|---|
| `src/geom.rs` | the IPR: `Path` (points, `filled`, closure = first==last), `Layer`, `PathDocument` |
| `src/context.rs` | `EffectContext` (layer id, translation, seed, page, line diameter) |
| `src/params.rs` | params from the same JSON Pydantic accepts, with Pydantic's coercion rules |
| `src/registry.rs` | `EffectModule` / `SourceModule` traits; run any port by its Python id |
| `src/pyfloat.rs` | CPython-exact float operations (see "Exactness rules") |
| `src/pyrandom.rs` | CPython `random.Random` (MT19937, CPython seeding and methods) |
| `src/noise.rs` | the shared lattice hashes, value noise, fbm, `_resample` |
| `src/image/` | the image foundation: `decode` (PNG via `png`, EXIF orientation), `jpeg` (libjpeg-turbo-exact baseline decoder), `pil` (Pillow's convert / transpose / LANCZOS resize / Gaussian and box blur), `assets` (`AssetStore`, `sample_rows`), `tone` (`image_processing`, CMYK/HSL plates) |
| `src/marching.rs` | marching squares (`axibridge/marching.py`) |
| `src/modules/pixelgen.rs` | `_pixelgen.py`: the plotterfun params, `working_dims`, `luma_grid`, `ImageSampler`, tone LUT, `pixel_doc`, `circle` |
| `src/io.rs`, `src/bin/axengine.rs` | binary request format and the CLI the harness drives |
| `src/modules/` | one file per ported module (or small family) |
| `parity/` | `survey.py`, `capture.py`, `cases.py`, `parity.py`, `bench.py`, `common.py` |

Two dependencies: `serde_json` with `float_roundtrip` (see Cargo.toml for why that feature is
load-bearing), and `png` for PNG decoding (lossless, so any correct decoder gives Pillow's
samples; raw samples are unpacked the way Pillow's `PngImagePlugin` does). JPEG is decoded
in-crate: no Rust JPEG decoder reproduces libjpeg-turbo's pixels (`zune-jpeg` 0.5 measured up
to 4 levels off per channel on the owner's photos).

## How a port is checked

For each module, `parity.py`:

1. compares the Rust field declarations with the Python params model (names, order,
   defaults including int-vs-float, `ge`/`le`/`gt`/`lt`, Literal options);
2. sends params Python rejects (beyond a bound, a fraction for an int, a list for a number,
   a bad Literal) and requires the port to reject them too;
3. runs every case through `inst.apply(paths, Params(**p), EffectContext(**ctx))` or
   `inst.generate(Params(**p))`, exactly as `compose` and `gencache` call them, and through
   the Rust CLI, with coordinates crossing as raw little-endian f64 (never decimal text);
4. passes a case only if layer ids/names/colours, width/height, the `source` string, path
   counts, `filled` flags and vertex counts are equal and every coordinate is equal as raw
   IEEE-754 bits. A case where Python raises must also fail in Rust.

The cases: defaults; every bounded field alone at its low and high bound (clamped by
`cases.LIMITS` only where a bound would take minutes in Python); every bool flipped and every
Literal option; all-low and all-high; six random settings from a fixed seed; stored params
from the owner's projects (generators), and captured real inputs with their stored params
(effects). Effects also run on an edge set (a dot, one segment, a back-and-forth, filled and
unfilled closed squares, consecutive duplicates, sub-step paths, negative coordinates).
Geometry-as-params sources (pen, drawing, territory, mosca2) get synthetic captured params,
including ones that must raise.
Image modules (`cases.IMAGE_SOURCES` / `IMAGE_EFFECTS`) run every case against an assets
folder that travels with the request (both sides load every file in it, as a project load
does): the grid on synthetic assets (`cases.synthetic_assets`: RGBA with soft alpha, a 4:2:0
JPEG, grey and palette PNGs, a 5-frame JPEG sequence, a non-image "font"), one-off cases (every
channel plate, legacy params, missing / non-image assets that must raise), and every stored
layer of the owner's projects on a copy of that project's `assets/`, with a few variations.

Nothing is loosened per module. If a port ever cannot be bit-identical, the rule is: the
harness still fails it, its source names the exact operation and why, and it stays under
1e-9 mm. No port needed that exception.

## Exactness rules (each one found by a failing comparison or a measurement)

1. **`math.hypot` / `math.dist` are not libm `hypot`.** CPython 3.12+ uses its own
   compensated `vector_norm`. Use `pyfloat::hypot` / `dist` / `hypot_n`.
2. **Builtin `sum()` of floats is Neumaier-compensated** in CPython 3.12+, not a left fold.
   `Path.length()`, means and box filters all go through it. Use `pyfloat::sum`.
3. **`sin` and `cos` of the same argument in one function are merged by LLVM into
   `__sincos_stret` on macOS**, which differs from separate libm calls in ~0.14% of
   arguments (283 of 200k measured). This broke `flowfield` at 5.7e-14 mm. Always call
   `pyfloat::sin` / `cos` (kept out of line).
4. **`x ** 2` is libm `pow(x, 2.0)`, and Apple's `pow(x, 2.0)` is not always `x * x`**
   (2577 of 2M in CPython itself). LLVM folds a constant `powf(2.0)` into `x * x`, so use
   `pyfloat::pow`, which hides the exponent behind `black_box`.
5. **Float `//` and `%` go through `_float_div_mod`** (quotient snapped to an integer), not
   `floor(a / b)`. Use `pyfloat::floordiv` / `fmod`.
6. **`min(a, b)` / `max(a, b)` keep the first argument on ties**; `max(seq, key=...)` keeps the
   first maximum. Use `pyfloat::min` / `max` and first-wins scans.
7. **`round(x)` is ties-to-even** (`pyfloat::round`); `int(x)` truncates.
8. **Pydantic never validates defaults**: a `float` field declared `default=3` holds the int
   `3`, which prints as `3` where a given `3` prints `3.0` (`lissajous`'s `source` string).
   Read such fields with `Params::float_int_default`; the schema check enforces it.
9. **JSON floats must parse correctly rounded**: serde_json's default fast path can land one
   ulp off; the `float_roundtrip` feature is required.
10. **Integer hashes** on Python's unbounded ints masked with `& 0xFFFFFFFF` are reproduced
    by i64 wrapping arithmetic then the same mask (mask = reduction mod 2^32).
11. **RNG draw order is part of the output**: `a if rng.random() > t else b[rng.randrange(n)]`
    draws the second number only on the else branch; a set comprehension
    `{rng.randrange(..) for _ in range(2) if rng.random() < p}` draws `random()` first.
    `sorted(..., key=...)` computes each key once, in list order, before sorting (that is
    when a key's `rng.random()` is drawn); `reverse=True` is still stable.
12. **Python's `Path(points=[])` raises** (`min_length=1`); the registry rejects empty output
    paths the same way, so a module that would emit one fails in both.
13. `math.exp/log/atan2/sqrt` and lone `sin`/`cos` are the same libm calls in both languages
    on macOS. On another platform (the Pi) libm differs: parity must be re-run there before
    trusting a port on that machine.

Image rules (the foundation in `src/image/`, checked by `parity.py --image` on arrays, against
PIL itself, before any module):

14. **Pillow's 8-bit filters are fixed point; port the C, not the maths.** `resize(LANCZOS)` is
    double-precision coefficients (libm `sin`, `M_PI`) normalised to 22-bit integers
    (`PRECISION_BITS = 32 - 8 - 2`, rounded half away from zero), a horizontal pass over only
    the rows the vertical pass reads, `int` accumulators starting at `1 << 21`, and a clip
    table. `GaussianBlur(r)` is NOT a Gaussian: three extended-box passes per axis whose box
    comes from `_gaussian_blur_radius` computed in C `float`, applied with `UINT32` wrapping
    accumulators. `convert("L")` is `(r*19595 + g*38470 + b*7471 + 0x8000) >> 16`.
15. **The C compiler's contraction choices are part of the output.** `_gaussian_blur_radius`
    has `l * (l + 1) - 3 * sigma2`: if a compiler fused `3 * sigma2` into an FMA, 39 of the
    40,000 two-decimal radii up to 400 would get a box weight one off. One-pass pixel windows
    that round differently under the two forms (`parity/image.py`, "blur contraction") show
    the shipped wheel computes it UNFUSED. Rust never contracts, so plain `f32` code matches.
    Resampling's `in0 + (xx + 0.5) * scale` could fuse too, but `in0` is always 0 here.
16. **A blur radius crosses into C as `float`** (`PyArg_ParseTuple "(ff)"`), after Python
    rounded it with `round(x, 2)` for the cache key: `pyfloat::round_ndigits` (exact-decimal,
    ties to even, as `{:.2}` formatting is) then `as f32`.
17. **JPEG pixels are the decoder's, so the decoder is ported too** (`src/image/jpeg.rs`):
    libjpeg-turbo's ISLOW IDCT with its range-limit table, "fancy" triangle upsampling with
    first/last rows duplicated as context and plain replication where libjpeg falls back
    (`downsampled_width <= 2`), and the 16-bit fixed-point YCbCr tables. Entropy decoding is
    lossless, so baseline and progressive (spectral selection + successive approximation)
    only need to be correct. Identical on every real JPEG/MPO asset (12 MP included), on
    synthetic 4:4:4 / 4:2:2 / 4:2:0 / grey / restart-marker files, and on progressive
    re-encodes of a real photo. Arithmetic coding, 12-bit and CMYK JPEGs are refused (an
    error, never an approximation); if one turns up, the fallback is to hand the engine
    PIL-decoded pixels (the store caches decoded planes, so a host can fill it from Python).
18. **PNG modes are Pillow's, not the file's**: 1-bit grey is `1` (0/255), 2/4-bit grey scale
    by 85/17, 16-bit colour keeps the high byte, 16-bit grey+alpha becomes `RGBA`, a palette
    stays `P` and `tRNS` never makes an alpha band. 16-bit grey (`I;16`, whose `convert("L")`
    clips) is refused.
19. **numpy element-wise maths is C maths, not CPython's**: `np.hypot` is libm `hypot` (not
    `math.hypot`'s compensated norm), `array ** 2` is `x * x` (numpy's fast scalar power, not
    libm `pow`), `np.gradient` is `(f[i+1] - f[i-1]) / 2.0` with one-sided edges.
20. **Python values are rows of `byte / 255.0`**: the store keeps exactly those doubles (and
    the CMYK / HSL plate maths in double), and the `ImageSampler` LUT index is
    `int(v * 255 + 0.5)` on them.

## Ported modules

All bit-identical on every case. Times are min of 5, single thread, module body only
(params already validated), on this Mac with another build running.

| # | id | kind | parity cases (raising) | coords compared | case | Python | Rust | speedup |
|---|---|---|---|---|---|---|---|---|
| 1 | `freehand` | effect | 62 | 2,490,934 | synthetic 200k vertices | 1690 ms | 38.5 ms | 44x |
| | | | | | largest real call (50k) | 1040 ms | 20.7 ms | 50x |
| 2 | `coherent_jitter` | effect | 62 | 794,076 | synthetic 200k | 958 ms | 6.4 ms | 149x |
| | | | | | largest real call (177k) | 116 ms | 2.0 ms | 59x |
| 3 | `multipass` | effect | 22 | 783,726 | synthetic 200k, count 4 | 72 ms | 0.63 ms | 113x |
| 4 | `perspective` | effect | 44 | 191,054 | synthetic 200k | 64 ms | 0.48 ms | 133x |
| 5 | `smoothen` | effect | 38 | 283,802 | synthetic 200k | 434 ms | 16.3 ms | 27x |
| 6 | `continue_strokes` | effect | 42 | 294,210 | synthetic 200k, both ends | 630 ms | 64 ms | 10x |
| 7 | `eyelets` | effect | 42 | 190,848 | synthetic 200k | 250 ms | 15.1 ms | 17x |
| 8 | `parasite_line` | effect | 56 | 588,998 | synthetic 200k | 666 ms | 35.1 ms | 19x |
| 9 | `polygon` | source | 27 | 11,790 | 40 rings, 64-point star | 1.7 ms | 0.042 ms | 41x |
| 10 | `rectangle` | source | 17 | 170 | defaults | 0.003 ms | 0.001 ms | 3x |
| 11 | `grid` | source | 23 | 6,912 | 200 x 200 cells | 0.30 ms | 0.010 ms | 29x |
| 12 | `lissajous` | source | 25 | 388,478 | 60 turns x 4096 | 82 ms | 2.8 ms | 30x |
| 13 | `flowfield` | source | 32 | 955,084 | defaults | 158 ms | 9.5 ms | 17x |
| | | | | | 400 x 400, separation 1 | 2877 ms | 238 ms | 12x |
| 14 | `pen` | source | 50 (22) | 18,242 | 12 random subpaths | 2.2 ms | 0.073 ms | 30x |
| 15 | `territory` | source | 27 (7) | 3,655,388 | 2 x 130k-point strokes | 50 ms | 0.081 ms | 623x |
| 16 | `mosca2` | source | 22 (14) | 56,928 | largest stored | 1.3 ms | 0.023 ms | 55x |
| 17 | `drawing` | source | 64 (21) | 1,516,692 | 20 strokes, velocity tube | 14.9 ms | 0.87 ms | 17x |
| 18 | `two_hands` | source | 39 | 126,562 | 60 rounds | 2.3 ms | 0.19 ms | 12x |
| 19 | `grammar` | source | 25 | 16,626 | radial x8, tol 0.05 | 1.7 ms | 0.074 ms | 23x |
| 20 | `image_threshold` | source | 250 (4) | 641,814 | flat: RGBA png 1018x622 (stored) | 178 ms | 2.7 ms | 65x |
| | | | | | anan: JPEG sequence frame (stored) | 207 ms | 5.0 ms | 42x |
| | | | | | stone: 12 MP photo, r plate (stored) | 162 ms | 3.9 ms | 41x |
| | | | | | same, cold (decode + plate + blur) | 1843 ms | 563 ms | 3x |
| 21 | `linescan` | source | 142 (4) | 151,652 | JPEG, both directions | 103 ms | 0.79 ms | 130x |
| 22 | `subline` | source | 140 (4) | 74,457,260 | JPEG, 100 lines x 5 | 347 ms | 2.0 ms | 173x |
| 23 | `margins` | source | 144 (4) | 3,438,090 | JPEG, 10000 squiggles | 45 ms | 0.71 ms | 63x |
| 24 | `squiggle_lr` | source | 142 (4) | 12,376,074 | JPEG, 200 lines | 209 ms | 3.4 ms | 61x |
| 25 | `longwave` | source | 148 (4) | 3,324,920 | JPEG, both, depth 4 | 90 ms | 2.2 ms | 41x |
| 26 | `polyspiral` | source | 140 (4) | 21,131,848 | JPEG, spacing 0.5 | 121 ms | 5.9 ms | 21x |
| 27 | `waves` | source | 132 (4) | 23,072,508 | JPEG, 30 deg, step 2 | 185 ms | 1.9 ms | 98x |
| 28 | `halftone` | source | 140 (4) | 3,230,538 | JPEG, 100 divisions | 87 ms | 1.5 ms | 58x |
| 29 | `dots` | source | 138 (4) | 8,974,580 | JPEG, resolution 1, random direction | 140 ms | 5.8 ms | 24x |
| 30 | `linedraw` | source | 130 (4) | 8,486,814 | JPEG, defaults | 974 ms | 10.0 ms | 98x |
| | | | | | RGBA png, resolution 2 | 4671 ms | 43.6 ms | 107x |
| 31 | `misremembered` | source | 157 (30) | 2,369,128 | teste (stored) | 1563 ms | 477 ms | 3x |
| 32 | `depth_displace` | effect | 214 (2) | 618,294 | synthetic 200k, RGBA map | 182 ms | 6.3 ms | 29x |

Image rows are warm (the asset store's caches hit, as min-of-5 makes them on both sides);
`bench.py` also prints a cold row per case (first call on a fresh store). Cold, the plotterfun
family keeps 15-80x; a 12 MP photo is 3x, since both sides build full-resolution f64 planes
(Python's probe, plate and alpha decode the file three times; Rust decodes once). `misremembered`
is 3x because its cost is numpy whole-array scans (`max`, `argmax(edge * bias)`) once per
stroke, which numpy already runs in C; making it faster means keeping the maxima incrementally.
`misremembered`'s 30 raising cases are the grid's tone settings that flatten the image (its own
"no structure to remember" error), raised identically in both.

The slowest ratios (10-17x) are the ports dominated by exactness-mandated libm work:
CPython's compensated `hypot` in every resample step, real `pow(d, 2.0)` calls in
`flowfield`'s spacing test, `atan2` per turning angle in `continue_strokes`. They are honest
numbers; making them faster means changing the Python reference first.

## The survey: every registered module

Class = the worst dependency in the module's import closure (its own file plus every
axibridge helper it imports, excluding shared infrastructure): image > external > shapely >
numpy > pure-loop. Uses = layers in `~/AxidrawProjects/*/project.json`, recovery snapshots
(date-suffixed folders) excluded. Regenerate with `survey.py --md`.

`fontTools` appears in most image modules only because `assets.py` decodes font assets
too; it is not used by the modules themselves.

| # | id | kind | class | uses | lines (own/closure) | third-party deps | status |
|---|---|---|---|---|---|---|---|
| 1 | `coherent_jitter` | effect | pure-loop | 14 | 123/123 | - | ported, bit-identical, 147x |
| 2 | `freehand` | effect | pure-loop | 8 | 183/183 | - | ported, bit-identical, 45x |
| 3 | `perspective` | effect | pure-loop | 3 | 78/78 | - | ported, bit-identical, 137x |
| 4 | `smoothen` | effect | pure-loop | 2 | 196/196 | - | ported, bit-identical, 26x |
| 5 | `continue_strokes` | effect | pure-loop | 1 | 221/221 | - +random | ported, bit-identical, 10x |
| 6 | `eyelets` | effect | pure-loop | 0 | 250/250 | - | ported, bit-identical, 17x |
| 7 | `multipass` | effect | pure-loop | 0 | 37/37 | - | ported, bit-identical, 100x |
| 8 | `parasite_line` | effect | pure-loop | 0 | 278/278 | - | ported, bit-identical, 18x |
| 9 | `pen` | source | pure-loop | 10 | 169/169 | - | ported, bit-identical, 29x |
| 10 | `polygon` | source | pure-loop | 6 | 57/57 | - | ported, bit-identical, 39x |
| 11 | `territory` | source | pure-loop | 6 | 91/91 | - | ported, bit-identical, 614x |
| 12 | `flowfield` | source | pure-loop | 3 | 131/254 | - | ported, bit-identical, 12x |
| 13 | `drawing` | source | pure-loop | 2 | 303/303 | - | ported, bit-identical, 17x |
| 14 | `two_hands` | source | pure-loop | 2 | 183/183 | - +random | ported, bit-identical, 12x |
| 15 | `mosca2` | source | pure-loop | 1 | 135/135 | - | ported, bit-identical, 56x |
| 16 | `rectangle` | source | pure-loop | 1 | 39/39 | - | ported, bit-identical, 3x |
| 17 | `grammar` | source | pure-loop | 0 | 325/325 | - +random | ported, bit-identical, 23x |
| 18 | `grid` | source | pure-loop | 0 | 67/67 | - | ported, bit-identical, 29x |
| 19 | `lissajous` | source | pure-loop | 0 | 59/59 | - | ported, bit-identical, 31x |
| 20 | `magnetic_field` | source | numpy | 0 | 589/589 | numpy |  |
| 21 | `invert` | effect | shapely | 3 | 127/127 | shapely |  |
| 22 | `offset_fill` | effect | shapely | 3 | 296/296 | shapely |  |
| 23 | `fat_tube` | effect | shapely | 2 | 72/72 | shapely |  |
| 24 | `ribbon` | effect | shapely | 2 | 245/1250 | shapely |  |
| 25 | `hatch_fill` | effect | shapely | 1 | 348/348 | shapely |  |
| 26 | `bitmap` | effect | shapely | 0 | 165/165 | shapely |  |
| 27 | `contract_expand` | effect | shapely | 0 | 85/85 | shapely |  |
| 28 | `offset_fill_v2` | effect | shapely | 0 | 762/1245 | numpy, shapely |  |
| 29 | `brush` | source | shapely | 1 | 199/199 | shapely |  |
| 30 | `shape` | source | shapely | 1 | 162/530 | shapely |  |
| 31 | `glyphgram` | source | external | 1 | 281/281 | vpype +random |  |
| 32 | `hand_drift` | source | external | 1 | 322/1906 | numpy, scipy, shapely |  |
| 33 | `text` | source | external | 0 | 189/581 | fontTools, pathops, vpype |  |
| 34 | `linemerge` | transform | external | 0 | 111/374 | numpy, svgelements, vpype, vpype_cli |  |
| 35 | `linesimplify` | transform | external | 0 | 111/374 | numpy, svgelements, vpype, vpype_cli |  |
| 36 | `linesort` | transform | external | 0 | 111/374 | numpy, svgelements, vpype, vpype_cli |  |
| 37 | `reloop` | transform | external | 0 | 111/374 | numpy, svgelements, vpype, vpype_cli |  |
| 38 | `depth_displace` | effect | image | 0 | 215/992 | PIL, fontTools | ported, bit-identical, 27x |
| 39 | `eigen_fill` | effect | image | 0 | 246/1530 | PIL, fontTools, numpy, scipy, shapely |  |
| 40 | `hand` | effect | image | 0 | 130/11400 | PIL, numpy, scipy, shapely, skimage |  |
| 41 | `image_threshold` | source | image | 12 | 199/951 | PIL, fontTools | ported, bit-identical, 42x |
| 42 | `fast_marching_contours` | source | image | 9 | 262/1787 | PIL, contourpy, fontTools, numpy, scipy, skfmm |  |
| 43 | `gesture_studies` | source | image | 7 | 412/17023 | PIL, numpy, scipy, shapely, skimage |  |
| 44 | `fast_marching_topo` | source | image | 3 | 171/1444 | PIL, contourpy, fontTools, numpy, scipy, skfmm |  |
| 45 | `lineart_hatch` | source | image | 2 | 138/1759 | PIL, fontTools, numpy, scipy |  |
| 46 | `linedraw_v3` | source | image | 1 | 33/3890 | PIL, contourpy, fontTools, numpy, scipy, shapely |  |
| 47 | `misremembered` | source | image | 1 | 406/1301 | PIL, fontTools, numpy +random | ported, bit-identical, 3x |
| 48 | `second_reading` | source | image | 1 | 261/2189 | PIL, fontTools, shapely +random |  |
| 49 | `dots` | source | image | 0 | 59/954 | PIL, fontTools +random | ported, bit-identical, 24x |
| 50 | `halftone` | source | image | 0 | 60/955 | PIL, fontTools | ported, bit-identical, 58x |
| 51 | `homeostat` | source | image | 0 | 374/1384 | PIL, fontTools, numpy |  |
| 52 | `lineart_edges` | source | image | 0 | 186/1807 | PIL, fontTools, numpy, scipy |  |
| 53 | `linedraw` | source | image | 0 | 284/1179 | PIL, fontTools +random | ported, bit-identical, 107x |
| 54 | `linescan` | source | image | 0 | 71/966 | PIL, fontTools | ported, bit-identical, 130x |
| 55 | `longwave` | source | image | 0 | 80/975 | PIL, fontTools | ported, bit-identical, 41x |
| 56 | `margins` | source | image | 0 | 54/949 | PIL, fontTools | ported, bit-identical, 63x |
| 57 | `mosca` | source | image | 0 | 120/1262 | PIL, fontTools, numpy, shapely |  |
| 58 | `polyspiral` | source | image | 0 | 66/961 | PIL, fontTools | ported, bit-identical, 21x |
| 59 | `squiggle_lr` | source | image | 0 | 62/957 | PIL, fontTools | ported, bit-identical, 61x |
| 60 | `subline` | source | image | 0 | 51/946 | PIL, fontTools | ported, bit-identical, 173x |
| 61 | `synthesis` | source | image | 0 | 305/32798 | PIL, experiments, networkx, numpy, scipy, shapely, skimage, sklearn |  |
| 62 | `text_fill` | source | image | 0 | 209/1337 | PIL, fontTools, pathops |  |
| 63 | `venation` | source | image | 0 | 224/1051 | PIL, fontTools, numpy |  |
| 64 | `waves` | source | image | 0 | 88/983 | PIL, fontTools | ported, bit-identical, 98x |

Totals: **19 pure-loop (all ported), 1 numpy, 10 shapely, 7 external, 27 image (13 ported).**

## What the rest needs

### A. The image sampler: DONE (2026-11-20)

The foundation (`src/image/`) reproduces `assets.asset_store.grayscale / alpha / channel /
resolve_frame` and `channels.sample_rows` exactly: decode (PNG, baseline JPEG, MPO), EXIF /
XMP orientation, quarter-turn rotation, `convert("L" / "RGB")`, LANCZOS `resize`,
`GaussianBlur`, band split, the CMYK / RGB / HSL plates, frame sequences (`clip#NNNN`), and the
same caches. `parity.py --image` checks it on arrays against PIL directly (no module on top):

| group | cases | result |
|---|---|---|
| decode: every distinct real asset (+3 frames per sequence) and synthetic PNG (all colour types, 1..16 bits, palettes, tRNS, Adam7) / JPEG (4:4:4, 4:2:2, 4:2:0, grey, restart markers, progressive, odd sizes, a 12 MP photo re-encoded progressive) / EXIF orientations 0..9 / XMP orientation; compared as `convert("L")`, `convert("RGB")` and the alpha band | 429 | identical; 1 refused as not ported (16-bit grey PNG) |
| ops on random L / RGB / RGBA / LA arrays, 1x1 to 640x427 and 3024x2000: 7 transposes, LANCZOS up / down / to 3x2 / to 1x1 / a >100:1 tall image, GaussianBlur 0.01..60 (radius > image too), BoxBlur 1..3 passes, converts, a 3000-radius impulse sweep, the blur-contraction windows | 3540 | identical |
| sampler: `round(x, 2)` on 6406 values (ties included), and the Rust store vs `asset_store` (every channel, black generation 0 / 0.5 / 1, blur, rotation, resize, alpha, sequences, missing and non-image assets) as raw f64 bits | 557 | identical |

Ported on top of it, all bit-identical: `image_threshold`, the plotterfun family (`linescan`,
`subline`, `margins`, `squiggle_lr`, `longwave`, `polyspiral`, `waves`, `halftone`, `dots`,
`linedraw`), `depth_displace` (effect), and `misremembered` (numpy maths reproduced; see rule
19). Image cases carry an assets folder through the request (`io.rs`: trailing assets dir;
`common.use_assets` on the Python side): synthetic assets (`cases.synthetic_assets`) and
copies of the real projects' `assets/`.

What is not covered yet: 16-bit grey PNG (`I;16`), GIF / WebP / TIFF / BMP assets (Pillow
opens them; the engine refuses), arithmetic-coded / 12-bit / CMYK JPEGs. None occurs in the
owner's projects. Cold calls
are slower than they need be: the Rust store builds the same full-resolution f64 planes Python
does (a 12 MP photo: ~0.6 s cold vs ~1.9 s in Python; warm calls hit the caches on both sides).

### B. numpy modules

`magnetic_field` (0 uses) is numpy maths plus `np.random.default_rng`. Needs: numpy's
`SeedSequence` mixing and PCG64 (128-bit LCG, XSL-RR output), `Generator.random/uniform`,
and `Generator.normal`, which is numpy's 256-region ziggurat with its precomputed `ki/wi/fi`
tables (those must be copied from numpy's source, `ziggurat_constants.h`, not regenerated).
Then `np.interp`, `np.cumsum` (a sequential left fold), `np.linalg.norm` on 1-D vectors,
`np.linspace`, `np.arange`. Any `np.sum` / `.sum()` on floats is NOT a left fold (8-way
unrolled partial sums, pairwise above 128 elements) and must be ported as such. None of the ported modules needed numpy's RNG, so it is not in the crate yet.
`homeostat` and `venation` sit on the same RNG plus the image sampler (now ported): PCG64 +
`Generator.normal` / `uniform` / `integers` is all they lack. (`misremembered`, which only
needed numpy array maths, is ported: rule 19.)

### C. shapely / GEOS modules (10)

`invert`, `offset_fill`, `fat_tube`, `ribbon`, `hatch_fill`, `bitmap`, `contract_expand`,
`offset_fill_v2`, `brush`, `shape` (and `compose`'s occlusion masks, which are not a module
but sit on the same library). They call buffer, unary_union, difference, make_valid and
prepared contains. A pure-Rust geometry crate (`geo`, `i_overlay`) will not reproduce GEOS
output vertex for vertex. The exact route is binding the SAME GEOS (shapely 2.1.2 ships
GEOS 3.13.1 in `.venv/.../shapely/.dylibs`) through its C API and calling it in the same
order with the same arguments; the remaining Python around those calls is pure loops.
`native/spikes/pathops-occlusion/` measured two non-GEOS clippers for occlusion: faster, but
not GEOS-exact, so choosing one means accepting a new reference rather than parity. Brush and
shape also reuse the ported pen flattening.

### D. external (7)

- `linesort`, `linemerge`, `reloop`, `linesimplify`: the plot-pass transforms are vpype 1.15
  CLI fragments. `linesort` is a greedy nearest-neighbour walk over a scipy `KDTree`
  (optional 2-opt), `linemerge` an endpoint search on the same index, `linesimplify`
  shapely/GEOS `simplify(preserve_topology=False)`, and `reloop` picks each closed path's new
  seam with numpy's GLOBAL, unseeded `np.random.randint`: it is nondeterministic from one
  process to the next, so no port can match it until the Python side seeds it. They run on
  resolved geometry, so they are good candidates once the resolve path itself is in Rust.
- `glyphgram`, `text`: Hershey / font outlines through vpype and fontTools/skia-pathops; need
  the font data shipped and a glyph flattener matched to vpype's.
- `hand_drift`: frozen research code on numpy/scipy/shapely; port only with its frozen kit.

### E. the research kits (image class, but really their own projects)

`gesture_studies` (17k lines), `synthesis` (33k lines), `hand` (11k lines),
`second_reading`, `linedraw_v3`, `fast_marching_*` (scikit-fmm + contourpy + scipy),
`lineart_*` (scipy `gaussian_filter` / `distance_transform_edt` + numpy PCG64; their image
input is the ported sampler), `eigen_fill` (scipy eigensolvers), `mosca`, `text_fill`
(skia-pathops + fontTools). Each needs its own
numerical stack reproduced (scikit-fmm's fast marching, contourpy's marching squares,
scipy's `gaussian_filter` and sparse eigensolvers). `second_reading` also seeds
`random.Random` from a SHA-256 digest (`PyRandom::from_be_bytes` is ready for that) and
creates one unseeded `random.Random()` (`_second_reading.py:305`), which is
nondeterministic by design and cannot have a parity test at that point.

## RNG inventory

| Generator | Where | In the crate |
|---|---|---|
| Integer lattice hashes masked to 32 bits | freehand, coherent_jitter, flowfield, eyelets, parasite_line | yes (`noise`, per module) |
| CPython `random.Random(int)`: `random`, `randrange`, `randint`, `choice`, `uniform`, `gauss`, `shuffle`, `getrandbits` | continue_strokes, grammar, two_hands, dots, linedraw, misremembered (ported); glyphgram, second_reading family | yes (`pyrandom`), tested against CPython 3.13 |
| CPython `random.Random(int.from_bytes(sha256(...)))` | second_reading family | yes (`PyRandom::from_be_bytes`), tested |
| numpy `default_rng` (SeedSequence + PCG64), `normal` (ziggurat), `uniform`, `integers` | magnetic_field, homeostat, venation, hand_drift, `_lineart`, `_eigenmode`, hand, gesture_studies and synthesis kits | no: no ported module needs it (see B) |
| numpy's legacy GLOBAL `np.random` (unseeded) | vpype's `reloop` (the `reloop` plot-pass transform) | no: nondeterministic, see D |

## Next steps, in order of value

1. ~~The image sampler (A)~~: done, with 13 image modules on top of it.
2. The resolve pipeline around the modules (`compose.transform_paths`, effect stacks,
   regions, tweens), so a whole layer can resolve in Rust; ported modules already run by id.
3. GEOS through its C API (C), starting with occlusion and `offset_fill` / `invert`.
4. numpy's PCG64 + ziggurat (B): unlocks `magnetic_field`, `homeostat`, `venation`, and with
   scipy's `gaussian_filter` / EDT the `lineart_*` pair (the image side is ready).
5. Re-run `parity.py` and `parity.py --image` on the Pi before trusting any port there (libm
   differs; the image foundation's resampling coefficients go through libm `sin`).
