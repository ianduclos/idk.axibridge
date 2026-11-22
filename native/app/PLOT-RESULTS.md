# Plotting from the native app: results (2026-11-22, branch `native/plot`)

**State:** built and checked on the simulator only. The document crate encodes a resolved layer into
the handover's bytes. Those bytes were checked against Python's `decode_geometry` bit for bit, both ways.
The app has a File > Plot… dialog in document mode. `check.py` passed 21 of 21 steps three times in a row,
including the new step 15b. Stage 5's verification passes: the plot document Python builds from the drawing
the app hands over equals `Session.plot_document()` on the same old folder, for every target. **Nothing was
run against hardware, port 2942, the Pi, AxiBridge.app or "AxiBridge Native".**

Commits: `02d4650` (document crate), `29f3d38` (app, check, README), and this report.

## What was built, file by file

- **`native/document/src/plot.rs` (new)**
  - `base64`: RFC 4648 standard alphabet with padding. It is written out here, so no new dependency.
  - `geometry_bytes` and `encode_geometry`: `axibridge_engine::io::write_paths`, which is the same
    byte layout as `door.encode_paths`, then base64.
  - `request(state, drawing, target)`: the body for `/api/plan/document` and `/api/plot/document`:
    - every layer of the state in drawing order, with `id`, `name`, `pen_id` and `visible` (the layer's
      eye and its groups';
    - `geometry` exactly when the resolved drawing has an entry for the layer. A region or a non-drawing
      layer is sent empty, and a hidden or keyframe layer is sent as `null`, which mirrors
      `Session.resolved()`;
    - the document's `pens_used`, `plot_options`, `backend_params`, `guide`, `view` and `target`.
  - `pens(state, library)`.
  - Five tests, two of which run the checkout's `.venv` Python.
- **`native/document/src/host.rs`**: `Published::exact_current()` returns the exact drawing of the newest
  revision, or of a state that draws the same (a Save As rename). It returns `None` while only the fast
  drawing exists, so the fast drawing is never handed over.
- **`native/document/src/lib.rs`**: `pub mod plot`.
- **`native/app/src/plotting.rs` (new)**: the Plot dialog (`PlotDialog`, `show`, `Scene::open_plot`), plus
  `exact_request`, `estimate` and `plan_request`. It also holds five unit tests of the queue's ordering
  rules.
  - Every HTTP request and the event stream run on their own threads; the UI thread only reads what they
    report.
  - The dialog shows:
    - the machine: backend, connected or not, job state, and which engine and whether this window started it;
    - the estimate: total, drawing, travel, mm drawn and pen lifts, then the layer, path and point counts and
      the estimator's note;
    - the warnings;
    - the passes: pen name, colour, time, and a done / next / plotting mark;
    - the queue line, and while a pass runs: percent, time left, paths, and the pen position;
    - the buttons Start (or "Start pass N"), Pause, Resume, Stop and Estimate again;
    - the last six log lines: refusals as the engine words them, and job messages.
- **`native/app/src/main.rs`**
  - New `AppCmd::Plot` ("Plot…", in the File menu after Save As, no shortcut). It is enabled only in
    document mode.
  - The dialog is shown after the file dialogs.
  - `ui.inspect` gets `plot`, which is `PlotDialog::report`.
  - On close, the window refuses to quit while an engine it started for a plot is plotting. Before this,
    `engine::stop()` would have sent it SIGTERM mid-job.
- **`native/app/src/engine.rs`**: `set_port` and `port` (the app's `--port`, for the dialog), `attached(port)`
  (probe only, never starts an engine), and `owned_base()`.
- **`native/app/src/control.rs`**: `doc.plot_request {target?, wait?}` returns `{rev, body}`: the request the
  document would send, unsent. `doc.plan {target?, wait?}` returns the engine's estimate for that request
  without the move list, and only attaches to an engine already answering on the app's port. No method
  starts motion, which the method table's header says.
- **`native/app/src/local.rs`**: its header comment no longer says plotting is missing.
- **`native/app/tools/check.py`**: new step `15b plot: estimate, simulator queue, refusals, stage 5`
  (`step_plot`, `stage5_parity`, `PARITY_SCRIPT`), run after step 15.
- **`native/README.md`**: a "Plot" paragraph in the document-mode section.

## Commands run, real results

- `cargo test --lib plot::` in `native/document`:
  - First run: 3 passed, 2 failed. Both failures were mistakes in my tests: `f64::MAX * -1.5` overflowed to
    infinity, which the decoder correctly refused, and Rust's `\` line continuation stripped the Python
    script's indentation. After fixing them: **5 passed**.
- `cargo test` in `native/document`: **44 passed** (lib), 0 + 0 in the empty targets, and **1 passed,
  1 ignored** in `versions_property` (52 s).
- `cargo build --release` in `native/app`:
  - cold: not timed;
  - each later app-only rebuild: 5 min 27 s to 5 min 47 s;
  - no warnings from this code.
- `cargo test --release` in `native/app`: **12 passed** (5 new `plotting::queue_tests`, 7 existing).
- `python3 native/app/tools/check.py` (document mode, background window):
  - Run 1: 20 passed, 1 failed. `/api/connect` returns connect info rather than the machine's status;
    I fixed the check.
  - Run 2: 20 passed, 1 failed. The dialog's machine state can land after its estimate; I fixed the
    check's wait.
  - Run 3: **21 passed**.
  - I then removed duplicated warnings from the dialog (below) and rebuilt.
  - Runs 4 and 5: **21 passed, 0 failed** each (65 s and 63 s).
  - Step 15b's line from the last run:
    `stage 5: handed-over plot document = Session.plot_document() on 6 fixture targets (717 points) and 5
    plot-project targets; simulator: 2 passes queued with a pen swap, paused and resumed, close refused
    mid-job, a third pass stopped (queue ended); changed drawing re-estimated, not sent; off the bed
    refused: Refused: 2 point(s) outside the bed …`
- Pictures (step 15b: 30 to 35, `plot-estimate` through `plot-refused`) were looked at. Their folder is in
  the scratchpad, so they are not durable.
  - The first version listed each bed and envelope warning twice: once from the whole drawing's estimate
    and once from the pass's, with different bounds.
  - Now only the whole drawing's warnings show, since they cover every point.

### What step 15b does

The engine is the check's own, on a temporary port with an isolated config. The step asserts that the
listener's command line carries that port, selects `simulator`, connects, and asserts `connect_info.port ==
"virtual"`. Then:

1. **Stage 5 on the walk's fixture.** The app opens `check-fixture`. For every target (`all`, each layer, each
   `pen:` pass) it takes `doc.plot_request`. A `.venv` Python process on the same config loads the folder
   into a `Session` (through `TestClient` and `/api/project/load`) and compares `Handover(body).document()`
   with `session.plot_document(target)`. Layer ids, names, colours, `filled` and every coordinate are
   compared by equality. `reloop` is asserted off.
2. **A two-pen project.** The engine builds two rectangles with two library pens, at simulator `time_scale`
   1, saved as an old folder. The app opens it and the same stage-5 comparison runs over 5 targets.
3. **Read-only checks.** `doc.plan` reports 2 passes and the machine stays idle. No `doc.plot`, `doc.start`
   or `plot.start` exists.
4. **Opening the dialog.** It shows the check's engine (attached, not started) and the simulator connected.
   The passes are pen A then pen B with their `pen:` targets, the estimate has no warnings, and the machine
   is still idle.
5. **Pass 1.**
   - Click Start pass 1, then wait until progress passes 5 %.
   - Pause: the job state is `paused` and the position does not change for 0.6 s.
   - The Close button and Escape both leave the dialog open.
   - Resume, then the pass finishes.
   - The dialog asks for the pen swap, naming pen B.
   - 1 s later the machine is still idle: pass 2 did not start by itself.
6. **Pass 2.** Click Start pass 2: Done, with 2 passes sent.
7. **Stop.** Estimate again, then Start pass 1. Once it is running, click Stop. The queue ends ("pass 1 was
   stopped"), the machine is idle, and 1 s later still idle.
8. **Off the bed.**
   - An agent (`doc.request`) moves pen A's layer to x = 280 (40 mm wide). The estimate warns "outside the
     bed".
   - The agent then renames the other layer. Clicking Start gives "The drawing changed since the estimate:
     estimated again. Nothing was sent", and the machine is idle.
   - Start again: the engine refuses with "2 point(s) outside the bed … — nothing was sent to the machine",
     shown in the dialog. The queue stays at pass 1 and the machine is idle.

## Choices made

1. **Every pass is plotted through its `pen:<id>` target, including a one-pen drawing.** It is never sent as
   `"all"`. This makes the queue the same for one pen and for several, and each pass's motion params carry
   its pen's heights (the handover's choice 4). The web app's ▶ Plot sends `"all"` for one pen, which uses
   no pen heights, so a one-pen drawing can plot at different pen heights here than from the web app.
2. **The estimate is the whole drawing's, plus one per pass.** The per-pass estimates give the time shown on
   each pass line. Only the whole drawing's warnings are shown.
3. **Start is never disabled because of warnings.** The engine is the authority, so its refusal is what
   stops an off-bed drawing, and the refusal is shown as it comes. The warning sits above Start.
4. **A drawing that changed since its estimate is never sent.** At Start, the document's revision is
   compared with the estimated one. On a mismatch the dialog estimates again and waits for another click.
   Each pass's request body is the one built at estimate time.
5. **Stop or an error ends the queue.** It does not resume where it was. "Estimate again" starts over from
   pass 1 with a new click. A refusal (nothing sent) leaves the same pass ready.
6. **Stop sends `{}`, so there is no return home.** That avoids extra motion.
7. **The dialog does not close while any job runs**, whether started here or elsewhere. Close and Escape
   reopen it with a note, so Stop stays on screen. Pause, Resume and Stop also act on a job another client
   started, since Stop is always safe.
8. **The dialog does not connect the machine** and has no backend picker. It says to connect in the web
   app's Machine panel.
9. **Which engine.** The dialog uses the engine on the app's port: 2942 unless `--port` is given. It
   attaches if one answers, else starts one exactly as engine mode does (`engine::start`). An engine the
   app starts this way runs the Python startup's auto-connect, as AxiBridge.app does. `doc.plan` only
   attaches.
10. **What is sent for each layer.**
    - The `visible` field is the effective visibility (the layer's eye and its groups).
    - Whether a layer is plotted is decided by whether the resolved drawing holds it, as in Python.
    - Held layers (a package whose module changed since saving, D6 (a)) plot their saved geometry, which is
      what the canvas shows.
11. **Paths with no points are left out of the encoding**, since the decoder refuses them. This is the one
    place the bytes differ from the drawing.
12. **The dialog's focus starts nowhere** (`Initial::Keep`) and `close_on_enter(false)` is set, so Enter
    never reaches Start unless Start has been given the focus. No key elsewhere starts anything.
13. **The window was not rearranged.** The plot runs in a modal dialog over the window.

## What Ian should try by hand, in this order

1. **Simulator, isolated.** Start a scratch engine with the simulator selected:
   ```bash
   AXIBRIDGE_CONFIG_DIR=$(mktemp -d) AXIBRIDGE_NO_AUTOCONNECT=1 .venv/bin/python -m axibridge --port 29873
   ```
   Connect the simulator in that engine's web page (`http://127.0.0.1:29873`). Then run the app on it:
   ```bash
   AXIBRIDGE_CONFIG_DIR=<same dir> native/app/target/release/axibridge-native --port 29873
   ```
   Draw two layers with two pens and choose File > Plot…. Read the estimate, Start pass 1, Pause, Resume,
   swap, Start pass 2. Try Stop, and try Close mid-job.
2. **Same setup, now off the bed and edited mid-dialog.** Move a layer past the bed's edge and see the
   warning and the refusal. Then edit the drawing while the dialog is open and click Start.
3. **The real machine, from the web app's engine.** With AxiBridge.app running and the AxiDraw connected in
   its Machine panel, open the native app (port 2942) and choose Plot…. Compare the estimate and the pass
   list with the web app's for the same drawing. Do the first real pass with a small drawing and a hand near
   the power switch.
4. **Multi-pen on paper.** Check that the queue's pen swap lines up with how you actually change pens, and
   look at registration with holder calibration on.

## Unverified

- **Hardware, above all.** No AxiDraw, no `native` backend, no `pi_ssh` and no Pi were touched; everything
  ran on the simulator. The real backends receive the same `(doc, params)` through `manager.start_plot`, but
  that is the Python side's claim, not checked here.
- **Pen heights per pass** (choice 1) were not checked on paper.
- **Enter on a focused Start button**: allowed by the brief, but not exercised. Whether craft's `Button`
  activates on Enter when it has the focus was not tested.
- **The dialog starting its own engine** (nothing on the port) was not exercised by the check, which always
  starts its engine first. Refusing to close while that owned engine plots is code-read only.
- **Large drawings**: the request carries base64 geometry for the whole drawing and once more per pass, all
  in memory. Nothing was timed above the check's few hundred points.
- **Event stream drop mid-pass**: fixed by the follow-up below; it was tested against a fake engine, not a
  real network drop.
- **The canvas does not show the pen position**, and editing controls stay visible behind the modal. Ian's
  "while plotting, always visible" list belongs to the plot-workspace build.
- **The wire format lacks nothing I needed.** One gap: a `pens_used` entry whose key differs from its pen's
  `id` (an old project, if any exist) is refused with a 400, as the handover specifies; the app does not
  rewrite it.

## Follow-up: the queue no longer depends on seeing a pass's end event (lead's fix, same day)

- **What changed.** While a pass this dialog sent is plotting, a thread reads `GET /api/state` (read-only)
  every 3 s. The event stream also reads it on every (re)connect.
  - When the end event (`finished`, `stopped`, `error`) never arrived, two idle reads in a row settle the
    pass. Requiring two lets an end event still on its way over the stream win.
  - A pass settled this way goes to "pass done, swap the pen" (or Done on the last pass). The log says "The
    end of pass N was not seen on the event stream; the engine reports the machine idle. Check the paper."
  - If Stop was clicked in this dialog during the pass, the queue ends as stopped instead.
  - The poll never starts a pass: the next one still needs a click on Start.
  - **Limitation:** an idle status cannot tell a pass that finished from one that failed. A missed `error`
    event is therefore taken as done, with that log line.
- **Tests** (`cargo test --release` in `native/app`: **15 passed**, 3 of them new):
  - `a_missed_end_is_settled_from_two_idle_reads_and_still_waits_for_a_click`;
  - `a_missed_end_after_stop_ends_the_queue_and_a_late_event_still_wins`;
  - `a_dropped_stream_mid_pass_is_settled_by_the_status_poll`. This one runs the real stream and poll threads
    against a fake engine on a loopback port. Its first event stream sends `started` and a progress event,
    then drops; every later stream stays silent; `/api/state` says plotting, then idle. The pass stays
    running while the reads say plotting, then settles at `Ready(1)`, with pass 2 not sent.
- **`check.py`.**
  - Run 1 after the fix: 21 passed.
  - Run 2: 20 passed, 1 failed. The check waited for "plotting" after Resume, but the 3 s pass had already
    finished through its normal end event. The dialog was right and the check raced it.
  - The check now accepts plotting or "pass 1 done". Three runs after that: **21 passed, 0 failed** each.
- `cargo test --lib plot::` in `native/document`: 5 passed. Nothing changed there.
