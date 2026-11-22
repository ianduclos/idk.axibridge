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
