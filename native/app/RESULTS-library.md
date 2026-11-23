# Module library, presets and the gallery: results (branch `native/library`, 2026-11-23)

Document mode only (engine mode keeps the web app's browsers and Gallery). Everything below was built in this
worktree; the main window's layout is untouched: two dialogs, three Layer-menu rows.

## What was built, file by file

**Document crate (`native/document`)**

- `src/library.rs` (new): the module library store, `CONFIG_DIR/module-library/library.json`. Reads Python's
  `LibraryFile` shape strictly (a file it cannot read is never written over), validates every record as Python's
  `Preset` / `Preference` models would (32-hex ids, names 1 to 200 after trimming, tags trimmed and case-folded, at
  most 32 of at most 60 characters, rating 1 to 5 or null, no extra fields), and applies one `Change` at a time:
  create, update (name and/or params), delete, preference (star, tags, rating, `null` clears), record use. Ports
  `portable_params` (unknown keys refused at any depth the schema names, defaults filled in, preset exclusions and
  image-asset fields dropped), `resolve` (defaults, the preset re-sanitized over them, the current image inputs kept:
  `_preserve_asset_leaves`) and Pydantic's int-to-float for `number` fields. Schemas, defaults, exclusions and
  representative params come from the compiled catalog, so presets work without Python. Pydantic-shaped UTC times.
- `src/gallery.rs` (new, a child of `ops` like `pens.rs`): the gallery store, `CONFIG_DIR/gallery/<id>.json`, one
  file per asset: `bounds`, `geometry_type`, Python-shaped records (`GalleryRecord.model_dump_json` field order),
  save (idempotent on the capture id), metadata update (re-read first), delete, a stat-keyed `Index` (newest first,
  tag counts ranked as Python's, generators, unreadable files as warnings), display sampling (`gallery.thumbnail`'s
  rule), `capture(state, pens, layer)` (`Session.gallery_capture`: own transform and effects, before regions and
  occlusion; door effects through the door memo) and the operation `insert_gallery_asset(name, paths)`
  (`Session.insert_gallery_asset`: a baked layer translated so the asset's bounds centre on the guide, one undo step).
- `src/replay.rs`, `src/http.rs`, `src/ops.rs`, `src/lib.rs`: one line each to register the op, its
  `POST /api/gallery/insert` route (document only; the body carries name and paths) and the modules.
- `parity/docops.py`: `insert_gallery_asset` on a Python `Session` and a `gallery-insert` script (two inserts, a
  refused one, undo/redo, a move). Applying a preset needs no new op: it is `regenerate` or `patch_layer`, already
  proved.

**App (`native/app`)**

- `src/library.rs` (new): Layer > Module Library… (Cmd+L). Generators | Effects; search over names, ids,
  descriptions, tags and preset names; Show All / Starred / Tagged; sort Name / Rating / Most used / Least used /
  Recently used; category chips (Procedural, Image, Bench / Line, Shape, Agnostic) from the catalog's
  `library_categories`; rows with an identifier picture, name, starred, rating, use count, preset count. The detail
  pane: a larger picture, Star, description, the preset select (Defaults or a named one), **Add as layer** (generator;
  Defaults is exactly New Layer's choice, a bench generator opens its bench) / **Add to selected** (effect, a new step),
  **Apply to selected** (regenerate the selected layer of that generator; a baked layer asks for a second click) /
  **Apply to step** (the selected layer's first step of that effect), Save as preset… (from the selected layer's
  settings), Update selected, Rename…, Delete (twice), a 1-to-5 Rating (Craft `Rating`) with Clear rating, tags as
  Craft `ChipField` with the six most used offered and Save tags, and the use line. Opening it with a generator layer
  selected shows that generator, scrolled to. Search, filters, sort, selection and the chosen preset survive closing
  the dialog for the window's life. The file is re-read when it changes on disk (0.7 s), so the web app's edits show.
  Usage is recorded as `api.py` records it (`uses_of`: a generator layer made or regenerated, a shape op, an effect
  whose (module, settings) pair is new to the stack; never a preview, undo, browse or refused change), on its own
  thread, after the host answered. Identifier pictures: `python -m axibridge.module_thumbnail_worker` (Python's own
  isolated renderer, which writes nothing but stdout), two at a time, only for rows painted, cached as SVG under
  `CONFIG_DIR/module-library/native-thumbnails/`, each pending one showing "drawing…" (the detail pane counts seconds);
  without Python a row keeps its name and says why. Also the control methods `library.*` / `gallery.*` (`control()`).
- `src/gallery.rs` (new): Layer > Save to Gallery… collects the open bench's drawing (its shown recipe generated
  again at full precision, Rust or the door) or the selected layer (`capture`, off the window's thread, with "Collecting
  … N s" and Cancel while it runs), shows it with size, point count and geometry type, a suggested name, tags (eight
  most used offered) and a note; a failed save keeps what was typed. Layer > Gallery…: search, tag / generator / type
  filters, three tile sizes, newest first, a picture per tile, details (size, type, origin, date), name / tags / note
  edited and saved, Delete (twice), **Add as layer** (one undo step via the new op), **Preview on canvas**: a small
  modal panel in the window's top-left corner while the asset is drawn over the canvas in blue at its insertion place
  and size (opacity, Hide overlay, Back to gallery, Add as layer); display only, no layer, no undo step. The folder is
  re-read every second while the dialog is open.
- One-to-five-line hooks: `main.rs` (two modules, three commands, two `Scene` fields, the Layer-menu rows, the
  `ui.inspect` report), `canvas.rs` (the overlay shapes after the lines, both renderers), `local.rs` (usage noted per
  operation tag and recorded when the host answers), `control.rs` (the `library.` / `gallery.` prefix and the
  `library` field of `ui.inspect`), `bench.rs` (`Bench::shown_recipe`).
- `tools/check.py`: step **14h** (below), plus two check-script fixes found on the way (below).

## How the two apps share the stores (the answer to "without overwriting each other")

- **library.json.** Python's `ModuleLibraryStore` holds nothing in memory: every operation re-reads the file, changes
  one record and replaces the file atomically. The native app does exactly the same from its process (re-read, one
  change, validate, temporary file of its own, fsync, rename). Unlike `pens.json` there is no engine memory to bypass,
  so no route through the engine is needed. Neither app loses the other's earlier change; two changes landing within
  the same few milliseconds can lose one of them (no cross-process lock on either side), never the file.
- **gallery/.** One file per asset, written whole and renamed into place by both apps; Python's listing re-reads by
  size and time. A new asset never collides; a metadata edit re-reads its one file first.
- **Thumbnails.** Python's cache keys hash every Python source file, which this app cannot reproduce, so the native
  pictures have their own cache folder (`native-thumbnails/`) keyed by the module's catalog entry.
- **The door stays stateless.** Nothing here goes through `axibridge/door.py`; no Python file changed.

## Commands run, with results

- `cargo test --release` in `native/document`: 57 passed, 1 failed in the full run
  (`door::tests::interrupt_stops_a_long_request`, door status Down under a machine running ~40 rustc jobs for the
  other worktrees); that test alone then passed. My new tests (library x3, gallery x3) pass. An earlier run failed my
  own `time_is_pydantic_shaped` (a wrong expected string, checked against Python's `datetime`, fixed).
- `native/document/parity/door.py`: 11 of 11 PASS, "door layers identical to Python's" (door-stateless included: the
  config dir byte-identical).
- `native/document/parity/docops.py`: all 20 scripts identical, `gallery-insert` included (8 steps, 1 refused on both
  sides).
- `cargo test --release` in `native/app`: 22 passed (20 before, plus `pictures_read_the_python_svg` and
  `uses_follow_the_web_rules`).
- `cargo build --release` in `native/app`: clean, no warnings (builds took 20 to 47 minutes under the shared load).
- `check.py` (document mode), nine runs while fixing. Failures on the way, each fixed at its cause: Polygon below
  the list's fold (the dialog now opens on the selected layer's generator, scrolled to); Cmd+Z and `edit.undo` are
  disabled while any modal dialog is open (the check undoes after closing); the preview overlay hidden under the
  centred dialog (the preview is now its own small panel in the top-left corner); a preset name typed and Enter'd
  kept the suggested name (Enter now saves on the next pass, after the field committed: a person would have hit it
  too); 14d "SIGTERM wrote no recovery point" twice (a check race, below). **Last run: 24 passed, 0 failed, 0
  skipped in 101 s** (14h: "engine star shown; native star, preset `Check hexagon`, apply (one step, one use,
  undo/redo) all in the engine's /api/module-library; polygon saved to the gallery and listed by the engine, the
  engine's asset shown here; preview 1 lines; added centred on the guide in one step, undone; 4 identifier
  pictures"). One green run after the last change, not several: the machine is shared and each rebuild took 20 to 47
  minutes.

## Check step 14h

Engine-side star shown natively; native star, preset saved from the selected polygon, rating and tags all read back
through the engine's own `/api/module-library`; the polygon changed by an agent, the preset applied from the dialog
as exactly one revision, counted as one use; dialog closed, Cmd+Z / Cmd+Shift+Z one step each; Save to Gallery of
the polygon listed by the engine's `/api/gallery`; an asset saved by the engine shows in the native gallery
(`gallery.list` newest first); Preview on canvas; Add as layer one revision, a baked layer whose resolved drawing is
centred on the guide within 0.01 mm; Cmd+Z removes it; identifier pictures counted. Pictures: `library-dialog`,
`gallery-grid`, `gallery-preview`, `gallery-inserted`.

## Check-script fixes outside 14h

- 14d: the check zeroed the recovery file's time after making the work unkept; the 2 s recovery timer sometimes wrote
  first, and the SIGTERM handler then (rightly) had nothing newer to write. The check now zeroes it before the edit
  and asserts a point of the unkept work exists after the SIGTERM. Not caused by this branch's code (the signal path
  is untouched), but it failed 2 runs in 6 here.
- A failure's screenshot no longer raises when the app is already gone, so the failure's own words are printed.

## Choices made

1. Placement: two dialogs (Module Library…, Gallery… / Save to Gallery…) under the Layer menu, a first placement.
   Alternatives for Ian: a Library tab beside Layers; the preset row inside each inspector row as the web has it; a
   gallery strip along the canvas's foot.
2. The preset row lives in the library's detail pane, acting on the selected layer, not in the inspector (shared
   file, his layout). Save takes the selected layer's settings; Apply needs a layer of that module (effects: its first
   step of that effect).
3. Identifier pictures through Python's own renderer rather than the Rust engine: one path for every module (image
   fixtures included) and exactly the web's pictures; costs about a second or two per module the first time only.
4. Layer capture uses the layer's own transform as Python does (a group's transform is not applied, as in the web).
5. Animation (tween) layers cannot be saved to the gallery yet: their frames exist only inside a resolve. The dialog
   says so.
6. Keys: Cmd+L opens the library. Undo is off while the dialog is open (framework rule for modal dialogs), so an
   Apply is undone after closing it.
7. The preview overlay is drawn as egui lines over the drawing (sampled to 60k points), 1.25 pt wide, in Flexoki
   blue 400; the preview panel sits in the window's top-left corner so the paper's middle stays visible.
8. A name prompt saves on Enter one pass later (after the field commits), so what was typed is what is saved.

## What Ian should try by hand

1. Layer > Module Library… with a generator layer selected: the list should open on it. Star, rate, tag; check the
   web app shows the same (and the other way round, with this dialog open).
2. Save as preset…, change the layer in the inspector, Apply to selected, then Cmd+Z after closing.
3. Effects tab: Add to selected with a preset; Apply to step on a layer that has that effect.
4. A bench open: Layer > Save to Gallery… saves the bench's drawing; a layer selected: saves the layer.
5. Layer > Gallery…: double click a tile or Preview on canvas; judge the corner panel and the blue overlay; Add as
   layer; Cmd+Z.
6. Judge: the dialog sizes, the muted row text, the pictures' look on dark, whether presets belong in the inspector.

## What is left (for a fresh agent)

1. The MCP's native target: `axibridge_mcp/native.py` does not map `/api/module-library*` and `/api/gallery*` yet;
   agents reach both through the control methods `library.list/change/resolve`, `gallery.list/save/update/delete/insert`
   (documented on `library::control`). Mapping them is a few lines in `NativeClient.request` plus `docs/MCP.md`;
   keep `tests/test_mcp_*.py` green.
2. Presets in the bench (the web's preset row in editable working benches): not built; the bench has its own strip.
3. Quick dropdowns narrowed by stars (the web's `quickModules`): New Layer and the inspector's Add effect still list
   everything; star filtering would be one filter in `browser.rs` and `inspector.rs`'s add-effect entries.
4. Rename/Delete live in the detail pane only; no keyboard navigation of the module list (arrow keys) yet.
5. Gallery: no animation-frame capture (`master_t`), no bench capture for Gesture Studies groups (it captures the
   study's drawing as one shape set), no folders or bulk edits (the web defers those too).
6. Picture cache key ignores Python code changes (only the catalog entry): a module whose code changed without its
   schema keeps its old picture until `native-thumbnails/` is cleared.
7. Usage of agent-made changes (control channel `doc.apply`) is not counted; the web counts MCP calls through its API.

## Unverified

- Nothing was tried by hand; all input was synthetic, on a window in the back.
- Two apps writing library.json at the same instant: reasoned, not provoked.
- The pictures of all 60 modules: the check saw 21 drawn and 9 pending; failures per module not surveyed.
