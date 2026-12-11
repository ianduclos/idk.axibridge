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

## Not built yet

- Auto-connect (it stays AxiDraw-only), the `pen_z_*` columns in the native app's Pens list, a
  pen-height test stroke for this machine, Wi-Fi.

## Bring-up checklist (needs the machine)

Switch the plotter on with the carriage in its home corner: it has no limit switches, and
machine zero is wherever it stood at power-on. (Unconfirmed: the maker's extension V7.0.2 shows a
"Mechanical Home" button, hidden in V7.0.1. Its Stop returns to the work origin. Whether homing
does anything on this machine is a bring-up question; don't press it before step 3.)

The maker's own software (Inkscape extension V7.0.2, Mac/Windows, from their Google Drive
"Inkscape Software and Extension for UUNA TEK 3.0") still converts drawings on their server,
keyed to the machine code. It is a reference for commands and defaults, not a dependency.

1. Select the backend, connect. Note the firmware string and whether a travel was read.
2. Raw console: `$I`, `$$`, `?`. Save the replies in this file. If `$$` is refused, set the model
   by hand.
3. Jog +10 mm in x, then y. The app's frame is x right, y toward you (down on the canvas), origin
   at the home corner. If an axis runs the wrong way, set Invert X / Invert Y / Swap X and Y. If
   it must run into negative machine coordinates, read the firmware's soft-limit setting (`$20`)
   before going on.
4. Pen heights with no paper risk: Pen down at 2 mm, then lower 0.5 mm at a time until it marks.
   Set "Pen height: down" there and "up" about 2 mm above. For reference, the maker's extension
   V7.0.2 defaults to up Z 1.0, down Z 5.0 (V7.0.1 had down Z 7.0).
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
    (`/dev/cu.wchusbserial*` expected).
