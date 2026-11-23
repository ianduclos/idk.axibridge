# Integration of main after the UI wave and the engine ports: results (2026-11-23)

Main at `2012135` (rsfm, rsmag, rshomeo, rs2r, rsgen, rsfx, rsperf, gesture-port, gspeed, rsoff merged after the
uilook / uiplot / uiwindow / uipen wave) was green branch by branch and not as a whole. This note says, for each
failure, whether the test was stale or the combination was wrong, and what changed. Nothing here moves the machine;
no document op was added or changed.

## State

Green on one tree, `e5bee15` (commits `4ef583e`, `e5bee15`; this note after them):

| check | result |
|---|---|
| `cargo test` native/engine | 115 passed (1 ignored) |
| `cargo test` native/document | 77 passed; integration 1 passed (1 ignored) |
| `cargo test` native/app | 55 passed (1 new: `a_state_read_older_than_the_streams_status_is_dropped`) |
| `cargo build --release` native/app | builds; only the warnings that were there before (`kitarch.rs` unread fields, `library.rs:855`) |
| `native/engine/parity/parity.py --no-real` | ALL PASS (text_fill same-kind, as before) |
| `native/document/parity/docops.py` | all scripts identical |
| `native/document/parity/door.py` | every line PASS, "door layers identical to Python's" |
| `tests/test_mcp_*.py` | 136 passed |
| `native/app/tools/check.py` | 37 of 37, three runs in a row (237 s, 214 s, 213 s) |

Nothing was tried by hand: every input in the check is synthetic. The Plot workspace fix (5 below) is for Ian to
confirm on the simulator: Start, Stop, then Return home should be clickable at once.

## Failures, causes, fixes

### 1. `native/document` cargo test: `gesture_route::tests`

- **`builtin_studies_route`: a real defect, in the engine.** It panicked in debug builds at
  `native/engine/src/gesture/nprandom.rs:418` ("attempt to subtract with overflow") on the `sampler` study.
  `choice_noreplace` (numpy's Floyd branch) indexed its output with `(j - pop + size)` while `j < pop`: an
  unsigned underflow. Release builds wrap to the right index, which is why `parity/gesture.py` (release) was
  bit-identical and the engine's own tests never reached it. Fixed as `(j + size - pop)` (both sites); same value,
  no wrap. The test only reached the sampler because, with the full port, every study before it now draws in Rust.
- **`builtin_studies_route`: stale expectation as well.** It asserted only that slices 1 to 4's studies draw in
  Rust. Now it proves more: every built-in study at its defaults draws in Rust, except those the router itself
  sends to the door (`draws_its_own_measure`), and a study at the door has that reason and no other. Shape atlas,
  the sampler, arch, listen and river_zoom were added to the named Rust list.
- **`unported_studies_go_to_the_door`: stale.** Shape atlas is in Rust (slice 5, part 3b). The test now proves the
  two routes to the door that still exist, each with its reason: `drawing_and_measure` (the router's measurement
  gate, which keeps the bench's Keep as group right) and a study with a measuring device (the engine's
  `NotPorted("measuring devices")`, slice 7, the one engine-side refusal a built-in study can still reach).

### 2. `native/app` cargo test: `bench_engine::tests::a_ported_generator_draws_in_rust`

**Stale.** It used `venation` as the Python-only example; venation is in Rust since rsgen. It now asserts
`engine_of("mosca") == "python"` (Mosca reads its recording through Python and no helper is porting it) and
`engine_of("venation") == "rust"` (the port moved it, through `source_ported`, with no app change).

### 3. `native/document/parity/door.py`

- **`no-python`: stale.** Its "layers only Python makes" were a Shape atlas study and venation, both Rust now.
  It now uses (a) a Gesture Studies layer with a measuring device (`DEVICES`, the scale ruler): genuinely
  Python's, since devices are not ported (slice 7) and nobody is porting them, and (b) `magnetic_field` with
  **`AXENGINE_RSMAG=0` pinned** for the Rust side only (restored afterwards): every seeded generator left in Python
  (synthesis, lineart, linedraw_v3) is being ported by a helper right now, so a switch keeps this meaningful past
  those merges. What it proves is unchanged: with the door off, Python's layers keep their geometry through every
  edit Rust can make, Rust's own edits go through, and each edit needing Python is refused saying it waits.
- **`no-memo-no-python`: stale.** `UNPORTED` listed `bitmap`, in Rust since rsfx; it is now `("hand",
  "eigen_fill")`. The fixture keeps its bitmap layers (one a region), so the check now also proves that, reopened
  without the memo and without Python, bitmap's layers do not wait and the whole drawing equals the saved one.

### 4. `native/app/tools/check.py`, step 14u

**Stale.** The stage-progress part picked Shape atlas and waited for Python's stage report; Shape atlas is drawn in
Rust now, in about a second and without stages, so no progress frame ever came. The step now turns on a measuring
device (Pen's flight) after Shape atlas is drawn in Rust: the drawing goes to the door (devices are Python's) and
the same assertions hold (a stage in the badge and the status line, the `drawing Shape atlas… N s · ` form, Cancel
stops it). The device is turned off again before the bench closes.

### 5. `check.py` 15d (uiplot), hidden behind 14u: a real defect, timing-dependent

Once 14u passed, 15d timed out "waiting for home": after Stop, the workspace showed **Return home disabled and
Pause enabled**, its cached machine state `job_state: plotting`, while Python's own state was idle (the check had
read it a second earlier). Cause in `src/plotting.rs`: every `/api/state` read (`Msg::Polled`) replaced the machine
state as "fresher than anything before it". Under load (other helpers on the CPU) a read asked while the pass ran,
from the slow poll or the read after Stop, answered after the stream's `idle` status and put `plotting` back;
once the queue halts the poll stops, so nothing corrected it. Not caused by the engine merges (the plot code is
unchanged since uiplot); the busier machine exposed it. Fix: a read carries the instant it was asked, a stream
status the instant it came, and a read asked before the newest status is dropped. The new unit test proves an
older `plotting` read after a stopped pass's idle leaves the workspace idle and homeable, and a newer read is still
taken. 15d then passed three times in a row.

### Not settled

- `gesture_route::draws_its_own_measure` still sends the measurement studies (drawing_and_measure,
  numbered_atlas, dance_atlas, margin_chart, merged_shadow) to the door, though the engine now draws their
  measurement roles (`measure_role`, slices 5 and 6). Lifting the gate means the bench's Keep as group asking the
  engine for each role; that is a feature decision, not an integration fix, so it stays as it is.
- `gesture_studies` is still not in the engine's `modules::sources()` (GESTURE-PORT.md, "What is left": Ian's
  decision, because of devices and older kept snapshots in real projects).
- `no-python` pins `AXENGINE_RSMAG=0` for its seeded layer. When the RSMAG switch is retired, use whatever
  generator is still Python's then (mosca needs its recording as an asset).

### Not failures

- `native/app/Cargo.lock` and `native/document/Cargo.lock` were left modified by the merges: the engine gained
  `skrifa` (the text port) and the dependents' lockfiles had not been updated. Committed.
