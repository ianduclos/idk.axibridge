# Images in the native app (branch `native/images`, 2026-11-23)

Everything image-driven, in order of everyday importance: the document's images (list, add one or several, replace,
rename, delete, what uses each), frame sequences (several images or one video, through the Python door, as the web
app makes them), clip-backed layers following the master timeline (Rust generators and, new, generators only Python
has), colour separation (one image into N plates, one undo step), and the image generators only Python has, run end to
end through the door. **Not built:** the Linedraw bench as an instrument (see "What is left").

## What was built, file by file

### `native/document` (the document crate)

- `src/asset_ops.rs` (new, a child module of `ops`): the asset table's operations, each in `replay::apply`'s
  vocabulary (`doc.apply`, `axdoc replay`):
  - `assets`: `asset_store.info()` plus bytes, the layers and effect steps that name each entry (`used_by`), and
    `in_history` (only an undo step names it). Sequences are one entry (`walk#`).
  - `put_assets {paths}`: `POST /api/assets` per file (named by `safe_asset_name`, probed as an image before anything
    is stored); a name that exists is replaced and its generator layers are drawn again (one undo step).
  - `replace_asset {name, path}`: new pixels under the same name; every generator layer whose source reads it is drawn
    again, one undo step (Python leaves them until each is regenerated: a deliberate difference, see choices).
  - `rename_asset {name, to}`: a still or a whole sequence (`old#` to `new#`); every layer and effect step that names
    it follows, one undo step; the old name's bytes stay while an undo step names them.
  - `delete_asset {name}`: refused while a layer uses it (the refusal names the layers).
  - `remove_unused_assets`: `DELETE /api/assets` without force (a used sequence is kept whole).
  - `import_sequence {paths, frames?, start?, every?}`: `POST /api/assets/sequence`; the frames are made by the door
    (`frames` command below), stored as `<stem>#NNNN.jpg`, a re-import replaces the sequence whole and redraws its
    layers. With `encoded: true, stem` it stores frames already made (the dialog makes them on its own thread so its
    Cancel can stop Python).
  - `separate {module, params, plates | mode, misregistration_mm, seed}`: below.
  - `touches_store(op)`: the host waits for a running resolve before these change the process-wide store (risk H4).
  - `door_files(params)`: the images a params object names, as files for the worker (used by the bench).
- `src/separation.rs` (new, a child of `ops`): `Session.add_separation_stack` ported line for line: one seed rolled
  for the whole stack, each plate's params merged over the base (keys filtered to a plate generator's own fields),
  everything generated before anything changes, plates of generators only Python has through the door (keep, no
  roll: Python's placement), `_misregister` with Python's string-seeded `random.Random` (a SHA-512 written here, the
  engine's `PyRandom`), names `"{label} · {plate}"`, pens snapshotted. `mode_plates` holds the web app's
  `SEPARATION_MODES` and `TONE_BANDS`. The route's bounds (1 to 8 plates, names 1 to 40 characters, slop 0 to 3 mm,
  seed 0 to 9999) are checked too.
- `src/door_clip.rs` (new, a child of `resolve`): clip-follow for generators only Python has (fast marching, lineart,
  Linedraw v3 on a `clip#`): before the engine sees the project, each such layer is generated through the door at
  `master_t + frame_offset` (memoised by generator, params, shift and the store's version), its geometry replaced for
  that resolve and its `frame_follow` cleared in the engine's copy. Before this the engine refused every timeline
  position of a document holding one ("clip-follow:fast_marching_contours").
- Small edits: `ops.rs` (two `#[path]` module lines), `replay.rs` (one hook), `host.rs` (`wait_idle_for` and its two
  calls), `http.rs` (routes `POST /api/layers/separate`, `GET/DELETE /api/assets`, `DELETE /api/assets/{name}`,
  `POST /api/assets/rename`), `door.rs` (`frames`), `resolve.rs` (three lines).
- `parity/docops.py`: a fixture `images` (a colourful 48 × 32 PNG and a three-frame JPEG sequence, saved by
  `project_io.save_project`), a script `separate` (18 steps), `py_apply` for `separate`, and the pinned `random`
  namespace now carries `Random` (Python's `_misregister` needs it; it is string-seeded, not pinned).

### `axibridge/` (Python, additive only)

- `axibridge/door.py`: a `frames` command: `{paths, frames, start, every}` -> the frames' JPEG bytes, made by the
  sequence route's own helpers (`_extract_video_frames`, `_select_indices`, `_reencode_jpeg`, imported lazily from
  `api.py`), so a native import stores exactly the bytes the web app would. Reads files, stores nothing. Why: video
  decoding is imageio + ffmpeg, and the frames must be Pillow's JPEGs for the same drawing in both apps.

### `native/app`

- `src/assets.rs` (new): File > Images… (described in its header). Placement: a dialog (first placement);
  alternatives: an Images tab beside Layers, or a thumbnail strip along the canvas's foot.
- `src/main.rs`: the command (`axibridge.assets`, File > Images…), its state, its `show`, its `ui.inspect` report
  (`assets`). Seven one-line edits.
- `src/bench_engine.rs`: a bench's try of a door generator now sends the images its params name (RESULTS-benches item
  6: image generators in the generic bench had no image).
- `tools/check_images.py` (new) and `tools/check.py` (`step_images`, its `DOCUMENT_STEPS` line `14q`, and
  `AXIBRIDGE_ASSET_FILES_ANSWER_FILE` in the app's environment).

## Commands run, with results

All from this worktree, `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config and projects folders (check.py's
own), temporary ports, simulator only.

| # | Command | Result |
|---|---|---|
| 1 | `cargo test --release` (native/document), first run | 67 passed, 1 failed: my SHA-512 test compared the wrong slice (the misregistration test, which matches Python, passed). Fixed the test |
| 2 | `parity/docops.py separate`, first run | FAIL: Python refused, `'types.SimpleNamespace' object has no attribute 'Random'` (the harness pins `session.random`; `_misregister` needs `Random`). Fixed in the harness |
| 3 | `parity/docops.py separate` | PASS, 15 steps, then 18 with the door clip layer (3 refused on both sides): separation (Rust plates, a `dots` plate, a `lineart_hatch` plate through the door, misregistration, tone bands, undo/redo) and a `linescan` and a `fast_marching_contours` layer on `clip#` at master_t 0, 0.5, 1 and with a frame offset, bit for bit |
| 4 | `cargo build --release` (native/app), first | 2 errors (a function added while it compiled; a `Text` of a `&String`). Fixed |
| 5 | step 14q alone (a scratch runner of check.py's setup) | 6 runs to green: the report sits under `canvas.tool` not at the top; the check read the list before the panel's answer started the job; Edit > Undo is disabled while the modal dialog is open (the check now closes it first); Linedraw v3 is refused by Python in an isolated config ("Linedraw models are not configured"); my own expectation after Remove Unused; Escape did not close the dialog after a reopen (the check clicks Close) |
| 6 | `check.py --shots …` (document mode, whole path) | **29 passed, 0 failed** in 140 s, 14q included |
| 7 | `parity/docops.py` (all scripts) | all scripts identical |
| 8 | `parity/door.py` | door layers identical to Python's; memo-reopen, memo-after-cleanup, no-memo-no-python PASS |
| 9 | `cargo test --release` native/document; native/app | 68 passed; 27 passed |
| 10 | `pytest tests/test_mcp_*.py` | 127 passed |

Pictures looked at (check run 6): `71-images-added` (two thumbnails, sizes, "not used"), `73-images-separate-dialog`,
`74-images-separated-canvas` (the four halftone plates overlapping on the paper, all in ink black: the check gives no
pens), `76-images-door-generators` (Lineart hatch and Fast marching rows in the Layers panel), `77-images-reopened`.

## Choices made

1. **Replace redraws.** Replacing an image (or adding/importing one over an existing name) draws its generator layers
   again, one undo step. Python keeps their old drawing until each is regenerated by hand; a person replacing an image
   expects the drawing to follow. Undo takes the drawings back; the pixels stay replaced (assets are outside history).
2. **Rename keeps the old name while undo needs it**, so an undo of the rename still draws. It then shows as "only an
   undo step uses it", and Remove Unused drops it. Python has no rename.
3. **Delete refuses a used image** (Python's `force` is not offered). Remove Unused is Python's default clear.
4. **Frames through the door**, never re-encoded in Rust: the same JPEG bytes as the web app (the engine decodes
   libjpeg-turbo's pixels; a different encoder would draw differently).
5. **Separate sends seed 0 and the image only** (`{"image": name}` over the generator's defaults); the web app sends
   its whole generator form. The plate set, per-plate pen and generator, and misregistration are as the web app's.
6. **Cancel** exists for frame imports (it stops Python). A separation through door plates shows its time but has no
   Cancel (it runs on the document host, whose door request has no interrupt handle).
7. Fonts are not handled by the Images dialog (Add takes PNG and JPEG; `POST /api/assets/font` is not ported).

## What Ian should try by hand

1. File > Images…, Add Images… with two photos at once; the thumbnails and sizes.
2. Select one, Separate (CMYK, a pen per plate, a little misregistration): four layers, one Cmd+Z.
3. Import Frames… with a short video; add a Linescan on it (New Layer, Image = the sequence) and scrub the timeline.
4. Rename the image; the layers keep drawing. Replace… it with another photo; the plates redraw; Cmd+Z.
5. Add a Fast marching layer on the sequence and scrub: slow (Python per frame), but it follows.

## What is left (precise, in everyday order)

1. **The Linedraw bench as an instrument** (not started; RESULTS-benches item 4). Reference `docs/LINEDRAW.md`,
   `static/js/linedraw_bench.js`, `linedraw_regions.js`, `linedraw_detail_regions.js`. Needs: a door command for the
   analysis jobs (`/api/linedraw/jobs` in `api.py`; stateless, returns the analysis JSON), an instrument
   `bench_linedraw.rs` like `bench_magnetic.rs` (image picker from `scene.catalog.assets`, Analyse with elapsed time
   and Cancel via `door::interrupt` on the helper thread, the face regions drawn over the image and editable, styles,
   an "automatic redraw" toggle). Linedraw v3 also needs its models configured on the machine
   (`tools/setup_linedraw.py`); the check sees Python's refusal in its isolated config.
2. **Pens in the check's separation**: the check's plates have no pens (the isolated library is empty); a plate with a
   pen is covered by the parity script only (`p-yellow`, unknown there too, so not snapshotted). Make a pen in the step
   (`doc.request POST /api/pens` or the Pens editor) and pick it in a plate's Pen select.
3. **Fonts**: `POST /api/assets/font` (TTF/OTF/TTC for `text_fill`) is not ported; the dialog lists a font as "not an
   image".
4. **The Separate row is only in the Images dialog**; the web app also shows it under the generator form. A second
   placement (the inspector of an image-generator layer) is Ian's call.
5. **Cancel for a separation through door plates** (runs on the document host; would need the plates generated on a
   helper thread first, as the frames are).
6. **Separate's params**: only `{"image": name}` over the generator's defaults; a way to set the base generator's
   params (blur, contrast, black generation) before separating, as the web form does.
7. Engine mode (`--engine`): the Images dialog says it needs document mode; the old single-image upload is unchanged.
8. MCP: the new routes (`POST /api/layers/separate`, `GET/DELETE /api/assets`, `DELETE /api/assets/{name}`,
   `POST /api/assets/rename`) reach the native target through `call_api`; `docs/MCP.md` does not list them, and asset
   upload by an agent is `doc.apply put_assets {paths}` (control channel only).
9. The sheets frame cache's key does not include assets (RESULTS-sheets item 6): a replaced image keeps old frames
   in a sheet until another edit.

## Unverified

- Everything by hand: all input in the check is synthetic; the file panels are answered by
  `AXIBRIDGE_ASSET_FILES_ANSWER_FILE`, so the macOS multi-select panel itself was never shown.
- A long video (only an 8-frame synthetic mp4) and the 240-frame cap; Cancel of a frame import (written, not driven).
- Scrubbing a door clip layer in the window (proved by the parity script at three positions, not by the bar): each
  new position is a Python generation (about a second); the memo holds 512 positions.
- Thumbnails of large photos (decoded by the engine on the UI thread, once per image and size).
- Rename of a sequence (written and unit-free; the check renames a still).
- The bundle (`bundle.sh`) was not rebuilt.
