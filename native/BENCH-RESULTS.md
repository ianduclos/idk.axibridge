# The Python door and the first bench: results

`native/BACKLOG.md` item 5. Built in the main checkout, in three parts, each reported here before
the next. Nothing was committed, stashed or reset.

## Part 1: the door (2026-11-22)

### What was built, file by file

New files:

- `axibridge/door.py` (380 lines), `python -m axibridge.door`: the stateless worker. Framing is
  `u64 length` + body each way. A request is `str command | str header JSON | payload`, a reply
  `u8 status | str header JSON | payload`. The payload of `generate` and `apply` is the parity
  harness's `AXEN0001` request, and their reply's payload a doc in that same encoding
  (`native/engine/src/io.rs`), so coordinates cross as raw f64 bits. Its commands:
  - `hello`: Python version, pid, commit, every module's `output_rev` (1 until modules
    declare one).
  - `catalog`: `/api/state`'s modules, the fonts, and the Gesture Studies studies, library and
    snapshot (as `GET /api/gesture-studies`, without thumbnails).
  - `generate {keep, roll, placement, view, frame_offset, assets}`. `keep` runs
    `Session._rolled_seed` (unless `roll` is false) and `Session._completed`, then
    `gencache.generate_cached`. With `placement` it also returns the layer's opening
    transform, computed by a throwaway `Session` with the given view calling
    `_placement_transform`, and `frame_follow`. `frame_offset` is folded with
    `registry.fold_time_axis`.
  - `apply`: one effect step with the full `EffectContext`.
  - `complete_effect`: an effect's `complete_params`.
  - `placement_frame`: a source's declared frame, needed by `set_view`.
  - `quit`.

  `assets` is `{name: path}`, loaded into the worker's own store when changed. Anything a
  module prints goes to stderr, so stdout carries only the protocol. The worker exits on stdin
  EOF and when its parent pid changes (a thread checks once a second, so even a busy worker
  goes). The encoders and decoders live in `door.py` rather than being promoted out of
  `native/engine/parity/common.py`: that file was not touched (see choices made).
- `native/document/src/door.rs` (407 lines): the client. There is one worker per process; it
  starts in the background on `door::start()` or on the first request. The interpreter is
  `AXIBRIDGE_REPO` (default: this checkout) + `/.venv/bin/python`, and the worker runs
  `-m axibridge.door`. Requests go one at a time, on the caller's thread (the document host or
  a bench thread), never the UI thread.
  - **Status:** `door::status()` (Off / Starting / Up / Down(why)) never blocks. A worker that
    dies is started again by the next request.
  - **Off switch:** `AXIBRIDGE_NO_DOOR=1` keeps it off.
  - **API:** `generate`, `apply`, `complete_effect`, `placement_frame`, `stop`, `hello` (with
    `start_seconds`) and `catalog`.
  - **Test:** a cargo test runs a round trip (generate, a refused module, one `apply`, stop) and
    skips without `.venv`.
- `native/document/src/door_layer.rs` (149 lines): a child module of `ops`, so it reaches
  `Document`'s private parts without widening them.
  - `add_door_layer`: the seed roll stays the document's, as for Rust modules. Python completes
    the params and places the layer. Its geometry is frozen as the layer's block with
    `made_with = {engine: "python", module, rev, build}`, in one `commit`, so one undo step.
  - `regenerate_door`: completes and generates before anything changes, keeps the coalesce key
    and folds in `frame_offset`.
  - `frame_view_delta`: `set_view` for a layer placed by its frame (`_fit_frame_placement`
    ported; the frame comes from the door).
  - A refusal says "`<Label>` waits for Python: why" when the worker is not up, else Python's
    own reason.
- `native/document/parity/door.py` (197 lines): door parity, timing, and the no-Python
  scenario (below).

Edits to shared files, kept small:

- `native/document/src/ops.rs` (+13/−4):
  - the `#[path] mod door_layer` line;
  - `add_generator_layer` and `regenerate` hand an unported module to the door (three lines
    each);
  - `update_project`'s view change asks the door for a frame-placed layer, where it used to
    refuse with "placed by Python; change the view in engine mode".
- `native/document/src/lib.rs` (+2): `pub mod door`.
- `native/app/src/browser.rs` (+29):
  - opening New Layer in document mode starts the door;
  - generators the Rust engine lacks read "(Python)", "(Python, starting)" or "(waits for
    Python)", and the list repaints while the door starts;
  - Add of one while the door is down puts the reason in the status bar instead.
- `native/app/src/inspector.rs` (+5): a generator layer the Rust engine lacks shows "made in
  Python" or "waits for Python (why)" in its Generator row (document mode only, via a new
  `Input::document`).
- `native/app/src/local.rs` (+9): a document that opens holding such a layer starts the door
  at once (`needs_python`).
- `native/app/src/main.rs` (+2): `door::stop()` on close; `Input::document`.
- `native/app/src/control.rs` (+15): `doc.state` reports `python: {status, why, start_seconds,
  pid}`.
- `native/document/parity/filelife.py` (the first small job): after Refresh the `held`
  scenario now polls `wait` + `state` until Refresh's own drawing has landed (120 s deadline),
  instead of trusting the first `wait`. Refresh bumps no revision, so `wait` could return on
  the exact drawing from before it.

### Commands run, with results

| # | Command | Result |
|---|---|---|
| 1 | `cargo test --release --lib door` (native/document) | 1 passed (2.8 s) |
| 2 | `.venv/bin/python native/document/parity/door.py`, first run | 3 of 4 scripts PASS. `door-portrait` FAILED: Rust refused the view change (a Gesture Studies layer, "placed by Python"). Fixed by the door's `placement_frame` + `frame_view_delta` |
| 3 | the same, after the fix | **all PASS**, `door layers identical to Python's` (table below), exit 0 |
| 4 | `cargo test --release` (native/document) | 35 + 1 passed, 1 ignored (as before) |
| 5 | `.venv/bin/python native/document/parity/docops.py` | `all scripts identical`, exit 0 |
| 6 | `filelife.py held` × 3, then `filelife.py` (all scenarios) | 3 of 3 exit 0; full run: `26 checks passed; all scenarios passed` |
| 7 | `.venv/bin/python -m pytest -q tests/test_mcp_*.py tests/test_territory_engine_js.py` | 128 passed |
| 8 | `cargo build --release` (native/app) | clean (only the framework's unused-patch warnings), 11 to 12 min |
| 8b | `.venv/bin/python native/app/tools/check.py` (document mode, the path) | `19 passed, 0 failed, 0 skipped in 32 s` |
| 9 | app run (scratch driver on `check.py`'s `Run`, isolated config and projects, temporary ports, window in the back) | 18 of 18 (below). The first attempt timed out at 60 s: the study I picked (Shape atlas, drawn by a hand) takes 43 s per generate in Python. The driver now uses Drawing and its measure (0.27 s) |

Door parity (row 3). Each script runs on a Python `Session` and on the Rust `Document`
(`axdoc replay`, which starts the door). They are compared after every step with
`docops.py`'s comparison: the project JSON with its types, every layer's source geometry as
raw bits, the exact resolved drawing, undo and redo, refusals and revisions.

| script | steps | what it covers |
|---|---|---|
| door-gesture | 14 | Gesture Studies (completes its params, placed by its frame): default study, Shape atlas, regenerate with new values, two coalesced regenerates + undo/redo, regenerate without params, an effect, undo × 3, Hand Drift study, a broken study (refused on both sides) |
| door-seeded | 7 | magnetic_field, venation, homeostat, second_reading (seed rolled by the document, pinned on both sides), regenerate with a seed, undo, a bad seed (refused on both) |
| door-portrait | 6 | in portrait: Gesture Studies, magnetic_field, text, text_fill; then back to landscape (the frame-placed layer moved through `placement_frame`) |
| door-synthesis | 2 | synthesis, hand_drift |
| no-python | 9 | see below |

All PASS, bit for bit.

What the Python side of that comparison is: the Python side is a real `Session` doing its own
`add_generated_layer` and `regenerate_layer`. The door runs the same `Session` helpers in its
own process. So what the test proves is that the transport (binary f64, JSON params with
their int/float types), the freezing into the document, the seed roll, the placement and the
undo steps all lose nothing.

**Start time to hello** (spawn to the `hello` reply, `door.py --timing`, the machine shared
with another build): 1.52 s cold, then 0.89 / 0.88 / 0.89 / 0.91 s (median 0.89 s).
`catalog` takes 0.66 s more (41 sources, 19 effects, studies listed). Inside the app the door
answered in 0.98 s on one run and 2.50 s on another (the second built alongside a parallel
cargo build). Almost all of it is importing the module registry.

**Without Python** (`no-python` in `parity/door.py`, `AXIBRIDGE_NO_DOOR=1`). A folder made by
Python with a Gesture Studies, a magnetic field and a rectangle layer:
- It opens and resolves at every step, and Python's layers keep their geometry bit for bit
  through every step.
- A rename, a move, an effect, adding a rectangle, a delete and an undo all go through.
- Regenerating either Python layer and adding a Gesture Studies layer are refused with
  "... waits for Python: Python is turned off (AXIBRIDGE_NO_DOOR)".

**The app** (row 9), 18 checks, pictures in the scratchpad's `shots-part1/`:
- Opening a folder that holds Python's layers starts the door, which is the app's child.
- The Gesture Studies layer's Generator row says "made in Python", and New Layer lists those
  generators as "(Python)".
- Adding a magnetic field through the door is one revision, with the seed as given.
- Regenerating the Gesture Studies layer works, and two undos return to the three layers.
- After `app.quit` the door process is gone.
- Restarted with `AXIBRIDGE_NO_DOOR=1`:
  - `doc.state` says the door is down, with the reason;
  - Python's layers draw from their stored geometry, and the inspector says "waits for Python
    (Python is turned off (AXIBRIDGE_NO_DOOR))";
  - regenerate is refused with that reason, while a rename and a freehand effect go through
    and the layer still draws;
  - New Layer says "(waits for Python)", and no door process was started.
- I looked at the four pictures: the texts sit where expected, the drawing shows all three
  layers, and the dialog's labels are legible.

### Choices made

1. **The door starts lazily**, from three triggers: New Layer opened in document mode, a
   document opening with a layer only Python makes, or the first request. It does not start
   with the app. The alternative (start it at launch, after the first frame) would make the
   catalog right from the first look, at the cost of a Python process that is usually unused.
2. **The seed roll stays in the document** (pinned the same way as for Rust modules), so the
   door's own roll is a no-op on add; on regenerate the door is told not to roll (`roll:
   false`), as `regenerate_layer` does not.
3. **The placement is computed in Python** (a throwaway `Session` per kept layer, about 30 ms)
   rather than porting `_placement_transform`'s frame and centring logic, so a door layer lands
   exactly where the web app puts it. `_fit_frame_placement` alone is ported, for `set_view`.
4. **Effects through the door are not wired into the resolver.** The worker answers `apply`
   (and the Rust client has `door::apply`, tested), but a stack step whose effect the Rust
   engine lacks still makes the resolver report it unsupported, as before. F3's door memo
   (results kept in the package, keyed by input hash) is a separate job; item 5 asks for
   generated layers. 19 effects are not ported (`hand`, `bitmap`, `eigen_fill`, ...).
5. **`mosca` is listed "(Python)" but still refused** on add. Its recording goes into the
   asset store at Keep, which the door does not carry back. Adding it says to use engine mode,
   as before.
6. **`frame_offset` patches on an unported time-axis generator** (`patch_layer` with a new
   offset) are still refused, as before; regenerate does fold the offset.
7. **The encoders are in `door.py`.** They were not promoted out of `parity/common.py`:
   changing the parity harness's module for this risked its suite and bought nothing.
   `common.py` could import from `axibridge.door` later.
8. **Regenerate stays clickable without Python** and answers with the reason in the status bar;
   greying it out would need the inspector to know the door's state per frame. Easy to change
   if Ian prefers it dimmed.

### What Ian should try by hand

- Open a project that has a Gesture Studies or magnetic field layer in the native app (document
  mode). The layer's Generator row should say "made in Python" after a second or two.
- File > New Layer: the Python generators carry "(Python)". Add a Magnetic field, then Cmd+Z.
  It should be one step.
- Quit the app and check Activity Monitor: no `python -m axibridge.door` should remain.
- Optional: start it from a terminal with `AXIBRIDGE_NO_DOOR=1`. Such layers should still draw,
  say "waits for Python", and refuse Regenerate with that reason.

### Unverified

- A kill -9 of the app with a long Python generation in flight. The worker exits on its
  parent's death within about 1 s of its check, or at the end of the request; that is
  reasoned, not tested.
- Image-driven generators through the door (`lineart_*`, `linedraw_v3`, `fast_marching_*`): the
  asset path is written (held bytes go to a temporary folder named by hash) but no script
  exercised it.
- The bundle (`bundle.sh`) was not rebuilt. The door finds `.venv` through the checkout the
  binary was built in, as the engine does.
- `check.py` has no door step yet (it passes unchanged, row 8b); its door path comes with part 3.

## Part 2: Territory in Rust (2026-11-22)

### What was built, file by file

All new files apart from two `mod` lines in `native/engine/src/lib.rs` (+5). No existing engine
module, no registry entry and no Python file changed. The engine registers no new module id: a
Territory layer stays the `territory` source, which replays kept strokes (choices made, 1).

- `native/engine/src/jsmath.rs`: JavaScript's `Math` as V8 (node 23.11, arm64) computes it.
  - Why it exists: Rust's `sin`, `exp`, `atan2` and the rest (the macOS libm) differ from V8
    in the last bit on 3 to 18 % of inputs. JS itself, with sin, cos, exp, log, atan2, pow and
    tanh nudged by one ulp on 5 % of calls, changed a dense sheet's stroke count from 803 to
    768, so those last bits matter.
  - What it is: V8 runs fdlibm compiled by clang, which fuses `a*b + c` within an expression
    into one FMA on arm64. Found by testing: plain fdlibm misses V8's `exp` on 77 of 400,000
    inputs, the fused version on none. The functions are fdlibm 5.3 transcribed from OpenJDK
    21's `FdLibm.java` (in the local JDK's `src.zip`) with those contractions: `sin`, `cos`
    (medium-range reduction), `exp`, `expm1`, `log`, `atan`, `atan2`, `tanh`, `pow`.
  - Also: V8's `Math.hypot` (scaled, Kahan-summed: it is not `sqrt(a*a + b*b)`), `Math.round`,
    `Math.min`/`max` with JS's NaN and -0 rules, `Math.sign`, `ToInt32`/`ToUint32`.
- `native/engine/src/territory/` (about 6,300 lines), the meander engine:
  - `mod.rs`: `Recipe` and its JSON (the `TerritoryRecipe` shape), `DIALS` (the bench's table),
    `run(recipe)`, which returns the strokes the worker returns, `kept_strokes` (Keep's
    Float32 pack, RDP at 0.05 mm, rounding to 0.01 mm) and `ink_mm`;
  - `base.rs`: mulberry32 and `rngFor`, `noise1`, polyline helpers, the ink `Sheet`, `chamfer`,
    `isolines`, cores (`randomSheet`, `makeCore`, `resolveCores`), the v2 camp fields (`add`,
    `sub`, `labels`, `contours`, the arrival loop), the hand (`catmullRom`, `makeHands`,
    `handLine`), the contour graph, and `v8_sort` (V8's sort call for call: the first run,
    then binary insertion);
  - `channels.rs`: meander M1 (`activityField`, `workMap`, `chainGraph`, `seedChannels` with
    the second river and its sprouts, `noiseWalk`, `wiggle`, `uncoil`, `curvatureOf`,
    `migrate` with necks, cutoffs, captures and the reversal);
  - `bundle.rs`: M2 (`bundleGeom` with the tangle zones, `hookFrom`, χ and `junc`);
  - `draw.rs`: the meander body (present bundles, the two passes of χ, strands and their
    hooks, accents, the search register, the M3 history with the tree-ring guard, oxbows and
    abandoned reaches) and the `put` pen;
  - `bridges.rs`: round 3's fillet and continuation bridges with their echoes;
  - `density.rs`: meander 4 and 5 (`noise2`, `chamferLab`, `densityPass` with its continue,
    ribbons, slash, wedges, fans, surprise, the z-mask, tone, facets, voids and the ground's
    scrubs; and `growField`'s echo trains).
- `native/engine/src/bin/territory-run.rs`: the engine on a list of recipes, writing binary
  strokes (for the parity check and timing).
- `native/engine/parity/territory.py`: the check.
  - The JS side is node running the bench worker's own call (`randomSheet`, then
    `runTerritory` with the worker's `BASE`; the Version 8 fill drops `planes` and `mutate`).
  - A case passes when the stroke count and every stroke's point count are equal and every
    point is within 0.05 mm of its twin.
  - `--math` checks `jsmath` against V8 on 400,000 inputs per function, through an ignored
    cargo test (`jsmath::tests::v8_compare`).

What is not ported, because the bench never reaches it: the v2 arrival's own pursuit lines and
the occupancy and distance fields they use (they never feed the meander drawing, which reads
only the camp fields), the organic, volume and v5 renders, the found window (`window` is 0), the
white channel (`white` is 0), and the metrics the JS gathers alongside (`meanderRecipe`, the
tangle metric, the accent spreads, the density `info`). None of those draws random numbers or
feeds back into the strokes.

### Commands run, with results

| # | Command | Result |
|---|---|---|
| 1 | `.venv/bin/python native/engine/parity/territory.py --quick` (the first run of the port) | 8/8 within 0.05 mm, same strokes, 1 bit-identical, largest deviation 5.86e-14 mm |
| 2 | `.venv/bin/python native/engine/parity/territory.py` | **88/88 within 0.05 mm with the same strokes, 10 bit-identical; largest deviation 4.45e-13 mm**. JS 23.8 s, Rust 6.0 s in all |
| 3 | `.venv/bin/python native/engine/parity/territory.py --math` | sin, cos: 38 mismatches of 400,000, none below \|x\| = 136. exp, log, tanh, atan2, hypot: 0. pow: 18,815 (4.7 %) |
| 4 | `cargo test --release` (native/engine) | 70 passed, 1 ignored (the V8 comparison, which needs node's file) |
| 5 | `.venv/bin/python native/engine/parity/parity.py` | `ALL BIT-IDENTICAL`, exit 0 (every ported module as before) |
| 6 | `cargo check --release` (native/document) | clean |

The 88 cases:
- 12 seeds on the default dials;
- 4 seeds dense (density 1, continue 1, slash 1, surprise 1, ink 60) in both fills;
- every one of the 15 dials alone at its low and its high bound, on a calm sheet (seed 13) and
  a dense one (seed 31);
- 8 recipes drawn from the bench's Surprise ranges with a fixed seed, 30 % in the Version 8
  fill.

They run from 20 to 1,116 strokes per sheet.

Speed, one sheet, single thread, the machine shared with another build:
- Rust: 34 to 109 ms (calm sheets 34 to 70, dense 54 to 109).
- JS: 137 to 379 ms.
- Rust is about 4× faster. On these runs, a dial redraw in the bench is one sheet.

### Where it is not bit-identical, and why

78 of the 88 cases differ from the JS in the last bits of some coordinates. Every difference is
below 4.5e-13 mm, and the strokes are always the same.
- **The cause is `Math.pow`.** V8's pow is neither fdlibm's (with or without FMA), nor the
  platform's, nor `exp(y log x)`. It differs from fdlibm by one ulp on 4.7 % of inputs,
  uniformly across ranges, and I could not find V8's algorithm offline. The engine calls `pow`
  about 20,000 times on a dense sheet:
  - strand profiles (`pow(·, 1.5)`, `pow(·, 0.8)`);
  - the tone stretch's search (`pow(p, gm)`);
  - `pow(eps, 8)`;
  - wedge spacing.
  A one-ulp change there moves coordinates by about 1e-13 mm. It could flip a branch only if
  a random draw fell within one ulp of a threshold, which did not happen in 88 cases.
- `sin` and `cos` differ from V8 only beyond |x| = 136 (38 of 400,000 inputs, cause
  unknown). The engine never passes more than 14, so this is not a source.
- Everything else runs the same operation in the same order: the V8 math functions above,
  values rounded to f32 wherever the JS stores them in a Float32Array, V8's sort (its call
  order matters for the accents' random comparator and for the history's tie rule), and
  evaluation order wherever several random draws sit in one expression.

### Choices made

1. **The kept layer stays the `territory` source with frozen strokes and the recipe**, as the
   web bench keeps it. There is no new module id in the registry: the Python registry has no
   generating `territory` module, so a Rust-only generator would have no Python twin for
   `parity.py` to check, and the web app could not regenerate such a layer. `kept_strokes`
   reproduces the bench's Keep (Float32, RDP at 0.05 mm, rounding to 0.01 mm), so a layer
   kept in the native bench replays in the web app and on the Pi.
2. **Exactness by the same operations, not by tolerance alone.** The brief allows 0.05 mm,
   but the ulp experiment showed the dense sheets are chaotic. Matching V8's math made the
   strokes equal everywhere, which is what "the same paths present" needs.
3. The metrics and the paths the bench cannot reach are left out (listed above).
4. `jsmath` is a general engine module (`src/jsmath.rs`), not part of the territory
   directory: the other client-engine benches, when they come to Rust, will need it too.

### What Ian should try by hand

Nothing yet. The Rust engine has no window until part 3's bench. The quickest look is
`parity/territory.py --quick`, which prints both engines' stroke counts and times per sheet.

### Unverified

- Seeds and recipes outside the 88 cases. A pow-driven branch flip remains possible in
  principle; the check would show it as a FAIL with "strokes N JS vs M Rust".
- Other machines' node: V8's `sin` and `cos` on x86 or other V8 versions may not match this
  arm64 build. The kept strokes are the contract, so a layer never depends on this.
- `pow` stays unexplained (see above).

## Part 2b: effects Rust lacks, resolved through the door (2026-11-22)

Ian's added job: effects the Rust engine lacks resolve in a document through the door
(DOCUMENT.md F3, "Effects"), with a memo saved in the package so a reopened document resolves
without Python.

### What was built, file by file

- `native/engine/src/compose.rs` (+110/−10), the compositor:
  - `ResolveOptions::foreign: Option<ForeignEffects>`: a hook that runs a step whose effect
    the Rust engine lacks, with the step's full `EffectContext`, plus a `waiting` set.
    `apply_effect_stack_with` and `region_stitch_paths_with` take it; the old functions keep
    their signatures and pass `None`, so nothing else changes.
  - Every place the compositor runs a stack goes through it: each layer's own stack, a
    region's stack on the pieces inside it, and the continuous region boundary.
  - `unsupported_with`: with a hook, every effect counts as available.
  - A step that answers `WAITS` (no Python, no memo hit) leaves that layer out of this resolve
    and is never cached. A region whose stack waits leaves the layers below it unclipped. The
    ids land in `waiting`.
- `native/engine/src/project.rs` (+2/−1): the folder-resolve path asks `unsupported_with` too.
  The first parity run failed on exactly this: the project path refused the effects before
  the compositor's own check ran.
- `native/engine/src/image/assets.rs`: `AssetStore::bytes` is public, so the memo can hash
  the assets a step names.
- `native/document/src/door_memo.rs` (new, 212 lines): the hook and the memo.
  - **Key:** SHA-256 of (the input paths' 128-bit content key, the effect id, the canonical
    params, the context as JSON, the hashes of the assets the params name, the REV).
  - **Lookup order:** memory first, then a package's saved entry (read on first use), else
    `door::apply`. A failure while the worker is up is Python's own error; otherwise the
    answer is `WAITS`.
  - `begin()`/`end(exact)` collect the keys each resolve uses; those of the last exact
    resolve are what a save writes (`to_save`). `register(dir, door_memo)` runs when a
    package is opened.
- `native/document/src/resolve.rs` (+13): every document resolve installs the hook (the app's
  resolver, `axdoc replay`, `axdoc save`, the session) and brackets the resolve for the memo;
  `waiting()`.
- `native/document/src/package.rs` (+14): a save writes the memo entries as `geom` pieces and
  names them in `document.json`'s new `door_memo` key (`{key: piece}`). The key is additive:
  older builds carry it as an unknown key. The cleanup keeps those pieces because it keeps
  every piece `document.json` names. Opening a package registers the entries.
- `native/document/src/host.rs` (+23): after a resolve, layers in `waiting` keep their last
  published drawing (`keep_last`), and the host sends `Event::File { what: "waits", layers }`.
- `native/document/src/door_layer.rs` (+32) and `ops.rs` (+1/−16): `completed_effects` now
  completes a step whose module completes its params in Python (Hand pins its hand) through
  `door::complete_effect`, with the layer's previous steps of that effect, as
  `Session._completed_effects` does. Before, it refused such a step.
- `native/app/src/file.rs` (+5): the status bar says "N layer(s) wait for Python … their last
  drawing stays". `native/app/src/local.rs` (+9): a document that opens holding a Python
  effect starts the door at once.
- `native/document/parity/door.py` (+124): the `effects` scenarios below, also run with
  `--effects` alone.

### Commands run, with results

| # | Command | Result |
|---|---|---|
| 1 | `door.py --effects`, first run | FAIL: "rust cannot resolve: bitmap, eigen_fill, hand" (`project.rs`'s own check). Fixed |
| 2 | `door.py --effects` | **4/4 PASS** (table below) |
| 3 | `door.py` (all) | 9/9 PASS: Part 1's six and the three memo scenarios; start to hello 0.82 s median |
| 4 | `docops.py` | all scripts identical |
| 5 | `roundtrip.py` / `versions.py` / `filelife.py` / `killloop.py` | 26/26 round trips equal / 26/26 restore parity / 26 checks passed / 300 kills, `failures: []` |
| 6 | `cargo test --release` in document / engine | 39 + 1 passed / 70 passed (1 ignored) |
| 7 | `parity.py --compose` (engine) | synthetic 40 identical; real projects 14 fully in Rust and 12 more given Python's sources, 0 differ (as before) |
| 8 | `check.py` (document path) | 20 passed, 0 failed (including the merged pen-tools step 14e) |
| 9 | app run (scratch driver, isolated) | 5/5, below; pictures looked at |
| 10 | `parity.py` (engine, all modules) | `ALL BIT-IDENTICAL`, exit 0 |

The memo scenarios (row 2). The fixture is made and saved by a Python `Session`:
- hand, then freehand (a Rust effect after a Python one, so the stack runs step by step);
- bitmap;
- eigen_fill on a moved layer;
- a region (a moved rectangle) whose stack is bitmap at scale 1.5, over the layers below it.

| scenario | what it shows |
|---|---|
| door-effects | the project resolves, step by step through a script, exactly as Python's `Session.resolved()`: the import, adding Hand to another layer (completed by Python: its hand pinned), changing bitmap's scale, two undos. Docops' comparison: project JSON, source geometry and the exact resolved drawing as raw bits |
| memo-reopen | `axdoc save` writes 5 door results into the package. The package reopened with `AXIBRIDGE_NO_DOOR=1`: no layer waits, and the exact drawing equals Python's resolve, sha for sha |
| memo-after-cleanup | `axdoc gc` then `axdoc verify` pass, and the reopen without Python is still equal |
| no-memo-no-python | the same package with `door_memo` removed, reopened without Python: the 4 layers with Python effects (the region included) wait, say so, and keep the saved drawing |

The app (row 9): a folder holding a bitmap layer opens, and the door starts on its own (0.93 s
to hello). The bitmap layer draws through the door. In the inspector, Add effect > Hand on
another layer is one stored change, completed by Python (`"pin": "matisse@3b4643415073"`).
The layer redraws through Hand, and the Hand row shows its form (Hand, Stray, Bend size, Let
it wander, Fine tuning). I looked at the picture: the polygon reads hand-drawn.

### Choices made

1. **The memo is process-wide and content-keyed.** A save writes the entries the last exact
   resolve used. Simpler than a per-document memo, and correct because the keys are content.
   The trade-off: a save made before the exact resolve of the saved state lands writes the
   entries of the previous exact resolve. When the stale drawing is rewritten later (H6), the
   memo is not.
2. **The REV in the key is 1, not the worker's `output_rev`.** A key must not depend on
   whether Python is up, and every module reports 1 today. When modules declare REVs (C2),
   the catalog should carry them.
3. **A waiting layer drops out of that resolve's occlusion**: it neither occludes nor is
   occluded. Its own drawing is its last one. The alternative, running the rest of its stack
   without the waiting step, would show a drawing Python never made. A region that waits
   leaves the layers below it unclipped.
4. **The effect forms come from the compiled catalog** (`data/modules.json`). It is generated
   from the same Python registry and holds every Python effect's schema, so the form shows
   with or without Python. The door's live `catalog` is not used for forms.
5. Tweens whose keys carry a Python effect stay unsupported (`tween.rs` asks the registry
   directly). Not needed by the scenarios; listed as a gap.

### What Ian should try by hand

- Open a project that uses Hand, Bitmap or the eigen fill in the native app. It should draw as
  in the web app, after about a second the first time.
- Add Hand from Add effect, change Stray, Cmd+Z. Each should be one step.
- Save, quit, then start the app with `AXIBRIDGE_NO_DOOR=1`. The project should still draw
  the same. That is the memo.

### Unverified and gaps

- The Hand picker is a text field in document mode: the app has no hand list without the
  engine (the door's catalog has one, `gesture_studies.library.hand`; not wired yet).
- Effects with image assets through the door (eigen_fill with an image): the asset files are
  handed over, but no scenario used one.
- Speed: a dense drawing through Hand is as slow as Python's effect. Drags with such a step
  call Python each frame, and nothing thins them.
- Tween keys with Python effects (above).

## Part 3: the bench workspace (2026-11-22)

### What was built, file by file

- `native/app/src/bench.rs` (new, 812 lines): the bench, a workspace that takes over the
  window's body for one generator.
  - **The drawing:** large, on the bed's paper (Flexoki paper, the ink at the 0.3 mm pen's
    width, at least a hairline).
  - **The controls:** the framework's own parameter rows, the inspector's sliders, fields and
    selects, so the bench looks like the rest of the app and the check's helpers work on it.
  - **Seed and dice:** Seed − / Seed +, Surprise (new seed and dials within the web bench's
    ranges, locked ones left alone), Back.
  - **Locks:** a collapsed "Locks (n)" section.
  - **Recent tries:** a strip of the last 8 under the drawing. A click restores a try at
    once (its strokes are kept). A whole drag is one try: drawings that land while a dial is
    held are shown but not added.
  - **Keep as layer:** one stored change through the same request as New Layer, so one undo
    step, in document and engine mode.
  - **Close and Escape** go back to the document.
  - **Drawing thread:** the bench's own, never the UI thread. The newest request wins (a
    stale one is skipped); a recipe already tried shows at once.
  - **Territory** draws with the Rust engine (Part 2). Keep stores what the web bench stores:
    the recipe, and the strokes packed as Float32, simplified at 0.05 mm, rounded to 0.01 mm,
    in the `territory` source, with `engine: "meander-v10-rust"`. The web app, the
    document and the Pi all replay such a layer.
  - **Gesture Studies** draws through the door: the studies and the library's hands, tempos
    and trails come from the door's catalog. The bench shows a study select and that study's
    controls (numbers as sliders, a seed as a number field, choices and library entries as
    selects, booleans as checkboxes). A study is fitted onto the bed as a kept layer is. Keep
    goes through the door's `complete_params`, which pins today's library.
  - **Reopening:** a kept layer of either generator opens in its bench with its recipe or its
    study and values ("Reopened from a kept layer · Keep makes a new layer").
- `native/app/src/main.rs` (+17/−2): `mod bench`; a `bench_ws` field on the scene; the
  command `OpenBench` ("Open in Bench", Cmd+B, in the Layer menu; params `{"bench":
  "territory" | "gesture_studies"}`); and three lines in `body()` that hand the body to the
  bench while one is open.
- `native/app/src/browser.rs` (+5): New Layer > Territory or Gesture Studies opens its bench
  instead of adding a layer with defaults.
- `native/app/tools/check.py` (+133): step **14f** of the document path, with helpers
  (`bench_texts`, `bench_click`, `bench_ready`, `bench_value`, `bench_dial`). See below.

### The layout I chose, and the alternatives

**Chosen:**
- The drawing fills the window left of a 320-point column, with the recent tries in a strip
  under it.
- The column holds, from the top: the bench's name and where it came from, Keep as layer and
  Close, Seed − / Seed + / Surprise / Back, the controls, and the locks (collapsed).
- The title and status bars stay. The status bar reads the drawing, e.g. "seed 22 · 1.5 m
  ink · 38 strokes · 54 ms".

The column sits on the right where the inspector sits, so the window keeps one habit.

**Alternatives for Ian to judge:**
1. Controls as a palette floating over the drawing, near the paper's edge: his "parameters on
   the canvas" pick, with more room for the drawing.
2. Controls on the left and the strip as a vertical column on the right: the drawing taller,
   the tries closer to the controls.
3. A web-like popup over the document instead of taking over the window.
4. A lock icon on each dial's row, as the web bench has. A row of the framework's parameter
   rows holds no extra button; that needs a framework change or a custom row.

The first cut put Keep at the bottom, under 15 lock checkboxes, scrolled out of sight. The
check could not find it either; that is why Keep and Close now sit at the top and the locks
fold away.

**The tool rail:**
- A bench replaces the canvas, and the rail goes with it: the rail's tools (pen, draw, shape,
  knife) edit the document's layers, and a bench is a separate place for trying one
  generator.
- The document's tool and selection are as they were when the bench closes.
- Bench drawings are not editable with the pen tools until kept; once kept they are layers
  like any other.
- The alternative, the rail staying beside the bench, would offer tools that have nothing to
  act on.

### Commands run, with results

| # | Command | Result |
|---|---|---|
| 1 | `cargo build --release` (native/app) | clean (one deprecation warning, fixed) |
| 2 | `check.py` (document path), first run | **FAIL 14f**: "timed out waiting for `Keep as layer`". The button was below the locks, scrolled out of sight. Layout fixed (above) |
| 3 | `check.py`, second run | 22/22 PASS. **But the pictures showed the "drift" drag had moved Band**: a bench slider sits on its label's line, not under it as the check assumed. Not caught by the assertions, which only checked that the drawing changed. Helper fixed, and the check now asserts the named dial's value moved |
| 4 | `check.py`, third run | 14f FAIL: "no value on the line of `Machine share`": a long label puts its slider on the next line. Helper takes both |
| 5 | `check.py`, fourth run | **22 passed, 0 failed** in 72 s |
| 6 | `native/app/bundle.sh` | built `native/app/dist/AxiBridge Native.app` (not opened) |

Step 14f in the last run:
- **Territory:** the bench opens on seed 22. Drift dragged 0.6 → 1 redrew the sheet 10 times
  during the one drag. Surprise drew seed 2696 (877 strokes, 95 ms). Keep was one step, a
  `territory` layer with seed 2696, its strokes and `meander-v10-rust`. Close, then Layer >
  Open in Bench on the kept layer reopened it on seed 2696 with the reopened note. Close,
  then undo: the layer was gone in one step.
- **Gesture Studies:** the bench opened on the first study through Python (Hand Drift,
  361 ms). The study select switched to "Drawing and its measure", whose own controls showed.
  Machine share was dragged 0.3 → 0.31 (that drag moved the slider very little; the kept
  layer has 0.31). Keep was one step: a `gesture_studies` layer pinned to the library
  (`library` and `pins` filled by Python).

The pictures, in `/private/tmp/claude-501/-Users-ianduclos--SecondBrain-02-Areas--Coding-idk-axibridge/911d7ad3-5b37-4e4c-9fc1-177bb789962d/scratchpad/check-3/` (30 to 36), which I looked at:
- 30: the Territory bench open;
- 31: after the drift drag (Drift at 1, the bends moved further, two tries in the strip);
- 32: after Surprise;
- 33: reopened from the kept layer;
- 34: the Gesture Studies bench on Hand Drift;
- 35: on Drawing and its measure, the drawing and its chart side by side, the three selects
  and the sliders as the inspector draws them;
- 36: the document after Keep, the study layer placed on the paper with "made in Python" in
  its inspector.

The drawings look as the web bench draws them.

### Choices made

1. **A bench takes over the body**, not the whole window: the title bar (with the unsaved
   mark) and the status bar stay. Ian's ruling asked for one real bench before generalising;
   both benches share one shell, and only the controls and the drawing call differ.
2. **Keep always makes a new layer**, as on the web, even when reopened from a kept layer.
   Updating the kept layer in place would be one more button; Ian decides.
3. **A Gesture Studies study's list controls** (several hands, toggles) are not shown; the
   study's own value stays. The same holds for modes, "when" dimming, measuring devices and
   the chorus: a voices study keeps as one layer drawing every voice. The web bench is the
   full one.
4. **The strip holds the last 8 distinct drawings.** Back steps through it, so Back and the
   strip are one history, not two.
5. **Gesture Studies draws whenever a control changes**, the newest request winning. A study
   that takes seconds per drawing (Shape atlas, about 43 s with a hand) keeps the bench busy:
   "drawing…" shows over the last drawing, which stays.

### What Ian should try by hand

- Layer > Open in Bench (Cmd+B) with nothing selected, or New Layer > Territory.
- Drag Drift, Band or Chaos slowly. The drawing should follow the dial; a sheet takes 34 to
  110 ms here.
- Surprise a few times. Click a thumbnail in the strip; Back.
- Keep as layer, Close. The layer is in the document. Then Cmd+B on it: it reopens on its
  recipe.
- New Layer > Gesture Studies. Pick "Drawing and its measure", move Machine share or Chart
  rows, Keep. Expect about 0.3 s a drawing for that study; some studies take seconds.
- Judge the layout against the alternatives above.

### Unverified

- The bench with no Python: Territory needs none, and Gesture Studies should say it waits for
  Python. The second is reasoned from the code; no run checked it.
- Typing a value into a bench field, and Escape out of a field being typed (Escape closes the
  bench only when no text is being edited).
- The bundle was built, not opened.
- Engine mode: Keep goes through the same request, but only document mode was run.
