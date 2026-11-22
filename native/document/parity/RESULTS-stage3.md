# Stage 3, phase A: versions and garbage collection, as a library (results, 2026-11-22)

`native/DOCUMENT.md` section L, tasks 1 to 5. Phase B was not started. Nothing was committed,
stashed or reset. `axibridge/` (the Python app) and `native/engine/` were not changed;
`native/app` was not touched (it compiles unchanged against the crate: `cargo check`, below).
`format_version` stays 1: everything this phase adds to the package is an optional key, and a
package stage 2 wrote opens, lists, restores and saves (fixture test, below).

## What was built, file by file

- `src/versions.rs` (new): versions on `Document`, and the dated list's thinning.
  - `thin(entries, now)`: a pure function. Walking from the newest entry (the last) back, an
    entry is kept when it is the first seen of its clock hour (younger than a day) or of its
    UTC day (younger than 30 days); older ones go. The newest entry always stays, and so does
    one whose date does not read. Order is kept. `utc_of`, `parse_utc`, `now_secs` (the
    civil-date code moved here from `package::now_utc`, which now calls it).
  - `Document::keep_version(name)`: the current state, with its asset table and unreadable
    layers, as a named snapshot `{id, name, state, at, layers}` (`id` is `s` + 8 hex). Not an
    edit: no undo step, no revision. Until the next save it is unkept work: `dirty()` is true
    and a recovery point carries it. Its state is held in memory (`FileMeta::held`) until a
    save or recovery point writes its manifest.
  - `Document::versions()`: `{snapshots, dated}`, each newest first, each row `{id, kind
    (snapshot | save | recovery), name, at, state, layers, pieces_present, held}`.
    `pieces_present` checks that the manifest and every piece it names are in the package;
    `layers` comes from the entry, else from the manifest (stage-2 entries have none).
  - `Document::restore_version(id)`: one ordinary undoable edit through `commit` (the current
    state goes on the undo stack, one revision). `id` is an entry id or a manifest name. The
    version's asset table is merged over the current one, and the version's bytes win a name
    both have. The engine's asset store is refilled to match. A version equal to the current
    state takes no step (`answer.unchanged`).
  - `Document::version_dirs()`: the packages a document's versions may be in.
  - 9 unit tests.
- `src/gc.rs` (new): `gc(dir, &Lock, dry_run) -> GcReport`.
  - It takes the package's `Lock` as proof the lock is held, and cancels when the lock is
    another package's.
  - The mark phase returns `Err` on any doubt, and `Err` means nothing is swept:
    - a root (`document.json`, `recovery.json`) that is missing, does not parse, or has a
      newer format;
    - the versions index or a manifest that is missing, does not hash to its name, does not
      parse, or has another format;
    - any reference field of an unexpected shape;
    - any reference to a piece that is not there;
    - both roots absent.
  - Marking is the structured references (the same fields `verify` follows, recovery
    snapshots included), plus a conservative closure. Every string or key anywhere in a root
    or a reached JSON piece that is a piece name marks that piece under every extension, and
    JSON pieces reached that way are followed too. So a key a later build adds keeps its
    pieces in this build. A mistake in the mark can only keep too much.
  - The sweep:
    - deletes only `pieces/<hh>/<64 hex>.<ext>` files in their own folder (anything else in
      `pieces/` is never touched), and `pieces/tmp-*` files older than the committed
      `document.json`;
    - re-reads the roots just before it deletes and cancels if one changed;
    - stops at the first failed deletion.
  - 7 unit tests, below.
- `src/package.rs`:
  - `WriteOptions { cap, cap_floor, now }` and `write_with`. `write_saved` and `write` call it
    with the defaults (cap on, 1 MiB floor, the real clock).
  - The write order is still D5. First the current state's pieces, its manifest and the
    resolved drawing, recorded with their sizes as the cap's "drawing alone". Then the dated
    list: earlier entries, `pending` (recovery points restored), any `recovery.json` the save
    replaces (saved over, `kind: "recovery"`), and this save (`kind: "save"`, `layers`),
    thinned. Then the undo and redo states the cap keeps. Then every version the index names:
    a held one written, and one the package lacks copied in from the package it was read from
    (`copy_version`, every piece checked against its name, the manifest last). Then the
    index, the full flush, and `document.json` by rename.
  - `size_cap`: what each undo, redo and dated state reaches is measured without writing (a dry
    `Writer` that records every piece it names with its size, or the manifest read back for
    states on disk). Pieces of the current state, its drawing and any named snapshot are
    outside the count. While what is left weighs more than the drawing alone (or the floor,
    whichever is more), the oldest undo state is left out, then the furthest redo; the last
    undo step always stays and the dated list is not trimmed here. In memory nothing changes.
  - New on `FileMeta`: `pending`, `held` (`Held`, versions in memory), and `sources` (where a
    save to another package finds version pieces; `read` sets it).
  - New on `WriteReport`: `snapshots`, `thinned`, `cap`, `copied`, `missing_versions`,
    `recovery_unreadable` and `gc`.
  - Recovery points (`write_recovery`) write held snapshots' manifests and list
    `snapshots`; `RecoveryInfo` and `Recovered` carry them.
  - Other changes:
    - `verify` follows a recovery point's snapshots;
    - `saved_state_of` takes the last `kind: "save"` entry;
    - new `read_version`, `version_missing`, `version_layers`, `version_name`,
      `export_version` and `Version`;
    - `export_one` is public;
    - the format constants, `check_format` and `state_refs` are crate-visible for `gc.rs`.
  - Unit test changed: `round_trip_keeps_state_stacks_and_drawing` expected two `saves` after
    two saves a second apart; with thinning they are one (the newest), which the test now
    checks.
- `src/file.rs`:
  - `dirty()` and recovery points use `point_id`, which is the content id, or with snapshots
    kept since the last save, a hash of the content id and the snapshots. `saved_snapshots`
    is the snapshots as last saved or opened.
  - Open offers a recovery point whose state is the saved one when it holds new snapshots.
  - `restore_recovery` merges the point's snapshots and puts the point in `pending`, and
    `open_untitled` does the same. `after_save` keeps the written lists, clears `pending` and
    `held`, and sets `sources`.
  - `save` and `save_as` run `gc` under the document's lock after the commit, the removal of
    `recovery.json` and the untitled package (D5 step 5), and report it in `WriteReport.gc`.
  - A `recovery.json` that exists but does not read is no longer removed by Save (the GC then
    cancels while it is there).
- `src/ops.rs`: `Asset::len()` (a file's size from its metadata); `commit` is `pub(crate)`.
- `src/host.rs`: the `saved` event's info carries `thinned`, `cap`, `copied`,
  `missing_versions` and `gc`. No new command (the app wiring is phase C).
- `src/lib.rs`: `pub mod gc; pub mod versions;`.
- `src/bin/axdoc.rs`:
  - `save` now takes the package's lock for its write and refuses a package another process
    holds, so a GC elsewhere never runs during it. New flags: `--gc` (collect after the
    commit; with `--announce` it prints `collecting` first) and `--no-cap`.
  - New commands: `gc PACKAGE [--dry-run]` (under the lock, or refused), `versions PACKAGE`,
    and `restore-check SRC PACKAGE [--with-history]` (restore parity in one process, below).
- `tests/versions_property.rs` (new): the property test.
- `tests/fixtures/stage2-t1.axibridge` (new, 68 KB): a package the stage-2 binary wrote before
  any of this phase's code. It is the scratch copy of `t1` with the round trip's edit script,
  saved twice, so it has two `saves` entries without `kind` and one unreferenced piece (the
  first save's versions index).
- `parity/versions.py` (new): restore parity and the size table on the 26 projects.
- `parity/roundtrip.py`: it compares against the part of each stack the cap reports it kept
  (`cap.undo_left_out`, `redo_left_out`), and each row records how many states were left out.
  Without that, a project whose history outweighs its drawing would fail by design.
- `parity/killloop.py`: `--gc`. The child runs `save --gc`, the kill window covers the write
  and the sweep, and kills that landed after the commit are counted.

No new dependency.

## Commands run and their results

Rust ran with `PATH="/opt/homebrew/opt/rustup/bin:$PATH"` and Python was `.venv/bin/python`. Every
package was written under the scratch dir (`~/Library/Caches/axengine-parity`, from
`common.copy_project` copies) or the system temp dir; `~/AxidrawProjects` was only read.
`~/.axibridge` was not written: the parity scripts use isolated `AXIBRIDGE_CONFIG_DIR`s, as does
the property test. No server, port or app was started or touched. The machine was heavily
loaded for most of the session (load average 60 to 120, from another process's build that I
left alone); that matters for row 4.

| # | Command | Result |
|---|---|---|
| 1 | `cargo build --release` and `cargo test --release` before any change | builds; 18 passed |
| 2 | the stage-2 binary: `axdoc save` of `t1` with the round-trip script, then saved over itself | the fixture, 68 KB; `verify` ok, 1 unreferenced piece |
| 3 | `cargo test --release`, first run after the write path changed | **1 failed**: `round_trip_keeps_state_stacks_and_drawing`. (a) The cap left out the tiny document's redo step, which led to the floor (choice 6). (b) After that, two saves in one hour gave one `saves` entry instead of two: thinning, as task 2 asks; the test's expectation was updated |
| 4 | `cargo test --release versions::`, first run | **1 failed**: my own assertion. The 2 MB history is above the 1 MiB floor, so the floor case trims too; assertion corrected |
| 5 | `cargo test --release` (final) | **34 unit tests passed**, plus the property test (1,000 rounds, 17 s) |
| 6 | property test, first run at 1,500 rounds | **passed** in 75 s: 216 saves, 122 restores, 101 kept versions, 112 recovery points, 90+18 reopens; default lowered to 1,000 rounds for speed |
| 7 | property test `--ignored` (seeds 1 and 0xa71b2d6e, 4,000 rounds each) | **passed** in 494 s: 1,125 saves, 629 restores, 552 kept versions, 648 recovery points, 572 reopens (72 restoring a point, 43 discarding it), every check green after every save |
| 8 | `filelife.py`, in the first full run (load about 100) | **failed 1 of 5 scenarios**: `held`, at "Refresh shows today's drawing". Rerun alone: passed 1 time in 3 |
| 9 | the same `held` scenario against a build of **HEAD** (stage 2's code, built in the scratchpad from `git archive HEAD`), same load | **also failed 1 time in 3**: a timing race already in stage 2's test. After Refresh, `wait` can return on the earlier exact drawing (Refresh bumps no revision) before the new resolve lands. Not caused by this phase; not fixed (it is stage 2's harness) |
| 10 | `filelife.py`, three full runs at load about 22 | **26 checks, all scenarios passed**, all three times |
| 11 | `docops.py` | **17 PASS, "all scripts identical"** (269 s under load) |
| 12 | `oldhistory.py` | **23 identical, 2 trimmed differently (budget), 0 failed**, as in stage 2 |
| 13 | `roundtrip.py --table` and `--with-history --table`, first run | **25/26 and 24/26**. The cap left out undo states of Mosca 2 (both runs) and ester (with history), about 2 MB of history against a drawing under 1 MB, while the script compared the full in-memory stack. `roundtrip.py` now compares against the part the cap reports it kept |
| 14 | `roundtrip.py --table`, `--with-history --table` (final) | **26/26 and 26/26 equal** |
| 15 | `killloop.py --n 300` (no GC, the stage-2 run) | **0 failures**; kept A 217, kept B 12, became A 18, became B 53 (59 finished) |
| 16 | `killloop.py --n 300 --gc` (angels) | **0 failures**; kept A 147, kept B 26, became A 36, became B 91 (52 finished); **71 kills landed after the commit, during the sweep** |
| 17 | `killloop.py --n 200 --project anand --gc` | **0 failures**; kept A 93, kept B 28, became A 20, became B 59 (78 finished); 1 kill during the sweep (anand's write dwarfs its sweep) |
| 18 | `killloop.py --n 100 --home --gc` (new temp folder in `$HOME`, removed after) | **0 failures**; kept A 55, kept B 9, became A 10, became B 26 (17 finished); 18 kills during the sweep |
| 19 | `versions.py`, first run | **23/26**: flat, sentinel and untitled were refused at my edit script ("select the complete animation family": a transform of every layer splits a family). The edits now go to the added layer |
| 20 | `versions.py --table` (final) | **26/26: restore parity 16/16 checks on every project** (flat and sentinel compare states only; they do not resolve in Rust). Both packages verify with no unreferenced or stray piece, and no GC was cancelled |
| 21 | `cargo check --release` in `native/app` (no source touched) | compiles |
| 22 | `axdoc versions`, `axdoc gc --dry-run`, `axdoc gc` on a copy of the fixture | 2 dated entries listed; the dry run names the one orphan and deletes nothing; the sweep deletes it and `verify` is clean |

Packages left with extra pieces after a kill (allowed, never missing ones): 237 of 300, 118 of
200 and 79 of 100 in rows 16 to 18. No run ended with a stray temporary file in its last
package.

### The GC tests (`gc.rs`)

- `sweeps_only_what_nothing_reaches`: the fixture's one orphan goes; the state reads back
  identical; a dry run deletes nothing; a second run sweeps nothing.
- `a_damaged_manifest_cancels_the_sweep`: one bit flipped in an undo manifest, then the
  manifest emptied. Both times nothing under `pieces/` changes (every file compared by
  hash), the orphan included.
- `a_missing_piece_cancels_the_sweep`: a current geometry piece removed, then a redo
  manifest; nothing changes.
- `an_unreadable_root_cancels_the_sweep`, each case alone:
  - `document.json` cut short;
  - from format 2;
  - `geometry` of the wrong shape;
  - `versions` not a piece name;
  - `recovery.json` that does not parse;
  - `recovery.json` from format 9;
  - no roots at all.
- `unknown_keys_and_the_pieces_they_name_are_kept`: a JSON piece named only under an unknown
  key of `document.json`, itself naming the orphan; both kept.
- `only_pieces_and_old_temporary_files_are_ever_deleted`: an old `tmp-*` goes and a young one
  stays; a README, a misnamed file, a piece in the wrong folder and an odd folder stay.
- `another_packages_lock_is_no_proof`: cancelled, nothing changes.

### Restore parity (`axdoc restore-check`, 16 checks per project)

1. Both snapshots are listed, with their pieces present.
2. The dated list is listed, with its pieces present.
3. v0 (the import) restores: state, assets, drawing, one undo step.
4. Undo of that restore gives the saved state; redo gives v0 again.
5. v1 restores: state, drawing.
6. The oldest dated save restores to its recorded state.
7. A save follows; the GC runs and `verify` is clean.
8. After a reopen, v0 restores (state and drawing) and v1 restores, from the package alone,
   after its garbage collection.

"State" is the Python-shaped project, every block's coordinates as raw bits with `made_with`,
and uploads. "Drawing" is the exact resolve's per-layer SHA-256 of the coordinates.

## Size table (26 projects, stored history imported, scratch copies)

Each package is the scratch copy imported with its stored `history/undo_*.json`, plus the
round trip's edit script (add a layer, move it, rename, undo). It is saved, then saved again
from itself, both times with garbage collection. "No cap" writes every undo and redo state;
"cap" is the default (D5 (a) with the 1 MiB floor). The measure columns are the first save's.

- "Drawing alone": the current state's pieces, assets included, and its resolved drawing.
- "History": what the undo, redo and dated states add before the cap.
- "History written": what they add after the cap.

| # | Project | Old folder MB | Stored history files | Package, no cap MB | Package, cap MB | Undo/redo written, no cap | Undo/redo written, cap | Drawing alone MB | History MB | History written MB | Restore parity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Mosca 2 _ first encounter | 3.1 | 1 | 4.1 | 2.8 | 3/1 | 1/0 | 0.9 | 2.0 | 0.7 | 16/16 checks |
| 2 | alar3 | 81.4 | 1 | 30.5 | 30.5 | 3/1 | 3/1 | 21.8 | 8.8 | 8.8 | 16/16 checks |
| 3 | anan | 153.7 | 4 | 29.0 | 29.0 | 6/1 | 6/1 | 25.0 | 3.9 | 3.9 | 16/16 checks |
| 4 | anand | 204.6 | 1 | 81.0 | 81.0 | 3/1 | 3/1 | 50.7 | 30.3 | 30.3 | 16/16 checks |
| 5 | angels | 14.1 | 4 | 6.0 | 6.0 | 6/1 | 6/1 | 2.9 | 2.5 | 2.5 | 16/16 checks |
| 6 | anim test | 7.1 | 0 | 5.5 | 5.5 | 2/1 | 2/1 | 5.4 | 0.1 | 0.1 | 16/16 checks |
| 7 | earlobe | 5.0 | 4 | 2.7 | 2.7 | 6/1 | 6/1 | 1.8 | 0.7 | 0.7 | 16/16 checks |
| 8 | ester | 12.6 | 4 | 3.5 | 2.2 | 6/1 | 2/1 | 0.8 | 2.1 | 0.8 | 16/16 checks |
| 9 | first-compo-grammar | 3.4 | 4 | 0.6 | 0.6 | 6/1 | 6/1 | 0.3 | 0.2 | 0.2 | 16/16 checks |
| 10 | firstcohen | 7.4 | 4 | 2.2 | 2.2 | 6/1 | 6/1 | 1.9 | 0.3 | 0.3 | 16/16 checks |
| 11 | flat | 135.0 | 1 | 48.3 | 48.3 | 3/1 | 3/1 | 28.5 | 19.8 | 19.8 | 16/16 checks, states only (not resolvable in Rust) |
| 12 | gest-3-incomplete | 4.8 | 4 | 0.6 | 0.6 | 6/1 | 6/1 | 0.4 | 0.2 | 0.2 | 16/16 checks |
| 13 | mudra1 | 100.6 | 4 | 10.9 | 10.9 | 6/1 | 6/1 | 6.5 | 4.4 | 4.4 | 16/16 checks |
| 14 | nibblepop | 9.4 | 4 | 2.2 | 2.2 | 6/1 | 6/1 | 1.3 | 0.9 | 0.9 | 16/16 checks |
| 15 | pr0nch | 1.9 | 4 | 1.6 | 1.6 | 6/1 | 6/1 | 1.5 | 0.1 | 0.1 | 16/16 checks |
| 16 | regimes-ce-A4 | 5.6 | 3 | 1.0 | 1.0 | 5/1 | 5/1 | 1.0 | 0.0 | 0.0 | 16/16 checks |
| 17 | sentinel | 149.1 | 1 | 48.1 | 48.1 | 3/1 | 3/1 | 25.5 | 22.6 | 22.6 | 16/16 checks, states only (not resolvable in Rust) |
| 18 | sketchywa | 0.6 | 2 | 0.3 | 0.3 | 4/1 | 4/1 | 0.2 | 0.1 | 0.1 | 16/16 checks |
| 19 | stone | 6.6 | 4 | 4.2 | 4.2 | 6/1 | 6/1 | 4.0 | 0.2 | 0.2 | 16/16 checks |
| 20 | study-morpho-1 | 2.2 | 4 | 0.3 | 0.3 | 6/1 | 6/1 | 0.2 | 0.1 | 0.1 | 16/16 checks |
| 21 | t1 | 0.0 | 1 | 0.0 | 0.0 | 3/1 | 3/1 | 0.0 | 0.0 | 0.0 | 16/16 checks |
| 22 | t2 | 0.0 | 1 | 0.0 | 0.0 | 3/1 | 3/1 | 0.0 | 0.0 | 0.0 | 16/16 checks |
| 23 | t3 | 0.0 | 1 | 0.0 | 0.0 | 3/1 | 3/1 | 0.0 | 0.0 | 0.0 | 16/16 checks |
| 24 | teste | 18.6 | 4 | 4.2 | 4.2 | 6/1 | 6/1 | 3.4 | 0.8 | 0.8 | 16/16 checks |
| 25 | untitled | 2.5 | 4 | 0.4 | 0.4 | 6/1 | 6/1 | 0.3 | 0.1 | 0.1 | 16/16 checks |
| 26 | yoyomah | 1.9 | 4 | 1.6 | 1.6 | 6/1 | 6/1 | 1.5 | 0.1 | 0.1 | 16/16 checks |

Totals: old folders 931 MB; packages 288.9 MB without the cap and 286.3 MB with it. The cap
bites on two projects, Mosca 2 (4.1 to 2.8 MB, undo 3 to 1, redo 1 to 0) and ester (3.5 to
2.2 MB, undo 6 to 2). Each has about 2 MB of history against a drawing under 1 MB, so the
1 MiB floor is what they keep. Everywhere else the stored history (at most 4 entries, as
Python keeps) weighs less than the drawing. anand's 30.3 MB of history against its 50.7 MB
drawing is the largest kept. Old history is short (Python trims to 4), so this table does not
show the cap on a long session; the unit test `the_cap_trims_the_oldest_undo_first_and_spares_
snapshots` does, with 11 regenerated states.

## Choices made

Forks section L does not settle. Each time I took the reading that keeps more data.

1. **Restoring a version merges its asset table over the current one.** L says "assets
   follow the version's table". Replacing the table would drop assets outside history that an
   undo of the restore needs, so the version's assets are added and its bytes win a name both
   have; nothing the document holds is dropped. Restore parity is checked as: the state is the
   version's exactly, every asset of the version's table is present with its bytes, and the
   drawing is the version's. Unreadable layers merge the same way.
2. **A kept version is unkept work until the next save.** D3 keeps saving explicit, so
   `keep_version` writes nothing by itself. Instead the document turns dirty (the unsaved mark,
   the unkept-work question), a recovery point carries the snapshot (its manifest written,
   `recovery.json` listing it), and Open offers a point that holds only new snapshots even when
   its state is the saved one.
3. **Which recovery points join the dated list.** A point is added when it is restored
   (`pending`, written at the next save) and when a save replaces it ("saved over": any
   `recovery.json` in the package, or in the untitled package for a first Save As). That
   includes this session's own timer points. Thinning then keeps at most one per hour, and the
   save's own entry is newest in its hour, so in practice a point survives only from another
   hour. A Discarded point is not added: Discard means discard.
4. **Thinning buckets are clock hours and UTC days** (`t / 3600`, `t / 86400`), not windows
   relative to now, so an entry kept at one save is not dropped at the next by a shifting
   window. The newest entry of each bucket is kept. The day and the month are measured as ages
   under 24 h and under 30 days. An entry dated in the future counts as this hour's; an
   unreadable date keeps the entry.
5. **The cap trims undo, then redo; never the dated list, never the last undo step.** Task 3
   names the undo stack as what is trimmed, while the measure includes the dated list. The
   dated list is bounded by thinning anyway (at most about 55 entries). The order is the
   in-memory rule's (`history.rs`): oldest undo first, then the furthest redo, never the last
   undo step. When the dated list alone outweighs the drawing, the cap stops short of its
   target; the report's `cap` says so (`history_bytes_written` above `allowed_bytes`).
6. **A floor of 1 MiB under the cap** (`WriteOptions::cap_floor`, `package::CAP_FLOOR`). It is
   not in the design note. Without it, the stage-2 unit test's tiny document (three manifests
   of 1.5 KB against a 1.7 KB drawing) lost its redo step on save, and every small document
   would lose its undo steps across sessions to save a few kilobytes. The cap's literal rule
   applies above the floor. To remove the floor, set the constant to 0: `the_cap_trims_...`
   tests with floor 0.
7. **Pieces the cap counts include manifests and staging pieces**, not only geometry: they are
   what a history step actually costs on disk (an `angels` manifest is about 0.5 MB, because
   its params hold strokes). "The drawing alone" is every piece the current state's manifest
   reaches (assets included), the manifest itself, and the resolved drawing's pieces.
   `document.json` is not a piece and is counted on neither side.
8. **Versions are copied in on Save As** (`copy_version`). Stage 2 carried the `saves` list to
   a new file without its manifests (its choice 5), so such a package named pieces it did not
   hold. Now every version the index names is written (held) or copied from the package it was
   read from, the manifest last. A version no package holds is **kept in the index**
   (`missing_versions`). `verify` then reports it and the GC cancels on that package until it is
   there. I kept the entry rather than drop it: dropping would lose a version that a damaged or
   unmounted source might still hold.
9. **The GC's doubt list is wider than L's three cases.** Also cancelled: a newer
   `format_version` in a root, the index or a manifest; a reference field of an unexpected
   shape; a lock that is not this package's; both roots absent; a root that changed between
   mark and sweep. Unknown keys are not a doubt in themselves, because the conservative scan
   keeps whatever they name.
10. **A `recovery.json` that does not parse is no longer removed by Save.** Stage 2 removed it
    unconditionally. It may name pieces, so it stays, and the GC cancels on that package while
    it is there. It is never offered either, so this package stops collecting until the file is
    removed by hand. I noted the case rather than invent a repair.
11. **Root-level temporary files** (`document.json.tmp`, `recovery.json.tmp`,
    `window.json.tmp-*`) are not swept. Task 4 names stray `tmp-*` files, which live in
    `pieces/`; the root ones are overwritten by the next write of the same file.
12. **`axdoc save` now takes the package's lock.** Without it, `axdoc gc` (or an app's Save)
    could sweep the pieces of a write in flight. This changes stage 2's CLI: a save into a
    package another process holds is refused. No stage-2 script saved into a held package.
13. **No host commands for versions yet.** `keep_version`, `restore_version` and `versions` are
    library calls. The host gains them with the app and the control channel (phase C, tasks 9
    and 10). The host already collects garbage, because `Document::save` does.
14. **The stage-2 fixture is a real stage-2 write**, made with the HEAD binary before any of
    this phase's code was in the tree (`t1`, 68 KB). A synthetic one would only prove what the
    test author believed stage 2 wrote.

## What is unverified

- **The app.** Nothing of this phase is wired to the window. `native/app` was only
  type-checked. `keep_version` and `restore_version` have no host command yet.
- **Power loss**, as in stage 2. The kill loop kills a process and the page cache survives. The
  GC's deletions are not synced (a lost deletion leaves an extra piece, never a missing one).
  That reasoning is not tested against a pulled plug.
- **Two apps on one package.** The GC holds the lock; a second app opens read-only and never
  writes into the package. A read-only app that restores a version the first app's GC has
  since thinned out gets an error, which is not data loss; I reasoned it, but did not test it.
- **Save As from a damaged source** (the missing-version path) is reasoned and not tested
  end to end; the GC side of it (a missing referenced piece cancels) is unit tested.
- **The thinning over real time.** It is tested with fixed clocks only; no package has lived
  long enough for an hourly or daily bucket to matter.
