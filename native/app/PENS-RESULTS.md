# Pens in the native app: results (2026-11-22, branch `native/pens`)

Built in document mode: a Pens editor over the machine library, pens on layers, the shared `pens.json` written
without the two apps overwriting each other, and pen registration in the Plot dialog's pass list. Nothing here moves
the machine. Not yet tried by hand.

## What was built, file by file

New files:

- **`native/document/src/pens.rs`**, a child module of `ops`, reached as `axibridge_document::pens`:
  - `Document::assign_pen(ids, pen)`: one pen (or none) on several layers, **one undo step**. The pen must be in the
    library or already in `pens_used`, and a library pen is copied into `pens_used` (`_snapshot_pen`). Exposed as the
    replay op `assign_pen` (`doc.apply`, agents too) and as `POST /api/layers/pen {ids, pen_id}` in `http.rs`. The
    engine has **no such route**, so in engine mode the picker still sets the lead layer only.
  - `Document::set_library(pens)`: swaps the library the document resolves and plots with. Pens it already carries
    in `pens_used` take the library's values, **outside undo**, as the engine's `POST /api/pens` does for its open
    project. A pen gone from the library stays in `pens_used`.
  - `write_change(path, Upsert|Delete)`: re-reads `pens.json`, changes that one pen, writes a temporary file
    beside it (fsync), and renames it over the original. It refuses to write over a file it cannot parse, and refuses
    a pen out of bounds or with a colour that is not `#rrggbb`.
  - `nib_offset`, bounds and helpers. 7 unit tests.
- **`native/app/src/pens.rs`**:
  - `Library`: the file's pens, checked for a changed size or modification time every 0.5 s, and writes on a thread.
  - `store()`: the write path (next section).
  - The **Pens dialog** (File > Pens…): the pens with swatch, name and `line · barrel · opacity · down · up`, plus
    New pen, Duplicate and Delete (the second click confirms). Fields with the `stores.py` bounds:
    - Name.
    - Colour: the framework's colour well plus a hex field.
    - Line width, 0.03 to 10 mm.
    - Opacity slider, 0.05 to 1.
    - Barrel diameter, 1 to 30 mm.
    - Pen-down and pen-up heights, each an optional 0 to 100 behind a checkbox.

    A typed value is stored when it commits; a drag is stored when the pointer is released.
  - `Scene::pen_to_selection`: the multi-layer pick.
  - Registration helpers for the Plot dialog.
  - 5 unit tests, including a fake engine that behaves like `PenLibrary`.

Small edits to shared files:

- **`document/src`**:
  - `host.rs`: `Command::SetPens` and `Remote::set_pens`. The host answers with `Changed("pens")` and re-resolves,
    because line widths shape occlusion.
  - `ops.rs`, `lib.rs`: the module.
  - `replay.rs`, `http.rs`: the op.
- **`app/src`**:
  - `main.rs`: the `Pens…` command in the File menu after Plot…, the `library` field, the tick and the dialog.
  - `edits.rs`: three lines that hand a pen pick to `pen_to_selection`.
  - `canvas.rs`: `PAPER`, and `inked()` for opacity.
  - `server.rs`, `local.rs`: `opacity` on a resolved layer; a `pens` change refreshes the pickers.
  - `control.rs`: `ui.inspect.pens` (library, file, last write, editor), and `opacity` in `doc.resolved`.
  - `plotting.rs`: calibration and per-pass barrel and offset in the estimate, the dialog and its report.
- `tools/check.py`: step **14g**.
- Docs: `native/README.md`, `native/DOCUMENT.md` B1 and `native/BACKLOG.md` item 7.
- Not touched: `bench.rs`, `pen.rs`, `inspector.rs`, anything under `axibridge/` or `axibridge_mcp/`.

## Where the library lives, and how the two apps don't overwrite each other

`CONFIG_DIR/pens.json` is the single library. The Python engine reads it once at start, keeps it in memory, and
rewrites the whole file on every change, so a file write made beside a running engine is lost at the engine's next
pen edit. The fake-engine test shows exactly that. The native app therefore writes one way or the other:

1. **An engine answers on the app's port** (the port the Plot dialog uses):
   1. The app first compares that engine's `GET /api/pens` with the file. If they differ, it refuses and writes
      nothing. This is what stops a run with an isolated config from writing into the real library of an engine on
      2942.
   2. It then sends `POST /api/pens` or `DELETE /api/pens/{id}`.
   3. It reads the file back to confirm the change landed.
2. **No engine answers**: `write_change`, the atomic re-read-and-replace. An engine started later reads the file at
   start.
3. **Either way**, a change to the file on disk is re-read and handed to the open document (`SetPens`). The canvas,
   the picker and `pens_used` follow, so edits made in the web app's Pens tab arrive within half a second.

A document opens and draws on a machine whose library lacks its pens: it uses its own copies in `pens_used`. Step
14g covers this.

Residual risk: an engine on another port that shares this config folder is not seen. A direct write then lands beside
its memory and is dropped at its next pen change (the window would show the pen disappear). The web app has the same
limit with two engines.

## Commands run, with real results

- `cargo test` in `native/document`: **51 passed** (lib, including 7 pens tests, one of them through the document
  host); `versions_property` 1 passed, 1 ignored.
- `cargo test` in `native/app`: **20 passed** (including 5 pens tests).
- `cargo build --release` in `native/app`: green.
- `python3 native/app/tools/check.py` (document mode, background window, isolated config and projects folder,
  temporary ports, simulator):
  - **23 passed, 0 failed**, three runs in a row (81 s, 81 s, 80 s).
  - An earlier run failed at 14g: the editor waited for the text focus to clear, which never happens after Enter in a
    dialog. Fixed, since typed values reach the fields only on commit.
  - `--engine` and `--deep` were not run.
- Step 14g asserts:
  1. New pen goes through the check's engine, and the engine and `pens.json` agree.
  2. Name, `#c02050` and 1.2 mm are typed in the dialog and each one is stored.
  3. Two layers are selected and the pen is picked in the inspector: **one undo step**.
  4. `pens_used`, `doc.resolved` (colour, width, opacity) and the **canvas picture's pixels**: distance 0 from
     `#c02050` on the curve, and more than 60 before the pick.
  5. Undo removes the pen from both layers in one step; redo brings it back.
  6. `doc.plot_request` carries the pen on both layers and in `pens_used`.
  7. Holder calibration is set to (0.02, -0.01) on the check's engine. The Plot dialog says "Pen registration: on"
     and lists the pen's pass as "barrel 10 mm, shifted -0.20, +0.10 mm". The machine stays idle; Start is never
     clicked.
  8. An outside `POST /api/pens` (opacity 0.5, as the web app would do) is re-read into the document and the canvas.
  9. The pen is deleted in the dialog (two clicks): it is gone from the engine and the file, and the document still
     draws it.
  10. Saved, quit, reopened on a library without the pen: the document draws the half-opaque tint (pixels checked) and
      the picker names the pen.
- Pictures looked at (from a kept run): `pens-editor`, `pens-on-two-layers`, `pens-plot-registration` and
  `pens-reopened-without-library-pen` all show what the assertions claim.

## Choices made

1. **Where the editor lives: a dialog from File > Pens…** (first placement, for Ian to judge). Alternatives:
   - a tab beside Layers and Inspector in the dock;
   - a section of the Plot dialog or a future plot workspace, where pens are swapped;
   - a row menu on the inspector's pen picker ("Edit pens…").
2. **Opacity is drawn as a tint toward the paper**, not as transparency. The GPU line renderer draws segment by
   segment, and a translucent colour would darken every joint. As a result, overlapping lines don't darken each other
   the way the web app's ink view does. The Layers panel swatch shows the tint; the inspector's readout shows the
   pure ink.
3. **Pen edits are not undoable.** They are machine settings, as in the web app. Assigning pens is undoable.
4. **A library edit refreshes the document's `pens_used` copy outside undo**, mirroring `upsert_pen`. A document that
   uses an edited pen therefore becomes unsaved (dirty).
5. **Several layers take a pen only in document mode.** The inspector's pick goes to every selected layer (not to
   layers inside selected groups). Engine mode keeps setting the lead layer only, because there is no engine route
   for this.
6. **Delete confirms with a second click** rather than a dialog over the dialog.
7. **An engine with a different library is refused, not worked around.**
8. The Pens command is document-mode only, like Plot.

## What Ian should try by hand

1. File > Pens…: New pen, then rename it.
2. Pick a colour with the well's popover (dragging in the picker stores once, on release) and type a hex.
3. Scrub the line width and drag the opacity slider; watch the canvas.
4. Toggle the pen-down and pen-up checkboxes.
5. Select three layers and pick the pen; ⌘Z once.
6. With the web app open on the same engine, edit a pen in its Pens tab and watch the native canvas follow. Then edit
   in the native dialog and reload the web app: the web app has no pen event, so it shows the change only after it
   refreshes its state.
7. Plot…: with calibration on in the web app's settings, read the pass list.
8. Judge the dialog's placement and density.

## Unverified, and what the engine's routes lack

- **Not tried by hand.** The colour popover, slider drags, Tab between fields and the wheel over number fields are
  unexercised. A wheel run over a number field may write once per notch.
- **No direct-file path in check.py**, because the check's engine is always up. That path is covered by the unit tests
  (atomic write, re-read merge, watcher). It was not exercised against a real Python engine starting afterwards.
- **The engine's pen routes lack:**
  - **an event:** `POST`/`DELETE /api/pens` emit no SSE, so the web app doesn't see the native app's edits until it
    refreshes;
  - **a revision or If-Match:** two clients editing the same pen means the last write wins;
  - **a route to set one pen on several layers in one step;**
  - **a 404 on deleting an unknown id;**
  - **a way to tell which config folder an engine uses.** The library comparison stands in for it.
- **Holder calibration wizard: not built, because it plots.** A native wizard would need:
  1. A way to plot the registration mark under the document's motion parameters.
     `POST /api/calibration/holder/mark` uses the session project's parameters, not the native document's; the
     simplest route is a `/api/plot/document` handover with a single registration-mark layer, which keeps the bed
     check and the `_MOTION` guard.
  2. The pen swap between the two marks, as the guided pass queue already does.
  3. A form for the two calipered barrel diameters and the measured displacement.
  4. `POST /api/calibration/holder/compute`, which does not move anything and writes `settings.json` through the
     engine.
  5. A refusal when the diameters differ by less than 0.5 mm, as `compute_holder_vector` refuses.

  The dialog's registration line is where its result would show.
