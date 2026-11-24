# Porting the engine to Rust: the map

The engine moves to Rust module by module. The Python engine (`axibridge/`) stays the
reference: a port counts only when the parity harness shows it reproduces the Python
output **bit for bit** on synthetic inputs, a params grid, and inputs captured from copies
of real projects. This file is the map: what is registered, how hard each module is to port,
what has been ported, and what the rest needs.

State on 2026-11-20: **37 of 64 registered modules ported, all bit-identical.** That is every
module in the pure-loop class, plus the image foundation (`src/image/`: PIL-exact decoding,
resampling, blur, plates, the asset store) and the 13 image modules it turned into loops,
including `image_threshold`, the most used generator; plus the polygon foundation
(`src/geom/poly.rs`: GEOS 3.13.1, statically linked, called as shapely calls it) and the first
five shapely modules on it (`fat_tube`, `offset_fill`, `invert`, `brush`, `shape`); plus **the compositor**
(`src/compose.rs`: `resolve_project`, uncached), identical on every real project it can
resolve (see "The compositor").

Update later on 2026-11-20: **40 of 64 ported** (`hatch_fill`, `ribbon`, `glyphgram` added, all
bit-identical), and **the engine resolves a project from its folder alone**: `src/svg.rs`
(the snapshot SVG reader), `src/project.rs` (`load_project` + `Session.resolved`),
`src/tween.rs` (tween layers), clip-follow generators under a master t, and the CLI
`axengine resolve DIR [--t T] --out FILE`. **24 of the owner's 26 real projects resolve from
the folder alone with output identical to Python's** (load + resolve, every layer, every
coordinate); the other 2 need scikit-fmm's fast marching (see "The compositor").

Later still on 2026-11-20: **two modes, one switch** (`Exactness::Exact`, the default, every
result still bit-identical; `Exactness::Fast`, polygon routes within 0.05 mm of Python), the
identical-output work run in parallel (paths, levels, layers; any thread count gives the same
bytes), and a `compose::Resolver` that keeps Python's caches across resolves. See "Two modes,
parallelism and caching".

Fast marching, 2026-11-23 (`RESULTS-rsfm.md`): `fast_marching_topo` / `fast_marching_contours` in
Rust WITHOUT bit-identity (`src/fm/`), ~15x the app's Python, drawings Ian could not tell apart;
**the default** (registered under the Python ids, so documents use it), `AXENGINE_RSFM=0` opts out
to the Python door. The one deliberate exception to the bit-for-bit rule below: `parity/common.py`
sets `AXENGINE_RSFM=0` for the bit-identical harnesses, so the counts above and `parity.py` are
unchanged; `parity/rsfm.py` is their evidence (times, fields, stroke statistics, contact sheets).
2026-11-23: **41 of 64** with `magnetic_field` (bit-identical, registered by default, `AXENGINE_RSMAG=0`
opts out; `RESULTS-rsmag.md`).
2026-11-23 (rs2r): **`second_reading` ported, bit-identical** (all five readings, the three
boundaries, strokes, control changes and branches; 125 bench-like recipes in `parity/rs2r.py`, 108
grid cases in `parity.py`, the bench's step report equal too), about 10x faster like for like and
55x at 12 turns. Registered by default; `AXENGINE_RS2R=0` leaves it to the door. See
`RESULTS-rs2r.md`. Its step report goes through the same `registry::process_report(id, params)`
and `axengine process ID PARAMS_FILE [ITERS]` as homeostat's.
2026-11-23 (rssyn): **Synthesis's player** (`src/gesture/synth.rs`, `synrel.rs`, `synlisten.rs`): the executor,
pins, the aware relations and listen's, bit-identical (227 cases in `parity/rssyn.py`, document, styles, extra and
the normalised score), about 8x. Not in `modules::sources()` (a score with devices or a ccolour / arch relation answers
"not ported" and needs the door); registered per request in `native/document/src/gesture_route.rs`, `AXENGINE_RSSYN=0`
opts out. See `RESULTS-rssyn.md` and GESTURE-PORT.md "Synthesis".

## Commands

```bash
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
(cd native/engine && cargo test --release)              # Rust unit tests
.venv/bin/python native/engine/parity/parity.py         # parity for every ported module (~20 min; ribbon alone ~7)
.venv/bin/python native/engine/parity/parity.py freehand -v   # one module, one line per case
.venv/bin/python native/engine/parity/parity.py --image       # the image foundation vs PIL (~70 s)
.venv/bin/python native/engine/parity/parity.py --poly        # GEOS operations vs shapely (~3 s)
.venv/bin/python native/engine/parity/parity.py --compose     # whole-project resolves, real + synthetic (~2 min)
.venv/bin/python native/engine/parity/parity.py --svg         # the project folder's SVG reader (~70 s)
.venv/bin/python native/engine/parity/parity.py --project     # project folder -> resolve, end to end, timed (~5 min)
.venv/bin/python native/engine/parity/parity.py --tweens      # synthetic tween projects x master t, captured geometry too (~4 min; --geometry: those alone)
.venv/bin/python native/engine/parity/parity.py --fast        # Exactness::Fast vs Python within 0.05 mm, pictures (~5 min)
.venv/bin/python native/engine/parity/bench_resolve.py [--head OLD_AXENGINE]  # whole projects: Python / Exact 1 thread / parallel / Fast / one-parameter edit
native/engine/target/release/axengine resolve DIR [--t T] --out FILE [--fast] [--threads N] [--keep-retraces]
native/engine/target/release/axengine resolve DIR --out FILE --edit LAYER:STEP:PARAM:V1,V2,...  # cached re-resolve timing
native/engine/target/release/axengine stress DIR N [--fast]   # N uncached resolves: distinct outputs must be 1
native/engine/geos/fetch.sh                                   # once per machine: the GEOS 3.13.1 source (build.rs compiles it)
.venv/bin/python native/engine/parity/gesture.py            # Gesture Studies (Hand Drift, all controls) + numpy RNG streams (~4 min)
.venv/bin/python native/engine/parity/gesture.py --kit      # the kit studies alone; --only TEXT filters labels
.venv/bin/python native/engine/parity/gesture.py --nib      # the nib / regime studies alone (slice 4)
.venv/bin/python native/engine/parity/gesture.py --linalg   # numpy's svd / matvec / dot vs src/gesture/accel.rs (Accelerate), bit for bit
.venv/bin/python native/engine/parity/gesture.py --eigh     # np.cov (dsyrk) + eigh (dsyevd) vs accel.rs; --tanh: numpy's own tanh
.venv/bin/python native/engine/parity/gesture.py --measure  # the measure family (slice 5)
.venv/bin/python native/engine/parity/gesture.py --pildraw  # Pillow's ImageDraw vs src/gesture/pildraw.rs, pixel for pixel (--both: also the unfused form)
.venv/bin/python native/engine/parity/export_kit_specs.py [--check]  # data/kit_specs.json from the frozen kit's kit.describe()
.venv/bin/python native/engine/parity/gesture_sheets.py NAME VALUES_JSON  # Python vs Rust contact sheet + 50-seed statistics
.venv/bin/python native/engine/parity/gspeed_check.py [-v]   # Gesture Studies fast mode (the default) within the approved drift of the exact path (~8 min)
.venv/bin/python native/engine/parity/gspeed_sheets.py        # exact vs fast contact sheets per study -> parity/sheets-gspeed/ (RESULTS-gspeed.md)
.venv/bin/python native/engine/parity/export_ziggurat.py --check  # data/ziggurat.bin still numpy's tables
.venv/bin/python native/engine/parity/rsfm.py           # the fast marching experiment (sets AXENGINE_RSFM=1 itself): times, fields, contact sheets (~7 min)
.venv/bin/python native/engine/parity/bench.py          # Python vs Rust, min of 5, single thread (~70 s)
.venv/bin/python native/engine/parity/rssyn.py          # Synthesis (exact path) vs Python: document, styles, extra, score (~15 min); --group NAME
.venv/bin/python native/engine/parity/rssyn_gfast.py --sheets  # Synthesis with the fast mode on vs exact; sheets -> parity/sheets-rssyn/
.venv/bin/python native/engine/parity/export_syn_specs.py [--check]  # data/syn_specs.json from the frozen Synthesis kit
.venv/bin/python native/engine/parity/rsmag.py          # magnetic_field: times over magnet counts, 4 contact sheets, the AXENGINE_RSMAG switch (~2 min)
.venv/bin/python native/engine/parity/survey.py --md    # regenerate the table below
.venv/bin/python native/engine/parity/capture.py ID...  # (re)capture real effect inputs
```

`parity.py` and `bench.py` build the release CLI (`target/release/axengine`) first. Both set
`AXIBRIDGE_CONFIG_DIR` to a fresh temp dir before importing axibridge, and only ever load
COPIES of `~/AxidrawProjects` (into `~/Library/Caches/axengine-parity/`, override with
`AXENGINE_SCRATCH`). Captured effect inputs are cached there too; delete
`capture-<id>.pkl` to recapture. Scratch used to live in `$TMPDIR`, where macOS prunes files
not accessed for a few days, file by file, leaving directories; `copytree`'s `copy2` carried
the originals' months-old access times onto the copies, so they were pruned almost at once
and the old `copy_project` (skip if the directory exists) then served empty folders. Now each
copy carries a manifest of the original (path, size, mtime) and `copy_project` re-copies when
the copy is incomplete or the original changed; files are copied with fresh timestamps.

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
| `src/geom/poly.rs` | GEOS through its C API: one function per shapely call the engine makes (see "GEOS") |
| `src/compose.rs` | the compositor (`compose.resolve_project`, `build_mask`, `clip_paths`, regions, groups), `ResolveOptions`, `Resolver`, the Fast clipping routes |
| `src/cache.rs` | the Resolver's memo: 128-bit content keys, one LRU byte budget |
| `src/geom/fast.rs` | Fast-mode polygon routes: i_overlay unions, the line clipper (`EdgeMask`), self-contact tests |
| `src/tolerance.rs` | drawn-linework comparison (Hausdorff, length, unmatched pieces, filled xor) for `parity.py --fast` |
| `src/svg.rs` | the project folder's SVG reader (`svg_io.doc_from_svg` on what the engine writes: snapshot SVGs, line-only uploads) |
| `src/project.rs` | a project folder: `project_io.load_project` (normalised `project.json`, snapshot geometry, pens, assets) and `Session.resolved()` |
| `src/tween.rs` | tween layers (`tween.materialize`, `Session._materialize_tweens`) |
| `src/gesture/` | Gesture Studies, slice by slice (`GESTURE-PORT.md`): `nprandom` (numpy's `default_rng`: SeedSequence, PCG64, `random`/`uniform`/`integers`/`choice`/`normal`/`permutation`), `npmath` (numpy's pairwise sum, `interp`, introselect `argpartition`, `linspace`), `npz` (`.npz` / `.json.gz` read in place), `library` (the frozen library and hands), `study` (a study's controls resolved), `handdrift` (the Hand Drift engine), `regime` / `penrender` / `prosody` (its regimes and nib styles), `scipy` (`gaussian_filter1d` / `gaussian_filter`, `map_coordinates` order 1, binary morphology), `kit` (the gesture kit's core: param specs from `data/kit_specs.json`, `validate`, seeds, `run`, Mark channels), `kitmods` (its ported voices and renderers), `kitnib` (Mark `remap`, the seed modulators, the `nib` renderer), `kitpen` (the kit's penrender: nib styles, `chain`), `kitpoly` (the polyphonic arrangers `poly_converse` / `poly_page` and annotation), `kitcorpus` (the `dance` voice and `own_tempo`), `kitpros` (the `prosody` modulator, `answer_mark`, `find_peaks`, numpy's default `argsort`, float `arange`), `kitswell` (the `swell` and `swell_dots` renderers, line-built fills), `kitchorus` (the `dev_chorus` arranger, `restate`, `coil`, `dev_beads`), `kithdist` (river_zoom's relay: the `hdist_zoom` voice, `lcorp_ink`), `kitsampler` (the Sampler study's recipe sampler), `accel` (numpy's BLAS / LAPACK calls made on Accelerate, as numpy makes them) and `pildraw` (Pillow's `ImageDraw` lines, ellipses and pie slices on an `L` image, from `Draw.c`). Not in the registry yet (GESTURE-PORT.md (f)) |
| `src/sha256.rs` | SHA-256 for `compose._layer_seed` |
| `build.rs`, `geos/fetch.sh` | fetch (checksum-verified) and build GEOS 3.13.1 statically, cached in `target/geos/` |
| `src/io.rs`, `src/bin/axengine.rs` | binary request format and the CLI the harness drives |
| `src/modules/` | one file per ported module (or small family) |
| `parity/` | `survey.py`, `capture.py`, `cases.py`, `parity.py`, `bench.py`, `common.py`, `image.py`, `poly.py` (GEOS ops), `compose.py` (whole resolves), `fast.py` (Fast within tolerance), `bench_resolve.py` (whole-project timing) |

Five crate dependencies plus GEOS (C++, static, see "GEOS"): `serde_json` with `float_roundtrip` (see Cargo.toml for why that feature is
load-bearing), `rayon` 1.12.0 (data parallelism; never reaches the output), `i_overlay` 9.2.0
(Fast mode only), `miniz_oxide` (inflate for the frozen gesture data; already in the lock through
`png`), and `png` for PNG decoding (lossless, so any correct decoder gives Pillow's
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

Polygon rules (`src/geom/poly.rs`, checked by `parity.py --poly` on geometry, against shapely
itself, before any module):

21. **Same library, same version, same flags.** Results are GEOS's vertex for vertex, so the
    engine links GEOS 3.13.1, the one inside the shapely 2.1.2 wheel (`shapely.geos_version`,
    `.dylibs/libgeos.3.13.1.dylib`). GEOS's own CMakeLists compiles with `-ffp-contract=off`
    (Apple clang otherwise fuses `a*b+c` by default: measured), and the wheel's dylib has no
    `fmadd` at all (`otool -tv | grep -c fmadd` = 0), so a source build with GEOS's flags is the
    same arithmetic. A diagnostic build against the wheel's dylib (`AXENGINE_GEOS_DYLIB_DIR`,
    see `build.rs`) gave the same results as the static build on the compositor case that
    first failed, which is how the cause (rule 22) was found to be in the calls, not the build.
22. **`geom.buffer(d)` (the METHOD) defaults to `quad_segs=16`; `shapely.buffer(g, d)` (the
    FUNCTION) to 8.** Every bare `.buffer(d)` in the engine is the method. `poly::Buffer` has no
    `Default`: `Buffer::METHOD` / `Buffer::FUNCTION`. Explicit keywords override per field
    (`fat_tube`'s `quad_segs=smooth` keeps the method's other defaults).
23. **Shapely builds rings its own way**: fewer than 3 points raise; the first point is
    appended when it is not already last AND always for exactly 3 points (`[A, B, A]` becomes
    4 coordinates). `LineString` of 1 point raises.
24. **`shapely.prepare` is state on the object**, and every later predicate with that object
    first uses the prepared engine. `clip_paths` prepares the mask in place, so a region mask
    reused for the next layer below is prepared from then on; `poly::Geom` carries the same
    flag and `compose` replays it. Plain and prepared predicates are expected to agree; the
    replay means it never has to be argued.
25. **Shapely guards GEOS calls that would crash**: `interpolate` on an empty line gives an
    empty point (`geos_interpolate_checker`), `project` of an empty point gives NaN. Ported
    as guards in `poly`. `unary_union(gs)` is `union_all`: clone into a
    GEOMETRYCOLLECTION, then `GEOSUnaryUnion` (an empty list gives `GEOMETRYCOLLECTION EMPTY`).

Project-folder rules (`src/svg.rs`, `src/project.rs`, `src/tween.rs`; checked by
`parity.py --svg`, `--project`, `--tweens`):

26. **A project load never runs a generator.** `project_io.load_project` reads every
    generator / baked / tween layer's `sources/gen-<id>.svg` snapshot ("loading prefers the
    snapshot"); `Session.resolved()` (master t None) re-materialises only tweens. So the
    engine's source geometry is the snapshot, read exactly as Python reads it, not a fresh
    generation (which would differ wherever generator code has drifted since the save).
27. **svgelements' units, not CSS's.** A length in mm is `amount * 96.0 * 0.0393701`; the
    reader divides by `1.0 * 96.0 * 0.0393701` (= 3.7795296, not 96/25.4). The viewBox becomes
    a transform STRING (`viewbox_transform`, xMidYMid meet: `min(sx, sy)` and a centring
    translate that is usually a few ulps, not 0) whose numbers go through `Length.str`
    (`"%.12f"`, trailing zeros stripped) and are parsed back, op by op, with
    `Matrix.pre_cat` = `matrix_multiply` term for term (`* 0` and `* 1` terms included). A
    point is `x * a + y * c + 1 * e`.
28. **A one-point snapshot path does not survive a load** (`_shape_to_paths` keeps subpaths of
    2+ points). `Z` appends the first point only when it differs from the last, at the `Z`.
29. **`model(**p).model_dump()` decides int vs float in tween lerps.** A given float field
    dumps as a float (`3` -> `3.0`), an unvalidated int default stays an int (rule 8);
    `_lerp_value` of two ints is `int(round(a + (b - a) * t))` (ties to even). `seed` keys use
    `_frame_seed`: SHA-256 of `f"{va}:{vb}:{t}"`, so `str()` of each value matters (a stored
    int `t` prints `1`, a float `1.0`).
    A captured-geometry field (pen `subpaths`, drawing `strokes`, brush `strokes`, shape `ops`)
    is compared as `model_dump(mode="json")` gives it (every declared key, defaults filled,
    floats as floats; `src/tween_geometry.rs`), then `_blend_geometry`: the bool test comes
    before the `None` tests (`filled` None against True steps, it does not block), a `None`
    handle against a 2-number list is `[0, 0]`, and any other mismatch keeps the stepped
    value for the whole field. Only `_source_paths_at` morphs; `effective_generator`'s nested
    reduction steps (`_blend_module_params`).
30. **CPython `set` iteration order is part of the output** where a set feeds a GEOS call:
    ribbon's `self_mask` unions the blocker faces in the order it iterates a `set` of face
    indices. `ribbon_geometry::PySetOrder` reproduces `setobject.c` for int keys (8 slots,
    9 linear probes then perturbed probing, resize to 4x used at fill*5 >= mask*3); a mirror
    agreed with `list(set(seq))` on 3,000 random sequences.
31. **`shapely.affinity.rotate`** is `angle * pi / 180.0`, `cos` / `sin` snapped to 0 below
    2.5e-16, then numpy element-wise `a * x + b * y + xoff` (unfused) on every coordinate
    (`poly::GeomOps::rotate_deg` / `affine`). `math.fmod` is C `fmod` (Rust `%`), not Python's
    `%` (`pyfloat::fmod`).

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
| 33 | `fat_tube` | effect | 32 | 294,582 | synthetic 200k | 409 ms | 182 ms | 2x |
| | | | | | same, solid (one union) | 465 ms | 386 ms | 1x |
| | | | | | largest real call (4.6k) | 13.2 ms | 2.7 ms | 5x |
| 34 | `offset_fill` | effect | 52 | 257,080 | synthetic 200k | 1060 ms | 724 ms | 1.5x |
| | | | | | largest real call (9.9k) | 1199 ms | 1072 ms | 1.1x |
| 35 | `invert` | effect | 32 | 170,894 | synthetic 200k | 2842 ms | 2576 ms | 1.1x |
| | | | | | largest real call (3.4k) | 3.8 ms | 1.4 ms | 3x |
| 36 | `brush` | source | 121 (45) | 32,086 | 25 strokes, paint + erase | 24.6 ms | 22.0 ms | 1.1x |
| | | | | | stored (angels) | 14.6 ms | 12.5 ms | 1.2x |
| 37 | `shape` | source | 120 (51) | 29,628 | 13 ops, add + subtract | 5.3 ms | 3.3 ms | 1.6x |
| | | | | | stored (earlobe) | 0.24 ms | 0.065 ms | 4x |
| 38 | `hatch_fill` | effect | 62 | 174,514 | synthetic 200k | 702 ms | 639 ms | 1.1x |
| | | | | | same, cross + connect | 990 ms | 667 ms | 1.5x |
| | | | | | largest real call | 1.04 ms | 0.40 ms | 3x |
| 39 | `ribbon` | effect | 163 (2) | 17,794,900 | synthetic 200k, steps 1 | 5271 ms | 1234 ms | 4x |
| 40 | `glyphgram` | source | 715 (102) | 2,306,410 | soup, defaults | 6.4 ms | 0.37 ms | 18x |
| 41 | `homeostat` | source | 39 | 35,282 | steps 1200 (Python runs 1201 steps for any `steps`; Rust `steps + 1`), 2026-11-23, `RESULTS-rshomeo.md` | 31.6 ms | 0.23 ms | 136x |
| | | | | | 200 glyphs, size 5, 4 echoes | 190 ms | 13.4 ms | 14x |
| 41 | `magnetic_field` | source | 429 (312) | 8,744,478 | defaults (2 bars) | 113 ms | 6.4 ms | 18x |
| | | | | | 16 magnets, chains | 1336 ms | 21.7 ms | 62x |

Image rows are warm (the asset store's caches hit, as min-of-5 makes them on both sides);
`bench.py` also prints a cold row per case (first call on a fresh store). Cold, the plotterfun
family keeps 15-80x; a 12 MP photo is 3x, since both sides build full-resolution f64 planes
(Python's probe, plate and alpha decode the file three times; Rust decodes once). `misremembered`
is 3x because its cost is numpy whole-array scans (`max`, `argmax(edge * bias)`) once per
stroke, which numpy already runs in C; making it faster means keeping the maxima incrementally.
`misremembered`'s 30 raising cases are the grid's tone settings that flatten the image (its own
"no structure to remember" error), raised identically in both.

The polygon modules (33-37) are 1-5x, and that is the honest ceiling: their time is GEOS
(buffer, overlay), which is the same C++ on both sides; Rust only removes shapely's Python
around it. A faster polygon module means doing less GEOS work (fewer, larger calls), which
changes the reference first.

The slowest ratios among the loop ports (10-17x) are the ports dominated by exactness-mandated libm work:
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
| 20 | `magnetic_field` | source | numpy | 0 | 589/589 | numpy | ported, bit-identical, 18-62x (63-157x threaded); opt out with `AXENGINE_RSMAG=0` (RESULTS-rsmag.md) |
| 21 | `invert` | effect | shapely | 3 | 127/127 | shapely | ported, bit-identical, 3x (GEOS-bound) |
| 22 | `offset_fill` | effect | shapely | 3 | 296/296 | shapely | ported, bit-identical, 1.5x (GEOS-bound) |
| 23 | `fat_tube` | effect | shapely | 2 | 72/72 | shapely | ported, bit-identical, 2x (GEOS-bound) |
| 24 | `ribbon` | effect | shapely | 2 | 245/1250 | shapely | ported, bit-identical (GEOS-bound) |
| 25 | `hatch_fill` | effect | shapely | 1 | 348/348 | shapely | ported, bit-identical (GEOS-bound) |
| 26 | `bitmap` | effect | shapely | 0 | 165/165 | shapely | ported, bit-identical (RESULTS-rsfx.md) |
| 27 | `contract_expand` | effect | shapely | 0 | 85/85 | shapely | ported, bit-identical (RESULTS-rsfx.md) |
| 28 | `offset_fill_v2` | effect | shapely | 0 | 762/1245 | numpy, shapely | ported with the arc engine, bit-identical (RESULTS-rsfx.md) |
| 29 | `brush` | source | shapely | 1 | 199/199 | shapely | ported, bit-identical, 1.2x (GEOS-bound) |
| 30 | `shape` | source | shapely | 1 | 162/530 | shapely | ported, bit-identical, 1.6x (GEOS-bound) |
| 31 | `glyphgram` | source | external | 1 | 281/281 | vpype +random | ported, bit-identical (vpype `text_block` + 10 Hershey fonts embedded) |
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
| 42 | `fast_marching_contours` | source | image | 9 | 262/1787 | PIL, contourpy, fontTools, numpy, scipy, skfmm | stopped: scikit-fmm path (see E) |
| 43 | `gesture_studies` | source | image | 7 | 412/17023 | PIL, numpy, scipy, shapely, skimage |  |
| 44 | `fast_marching_topo` | source | image | 3 | 171/1444 | PIL, contourpy, fontTools, numpy, scipy, skfmm | stopped: scikit-fmm path (see E) |
| 45 | `lineart_hatch` | source | image | 2 | 138/1759 | PIL, fontTools, numpy, scipy |  |
| 46 | `linedraw_v3` | source | image | 1 | 33/3890 | PIL, contourpy, fontTools, numpy, scipy, shapely |  |
| 47 | `misremembered` | source | image | 1 | 406/1301 | PIL, fontTools, numpy +random | ported, bit-identical, 3x |
| 48 | `second_reading` | source | image | 1 | 261/2189 | PIL, fontTools, shapely +random | ported, bit-identical, 10x (RESULTS-rs2r.md) |
| 49 | `dots` | source | image | 0 | 59/954 | PIL, fontTools +random | ported, bit-identical, 24x |
| 50 | `halftone` | source | image | 0 | 60/955 | PIL, fontTools | ported, bit-identical, 58x |
| 51 | `homeostat` | source | image | 0 | 374/1384 | PIL, fontTools, numpy | ported, bit-identical, 136x (`RESULTS-rshomeo.md`) |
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

Totals: **19 pure-loop (all ported), 1 numpy, 10 shapely (7 ported), 7 external (1 ported), 27 image (13 ported).**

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

`magnetic_field`: DONE (2026-11-23, `RESULTS-rsmag.md`), bit-identical on the numpy RNG of
`gesture::nprandom`, with the filings' `matmul` made as numpy makes it (Accelerate `cblas_dgemm`);
registered by default, `AXENGINE_RSMAG=0` leaves the id to the door. What it needed (kept for
`homeostat` and `venation`): numpy maths plus `np.random.default_rng`. Needs: numpy's
`SeedSequence` mixing and PCG64 (128-bit LCG, XSL-RR output), `Generator.random/uniform`,
and `Generator.normal`, which is numpy's 256-region ziggurat with its precomputed `ki/wi/fi`
tables (those must be copied from numpy's source, `ziggurat_constants.h`, not regenerated).
Then `np.interp`, `np.cumsum` (a sequential left fold), `np.linalg.norm` on 1-D vectors,
`np.linspace`, `np.arange`. Any `np.sum` / `.sum()` on floats is NOT a left fold (8-way
unrolled partial sums, pairwise above 128 elements) and must be ported as such. None of the ported modules needed numpy's RNG, so it is not in the crate yet.
`homeostat` and `venation` sit on the same RNG plus the image sampler (now ported): PCG64 +
`Generator.normal` / `uniform` / `integers` is all they lack. (`misremembered`, which only
needed numpy array maths, is ported: rule 19.)

### C. shapely / GEOS: the foundation DONE (2026-11-20), 7 of 10 modules ported

**How GEOS is linked (decision).** The engine links GEOS **3.13.1, statically**, compiled
from the official source release (`geos/fetch.sh` downloads it from download.osgeo.org and
checks SHA-256 `df2c5050...fd28c`; `build.rs` checks it again, then runs CMake with
shapely's wheel configuration, Release, static, and installs into `target/geos/install-3.13.1/`,
built once per machine, ~1 min). Reasons:

- exactness needs the SAME GEOS version (rule 21); no crate provides it: `geos-src` 0.2.5
  (what `geos-sys`'s `static` feature builds) vendors a GEOS 3.15.1dev snapshot;
- a static library keeps the engine self-contained (no Python, no wheel at run time), which is
  the end goal; option (b), loading the wheel's dylib, is kept only as a diagnostic
  (`AXENGINE_GEOS_DYLIB_DIR`) to tell "our build differs" from "our calls differ";
- parity is proven against the wheel's library itself: `parity.py --poly` runs every case
  through shapely (the wheel's GEOS) and through the engine (the static build) and compares WKB.
- FFI is a hand-written `extern "C"` block of the ~60 `_r` functions used (no bindgen, no
  wrapper crate): the module is a thin, auditable mirror of shapely's own calls.

Building needs CMake and a C++ compiler (Xcode CLT here); the Pi needs the same, and parity
re-run there (libm, and GEOS's own maths, compiled by another compiler).

**Licence flag (not a decision).** GEOS is LGPL-2.1. Linking it statically into a binary is
allowed, but if that binary is ever DISTRIBUTED, the LGPL requires shipping the GEOS licence
and notice, the GEOS source (or an offer), and a way for the recipient to relink the app
against a modified GEOS (object files of the rest, or dynamic linking instead). For a private
app that is never distributed, no obligation is triggered. Whether `native/app` may ever be
distributed, and so whether to switch to dynamic linking or prepare relinkable objects, is the
owner's call.

**Operation-level parity** (`parity.py --poly`, `parity/poly.py`): 4,253 cases, all identical
(WKB byte for byte, predicates, f64 bits; 1 case raises in both): constructors and ring
closure; buffer of lines, points, valid and self-intersecting polygons and holes at
distances 0 / +-0.01..5 mm, every cap and join style, quad_segs 1..16, mitre limits, and the
method's own defaults; union / difference / intersection / symmetric_difference; unary_union of
2..60 stroke bands with signed margins; line minus / within masks; covers / contains /
intersects plain and prepared; is_valid, area, length, bounds, representative_point,
project / interpolate; simplify (both algorithms); and the same ops on 1,500 real paths from
the captured effect inputs.

**Ported on it**: `fat_tube`, `offset_fill`, `invert`, `brush`, `shape` (bit-identical; `brush`
and `shape` share `brush::{prepare_strokes, stamp, rings, grow}`, `shape` reuses the pen port's
flattening), and the compositor.
**Ported since** (same day): `hatch_fill` (`affinity.rotate` as `poly::rotate_deg`, centroid,
`connect_strokes` with ring distance / project and prepared `covers`; 62 cases) and `ribbon`
(all four files: Mulberry32 profiles, frames, corner envelopes, the fractured variant,
silhouettes, `self_mask` with CPython set order (rule 30), `make_valid`; 163 cases, 17.8 M
coordinates). `poly` gained `centroid`, `distance`, `boundary`, `make_valid` (GEOSMakeValid,
shapely's "linework" default), `project_normalized`, `affine`, `rotate_deg`.
**Since 2026-11-23** (`RESULTS-rsfx.md`): `contract_expand`, `offset_fill_v2` (both engines) and
`bitmap`, all bit-identical; `poly` gained `offset_curve`, `orient_polygons`, plain `interpolate`.
Rule 43 below. (The old note follows.) Not yet then: `bitmap` (`make_valid`, `box` grid, prepared), `contract_expand` (`make_valid`),
`offset_fill_v2` (numpy + `orient` + prepared). `make_valid` is shapely 2.1's
`GEOSMakeValidWithParams` (method "linework", keep_collapsed): add it to `poly` with the
same parameters when the first of these is ported. Each is now "port the Python loops, call
`poly`"; the parity harness picks a registered port up automatically (capture its real
inputs with `capture.py ID` first).

### D. external (7)

- `linesort`, `linemerge`, `reloop`, `linesimplify`: the plot-pass transforms are vpype 1.15
  CLI fragments. `linesort` is a greedy nearest-neighbour walk over a scipy `KDTree`
  (optional 2-opt), `linemerge` an endpoint search on the same index, `linesimplify`
  shapely/GEOS `simplify(preserve_topology=False)`, and `reloop` picks each closed path's new
  seam with numpy's GLOBAL, unseeded `np.random.randint`: it is nondeterministic from one
  process to the next, so no port can match it until the Python side seeds it. They run on
  resolved geometry, so they are good candidates once the resolve path itself is in Rust.
- `glyphgram`: ported. vpype 1.15's `text_block` on the module's narrow path (left aligned, no
  justify / hyphenation) with `_word_wrap` (Python `isspace` groups) and `LineCollection`'s
  2+-point rule; the ten fonts of its `font` Literal are embedded (`data/hershey/*.bin`, 123 KB,
  exported losslessly from vpype's pickles by `parity/export_fonts.py`; all values are ints).
  715 cases incl. wrapped text, blank lines, leading spaces, over-wide words, characters
  outside the font, Unicode whitespace, text the font cannot render (raises in both).
- `text`: font outlines through fontTools/skia-pathops; needs the font data and a glyph
  flattener matched to vpype's.
- `hand_drift`: frozen research code on numpy/scipy/shapely; port only with its frozen kit.

### E. the research kits (image class, but really their own projects)

**Fast marching, measured (2026-11-20): not ported, deliberately.** `_fast_marching.py` uses
scikit-fmm when it is importable (`USE_SKFMM`, true in the pinned `.venv`), else its pure-Python
heap solver. Run with each solver on all 12 distinct stored `fast_marching_*` layers of the
owner's projects, the module's OUTPUT differs between the two Python paths on every one: 11 of
12 have different path or vertex counts (e.g. `flat` 9ef92dcd: 348 paths / 312,223 points with
scikit-fmm, 347 / 312,161 pure), and the one with equal structure (`anan` 1a137f83) differs by
up to 1.7e-8 mm. So porting the pure solver would give parity with a path the app does not
take; parity with the default path means reproducing scikit-fmm's C++ (order-1 travel time on
a masked grid) and contourpy, which was not attempted. `sentinel` and `flat` stay blocked on
this.

`gesture_studies` (17k lines), `synthesis` (33k lines), `hand` (11k lines),
`second_reading`, `linedraw_v3`, `fast_marching_*` (scikit-fmm + contourpy + scipy),
`lineart_*` (scipy `gaussian_filter` / `distance_transform_edt` + numpy PCG64; their image
input is the ported sampler), `eigen_fill` (scipy eigensolvers), `mosca`, `text_fill`
(skia-pathops + fontTools). Each needs its own
numerical stack reproduced (scikit-fmm's fast marching, contourpy's marching squares,
scipy's `gaussian_filter` and sparse eigensolvers). `second_reading` is ported (2026-11-23,
RESULTS-rs2r.md): its streams are seeded from a BLAKE2b digest (`src/blake2b.rs` +
`PyRandom::from_be_bytes`), and its "unseeded" `random.Random()` is immediately
`setstate(rng.getstate())`, a copy, so deterministic after all.

## The compositor (`src/compose.rs`, 2026-11-20)

`compose::resolve_project(project, source_geometry, pen_diameters, sources_given)` is
`compose.resolve_project` without its caches (they are pure accelerators; Python's own tests pin
cached == uncached): `groups.placed_project` (group transform chain with `groups.mul` ported
literally, group visibility), the transform, the effect stack through the registry with the
same `EffectContext` (placed (e, f), `effect_seed` or `sha256(id)[:4]`, the paper guide, the
pen's line diameter), regions bottom to top (`cut`: `clip_paths_inside` + `clip_paths` +
the region's effects on the inside; `continuous`: `region_stitch_paths`), and occlusion top
to bottom with the global channel and one per group letter (`build_mask` with even-odd fills,
`quad_segs=16` stroke bands and signed margins; `clip_paths` with its bounds and prepared
`intersects` rejects, `_dedupe`, the survived-closed `filled` rule).

Input is the project as `Project.model_dump(mode="json")` (the saved `project.json` structure,
after Python's load-time validators), pen line diameters by pen id (`Session.pens()`), and the
source geometry `Session.resolved()` hands `resolve_project`. The engine does not yet generate
sources itself: a layer whose generator is not ported, an enabled effect that is not ported, or
a visible tween layer makes the whole resolve return `Unsupported([ids])` instead of guessing.
With `sources_given` (CLI `compose REQ OUT N given`) generator layers resolve from the supplied
geometry, which checks the compositor on projects whose generators are not ported yet.
With `sources_given` the caller's geometry is used for generator AND tween layers (tweens
are then the caller's materialised geometry). Out of scope here: sheets / staging, plot-pass
transforms, `flatten_to_document`. Tweens, clip-follow and the project folder are handled one
level up (`project.rs`, `tween.rs`; next section).

Parity (`parity.py --compose`, `parity/compose.py`): every real project (scratch copies) via
`Session.resolved()` (default master t) vs Rust on the same recorded inputs, layer by layer,
coordinates as raw bits; plus 40 synthetic projects built to hit every branch (filled nests,
stroke bands, dots, margins +-, group channels A/B, `draw` / `receives_occlusion` off, nested
group transforms and hidden groups, `-0.0` translations, regions cut and continuous with
ported effects, pens of 0.1 / 0.8 mm, explicit effect seeds): all 40 identical.

Real projects (26, recovery snapshots excluded): **14 resolve fully in Rust, identical** (every
layer, every coordinate); 8 more are identical with Python's generated sources given (their
compositor work, occlusion included, is checked; only a generator is missing); 4 are blocked by
an effect or tweens; 0 differ. Occlusion and regions are exercised for real: `earlobe` (2
occluders), `teste` (a region, 2 occluders, `fat_tube`), `angels` and `anan` (1 and 7
occluders, sources given).

| project | layers | resolved points | Python (uncached) | Rust | speedup |
|---|---|---|---|---|---|
| Mosca 2 _ first encounter | 1 | 12,266 | 3.0 ms | 0.04 ms | 76x |
| alar3 | 1 | 61,986 | 978 ms | 10.2 ms | 96x |
| anim test | 19 | 205,085 | 47.9 ms | 0.48 ms | 101x |
| earlobe | 4 | 5,931 | 2.1 ms | 0.13 ms | 16x |
| ester | 2 | 17,035 | 4.8 ms | 0.08 ms | 58x |
| firstcohen | 1 | 96,881 | 332 ms | 7.8 ms | 43x |
| pr0nch | 3 | 1,037 | 0.2 ms | 0.01 ms | 36x |
| regimes-ce-A4 | 1 | 30,491 | 7.2 ms | 0.08 ms | 85x |
| stone | 1 | 25,039 | 1397 ms | 1081 ms | 1.3x (`offset_fill`: GEOS) |
| t1, t2, t3 | 1 | 43-53 | 0.02 ms | 0.003 ms | 7-8x |
| teste | 6 | 84,724 | 1865 ms | 1184 ms | 1.6x (`fat_tube` + occlusion: GEOS) |
| yoyomah | 3 | 1,037 | 0.2 ms | 0.01 ms | 34x |

Times are min of 3, single thread, the whole `resolve_project` (effects included) on both
sides; Python without its session caches, as Rust has none.

### From the project folder (2026-11-20, later)

`axengine resolve DIR [--t T] --out FILE [--sources FILE] [--pens PENS_JSON]` loads a project
folder and resolves it with no Python: `project::load` (rules 26-28) normalises `project.json`
the way `Project.model_validate_json` does for the compositor (the paper-guide default, the
`occlusion_group` migration, `_animation_families`: adopting old Animate keyframes, hiding owned
keys, `normalize_animation_order`), reads every layer's source file with the snapshot reader
(`svg_layer` selecting an upload's layer), takes pens from `pens_used` (`--pens` merges a
machine library over them, as `Session.pens()` does), and points the asset store at `assets/`.
`LoadedProject::resolve_at(t)` then does what `Session.resolved(master_t)` does: clip-follow
generators regenerated with `master_t + frame_offset` folded into their time axis
(`_clip_overrides`, `fold_time_axis`), tweens materialised in dependency order
(`_materialize_tweens`, `tween.materialize`), then the compositor. A project that needs
something not ported prints `unsupported: <ids>` and exits 3. Generator layers are never
regenerated at the default t: Python's loaded session holds the snapshots (rule 26), so the
"run the ported generator" path only happens where Python runs one (clip-follow, tweens).

Parity (`parity.py --project`): every real project's scratch copy loaded by Python
(`project_io.load_project` into a fresh Session) and resolved, vs `axengine resolve` on the
folder alone; first the loaded source geometry of every layer (107 of 107 identical), then
every resolved layer, bit for bit. `--project --t=0,0.37,1` repeats it at master t values
(`anan`'s clip-follow `image_threshold` sequence layer and `untitled`'s follow-master tween:
identical at every t). `parity.py --svg`: the reader on all 125 SVG files under `sources/` of
every folder in `~/AxidrawProjects` (recovery snapshots included): 124 identical, 1 refused
(`untitled/sources/Untitled-1.svg`, an Illustrator export with CSS classes and ellipses that no
layer references); plus 300 synthetic snapshots, all identical. `parity.py --tweens`: 40
synthetic tween projects (pairs, 3-4-key chains, sweeps, nested sweeps of tweens, both
compatibility routes, mismatched stacks, transforms across the +-pi seam, int and float
params, seeds, time offsets folded into `grammar`'s axis, own effects, pens, occluders) saved by
`project_io.save_project` and resolved at master t None / 0 / 0.37 / 1: 160 of 160 identical
(128 with drawn tween geometry; the rest empty in both, e.g. incompatible pairs).

Real projects: **24 of 26 resolve from the folder alone, identical** (before: 14 with Python's
source geometry handed over). Times: Python `load_project` + fresh Session + `resolved()` (all
caches cold), min of 3; Rust `project::load` + resolve, min of 3, in one process (the load
column is Rust's load alone):

| project | layers | resolved points | Python load + resolve | Rust load + resolve (load) | speedup |
|---|---|---|---|---|---|
| t1 | 1 | 43 | 0.8 ms | 0.07 ms (0.06) | 12x |
| t2 | 1 | 53 | 0.8 ms | 0.07 ms (0.07) | 11x |
| t3 | 1 | 53 | 0.8 ms | 0.07 ms (0.07) | 12x |
| pr0nch | 3 | 1,037 | 12.6 ms | 0.23 ms (0.21) | 56x |
| yoyomah | 3 | 1,037 | 13.1 ms | 0.23 ms (0.22) | 56x |
| sketchywa | 1 | 3,362 | 27.6 ms | 0.43 ms (0.41) | 64x |
| untitled | 7 | 2,729 | 55.6 ms | 0.52 ms (0.43) | 107x |
| study-morpho-1 | 1 | 5,226 | 65.5 ms | 0.82 ms (0.76) | 80x |
| earlobe | 4 | 5,931 | 66.5 ms | 1.72 ms (1.55) | 39x |
| first-compo-grammar | 3 | 7,958 | 94.4 ms | 1.26 ms (1.18) | 75x |
| Mosca 2 _ first encounter | 1 | 12,266 | 106.1 ms | 4.82 ms (4.74) | 22x |
| gest-3-incomplete | 4 | 11,108 | 132.1 ms | 2.13 ms (1.57) | 62x |
| ester | 2 | 17,035 | 204.7 ms | 4.44 ms (4.28) | 46x |
| regimes-ce-A4 | 1 | 30,491 | 309.6 ms | 1.87 ms (1.73) | 165x |
| nibblepop | 1 | 39,158 | 410.6 ms | 3.64 ms (3.49) | 113x |
| angels | 6 | 50,922 | 450.7 ms | 10.31 ms (4.44) | 44x |
| firstcohen | 1 | 96,881 | 547.4 ms | 9.20 ms (1.41) | 60x |
| stone | 1 | 25,039 | 1626.2 ms | 1159.40 ms (0.94) | 1x |
| teste | 6 | 84,724 | 2440.1 ms | 1167.82 ms (4.09) | 2x |
| anim test | 19 | 205,085 | 2618.9 ms | 80.90 ms (14.16) | 32x |
| alar3 | 1 | 61,986 | 5812.2 ms | 57.84 ms (47.30) | 100x |
| mudra1 | 11 | 137,150 | 6669.3 ms | 169.84 ms (19.41) | 39x |
| anan | 11 | 74,957 | 10678.7 ms | 5020.15 ms (23.84) | 2x |
| anand | 3 | 1,363,992 | 19180.2 ms | 140.06 ms (106.47) | 137x |

Python's load is mostly svgelements parsing the snapshots; the projects at 1-2x (`stone`,
`teste`, `anan`) spend their time in GEOS (`offset_fill`, `fat_tube`, occlusion), the same C++
on both sides.

**What blocks the remaining 2** (both need a module whose default path is scikit-fmm, E):
| # | project | blocker |
|---|---|---|
| 1 | `sentinel` | `fast_marching_contours` (two tweens over its layers) |
| 2 | `flat` | `fast_marching_topo` (a tween over its layers) |

## Two modes, parallelism and caching (2026-11-20, later)

Measured first in `native/spikes/poly-speed` (handles below are the spike's): polygon work
(GEOS) was the engine's bottleneck, and most of it could either run in parallel with the same
calls, or be replaced by routes that differ from Python by far less than a pen line.

**The switch.** `context::Exactness::{Exact, Fast}`; Exact is the default everywhere (the parity
harness, `resolve_project`, the CLI). It is a field of `compose::ResolveOptions` (with `threads`,
0 = every core, and `keep_retraces`) and reaches effects through `EffectContext.exactness`
(a key `"exactness": "fast"` in a harness ctx JSON; Python's context has no such field). Tween
materialisation always runs Exact (its output is source geometry). CLI: `--fast`, `--threads N`,
`--keep-retraces`.

**Both modes: identical output, in parallel** (every exact parity command passes unchanged at
any thread count; `axengine stress` checks repeated runs byte for byte):

| where | what runs in parallel | why it is the same output |
|---|---|---|
| `compose::clip_paths` (L2) | paths; each path is subtracted only from the mask polygons whose box meets its own (one part, or a MultiPolygon of those parts) | the meets-test is the same question part by part; the subset `difference` is measured identical on every real and synthetic case (this one step is not provable by construction: the parity harness carries it) |
| `clip_paths_inside` | paths (the same `intersection` call each) | same calls |
| `build_mask` | per-path polygons / bands, and the fill depths (`covers` with a bounding-box reject, which cannot change a `covers` answer) | consumed in Python's order |
| shaping (step 1) | layers: a layer's transform + effect stack depends on that layer alone | inserted in layer order |
| occlusion (step 2) | (a) every occluder's mask, (c) every receiver's union + clip; (b) the channel unions stay a sequence | a mask depends only on its occluder's shaped geometry, a clip only on its receiver and the channels above it |
| `fat_tube` (T1), `invert` bands | one buffer per path | taken in path order |
| `offset_fill` (O1) | levels in batches of `threads` (each is an erosion of the same region), medial tails and ring simplification per polygon | consumed in the module's order; levels past the first empty one are discarded, with their errors |
| `freehand`, `coherent_jitter`, `smoothen`, `continue_strokes`, `eyelets`, `parasite_line` | paths | each path's randomness is its own (`base + index * 7919` seeds, or one field sampled by position); no RNG stream runs across paths |

Not parallelised: `perspective`, `multipass` (trivial), `depth_displace` (the asset store's lock),
`hatch_fill`, `ribbon` (per-path work feeds shared GEOS state in order), regions (bottom to top
by definition), `region_stitch_paths`.

Rules that keep it identical (new exactness rules):

32. **Results are assembled in input order, and the first error is the sequential first
    error**: parallel work is collected as `Vec<Result<..>>` (rayon's indexed `collect`
    preserves order) and consumed in order with `?`; never `collect::<Result<Vec<_>>>()` on a
    parallel iterator (it may return any error). One exception: the occlusion phases raise a
    mask error before a clip error of a layer above it (both still raise; messages may differ).
33. **GEOS and threads**: every thread has its own context (the thread-local handle). A `Geom`
    may move between threads (`Send`) but not be shared (`!Sync`): a prepared geometry builds
    its indexes lazily. Read-only sharing goes through `poly::ReadOnly` (envelopes are computed
    at construction; the one lazily set field, a coordinate sequence's dimension flag, is
    settled before sharing) or `poly::Frozen` (a never-prepared geometry, as the cache holds).
34. **Prepared state is still replayed**: dots are decided on the calling thread with the
    prepared mask, as Python's vectorised `clip_paths` does; a shared (cached) mask gets a
    prepared engine made for the call (`Geom::prepared_ref`), never marked on the geometry.

numpy / scipy rules (`src/gesture/`, checked by `parity/gesture.py`; measured in GESTURE-PORT.md (c)):

35. **The numpy and scipy wheels are FMA-contracted where their C writes `a * b + c`.**
    `np.interp` is `fma(slope, x - xp[j], fp[j])`, `Generator.uniform` is `fma(high - low, u, low)`,
    `Generator.normal` is `fma(scale, z, loc)` (and the ziggurat's wedge test), cKDTree's squared
    distance is `fma(dy, dy, dx * dx)`. Each was found as a last-bit mismatch against the plain
    form and matches with `f64::mul_add`. A new numpy or scipy C routine is measured both ways
    before a port uses it. numpy's element-wise `sin cos exp log log2 sqrt arctan arctan2 arcsinh
    hypot` are libm (0 of 300,000 differ); `np.tanh` is numpy's own (51,116 of 300,000 differ).
36. **`np.sum` is pairwise in 8,192-element chunks; `np.argpartition` is introselect.** See
    `gesture::npmath`; the ORDER of argpartition's first k matters wherever a random index picks
    among them.
37. **A small numpy matmul is Accelerate's, and it fuses.** `(n, 2) @ (2, 2)` computes every row
    as `fma(b, R[1][j], a * R[0][j])` except the last row of an odd n below 1600, which is plain;
    one row is plain (`gesture::kitmods::rot`, 0 of 3M). Any other shape is measured before use.
38. **`array ** python_float` takes numpy's fast scalar powers**: `** 2.0` is `x * x`, `** 0.5` is
    `sqrt`, `** 1.0` a copy, others libm `pow` (`gesture::kitmods::np_pow`). Not CPython's `**`
    (rule 4), which is always libm `pow`.

39. **Pillow's C is FMA-contracted too.** `polygon_generic`'s scanline x, `(y - y0) * dx + x0` in
    `float`, is an `fmaf` in the wheel (the plain form misses pixels on 51 of 560 test canvases);
    coordinates cross as `(int)` of a double and angles as `float` (`gesture::pildraw`, checked by
    `parity/gesture.py --pildraw`). Rule 15's blur radius, by contrast, is unfused: measure each
    expression, never assume.

40. **numpy's linear algebra is Accelerate's, so call Accelerate.** The macOS numpy wheel calls
    `cblas_ddot` / `cblas_dgemv` / `cblas_dgemm` / `dgesdd` / `dsyevd` / `dgesv` / `dgetrf` with the
    `$NEWLAPACK$ILP64` suffix (`nm -u` on its `.so` files). `gesture::accel` links the system
    framework and calls the same symbols with numpy's arguments (`matmul`'s matrix-vector case is
    `dgemv(ColMajor, Trans, n, m, ...)`, `dot` is `0.0 + ddot`, `svd(full_matrices=False)` copies to
    Fortran order and calls `dgesdd('S')` with the queried workspace): 600 of 600 random SVDs,
    matvecs and dots identical (`parity/gesture.py --linalg`). Off macOS it falls back to plain loops
    and a two-column Jacobi SVD (correct, not numpy's bits). Not a crate dependency: a system
    framework, linked only on macOS.

41. **numpy's default `argsort` is introsort with SMALL_QUICKSORT 15** (median of 3, unguarded
    partition, heapsort past depth `2 * msb(n)`): unstable on ties from 17 values on
    (`gesture::kitpros::argsort_quick`, 0 of 4,000 tie-heavy arrays differ). `kind="stable"` is
    Rust's stable sort.
42. **Float `np.arange(start, stop, step)` fills `fma(i, (start + step) - start, start)`** from the
    third value on (the first two are `start` and `start + step`); `ceil((stop - start) / step)`
    values (`gesture::kitpros::arange`, 0 of 20,000 differ).

43. **CPython `set` order for tuple keys** (`bitmap` blocks: lit cells reach `unary_union` in set
    order): `hash((i, j))` is 3.8+'s xxHash `tuplehash` over `long_hash` lanes (mod 2**61 - 1,
    sign kept, -1 -> -2), then `setobject.c`'s probing as in rule 30
    (`modules::bitmap::PyTupleSet`, checked against CPython's own `list(set)` order).
43. **`np.tanh` is numpy's own SIMD loop, and its table can be read out of the wheel.** `_DOUBLE_tanh`
    indexes a 16 x 18 table by the exponent and first mantissa bit of |x| (from 0.125 on), takes
    `y = |x| - b` and a degree-16 fused Horner polynomial, 1.0 from 2^511 on, the sign or-ed back
    (`gesture::npmath::np_tanh`, 0 of 450,013 differ, `parity/gesture.py --tanh`). `math.tanh` is libm.
44. **`np.cov(q.T)` is a `cblas_dsyrk`**, not a dgemm: `dot(X, X.T.conj())` of a real X is the same
    buffer transposed, so numpy calls `dsyrk(RowMajor, Upper, Trans, 2, N, ...)` and copies the upper
    triangle down; the means are axis-1 left folds of the F-ordered copy. `eigh` is `dsyevd('V', 'L')`
    with the queried workspace (`gesture::accel::cov2` / `eigh2`, 1,500 of 1,500, `--eigh`).
45. **scipy's Ward linkage**: `pdist` is a plain left fold of `|a - b|^2` per pair, `nn_chain`'s
    Lance-Williams update is FMA-contracted as `sqrt(fma(-(C dxy), dxy, fma(A dxi, dxi, (B dyi) dyi)))`
    (the plain form and the other two contractions miss ~90 % of linkages), then a mergesort on the
    distance and the union-find relabel (0 of 300 Z matrices differ). `fcluster(Z, k, "maxclust")` with
    k >= n numbers the points 1..n in order; otherwise it undoes the last k - 1 merges and numbers the
    clusters in the tree's depth-first order (0 of 6,400; `gesture::kitnext`).
46. **Rule 37 holds for any 2 x 2 right operand**, transposed views and 2 x 2 @ 2 x 2 included (0 of
    6,000): `kitnext::matmul_n22`.
47. **`np.linalg.det` is `sign * exp(sum(log|u_ii|))` from `dgetrf`**, numpy's slogdet route, not
    the product of the LU diagonal (12,195 of 20,000 random 2 x 2s differ from `u00 * u11`; 0 from
    the slogdet form). `np.linalg.solve` of a 2 x 2 and a vector is `dgesv` (`accel::det2`,
    `solve2`; `parity/gesture.py --det`, 30,000 of 30,000).
48. **`Generator.choice(n, k, replace=False)` without `p`** is Floyd's algorithm over a linear-probing
    hash set (`random_bounded_uint64(0, j)`, Lemire), then `_shuffle_int` with the same bounded
    draws; `Generator.shuffle` of a list uses `random_interval` (masked rejection) like
    `permutation` (`nprandom::choice_noreplace`, `shuffle`; both in `--rng`).
49. **scipy's `erfc` is Cephes' with FMA-contracted `polevl` / `p1evl`** (60,801 of 60,801;
    `clothoid::erfc`). `np.exp` and `x ** 3` of float64 arrays are libm.
50. **`np.einsum("ij,ij->j", H, H)`**: 2+ columns, a fused fold down the rows from 0; one column, numpy's
    NEON output-stride-0 kernel (2 lanes, blocks of 8 accumulated last pair first, then lane 0 + lane 1).
    `A.T @ A` of one buffer is `dsyrk` (upper copied down), `A.T @ y` a row-major `dgemv`
    (`accel::gram`, `matvec_t`; `clothoid::einsum_colsq`).
51. **Never call `f64::cos` and `f64::sin` on the same argument**: LLVM may merge them into
    `__sincos_stret` (rule 2); use `pyfloat::cos` / `sin`. `integrate_kappa` missed 22 of 1,002 fits by it.
52. **`np.percentile` of a float32 array stays float32** (`q / float32(100)`, `(n - 1) * q`, the lerp):
    `npmath::percentile_f32`. A numpy float64 scalar `** 2` is libm `pow`, as Python's.
53. **`np.einsum("ij,ij->i")` of 2 columns is `a0 * b0 + a1 * b1`, unfused** (0 of 200,000 rows differ;
    rule 50 is the `->j` form). shapely's binary predicates use only a prepared FIRST argument, so
    `intersects(segs, prepared_boundary)` is the plain predicate; `intersects_xy(g, x, y)` is a
    prepared intersects of a point (`kitfound::intersects_xy`).
54. **`distance_transform_edt(m)` is exact**: scipy returns `sqrt(dy^2 + dx^2)` of the nearest zero's
    integer offset, so any exact EDT gives its bits (`scipy::distance_transform_edt`, 120 of 120,
    `parity/gesture.py --listenf`); `binary_dilation(m, iterations=k)` is the 3 x 3 cross k times.
    `np.searchsorted` can return `len(a)`: a Python slice past the end clips, a Rust one panics.
55. **Accelerate's `ddot` groups its sum by the pointers' alignment**, so a port must call it on the same
    offsets numpy does. `np.convolve(x, k, "same")` (`_pyarray_correlate`): the end windows are `ddot`
    with the kernel pointer starting `n_left - i` into the kernel on the left; the full windows are
    `small_correlate`, a fused left fold from 0, for kernels up to 11 taps, `ddot` past that (900 of 900
    end windows, 600 of 600 full ones; `gesture::kitarch::convolve_const_same`).
56. **cKDTree's single-point `query_ball_point` is `tree.indices` filtered by distance** (its traversal is
    in order), and the build is reproducible: libc++ `nth_element` at `(end - start) / 2` with a plain
    `<`, scipy's `< split` Hoare partition, `nextafter(split, +inf)` when nothing is below the median, then
    sliding midpoint (`gesture::kdtree`, 600 of 600 permutations, 12,000 of 12,000 queries, `--kdtree`).
57. **LLVM rewrites `pow` with a constant base**: `pow(10.0, y)` becomes `exp10(y)` and `pow(2.0, y)`
    `exp2(y)`, which are not libm's `pow` (river_zoom relay's `np.geomspace` level missed by one ulp, then
    every point of the line by 1e-14). `pyfloat::pow` now passes the base through `black_box` as well as the
    exponent; a bare `.log10()` / `.ln()` of a literal can be folded at compile time the same way.
    `np.geomspace(a, b, n)` is `10 ** linspace(log10 a, log10 b, n)` (libm `pow` and `log10`) with both ends
    set back to `a` and `b` (3,000 of 3,000; `gesture::kithdist::geomspace`).

**Fast mode only** (`Exactness::Fast`):

| route | spike | where |
|---|---|---|
| a receiver listening to one channel is clipped by that mask, no `unary_union` | U3 | occlusion |
| fills of the same parity folded with one `unary_union` per run; the final union as a tree | M3 | `build_mask` (GEOS) |
| channel merges (`unary_union([prev, m])`, a receiver's channels) through i_overlay | U1 | occlusion |
| line clipping through the purpose-built clipper (edge grid, crossings, ray cast) | L7 | occlusion; region cuts |
| invert's stroke-band union through i_overlay (bands still GEOS buffers) | I5 | `invert` |
| occlusion masks never unioned: fill polygon + stroke bands kept apart (`EdgeMask::new_any`), channels as mask lists clipped in turn (rsperf) | - | occlusion |
| `hatch_fill` rows by a scanline sweep; region by one i_overlay overlay when the shapes cross a lot (rsperf) | - | `hatch_fill` |
| `offset_fill` region by one i_overlay overlay when the shapes cross a lot; erosions stay GEOS (rsperf) | - | `offset_fill` |

`AXENGINE_GEOS=1` (or a list: `occlusion,hatch_fill,offset_fill`) puts these rsperf routes
back on GEOS; measurements and proof in `RESULTS-rsperf.md`.

Kept on GEOS (the spike found the pure-Rust versions structurally different): every buffer and
erosion, `build_mask`'s fill rule, `buffer(0)` repair, `region_stitch_paths`, and three cases
the clipper hands back to GEOS because the piece STRUCTURE matters there, not only the drawn
lines: (1) a region's inside pieces when the region has an enabled effect (the effect redraws
each piece, and GEOS cuts a line where it crosses itself and joins pieces across a closed path's
seam; the clipper finds which paths touch, GEOS cuts those); (2) a filled path that crosses or
touches itself (GEOS's node there decides which pieces come out closed, hence filled; found as a
filled-area difference on `teste` before this rule); (3) retraces (below).

**Retraces (decision).** GEOS's line `difference` dissolves the stretches a path draws twice; the
clipper alone keeps them. Default: **dissolve, matching GEOS**: a touched path whose segments
overlap collinearly (`fast::self_contact`, a per-path grid) goes through GEOS on its nearby mask
polygons. Cheap: on the owner's projects the default and `--keep-retraces` measure the same
time and the same drawn length (after the rules above, no real path takes that branch);
on a synthetic out-and-back stroke across a mask, keep draws 14 mm where GEOS (and the default)
draws 8 (`compose::tests::fast_clip_dissolves_retraces_like_geos`).

**Tolerance check** (`parity.py --fast`, `parity/fast.py`, `axengine tolcmp`, `src/tolerance.rs`):
per case the two-sided Hausdorff distance of the drawn linework (both sides sampled every
0.01 mm, nearest segment of the other side), the drawn-length difference, pieces with no
counterpart within 0.05 mm (either side), and the filled area's even-odd xor; a xor piece
thicker than 0.05 mm (2 x area / perimeter) counts as a filled region gained or lost. A case
fails over 0.05 mm or with any structural difference; every failing or over-0.01 mm case gets
an overlay picture in `~/Library/Caches/axengine-parity/fast-pictures/`. Cases: every `invert`
parity case (the module with a Fast route), the 40 synthetic compositor projects, every real
project that resolves from its folder.

Result (2026-11-20): **no case over 0.05 mm, no structural difference, no picture needed**
(nothing over 0.01 mm either). `invert`: 29 cases, 3 identical, 26 within, worst 2.4e-6 mm.
Synthetic compositor projects: 40, 23 identical, 17 within, worst 2.8e-6 mm. Real projects: 24,
20 identical (no occlusion or region), 4 within (`anan` 2.2e-6 mm, `teste` 2.2e-6, `angels`
5.7e-14, `mudra1` 2.8e-14); drawn length and filled area equal to Python's (to 1e-6 %).

**Caching (`compose::Resolver`).** `Resolver::new(opts)` holds Python's caches across resolves
(`resolve(project, source, diameters, sources_given)`, or `LoadedProject::resolve_with(&mut r,
master_t)`); results are the uncached resolve's, byte for byte (the CLI's `--edit` checks every
edited resolve against a fresh one). Keys are CONTENT hashes (`cache::hash_paths`, 128 bits over
every path's flag, length and coordinate bits) where Python uses object identity, plus what
Python's keys hold:

| entry | key (Python's) | + here |
|---|---|---|
| shaped layer | source geometry, placed transform, effect stack (ids, enabled, params), page; with an enabled effect: pen line diameter, effect seed, asset-store version (`_shape_key`) | mode |
| occluder mask | shaped geometry, diameter, margin (`OcclusionCache.mask`) | mode |
| channel union | the chain of masks folded in, in order (`_Channel.sig`) | mode |
| receiver union | its channels' signatures (`("|",) + sig`) | mode |
| clip | receiver's shaped geometry + the union's signature (`clipped`) | retrace policy |

Regions are not cached (as in Python); the layers under a region then hit the occlusion cache
on content whenever the region's output did not change. The asset store's `version()` changes on
every replace, as `asset_store.version()` does. Memory: one byte budget over every entry
(default 1 GiB x `AXIBRIDGE_CACHE_BUDGET`), least-recently-used eviction, the entry just made
always kept (Python: per-kind point budgets with LRU). An edit to one layer's effect parameter
redoes that layer's shaping, then every mask, union and clip whose inputs changed: its own clip,
and, if it occludes, its mask, the channel unions from it down, and the clips of every receiver
below it; layers above, and masks of other occluders, hit.

Timing (`bench_resolve.py --head`, load + resolve, min of 5, cold; 12-core Mac, load average
2.1-2.6; "before" = the engine binary before this change; edits: min over 5 new values of
one parameter, the resolve after a warm one):

| project | Python | Rust before | Exact 1 thread | Exact parallel | Fast | one-parameter edit, Exact / Fast |
|---|---|---|---|---|---|---|
| teste | 2161 ms | 1153 ms | 1077 ms | 494 ms | 140 ms | mid-stack 7.5 / 4.4 ms; occluder (under a region) 318 / 128 ms |
| anan | 10455 ms | 4925 ms | 4034 ms | 2130 ms | 323 ms | mid-stack 31 / 22 ms; occluder 1766 / 178 ms |
| stone | 1466 ms | 1075 ms | 1082 ms | 372 ms | 374 ms | its only layer 365 / 359 ms |
| mudra1 | 6181 ms | 163 ms | 153 ms | 92 ms | 41 ms | bottom layer 2.6 / 1.9 ms; occluder 62 / 21 ms |
| earlobe | 65 ms | 1.8 ms | 1.7 ms | 1.9 ms | 1.9 ms | no effects |
| anand | 18291 ms | 131 ms | 137 ms | 132 ms | 134 ms | mid-stack 33 / 33 ms |

`stone` is one `offset_fill` (no occlusion: Fast has nothing to change; its levels run in
parallel in both modes). `anand` is mostly load (SVG parsing). Every edited resolve was
byte-identical to an uncached resolve of the edited project. Thread safety: `axengine stress`,
50 uncached resolves each of `teste` and `anan`, Exact and Fast: one distinct output every time.

## What the app would need from this crate

The public API an in-process caller has today (a list of what exists, not an integration
design):

| Item | What it is |
|---|---|
| `project::load(dir) -> Result<LoadedProject, String>` | read a project folder (read only): normalised `project.json`, snapshot geometry per layer, pens, assets dir |
| `LoadedProject { json, project, geometry, unreadable, diameters, assets_dir }` | the loaded state; `geometry: HashMap<layer id, Vec<Path>>`, `diameters: HashMap<pen id, mm>` |
| `LoadedProject::merge_pen_library(&pens_json)` | `Session.pens()`: a machine pen library over the project's pens |
| `LoadedProject::resolve() / resolve_at(master_t)` | `Session.resolved(master_t)` -> `compose::Resolve` |
| `compose::Resolve::{Done(Vec<(layer id, Vec<Path>)>), Unsupported(Vec<String>)}` | resolved layers in Python's dict order, or what is not ported |
| `compose::Project::from_json(&Value)`, `compose::resolve_project(project, source, diameters, sources_given)` | the compositor on caller-supplied geometry (Exact, uncached, every core) |
| `compose::ResolveOptions { exactness, threads, keep_retraces }`, `compose::resolve_project_with(.., &opts)` | the same with a mode and a thread count |
| `compose::Resolver::new(opts)` -> `resolve(..)`, `stats()`, `clear()`, `set_budget(bytes)`, `install(f)` | the compositor with caches across calls (and its own thread pool) |
| `LoadedProject::resolve_with(&mut Resolver, master_t)` | a loaded project through a Resolver |
| `context::Exactness::{Exact, Fast}`, `EffectContext.exactness` | the switch, as effects see it |
| `tolerance::compare(a, b, filled_a, filled_b)` | drawn-linework comparison (the `--fast` harness) |
| `image::assets::store()` (`load_dir`, `replace_all`) | the process-wide asset store the image modules read (load the project's `assets/` before resolving) |
| `svg::read_svg(text) -> Vec<(layer id, Vec<Path>)>` | the snapshot reader on its own |
| `tween::materialize_all(&Scene, &mut geo, master_t, &diameters)` | tween geometry into a geometry map |
| `registry::{effects, sources, get_effect, get_source, run_effect, run_source}` | any ported module by its Python id, params as the JSON Pydantic accepts |
| `geom::{Path, Layer, PathDocument, Pt}`, `context::EffectContext` | the IPR and the effect context |
| `geom::poly` | GEOS 3.13.1 wrappers (shapely-exact) |

Not there: tween and gencache memos (the Resolver caches shaping and occlusion), saving (the crate never writes a project), plot-pass transforms,
sheets and staging, clip-follow generators under a master t, and more than one project per process at a time (the asset store is a global; a Resolver is
`Send`, its parallel work is internal).

## RNG inventory

| Generator | Where | In the crate |
|---|---|---|
| Integer lattice hashes masked to 32 bits | freehand, coherent_jitter, flowfield, eyelets, parasite_line | yes (`noise`, per module) |
| CPython `random.Random(int)`: `random`, `randrange`, `randint`, `choice`, `uniform`, `gauss`, `shuffle`, `getrandbits` | continue_strokes, grammar, two_hands, dots, linedraw, misremembered (ported); glyphgram, second_reading family | yes (`pyrandom`), tested against CPython 3.13 |
| CPython `random.Random(int.from_bytes(blake2b(..., digest_size=16)))`, `choices(weights=)`, `sample` | second_reading family (ported) | yes (`blake2b`, `PyRandom::from_be_bytes`, `choices_weighted_index`, `sample_indices`), tested |
| numpy `default_rng` (SeedSequence + PCG64), `normal` (ziggurat), `uniform`, `integers`, `choice(p=)`, `permutation` | magnetic_field, homeostat, venation, hand_drift, `_lineart`, `_eigenmode`, hand, gesture_studies and synthesis kits | yes (`gesture::nprandom`, 2026-11-22): 51 streams, 341,600 values identical to numpy 2.2.6 (`parity/gesture.py --rng`); `gamma`, `lognormal`, `multivariate_normal` not yet |
| numpy's legacy GLOBAL `np.random` (unseeded) | vpype's `reloop` (the `reloop` plot-pass transform) | no: nondeterministic, see D |

## Next steps, in order of value

1. ~~The image sampler (A)~~: done, with 13 image modules on top of it.
2. ~~The resolve pipeline~~ and ~~GEOS~~: done (7 polygon modules).
3. ~~Sources in Rust, tweens, the project folder~~: done (24 of 26 real projects from the folder
   alone). The 2 left need scikit-fmm reproduced (`fast_marching_*`, E): its C++ order-1 solver
   on a masked grid plus contourpy's contouring. Measure before deciding: the pure-Python
   solver is NOT an equivalent target (it changes the output of every stored layer).
4. `lineart_hatch` (not started; blocks no project now that sources load from snapshots):
   needs numpy's PCG64 + `Generator.standard_normal` (ziggurat) / `integers` / `uniform`,
   scipy's `gaussian_filter` / `gaussian_filter1d` (`correlate1d`, reflect mode, truncate 4.0)
   and `distance_transform_edt`, and numpy's `tanh` / `arctan2` checked against libm. Same
   foundation as `magnetic_field`, `homeostat`, `venation` and `lineart_edges` (B).
5. ~~Caches~~: done (`Resolver`, content-keyed). Not cached yet: regions, tween
   materialisation, clip-follow regeneration.
6. Re-run `parity.py`, `--image`, `--poly`, `--compose`, `--svg`, `--project` and `--tweens` on the
   Pi before trusting any port there (libm differs; the image foundation's resampling
   coefficients go through libm `sin`).
