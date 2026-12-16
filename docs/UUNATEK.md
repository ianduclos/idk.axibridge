# UUNA TEK 3.0: the G-code backend and its bring-up

The backend (`axibridge/backends/uunatek.py`, wire protocol in `grbl_link.py`) was written in
November 2026, before the machine arrived. Its facts come from
`docs/research/uunatek-3-a2-2026-11-23.md` (one owner's A3 unit and the maker's own sender), and it
has only ever met a fake serial port (`tests/fake_grbl.py`, `tests/test_uunatek.py`). Treat every
default below as a guess until the checklist is done.

The default machine is unchanged: AxiDraw, 300 × 218 mm. Nothing here is active until the
"UUNA TEK 3.0 (G-code)" backend is selected.

## What is built

- **Driver.** G-code lines at 115200 baud. Travel is `G1` at the pen-up feed, never `G0`. Pen
  heights are Z in millimetres (0 = fully up, larger = lower). Connect asks `$I` and `$$`, moves
  nothing, and unlocks an alarmed controller with `$X`.
- **Streaming.** `wait` (one line, then its `ok`; the default) or `buffered` (keeps the
  controller's receive buffer filled). A lost `ok` is recovered when the machine reports `Idle`
  while it still owes one, and the job says how many were lost.
- **Stop** is feed hold, soft reset, unlock, pen up, then the position is read back from the
  machine. **Pause** lifts at the end of the current line by default; `immediate` is a feed hold
  with the pen on the paper.
- **Bed and envelope per machine.** `MachineManager.machine_bed()` is the hard limit of the active
  machine: the firmware's travel (`$130/$131`) when it could be read, else the model's (A3, A2, A1,
  A0). The UUNA TEK keeps its own soft envelope; the AxiDraw backends share theirs as before.
  The plot handover refuses on the active machine's bed.
- **Simulator stand-in.** Simulator param "Stands in for: uunatek" gives the simulator the UUNA
  TEK's bed and envelope, so an A2 job can be rehearsed with nothing plugged in.
- **Estimate.** Feed rates, the firmware's acceleration (`$120/$121`) and GRBL's junction rule
  (`estimate.plan_feed_job`). Approximate until calibrated on the machine.
- **Pens.** A pen can carry `pen_z_down` / `pen_z_up` (mm) beside its AxiDraw percentages.
- **Send tolerance.** Points that deviate less than 0.01 mm from the line are not sent. Geometry
  resolution is never tied to the machine; this only spares the firmware's planner.

- **The document's own bed** (2026-11-26, branch `native/docbed`). A project records the bed it
  was made for (`Project.bed`, default 300 × 218; 10..1200 mm a side), in both engines. The canvas,
  the hand-drawn tools, the bed crop, sheets, exports and renders follow it; changing it
  (`Session.set_bed`, `POST /api/project/bed`, the native app's Plot workspace > Document > Bed)
  moves no layer. Whether a drawing fits is still the active machine's bed, at plot time.
  Generators and benches with their own 300 × 218 frame stay that size, placed on the bed.

- **Auto-connect.** At startup an AxiDraw still comes first, unchanged. Only when no AxiDraw is
  plugged in does the app look at CH340 ports. Each is asked for a status report (`?`: no G-code
  line, nothing moves). If exactly one answers as GRBL, the UUNA TEK backend is selected and
  connected. If several answer, nothing happens and the log says so; pick the port by hand. Picking
  the UUNA TEK backend by hand runs the same search for this machine only, never switching back to
  an AxiDraw. Nothing happens while a job runs or something is connected.
- **Pen-height ladder** (Settings › Pen & origin › Pen height test, shown for the UUNA TEK and
  the simulator standing in for it; `POST /api/calibration/zladder`). One plot of short vertical
  strokes side by side (15 mm long, 5 mm apart, from 20, 20), stroke i lowered to
  start + i × step mm. Count 1..20, step above 0; a ladder that would go past 12 mm is refused. It is a normal job: Stop,
  Pause, the soft envelope and the bed check apply. The reply and the log list the heights left
  to right. The per-stroke height rides in the job's params (`layer_pen_z_down`: layer id →
  mm, never stored, not in the form), not in the drawing: layers never carry pen heights.
- **Mechanical home** (Motion parameters › Bring-up › Mechanical home: off, `$H`, `G28`; off by
  default). When it is not off, Settings › Pen & origin shows a Mechanical home button (with a
  confirmation; `POST /api/machine/mechanical_home`). It lifts the pen, sends `$H` or `G90 G28`,
  waits for Idle (3 minutes at most), then reads the position back from the machine. Afterwards
  the custom origin is cleared: the origin is machine zero again, so set it again if you had one.
  A refused command (`error:n`, e.g. a firmware without homing) changes nothing. An alarm (a
  failed homing cycle) ends like a stop: reset, unlock, pen up, position re-read. `G28` is not a
  homing cycle: it moves at the firmware's maximum rate (the rate the Y gantry is said to lose
  steps at) to the stored G28 position, machine zero unless changed.

## Not built yet

- Wi-Fi. (The native app's Pens list has the `pen_z_*` columns since 2026-12-11.)

## Bring-up checklist (needs the machine)

Switch the plotter on with the carriage in its home corner: it has no limit switches, and
machine zero is wherever it stood at power-on. (Unconfirmed: the maker's extension V7.0.2 shows a
"Mechanical Home" button, hidden in V7.0.1. Its Stop returns to the work origin. Whether homing
does anything on this machine is a bring-up question; ours is off until after step 3.)

The maker's own software (Inkscape extension V7.0.2, Mac/Windows, from their Google Drive
"Inkscape Software and Extension for UUNA TEK 3.0") still converts drawings on their server,
keyed to the machine code. It is a reference for commands and defaults, not a dependency.

1. Select the backend, connect. Note the firmware string and whether a travel was read.
2. Raw console: `$I`, `$$`, `?`. Save the replies in this file. If `$$` is refused, set the model
   by hand.
   Then settle homing, the first question about this machine: does it find home by itself after
   a power cut, as the AxiDraw cannot? Look at the home corner for small limit switches, and read
   `$22` in the `$$` reply (homing enabled = 1). Expect no: then it is like the AxiDraw, the
   power-on spot is home, and after a power cut the carriage goes back to the corner by hand
   before switching on. Do not send `$H` until step 3 has shown the axis directions.
3. Jog +10 mm in x, then y. The app's frame is x right, y toward you (down on the canvas), origin
   at the home corner. If an axis runs the wrong way, set Invert X / Invert Y / Swap X and Y. If
   it must run into negative machine coordinates, read the firmware's soft-limit setting (`$20`)
   before going on.

   Optional, after the jogs: Mechanical home. Only if the machine turns out to have limit
   switches, or `$$` shows the firmware homes (`$22=1`). Otherwise leave "Mechanical home" off and
   skip this. Set it to `$H`, press Mechanical home with a hand near the power switch, and note
   where the carriage ends and the position the log reports. If that is not the home corner at
   about 0, 0, set it back to off and write down what happened here. Try `G28` only knowing it
   runs at the firmware's maximum rate.
4. Pen heights with no paper risk: the pen-height ladder, from 2 mm in 0.5 mm steps (the
   defaults: 11 strokes, 2 to 7 mm). The first stroke that marks, counted from the left, is the
   pen-down height; the log lists the heights left to right. Set "Pen height: down" there and "up"
   about 2 mm above. For reference, the maker's extension V7.0.2 defaults to up Z 1.0, down Z 5.0
   (V7.0.1 had down Z 7.0).
5. A 20 mm square at the origin. Check size with a ruler (steps per mm), closure, and that the
   pen lifts between paths.
6. Stop in the middle of a long line: the pen must lift and the reported position must match
   where the carriage is. Then Return home.
7. Pause in both modes.
8. A dense drawing (thousands of short segments) in `wait`, then `buffered`. Listen for stutter;
   watch the "acknowledgements went missing" message. Pick the default from this.
9. Feeds: raise the pen-up feed until the Y gantry loses steps, then back off by a quarter.
10. Compare the estimate with a timed plot; set "Acceleration for estimates" if `$120` was not
    read.
11. Whether opening the port resets the controller, and the port's name on macOS
    (`/dev/cu.wchusbserial*` expected). Auto-connect at startup opens the port twice (a status
    probe, then the connection); if opening resets the controller and that fails, connect by
    hand and note it here.
