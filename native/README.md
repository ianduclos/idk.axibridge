# native/ — the Rust frontend

A native window for AxiBridge, developed beside the web app, not in place of it. The web app is
the checkpoint (tag `web-v0.2.0`); the Python engine stays the single resolve path and this code
only draws and edits through its HTTP API. Why, and what was measured first:
`docs/research/native-frontend-survey-2026-11-19.md`.

- `app/` is the app. `spikes/` holds the two throwaway experiments that came before it; the UI
  spike there builds against a checkout that no longer exists and is kept as a record only.

## Build and run

Needs Rust 1.95 or newer. Homebrew's `rustc` is older; the keg-only `rustup` has a current one:

```bash
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
native/app/bundle.sh          # builds native/app/dist/AxiBridge Native.app
open "native/app/dist/AxiBridge Native.app"
```

The first build fetches and compiles the Craft libraries (several minutes). The release profile is
the engine's (`lto = "fat"`, one codegen unit): a full build takes about ten minutes.

## Document mode and engine mode

Since stage 1 of `DOCUMENT.md` the window holds the open project itself by default (document
mode, crate `native/document`); since stage 2 it keeps it in a file of its own, a `NAME.axibridge`
package (`DOCUMENT.md` section D). The window starts on a new document and `--open NAME` opens
`<projects folder>/NAME.axibridge`, else the old project folder `NAME` (or a path).

- **Old project folders** open as a new untitled document named after the folder, with the
  folder's stored undo history attached once the drawing shows; the folder is never written.
  The first Save asks for a name, proposing the folder's, and writes `NAME.axibridge` beside it.
  A folder the Rust engine cannot resolve (today `sentinel` and `flat`) opens in engine mode
  instead, with the reason in the status bar.
- **File menu:** New, Open… (the projects folder's documents and old folders, and "Other
  location…" for the macOS panel), Open Other Location…, Open Recent (`CONFIG_DIR/recent.json`),
  Save, Save As (into the projects folder; replacing an existing document is asked first).
  Replacing unkept work asks Save, Continue with recovery, Discard or Cancel, as the web app
  does. The title bar shows the document's name, the unsaved mark and "(read-only)" when another
  app has the package open.
- **Recovery:** while there is unkept work a recovery point is written every 30 s
  (`AXIBRIDGE_RECOVERY_SECONDS` overrides, for the check), on close, and on SIGTERM, SIGINT or
  SIGHUP. It goes into the document's package (`recovery.json`, `document.json` untouched), or,
  for a document never saved, into `CONFIG_DIR/untitled/`. Opening a package with a newer
  recovery point offers Restore, Discard or Keep for later; at start the never-saved documents
  are offered the same way.
- **Opened drawing:** a package shows its stored drawing at once. If today's exact resolve
  draws some layers differently (a module changed since), those layers keep their saved drawing
  and the status bar says so until they are edited or View > Update Drawing is chosen.

- **Plot (File > Plot…, document mode; stage 5 of `DOCUMENT.md`):** a plain dialog over the Python engine the window
  attaches to on its port (2942 unless `--port`), or starts as engine mode would. It shows the machine (backend,
  connected, job), the estimate of the document's exact drawing from `/api/plan/document` with its warnings, and the
  pass list, one per pen in pass order. Nothing moves until Start is clicked in the dialog; a drawing with several
  pens runs as a guided queue (each pass, then the pen swap, then another click). Pause, Resume and Stop follow the
  engine's event stream; refusals show as the engine words them. The dialog does not connect the machine (the web
  app's Machine panel does) and does not close while a job runs. `doc.plot_request` and `doc.plan` show the request
  and its estimate to a script; no control method starts motion. Report: `app/PLOT-RESULTS.md`.

- **Pens (File > Pens…, document mode):** a dialog over the machine pen library (`CONFIG_DIR/pens.json`, shared
  with the web app): the pens with colour and line width, New, Duplicate, Delete (twice), every field of `Pen` with
  its bounds. A change goes through the engine's `POST/DELETE /api/pens` when an engine answers on the app's port
  (refused when that engine's library is not this file), else into the file by an atomic re-read-and-replace; the
  app re-reads the file when it changes on disk, so the web app's edits reach the open document. Layers: the
  inspector's pen picker (swatches), several selected layers take a pen in one undo step, the canvas draws each layer
  in its pen's colour, line width and opacity (as a tint toward the paper). The Plot dialog shows whether holder
  calibration is on and each pass's shift. Report: `app/PENS-RESULTS.md`.

- **Finishes (Layer > Finishes…, document mode):** a surface of Matter's on the closed shapes of the selected layers, in
  a bench of its own: Grown in, Mould (its starting spots are handles on the drawing) or Worn surface (dragged about under
  the shapes), each with its starting points, a few dials and three or four inks (the preset's or a library pen), drawn
  live by the engine's `finish` module. Keep makes a group of one layer per ink and hides the shapes, one undo step; opened again it
  takes the shapes as they are now, and Update group swaps the members in place. Native only: the web app gets such
  layers baked. Report: `app/RESULTS-finishes.md`.

`--engine` (or `--url`) is the old way: the window edits the Python engine's project over
HTTP, as described below. Agents reach a document-mode window through the control channel's
`doc.*` methods (`src/control.rs`, including `doc.save`, `doc.save_as`, `doc.open`, `doc.new`
and `doc.file`) and the MCP's `native` target (`docs/MCP.md`). A double-clicked `.axibridge`
in Finder does not reach the window yet (`DOCUMENT.md` risk H5); File > Open is the way in.

## How it finds the engine

The same contract as `launch/axibridge_app.py`: if a server is already listening on port 2942 the
window attaches to it and leaves it running on close; otherwise it starts
`.venv/bin/python -m axibridge` from this checkout, bound to 127.0.0.1, and stops it on close. It
will not stop an engine it started while a plot is running. Both apps can be open on the same
engine: the window follows the engine's `project` events (live sync) and reads the project again
when another client changed it, once nothing here is mid-gesture; its own requests carry its name
(`X-Axb-Client`), so they cause no second read.

An engine the window started also goes when the window goes some other way: SIGTERM, SIGINT and SIGHUP checkpoint
it for recovery and stop it (`engine::stop_on_signals`), and it watches a pipe from the window on its stdin, so even
a SIGKILL of the window closes the pipe and the engine stops itself with SIGTERM, after any running plot has ended
(`engine::GUARD`: the pinned interpreter runs `axibridge` as `__main__` behind that watch, with the same `--host` and
`--port`). An engine the window only attached to is never stopped.

For development, never test against port 2942:

```bash
AXIBRIDGE_CONFIG_DIR=$(mktemp -d) native/app/target/release/axibridge-native --port 29873
```

`--url` attaches to a given server without ever starting one. `--screenshot FILE` and
`--close-after N` let a script check the window without a person at the screen.

## Driving the app from a script

`--control-port N` opens the framework's control channel (`craft::automation`) on 127.0.0.1:N, so
a script can click, drag, type and take pictures while the window runs. Without the flag nothing
listens. `app/tools/ctl.py` (Python 3, no dependencies) sends one command and prints the reply:

```bash
native/app/target/release/axibridge-native --port 29873 --open angels \
    --control-port 29874 --control-token-file /tmp/axi-token &
ctl() { python3 native/app/tools/ctl.py --port 29874 --token-file /tmp/axi-token "$@"; }
ctl screenshot /tmp/before.png        # the window as a PNG
ctl click 1206 196                    # a layer row
ctl drag 1176 585 1260 585            # a slider: press, move in steps, release
ctl key Z --command                   # a key by name, with modifiers
ctl type 123                          # text into the focused field
ctl wheel 600 400 0 -80 --command     # scroll (dx, dy) with the pointer there
ctl call ui.move '{"x": 1161, "y": 124, "rest": 1.5}'   # any method, raw JSON params
ctl inspect                           # painted texts with rects, selection, project, status
ctl command edit.undo                 # a command by id, as the native menu fires it
ctl command axibridge.open '{"name": "angels"}'
ctl methods                           # what the app serves
ctl quit                              # the window's own close path
```

- **Find things, don't hard-code them.** `ui.inspect` returns every text the last finished pass
  painted, `{text, x, y, w, h, layer}` in points, plus `selected` (layer ids), `project`,
  `status` (the status bar), `pending` (engine requests in flight) and `window`. `canvas` holds the canvas's view
  (`view.affine`, millimetres of the machine frame to screen points, `x' = a x + c y + e`, `y' = b x + d y + f`; a
  portrait project shows a quarter turn there), the selection box's corners in millimetres (`box`), the layer under
  the pointer (`hover`), whether a drag is being shown (`moving`) and the last hit test's time (`hit_us`);
  `pass_ms` and `frame_ms` are the last pass's CPU time and the time between frames; `frames` the last 240 frames
  as `[between frames, eframe's CPU time of the frame, the app's pass]` in ms; `workbench` the bench while one is open
  (`kind`, `waiting` with `elapsed` seconds and the `drawing` it waits for, `study`, `tries`, `current`, `drawn`,
  `devices`, `keeps_group`, `error`); `canvas.lines` whether the GPU line
  renderer is on, the drawing's vertices and the bytes its GPU buffers hold. `app.bench {motion, frames, zoom?,
  center?}` makes the canvas pan in a circle (`pan`), zoom to four times and back (`zoom`) or hold a view (`still`)
  by itself for `frames` frames, from a given zoom (the canvas's `view.zoom`) and centre (mm) when named; its frames
  come back in `ui.inspect`'s `bench`. A point of the drawing is found
  on screen from the engine's resolved geometry through `view.affine`. It describes the
  pass before the request, so poll it until what you wait for shows and `pending` is 0. A row is
  found by its name; a control by its label (a slider sits on the line under its label, a number
  field on the label's own line).
- **Pen tools** (`app/src/pen.rs`, `app/PEN-RESULTS.md`): the rail at the canvas's start and the Tools menu;
  V Select, P Pen, N Draw; Repeat keeps the Pen after a path. `ui.inspect`'s `canvas.tool` reports the tool, Repeat,
  the draft's anchors, the selected pen layer's subpaths on the bed and whether an anchor edit is live. Edits of a pen
  layer's anchors take ⌘ (Direct Selection) or ⌥ (Convert Point), Craft's and Photoshop's table.
- **Menu commands.** The File and Edit menus live in the macOS menu bar, which synthetic input
  cannot click. `app.command {"id", "params"?}` fires a command exactly as a menu row does:
  `edit.undo`, `edit.redo`, `edit.delete`, `axibridge.reload`, `axibridge.open` with `{"name": …}`,
  `axibridge.new`, `axibridge.open_dialog`, `axibridge.save`, `axibridge.save_as`,
  `axibridge.new_layer`, `axibridge.duplicate`, `axibridge.delete_layer`, `axibridge.rename`,
  `axibridge.group`, `axibridge.ungroup` (ids are the variant names in snake case). An unknown id,
  or a command that is disabled, is an error reply.
- **The scripted check** is `app/tools/check.py [--shots DIR] [--keep] [--deep] [--front]`: it
  starts the release binary on free ports with an isolated config and projects folder, builds its
  own project through the engine, walks one continuous path (open, select, slider drag as one
  undo step, undo and redo, typed value then Cmd+Z, the inspector's rows opening one at a time, a
  layer property, effects added, switched, moved and removed, a generator param, rows following
  the selected layer, eye and reload, layer operations (New Layer browser, rename, row menu,
  multi-selection duplicate and delete, drag, groups, an engine refusal, footer drop and Delete), canvas selection
  and a drag stored as one change in landscape and portrait, undone,
  file basics and live sync (in document mode: an agent's edit, the MCP's `native` target, the
  window's operations replayed on the engine and compared, then the document's file path: Save As
  of the imported folder, dirty by content, quit and start again on the document, compared with
  what was saved, undo past the reopen, a recovery point by the timer and kill -9, the offer and
  Restore, a SIGTERM and Discard; in engine mode: Save, Save As, the unkept-work question, Open),
  open a second project, quit; about 30 s), takes its pictures and stops everything it started. `--deep` runs the older scenario per feature instead
  (about 30 s). Look at the pictures, not only at the PASS lines.
- **The window stays in the back.** The check starts the app with `--background` (the window
  opens below every other window) and gives the keys back to the app that was in front. Input,
  `ui.inspect` and pictures all work on a covered window, because the app keeps painting while a
  script waits on it (`RequestPaintWhileHidden`); a minimised window takes input but the
  framework refuses its picture. The window never holds the keys, so typing and clicking
  elsewhere does not cancel its input; an input the framework still withdraws is sent once
  more. `--front` is the old behaviour. `ctl.py call app.window '{"state": "front"}'` (or
  `back`, `minimized`, `normal`) moves the window by hand.
- **Footer buttons** are icons without text: the check finds them at fixed steps from the window's
  end edge on the line above the Inspector's heading (Delete 20, New Layer 48, New Group 76 points).
- **Enter in dialogs.** Enter does not reach a dialog's buttons from its text field in this app, nor
  commit the Layers panel's in-place rename field (Tab, Escape and a click away do not either); the
  dialogs read Enter themselves, and renaming goes through a name prompt.
- **Typing into a number field:** one click enters edit with the text selected; type, then
  Enter or Tab commits. A second click on a field already in edit leaves edit, so a double click
  followed by typing changes nothing.
- **Focus and the wheel.** The framework gives a focused number field or select the wheel wherever
  the pointer is, and Edit › Undo goes to a focused text field first. The inspector lets go of the
  focus when a value is committed with Enter, and when the pointer is off the focused control
  while nothing is being typed (focus that came by Tab stays).
- **File dialogs.** `AXIBRIDGE_OPEN_FILE_ANSWER=PATH` answers every upload panel with `PATH`
  instead of showing it (a native panel takes no synthetic input); the check uploads through it.
  `AXIBRIDGE_OPEN_DOCUMENT_ANSWER=PATH` does the same for File > Open Other Location….

- **Points, not pixels.** Positions are egui points: the window is 1440 × 900 of them by default,
  while a screenshot on a Retina display is 2880 × 1800. Halve a screenshot's coordinates.
- **The token.** Every connection authenticates first. `--control-token-file PATH` reads the
  token from the file, creating it (mode 0600) when missing; `--control-token HEX` gives it
  inline (64 hex characters); with neither, a fresh one is printed to stderr as
  `axibridge-native: control token: …`. `AXIBRIDGE_CONTROL_PORT`, `AXIBRIDGE_CONTROL_TOKEN` and
  `AXIBRIDGE_CONTROL_TOKEN_FILE` stand in for the flags, and `ctl.py` reads the last two as well.
- **A reply means it happened.** An input command answers once the window has run the input, so
  the next screenshot shows its effect; what the engine then does (a resolve after an edit) still
  takes its own time.
- **Held input ends with the connection.** Each `ctl.py` call is one connection, and the app lets
  go of everything held when it closes. That is why `drag` is one command; `click --hold` followed
  by a separate `move` does not drag.
- **A covered window** is painted for a picture or a script on request; `screenshot --focus`
  still brings the window forward first when wanted.
- The protocol is one JSON object per line: `{"id": 1, "method": "auth", "params": {"token": …}}`
  first, then `{"id": 2, "method": "ui.click", "params": {"x": 10, "y": 20}}`, each answered by
  `{"id", "ok", "result" | "error"}`. The method table is `app/src/control.rs`.

## Drawing large projects

The canvas draws the engine's lines with its own GPU renderer (`app/src/lines.rs`), not with egui shapes: each
drawing's points are copied once, off the UI thread, into flat arrays, uploaded into storage buffers the first frame
they are shown, and drawn by a paint callback (`egui_wgpu::Callback`, in the canvas's picture slot, so the paper is
under them and the selection overlays over them). Each segment is a quad the vertex shader widens to the pen on
screen (the pen's millimetres times the zoom, at least one device pixel); the fragment shader shades it by its
distance to the segment, so ends and joins are round and the edge fades over one device pixel as egui's feathering
does. The view, a drag's display transform, colour and width are per-layer uniforms; chunks of about 16k points
outside the view are skipped. Nothing is rebuilt when the view moves.

The renderer needs the window's surface format, which only eframe's creation context holds, so `main.rs` runs the
framework's driver itself (`run_app`, through `craft::ui::shell::embed`'s public hooks) instead of
`craft::ui::shell::app::run`. Recheck that copy when the Craft pin moves. `AXIBRIDGE_LINES=shapes` brings back the
egui shapes (tessellated on the CPU every frame) for comparison.

`app/tools/bench.py` measures it: an isolated run per renderer, synthetic drawings of 100k to 5M vertices built
through the engine, the canvas panning and zooming by itself (`app.bench`), presenting without vsync
(`AXIBRIDGE_NO_VSYNC=1`) so a frame time is what the frame costs; `--real NAME` measures a copy of a saved project,
`--compare DIR` takes pictures of both renderers at three views and their differences.

## Dependencies

The UI is storytold's Craft libraries (`craft-libs`, branch `next`, MIT/Apache), pinned by commit
in `app/Cargo.toml`. Canvas, layers panel and shell exist only on that unreleased branch. The
`[patch.crates-io]` block repeats the framework's own patches (its egui and winit forks and a few
vendored crates), because Cargo applies patches only from the top-level manifest; when the pin
moves, copy that block again from the framework's root `Cargo.toml`.
