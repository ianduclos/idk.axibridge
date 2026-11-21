# Stage 2, phase A: the format, as a library (results, 2026-11-20)

`native/DOCUMENT.md` section K, tasks 1 to 5. Phase B and `native/app` were not touched. Nothing
was committed. `axibridge/` (the Python app) and `native/engine/` were not changed.

## What was built, file by file

- `src/pieces.rs` (new): the content-addressed store. `Store::put(bytes, ext)` writes
  `pieces/tmp-<random>`, runs a plain `fsync`, then renames it to `pieces/<hh>/<sha256>.<ext>`. A
  name that is already there is skipped. `Store::get` checks the hash of what it reads.
  `Store::flush` runs `fsync` on every folder a rename went into, then one `F_FULLFSYNC`. Also
  here: the D3 geometry codec (`encode`, `decode`, with every length checked against the header;
  a set compression flag is refused), the `fsync`, `F_FULLFSYNC` and `flock` calls (declared
  `extern "C"` against libSystem, so no new crate), and `ext_of(name)`. Five unit tests.
- `src/package.rs` (new): the D1 layout.
  - `write(dir, &Document, Option<(&Drawing, Exactness)>)` follows the D5 order: assets and
    uploads, every state's geometry pieces and its manifest (undo, redo, current), the resolved
    drawing's pieces, the versions index, `Store::flush`, then `document.json.tmp` with
    `F_FULLFSYNC`, the rename over `document.json`, and an `fsync` of the folder.
  - `read` and `read_timed` restore the current state, both stacks, the asset table (also put
    into the engine's store), the last resolved drawing (`Document::last_resolved`), `made_with`
    on every block, and `FileMeta` (saves, snapshots, note, unknown keys).
  - `pretty` writes `document.json` with arrays of numbers kept on one line.
  - `check_format` refuses a higher `format_version`, saying that a newer AxiBridge wrote it.
  - The rest: `lock` (`flock`; `None` means open read-only) with `held_by_another`;
    `read_window`/`write_window`; `verify`; `info`; and `export_state` for the tests.
  - Six unit tests.
- `src/model.rs`: `Block` gains `made_with: Option<Value>` and a cached piece hash
  (`Block::piece()`). New constructors are `Block::made`, `Block::generated(paths, module)` and
  `Block::stored`, plus the functions `made_with_rust` and `made_with_imported`. `State` gains
  `svg_files` (uploads, verbatim). New `State::from_stored`: the stored project is taken as it
  is, with no defaults applied.
- `src/ops.rs`: the three generation sites use `Block::generated`. `Document` gains:
  - `assets: AssetTable`: name -> `Asset::Bytes | Asset::File`, kept by `put_asset` and import;
  - `last_resolved`;
  - `file: FileMeta`;
  - `stacks()` and `Document::restored(state, undo, redo)`.
- `src/history.rs`: `stacks()`, and `restore(undo, redo)`, which opens no coalesced run and trims
  nothing.
- `src/import.rs`: imported blocks get `{engine: "python", module, rev: 0, imported_from:
  <folder>}`. The asset table lists `assets/` by file. Uploads of svg layers are read into
  `svg_files`.
- `src/lib.rs`: `pub mod package; pub mod pieces;`.
- `src/bin/axdoc.rs`: new subcommands are `save SRC PACKAGE` (SRC is an old folder or a package;
  flags `--script`, `--no-resolve`, `--keep-resolved`, `--fast`, `--export-before`, `--announce`),
  `info`, `verify` (exits 1 on a problem), `cat PIECE_FILE | PACKAGE HASH [--json|--svg]`,
  `export-state`, `open` (read timings) and `hash FILE` (H9).
- `parity/roundtrip.py` (new): the round trip and the size and time table over every real project.
- `parity/killloop.py` (new): the kill loop.

## Commands run and their results

All Rust commands ran with `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`; Python was `.venv/bin/python`.

| # | Command | Result |
|---|---|---|
| 1 | `cargo build --release` + `cargo test --release` before any change | builds; 0 tests (the crate had none) |
| 2 | first build of `package.rs` | **failed**: `compose::Exactness` is private; imported from `context::Exactness` instead |
| 3 | `cargo build --release` after that | clean, no warnings |
| 4 | `cargo test --release` (final) | 11 passed, 0 failed |
| 5 | `parity/roundtrip.py angels` | 1/1 equal |
| 6 | `parity/roundtrip.py --table …` (all 26) | **26/26 round trips equal**; verify ok on all; every script step accepted; undo 2, redo 1 on each |
| 7 | `parity/killloop.py --n 20` (trial) | 0 failures |
| 8 | `parity/killloop.py --n 300` (angels, scratch) | **0 failures**; kept A 214, kept B 23, became A 15, became B 48 (49 finished before the kill) |
| 9 | `parity/killloop.py --n 200 --project anand` (scratch) | **0 failures**; kept A 95, kept B 27, became A 19, became B 59 (76 finished) |
| 10 | `parity/killloop.py --n 100 --home` (angels, new temp folder `~/.axdoc-killloop-fug30khp`, removed afterwards) | **0 failures**; kept A 57, kept B 12, became A 9, became B 22 (26 finished) |
| 11 | `parity/docops.py` (stage 1 harness) | **17 PASS, "all scripts identical"**, 96 s |
| 12 | `cargo check --release` in `native/app` (no source touched) | compiles against the changed crate |
| 13 | `axdoc hash` on anand's largest block, against `shasum -a 256` | same digest, 230 MB/s |
| 14 | `fcntl(F_FULLFSYNC)` on a folder fd and a file fd (APFS, Python probe) | both return 0, so the flush has no silent fallback here |

The scratch dir is `~/Library/Caches/axengine-parity`. The packages are in `stage2/packages/` and
the kill-loop packages in `stage2/kill/`. `~/AxidrawProjects` was only read, through
`common.copy_project`.

## Hash speed (H9)

`anand`'s largest source block is 10.3 MB (642,594 points). The engine's SHA-256 hashes it in
45 ms (best of 5), 230 MB/s. A full first save of `anand` spends 0.23 s of its 0.27 s hashing:
about 45 MB, source and resolved drawing. Saves run on the host thread and never wait on a
resolve, and the UI does not wait on them, so the engine's SHA-256 was kept with no new crate.
If a later measurement shows a save blocking something, a SHA-extension implementation would be
the fix (likely several times faster; not measured).

## Size and time table (26 projects, scratch copies)

"Old" is the scratch copy's files; "w/o history" leaves out `history/`. The package holds the
source geometry and the last exact resolved drawing at 16 bytes per point, assets verbatim, the
edit script's undo states (2 undo, 1 redo, sharing pieces) and a second save.

- **Save** is the first write of the package, with every piece new.
- **Resave** is the package saved again from itself: the pieces are already there, but the
  resolved drawing is still re-encoded and hashed.
- **Open: drawing** is the time from the start of the read to the stored drawing being decoded,
  which is what stage 2 shows first.
- **Open: state** adds the current state and the assets.
- **Open: all** adds both stacks.

Times in seconds, on this Mac.

| # | Project | Old folder MB | Old w/o history MB | Package MB | Import s | Resolve s | Save s | Resave s | Open: drawing s | Open: state s | Open: all s | Round trip |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Mosca 2 _ first encounter | 3.1 | 3.1 | 4.1 | 0.01 | 0.00 | 0.036 | 0.035 | 0.004 | 0.007 | 0.033 | equal |
| 2 | alar3 | 81.4 | 33.8 | 21.8 | 0.05 | 0.01 | 0.118 | 0.067 | 0.005 | 0.100 | 0.100 | equal |
| 3 | anan | 153.7 | 29.2 | 25.1 | 0.03 | 2.17 | 0.213 | 0.105 | 0.006 | 0.118 | 0.119 | equal |
| 4 | anand | 204.6 | 40.6 | 50.7 | 0.10 | 0.04 | 0.268 | 0.117 | 0.099 | 0.229 | 0.230 | equal |
| 5 | angels | 14.1 | 3.4 | 4.4 | 0.01 | 0.00 | 0.044 | 0.035 | 0.006 | 0.015 | 0.029 | equal |
| 6 | anim test | 7.1 | 7.1 | 5.5 | 0.01 | 0.07 | 0.064 | 0.035 | 0.015 | 0.040 | 0.041 | equal |
| 7 | earlobe | 5.0 | 2.1 | 2.3 | 0.00 | 0.00 | 0.028 | 0.023 | 0.002 | 0.009 | 0.015 | equal |
| 8 | ester | 12.6 | 2.0 | 2.2 | 0.01 | 0.00 | 0.027 | 0.024 | 0.003 | 0.006 | 0.023 | equal |
| 9 | first-compo-grammar | 3.4 | 0.4 | 0.4 | 0.00 | 0.00 | 0.018 | 0.012 | 0.001 | 0.002 | 0.003 | equal |
| 10 | firstcohen | 7.4 | 0.5 | 1.9 | 0.00 | 0.00 | 0.024 | 0.018 | 0.008 | 0.009 | 0.009 | equal |
| 11 | flat | 135.0 | 37.0 | 28.5 | 0.07 | 0.00 | 0.163 | 0.054 | 0.000 | 0.130 | 0.131 | equal, no drawing (not resolvable in Rust) |
| 12 | gest-3-incomplete | 4.8 | 0.5 | 0.5 | 0.00 | 0.00 | 0.019 | 0.016 | 0.001 | 0.003 | 0.004 | equal |
| 13 | mudra1 | 100.6 | 6.7 | 6.5 | 0.02 | 0.08 | 0.053 | 0.024 | 0.011 | 0.032 | 0.033 | equal |
| 14 | nibblepop | 9.4 | 1.6 | 1.3 | 0.00 | 0.00 | 0.020 | 0.014 | 0.003 | 0.006 | 0.006 | equal |
| 15 | pr0nch | 1.9 | 1.5 | 1.6 | 0.00 | 0.00 | 0.024 | 0.018 | 0.000 | 0.007 | 0.008 | equal |
| 16 | regimes-ce-A4 | 5.6 | 0.5 | 1.0 | 0.00 | 0.00 | 0.031 | 0.026 | 0.003 | 0.007 | 0.008 | equal |
| 17 | sentinel | 149.1 | 36.2 | 25.5 | 0.09 | 0.03 | 0.147 | 0.064 | 0.000 | 0.115 | 0.116 | equal, no drawing (not resolvable in Rust) |
| 18 | sketchywa | 0.6 | 0.2 | 0.3 | 0.00 | 0.00 | 0.019 | 0.012 | 0.001 | 0.001 | 0.002 | equal |
| 19 | stone | 6.6 | 3.7 | 4.0 | 0.00 | 0.44 | 0.033 | 0.027 | 0.002 | 0.019 | 0.019 | equal |
| 20 | study-morpho-1 | 2.2 | 0.2 | 0.2 | 0.00 | 0.00 | 0.015 | 0.011 | 0.001 | 0.001 | 0.002 | equal |
| 21 | t1 | 0.0 | 0.0 | 0.0 | 0.00 | 0.00 | 0.013 | 0.010 | 0.000 | 0.000 | 0.001 | equal |
| 22 | t2 | 0.0 | 0.0 | 0.0 | 0.00 | 0.00 | 0.012 | 0.010 | 0.000 | 0.000 | 0.001 | equal |
| 23 | t3 | 0.0 | 0.0 | 0.0 | 0.00 | 0.00 | 0.013 | 0.011 | 0.000 | 0.000 | 0.001 | equal |
| 24 | teste | 18.6 | 2.4 | 3.4 | 0.00 | 0.52 | 0.034 | 0.025 | 0.007 | 0.016 | 0.017 | equal |
| 25 | untitled | 2.5 | 0.3 | 0.3 | 0.00 | 0.00 | 0.022 | 0.018 | 0.001 | 0.002 | 0.004 | equal |
| 26 | yoyomah | 1.9 | 1.5 | 1.6 | 0.00 | 0.00 | 0.024 | 0.019 | 0.000 | 0.007 | 0.008 | equal |

Totals: old folders 931 MB (214 MB without `history/`), packages 193 MB. `anand` is 50.7 MB,
against the 45 MB D8 estimated. `angels`' `document.json` is 0.58 MB, against 1.2 MB for its
`project.json`, because the stroke arrays now sit one pair per line.

Rows 15, 21-23 and 26 show 0.000 s for "Open: drawing" because their drawings are tiny. For
`flat` and `sentinel` it is because they have no stored drawing.

## Choices made

D and the Rulings do not settle these. In each case I took the conservative reading.

1. **`source.file` stays in the stored project.** D2 says the project is stored "minus
   source.file". Stage 1's state carries `file` (the parity harness compares it with Python's
   `model_dump`), and dropping it on save would change the state across a round trip. It is
   kept verbatim, as a harmless string recording where the layer came from. Export (E3) can
   rewrite it.
2. **Piece references hold the hash only.** The reader works the extension out from context:
   `.geom` for geometry, `.json` for manifests, the index and snapshots, and the name's own
   extension for assets and uploads (`ext_of`; `bin` when the name has none or an odd one).
3. **Padding in D3** is read as "pad until the coordinates start at an 8-byte offset within the
   piece". The bitset is least significant bit first: bit `i % 8` of byte `i / 8` is path `i`.
4. **Capture snapshots** move into JSON pieces only when their group id is unique; otherwise they
   stay inline. `staging.documents` is always `{}`, because stage 1's import does not read staged
   SVGs (task 9, phase B).
5. **Every manifest records the asset table and `unreadable` as they are at save time.** Undo
   states carry no asset table of their own, because assets are outside history.
6. **Two additive `document.json` keys**: `unreadable` (layers whose imported geometry could not
   be read, so a reopened document refuses to resolve them just as the import did) and
   `staging.snapshots`. The manifests carry `format: "axibridge-state"` and the versions index
   carries `format: "axibridge-versions"`, each with `format_version`, so stage 3 can read them
   on their own.
7. **`resolved.inputs`** is the SHA-256 of `{state: <current manifest>, diameters: <pen id ->
   line diameter, sorted>}`. `modules` lists every enabled effect at REV 1 and `compositor` is 1:
   the REVs belong to stage 3.
8. **`made_with.build`** is `"axibridge-document 0.1.0"` with no git commit, and
   `written_by.engine` is the bare `"axibridge-engine"`. The engine exports no version constant,
   and adding a build script for the commit was out of scope. Both fields are informational.
9. **Imported svg layers** get `made_with.module = null`. Baked layers record their `generator`.
10. **Blocks read back are shared by (piece, made_with).** Two separate in-memory blocks with
    equal content and provenance become one `Arc` after a read. The undo budget then counts them
    once, which only ever lowers it.
11. **`write` does not take or check the lock.** `lock()` is separate and phase B wires it to
    Open. **`window.json`** is written by rename with no sync.
12. **Saves**: `write` appends `{state, at}` to `doc.file.saves` and returns the new list in
    `WriteReport.saves`. It takes `&Document` as the task states, so keeping the list is up to
    the caller (phase B's `save()`).
13. **The coalesced-undo key is not saved.** A run of coalesced edits never continues across a
    reopen.
14. **Leftover temporary files** (`pieces/tmp-*`, `document.json.tmp`) are never deleted in stage
    2: "nothing deletes a piece" was read to cover them too. `verify` counts them as `stray`, not
    as problems. Stage 3's GC should sweep them.
15. **Plain `fsync` per piece, then one `F_FULLFSYNC`**, through libc directly. I did not use
    std's `sync_all`, because on Apple I believe it already is the full flush, which would cost
    one drive-cache flush per piece. That belief is not checked against std's source: no
    rust-src is installed here.

## What is unverified

- **Power loss.** The kill loop kills the process, so the OS page cache survives every kill. It
  proves the rename-commit logic and that a killed write never corrupts what `verify` and a read
  see. It cannot prove the `fsync`/`F_FULLFSYNC` ordering against a pulled plug. Both runs were
  on the Data volume that holds `~/AxidrawProjects`: the scratch dir and the `$HOME` temp folder
  are both on `/System/Volumes/Data`. iCloud Drive or Time Machine touching a package mid-save
  (H8) was not tried.
- **Stray files from killed writes.** The final kill-loop packages held no `tmp-*` files.
  Leftovers in the middle of a run were not tallied, because half the iterations start from a
  fresh copy. The kills did land inside piece writes ("kept" outcomes with partial new pieces),
  but how many left a tmp file is not recorded.
- **Old folders' Python history** (`history/undo_*.json`) and staged SVG documents are still not
  imported (phase B, task 9). A round trip of an old folder therefore keeps only the history made
  in Rust.
- **The lock across processes.** It was tested inside one process (two `open`s conflict, as
  `flock` does). Read-only open is not wired anywhere yet.
- **`native/app`** was only type-checked (`cargo check --release`), not run or bundled.
- **Asset hashing** is redone on every save (about 0.1 s for `anan`'s 20 MB) and the resolved
  drawing is re-encoded and re-hashed on every save. Neither is cached.

# Stage 2, phase B: the document's file life (results, 2026-11-20)

`native/DOCUMENT.md` section K, tasks 6 to 10, plus the lead's `put_hashed` fix. Nothing was
committed. `axibridge/` and `native/engine/` were not changed. `native/app` got one match arm
(below) and nothing else.

## What was built, file by file

- `src/pieces.rs`: **the lead's fix.** `put_hashed` skips an existing piece only when its length
  equals the bytes'. Otherwise it writes the piece again (temporary file, rename) and counts it
  in `Store::rewritten`. New `has_len` and `encoded_len` let the writer check a geometry piece's
  length without encoding it. New unit test: `a_short_piece_left_by_a_power_cut_is_written_again`
  (a short file is rewritten, an empty file is rewritten, a correct length is trusted).
- `src/file.rs` (new): the file life on `Document` (task 6, 8, 9).
  - `config_dir()` honours `AXIBRIDGE_CONFIG_DIR`; `untitled_dir()` is `CONFIG_DIR/untitled`.
  - `FileState` holds the path, the saved content id, `read_only`, the untitled package, the
    recovery offer, the last point's id, and the locks.
  - `Document::untitled` (New, clean).
  - `Document::open` opens three kinds of path:
    - a package: locked, or read-only when another app holds it, with the recovery offer when
      `recovery.json` differs from the saved state;
    - an old folder: D8, a new untitled document named after it, clean, its first Save proposed
      beside it;
    - an untitled package (`open_untitled`).
  - `dirty()` compares content ids. `save`, `save_as` (rename as one undo step, `replace`, the
    lock moved, the untitled package moved), `proposed_path`, `title`.
  - `write_recovery_point`, `restore_recovery`, `discard_recovery`, `untitled_offers`,
    `file_json`.
  - Three unit tests.
- `src/package.rs`:
  - The writer has a dry mode: `content_id(doc)` is the name the current state's manifest would
    have. It includes the asset table, as Python's fingerprint includes its asset store.
  - `write_saved` takes `Resolved { drawing, exactness, current, held }`: a stale drawing is
    recorded as `stale: true, inputs: null` (H6), held layers as `held`.
  - `rewrite_resolved` replaces only the drawing, atomically, and is refused when the package no
    longer describes that state.
  - Recovery points: `write_recovery`, `recovery_info`, `read_recovery` and
    `remove_recovery`, with `recovery.json` (`format: "axibridge-recovery"`) committed by rename
    after a full flush.
  - Staged documents are written and read as `staging.documents` pieces. `verify` follows a
    recovery point's references too.
  - Asset pieces skip re-reading when present (`Asset::hash` is computed once).
  - Three unit tests.
- `src/host.rs` (task 7, 8, 10):
  - New commands: `Open`, `New`, `Save`, `SaveAs`, `RestoreRecovery`, `DiscardRecovery`,
    `Refresh`, `Checkpoint`, plus the internal `Landed` and `History`. `Remote::checkpoint` is
    the call a signal handler makes.
  - Events: `Changed` carries `file` (the file facts). A single new variant,
    `Event::File { what, info, tag }`, covers `saved`, `drawing`, `recovery point`, `recovery
    discarded`, `history` and `held`.
  - `Published` gains `file`, `held`, `drawn` and `exact`.
  - `HostOptions { recovery_every }`; `start_with`.
  - Open publishes the stored drawing at once, then runs the exact resolve directly. Identical
    is silent. Layers that differ keep their saved geometry and are marked (D6 (a)) until edited
    or until `Refresh` asks.
  - Save writes the newest exact drawing: current when it is of the saved state (or of one that
    differs only in name), else stale, rewritten when the exact one lands.
  - A recovery point is written on the timer while dirty, and on `Checkpoint`.
  - An old folder's `history/` is parsed on its own thread after the document is shown and put
    below the undo stack.
- `src/import.rs`:
  - Staged documents (`staging[].sheets[].file`) are read verbatim.
  - New `folder_history(dir, current)` reads `history/undo_*.json` through serde's `Deserializer`
    traits straight into paths, so no JSON tree is built for 164 MB files. Each entry goes
    through the engine's `project::normalize` and Python's defaults, and its geometry shares
    blocks equal to the current state's or an earlier entry's.
- `src/model.rs`: `State::staged`.
- `src/history.rs`: `prepend` (older states below, then trimmed by count and budget).
- `src/ops.rs`: `Asset` becomes a struct with a cached hash (`held`, `stored`, `file`,
  `bytes`, `hash`), plus `Document::disk`, `replace_contents` and `prepend_history`.
- `src/bin/axdoc.rs`:
  - `axdoc session [--open PATH] [--recovery-every S]` runs the host, driven by JSON lines on
    stdin, one event per line on stdout. SIGTERM, SIGINT and SIGHUP write a recovery point and
    exit 128 + n, through a socket written by the handler.
  - `replay --with-history` and `save --with-history`.
- `Cargo.toml`: `serde = "1"` as a direct dependency, with no derive. It was already in the
  build through serde_json; both lockfiles gain only that edge, no new package. It is there for
  `folder_history`.
- `native/app/src/local.rs`: `Event::File { .. } => {}`, the one arm needed to compile.
- New tests: `parity/filelife.py` (the host scenarios) and `parity/oldhistory.py` (old history
  against Python). `parity/roundtrip.py` gains `--with-history` and the History s / Undo columns.

## Commands run and their results

| # | Command | Result |
|---|---|---|
| 1 | `cargo test --release` | 18 passed (11 from phase A, 7 new) |
| 2 | first full `filelife.py` | **failed 2 of 5 scenarios, both real bugs.** (a) A save right after an edit kept *no* drawing: the host looked only at the newest published drawing, which was by then fast; it now keeps the newest exact one apart (`Published::exact`). (b) The "held" release came before the edit's `Changed`; it now follows it. |
| 3 | `filelife.py` (final) | **26 checks passed, all 5 scenarios** |
| 4 | `docops.py` | **17 PASS, "all scripts identical"** |
| 5 | first `oldhistory.py` | 23 identical, **2 failed** (anan, mudra1): the trimming difference below, flagged by a comparison that also compared `can_undo` at the step where it differs by construction; the check was corrected |
| 6 | `oldhistory.py anan mudra1` (after the fix) | 2 "trimmed differently"; the one entry Python keeps is identical |
| 7 | `roundtrip.py --table` (26 projects) | 26/26 equal |
| 8 | `roundtrip.py --with-history --table` | **26/26 equal**, with every folder's stored Python history in the stacks |
| 9 | `killloop.py --n 300` (angels) | **0 failures**; kept A 166, kept B 31, became A 28, became B 75 (87 finished) |
| 10 | `killloop.py --n 200 --project anand` | **0 failures**; kept A 125, kept B 26, became A 8, became B 41 (49 finished) |
| 11 | `killloop.py --n 100 --home` | **0 failures**; kept A 64, kept B 5, became A 9, became B 22 (28 finished); temp folder removed |
| 12 | `cargo check --release` in `native/app` | compiles |

The scenarios in `filelife.py`, each with a fresh `AXIBRIDGE_CONFIG_DIR` under
`<scratch>/stage2/filelife/`:

- **open-save.** angels' old folder opens untitled, clean, with Save As proposed at
  `<folder>.axibridge`. Its 4 stored entries attach after the drawing. Save is refused without a
  file. Save As renames the project (one undo step) and keeps a current drawing. An edit dirties;
  undo back is clean; redo is dirty. Save is clean again. A save right after an edit keeps a
  stale drawing, and a `drawing` event rewrites it. Reopen shows the stored drawing in 0 ms,
  with no further resolve event and no held layer, and an equal state. Undo works past the
  reopen. The old folder's file manifest is unchanged.
- **recovery.** A checkpoint leaves `document.json` byte-identical. kill -9, then reopen: the
  offer. Restore gives the edited state, dirty; Save removes `recovery.json`. The same with
  Discard keeps the saved state. A 0.3 s timer writes a point by itself and no second point
  without new work. SIGTERM writes a point and exits 143, and that point restores.
- **untitled.** A new document's checkpoint goes to `CONFIG_DIR/untitled/<id>.axibridge`. After a
  kill it is offered at the next start, restores equal and dirty, and Save As moves it out of the
  store. A second one is discarded: its package is removed and nothing is offered. The real
  `~/.axibridge/untitled` listing was the same before and after.
- **lock.** Two `axdoc session` processes on one package. The second is read-only (and `axdoc
  info` says the package is held). Its Save is refused; Save As to another file works and takes
  that file's lock. Save As over a file the other process holds is refused. Once the holder
  quits, the package opens writable.
- **held.** A package whose stored drawing of one layer was pointed at another valid piece. Its
  stored drawing is shown and today's exact resolve marks that layer `held`. Refresh shows
  today's drawing. In a new session, editing the held layer releases it.

## Old history against Python (`oldhistory.py`, 25 projects with `history/`)

23 projects are identical at every step: project JSON with types, every source block's bits,
`can_undo`/`can_redo`, refusals and rev deltas. The walk is undo through every stored entry and
one more (refused on both sides), redo, undo. **anan and mudra1** are "trimmed differently": with
the 500,000-point budget, Python keeps 1 of 4 entries and the document keeps 4. The kept entry is
identical. The cause: Python loads each entry's geometry as separate lists, so its budget counts
every copy. The document shares equal geometry, as Python's own in-session history shares it by
reference. That is a deliberate difference. The document's 3 older entries on those two projects
are not checked against anything.

## Sizes and times with the stored history (26 projects)

Same columns as phase A, plus "History s" (parsing `history/`) and "Undo" (undo/redo kept after
the edit script). Packages total 289 MB with history, against 193 MB without. anand grows from
50.7 to 81.0 MB, because its one stored entry's geometry differs from the current state's. Its
156 MB history parses in 0.20 s.

| # | Project | Old folder MB | Old w/o history MB | Package MB | Import s | History s | Undo | Resolve s | Save s | Resave s | Open: drawing s | Open: state s | Open: all s | Round trip |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Mosca 2 _ first encounter | 3.1 | 3.1 | 4.1 | 0.01 | 0.00 | 3/1 | 0.00 | 0.039 | 0.032 | 0.004 | 0.007 | 0.035 | equal |
| 2 | alar3 | 81.4 | 33.8 | 30.5 | 0.05 | 0.06 | 3/1 | 0.01 | 0.103 | 0.016 | 0.005 | 0.097 | 0.136 | equal |
| 3 | anan | 153.7 | 29.2 | 29.0 | 0.03 | 0.15 | 6/1 | 2.16 | 0.144 | 0.020 | 0.006 | 0.115 | 0.135 | equal |
| 4 | anand | 204.6 | 40.6 | 81.0 | 0.11 | 0.20 | 3/1 | 0.04 | 0.403 | 0.109 | 0.098 | 0.229 | 0.367 | equal |
| 5 | angels | 14.1 | 3.4 | 6.0 | 0.01 | 0.02 | 6/1 | 0.00 | 0.046 | 0.040 | 0.006 | 0.015 | 0.050 | equal |
| 6 | anim test | 7.1 | 7.1 | 5.5 | 0.02 | 0.00 | 2/1 | 0.07 | 0.057 | 0.027 | 0.015 | 0.040 | 0.041 | equal |
| 7 | earlobe | 5.0 | 2.1 | 2.7 | 0.00 | 0.01 | 6/1 | 0.00 | 0.027 | 0.022 | 0.001 | 0.009 | 0.021 | equal |
| 8 | ester | 12.6 | 2.0 | 3.5 | 0.01 | 0.02 | 6/1 | 0.00 | 0.041 | 0.036 | 0.003 | 0.006 | 0.046 | equal |
| 9 | first-compo-grammar | 3.4 | 0.4 | 0.6 | 0.00 | 0.01 | 6/1 | 0.00 | 0.022 | 0.014 | 0.001 | 0.002 | 0.005 | equal |
| 10 | firstcohen | 7.4 | 0.5 | 2.2 | 0.00 | 0.01 | 6/1 | 0.00 | 0.025 | 0.040 | 0.008 | 0.009 | 0.011 | equal |
| 11 | flat | 135.0 | 37.0 | 48.3 | 0.08 | 0.12 | 3/1 | 0.00 | 0.242 | 0.038 | 0.000 | 0.131 | 0.224 | equal, no drawing (not resolvable in Rust) |
| 12 | gest-3-incomplete | 4.8 | 0.5 | 0.6 | 0.00 | 0.01 | 6/1 | 0.00 | 0.031 | 0.017 | 0.001 | 0.002 | 0.006 | equal |
| 13 | mudra1 | 100.6 | 6.7 | 10.9 | 0.02 | 0.13 | 6/1 | 0.09 | 0.078 | 0.026 | 0.011 | 0.032 | 0.054 | equal |
| 14 | nibblepop | 9.4 | 1.6 | 2.2 | 0.00 | 0.01 | 6/1 | 0.00 | 0.025 | 0.013 | 0.003 | 0.006 | 0.011 | equal |
| 15 | pr0nch | 1.9 | 1.5 | 1.6 | 0.00 | 0.00 | 6/1 | 0.00 | 0.016 | 0.011 | 0.000 | 0.008 | 0.009 | equal |
| 16 | regimes-ce-A4 | 5.6 | 0.5 | 1.0 | 0.00 | 0.01 | 5/1 | 0.00 | 0.033 | 0.028 | 0.003 | 0.007 | 0.008 | equal |
| 17 | sentinel | 149.1 | 36.2 | 48.1 | 0.09 | 0.14 | 3/1 | 0.03 | 0.247 | 0.017 | 0.000 | 0.116 | 0.221 | equal, no drawing (not resolvable in Rust) |
| 18 | sketchywa | 0.6 | 0.2 | 0.3 | 0.00 | 0.00 | 4/1 | 0.00 | 0.055 | 0.016 | 0.001 | 0.001 | 0.003 | equal |
| 19 | stone | 6.6 | 3.7 | 4.2 | 0.00 | 0.00 | 6/1 | 0.45 | 0.023 | 0.016 | 0.002 | 0.019 | 0.020 | equal |
| 20 | study-morpho-1 | 2.2 | 0.2 | 0.3 | 0.00 | 0.00 | 6/1 | 0.00 | 0.021 | 0.011 | 0.001 | 0.001 | 0.003 | equal |
| 21 | t1 | 0.0 | 0.0 | 0.0 | 0.00 | 0.00 | 3/1 | 0.00 | 0.014 | 0.012 | 0.000 | 0.000 | 0.001 | equal |
| 22 | t2 | 0.0 | 0.0 | 0.0 | 0.00 | 0.00 | 3/1 | 0.00 | 0.015 | 0.012 | 0.000 | 0.000 | 0.001 | equal |
| 23 | t3 | 0.0 | 0.0 | 0.0 | 0.00 | 0.00 | 3/1 | 0.00 | 0.014 | 0.014 | 0.000 | 0.000 | 0.001 | equal |
| 24 | teste | 18.6 | 2.4 | 4.2 | 0.00 | 0.02 | 6/1 | 0.52 | 0.038 | 0.022 | 0.007 | 0.016 | 0.021 | equal |
| 25 | untitled | 2.5 | 0.3 | 0.4 | 0.00 | 0.00 | 6/1 | 0.00 | 0.036 | 0.019 | 0.001 | 0.003 | 0.006 | equal |
| 26 | yoyomah | 1.9 | 1.5 | 1.6 | 0.00 | 0.00 | 6/1 | 0.00 | 0.020 | 0.011 | 0.000 | 0.007 | 0.009 | equal |

## Choices made (phase B)

1. **`dirty` is a content id**: the state manifest's name, with assets and unreadable layers in
   it. It is computed after every committed command on the host thread. Blocks and assets hash
   once (cached), so the cost per edit is the project JSON plus capture snapshots.
2. **The app keeps stage 1's behaviour.** `Handle::start` (what the app calls) runs with no
   recovery timer, and `Replace` (the app's own import) attaches no stored history. Only
   `start_with(HostOptions::default())` (30 s) and `Command::Open` turn them on. Phase C opts the
   app in. Otherwise today's app would start writing unoffered packages into
   `~/.axibridge/untitled`.
3. **One new event variant** (`Event::File`), so the app needed one arm. `Event::Resolved`'s
   fields are unchanged (the app destructures it exhaustively).
4. **Save As renames the project to the file's stem** when they differ, as one undo step (B3 row
   20, as Python). The drawing then still counts as current (`same_drawing`: same layers,
   groups and geometry; only the name differs).
5. **Save As over an existing path** needs `replace`, refuses anything that is not a document,
   and refuses a document another app holds. **Save As carries the `saves` list** to the new
   file (data kept rather than dropped).
6. **The untitled package moves on Save As** by rename, keeping its recovery pieces. When a
   rename is impossible (the target exists, or another volume), a fresh package is written and
   the untitled package removed. Removing it on Save As or Discard is the one deletion besides
   `recovery.json`.
7. **Recovery-point placement.** Points go into the document's own package, or into the untitled
   store when it has none or is read-only. A point is skipped when the content equals the saved
   state or the last point. Restore keeps `recovery.json` until Save (D7: "Save removes it").
   An untitled package is locked while open, so a second app does not offer it.
8. **D6 (a).**
   - The check is the exact resolve of the opened state, compared layer by layer with the stored
     drawing; the fast pass is skipped while the stored drawing shows.
   - Previews never hold the layer being dragged.
   - "Edited" means the layer object or its geometry block is another object after the command,
     undo and redo included.
   - An edit made before the check finishes cancels it (the check's resolve goes stale): nothing
     is held.
   - A save while layers are held writes the held composite, which is what the canvas shows,
     and records `held`.
9. **H6.** A save with no exact drawing, or one of an earlier state, writes the newest exact
   drawing as `stale`, or none at all. The host rewrites the drawing when the exact one of the
   saved state lands, only while the document is still exactly that saved state. An edit before
   then leaves it stale, and the next save writes a fresh one.
10. **Old history.**
    - Staged documents in the stored entries are parsed documents, not SVG, so each history state
      gets the current state's staged documents.
    - Uploads come from the entry, shared when equal.
    - Equal geometry is shared across entries and with the current state.
    - The read runs after the drawing is shown and goes below any undo steps made meanwhile; a
      read for a document no longer open is dropped.
11. **Signals in `axdoc session`** use `signal(2)` and a socket pair, declared directly against
    the C library, as phase A did for `fsync`. The app keeps its own `engine::stop_on_signals`;
    phase C calls `Remote::checkpoint` from it.

## What is unverified (phase B)

- **The app** was only type-checked. None of this is wired to its UI (phase C), and nothing was
  tried by hand.
- **Power loss** remains out of reach, as in phase A. The `put_hashed` length check is unit
  tested with simulated short and empty files, not real cut power. A piece with the right
  length but wrong bytes is still skipped on save (`verify` and every read catch it).
- **D6 (a) on real module drift.** No module has changed since the packages were written, so the
  held path was tested only with a doctored stored drawing.
- **anan's and mudra1's 3 older stored entries** have nothing to compare against (Python trims
  them).
- **Recovery on SIGINT and SIGHUP** goes through the same handler and code as SIGTERM, but only
  SIGTERM was sent in the test.
- **The 30 s default timer** was tested at 0.3 s. Writing a point for `anand` costs about a save
  (0.1 to 0.4 s, on the host thread).
- **Opening from Finder (H5)** is phase C's spike.

# Stage 2, phase C: the app, agents, the check, docs (results, 2026-11-21)

`native/DOCUMENT.md` section K, tasks 11 to 16. Nothing was committed. `axibridge/` (the Python
app) and `native/engine/` were not changed.

## What was built, file by file

- **Task 11, the spike (H5), time-boxed, from source.** The pinned winit
  (`storytold/winit@a517b38`) delivers no open-file or open-URL event. Its `platform/macos.rs`
  says winit registers no application delegate, and it shows how an app registers its own
  (`application:openURLs:`). Neither Craft nor the egui fork registers one, so that route is
  open. It was not built: it needs objc2/objc2-app-kit as direct dependencies, and proving it
  takes a Finder double-click, which would open the app on Ian's screen. Recorded in DOCUMENT.md
  H5. File > Open and Open Recent are the ways in.
- `native/document/src/host.rs`:
  - `Command::Then { command, reply }` and `Remote::file(command, timeout)`: a file command that
    a caller on another thread waits for (the control channel).
  - The old folder's stored history is attached whenever `Document::open` made the document
    (`FileState::history_pending`), so `--open` of a folder attaches it too.
  - Save As's rename `Changed` carries the save's word.
- `native/document/src/file.rs`:
  - `openable(root)` lists a projects folder's documents and old folders.
  - `path_for(root, name)` prefers `NAME.axibridge` over the old folder `NAME`.
  - `discard_untitled(path)` refuses anything outside the untitled store or held by another app.
  - `discard_recovery` also serves the unkept-work question's Discard: it removes the package's
    `recovery.json` unless the package is open read-only.
  - `write_recovery_point` removes a point this session wrote once the document is clean again.
    This fixes the bug the check found (below). An earlier session's point is never touched.
  - One unit test extended.
- `native/app/src/server.rs`: `Change::File(FileOp)` with `FileOp` = New, Open(path), Save,
  SaveAs{path, replace}, Restore, Discard, Checkpoint, Refresh. Engine mode refuses it and keeps
  its HTTP calls. New outcomes `Outcome::File(facts)` and `Outcome::FileDone(what, info)`.
- `native/app/src/local.rs` (the document worker):
  - The host now runs with the 30 s recovery timer (`AXIBRIDGE_RECOVERY_SECONDS` overrides it for
    the check), switched on together with the offer UI in `file.rs`.
  - Opens go through `Command::Open` (a package, an old folder, an untitled package). An old
    folder whose first resolve is unsupported still falls back to engine mode, as in stage 1.
  - File ops map to host commands; host file events become `Outcome::File` and `FileDone`.
  - `recent()` and `remember()` keep `CONFIG_DIR/recent.json`; `save_path(name)`.
  - The "this build does not save" wording is removed.
- `native/app/src/file.rs` (the window's file basics), document-mode branches throughout:
  - **Save:** a document with no file, or open read-only, asks for a name. Save As proposes the
    imported folder's name, beside it.
  - **The unkept-work question's four answers:**
    - Save saves, and replaces only once `saved` has arrived; a failure or a cancelled prompt
      replaces nothing.
    - Continue with recovery writes a recovery point, then replaces.
    - Discard removes the document's recovery points, then replaces.
    - Cancel leaves everything as it is.
  - **Open:** lists documents and "(old project)" folders, with an "Other location…" button that
    opens the macOS folder panel (`AXIBRIDGE_OPEN_DOCUMENT_ANSWER` answers it in a script).
  - **Two offers:**
    - an opened package with a newer recovery point: "Restore unsaved work?" with Restore, Discard
      and Keep for later, shown once per open;
    - at start, the untitled store's documents: "Recover unsaved document" with Restore, Start
      fresh and Keep for later.
  - Open Recent rows.
- `native/app/src/prompt.rs`: in document mode Save As asks before replacing an existing document
  file other than its own, and cancelling the prompt cancels a waiting replacement.
- `native/app/src/main.rs`:
  - New commands: View > Update Drawing (D6 (a)) and File > Open Other Location….
  - Open Recent lists recent documents in document mode.
  - The title shows the document's name, the unsaved mark, and "(read-only)" when another app
    holds the package.
  - Close writes a recovery point when there is unkept work (a failed one asks to close again).
  - `--open` in document mode starts on a new document and opens on the host once the window is
    ready, so a package shows its stored drawing at once.
  - Untitled offers are shown at start.
- `native/app/src/engine.rs`: the signal thread calls `Remote::checkpoint` (10 s) for the open
  document before it exits, through `engine::set_document` (cleared on engine fallback).
- `native/app/src/control.rs` (task 14): `doc.file`, `doc.save`, `doc.save_as {name|path,
  replace}`, `doc.open {name|path, recovery_action}`, `doc.new {recovery_action}`. Replacing
  unkept work without `recovery_action` is refused, as the engine's `_guard_replacement` does.
  `save` is refused for a document with no file yet; `recover` writes a point; `discard` drops it.
- `native/app/bundle.sh` (task 13): `UTExportedTypeDeclarations` (`local.axibridge.project`,
  conforming to `com.apple.package`, extension `axibridge`, kind "AxiBridge Project") and
  `CFBundleDocumentTypes` (Editor, Owner, `LSTypeIsPackage`), plus `plutil -lint` of the plist.
- `axibridge_mcp/native.py`: `/api/project/save` maps to `doc.save` (with a name, to
  `doc.save_as` replacing, as the engine replaces a folder), `/api/project/load` to `doc.open`,
  `/api/project/new` to `doc.new`, `/api/projects` and `/api/recovery` to `doc.file`, and the
  state's `project_dir` is the document's path. `docs/MCP.md` follows. New file
  `tests/test_mcp_native.py`, 7 tests against a recording channel.
- `native/app/tools/check.py` (task 15), one broad path:
  - Step 14 keeps the agent edit and the unkept mark.
  - New step 14d, after the agent and replay steps, which read the session's log:
    1. Save on the imported fixture asks for a name and proposes `check-fixture` beside the folder.
    2. Save As `check-doc`.
    3. Eye on (dirty), eye off (clean again, by content).
    4. The package's drawing is exact.
    5. The old folder's `project.json` is unchanged.
    6. Quit, start again with `--open check-doc`: project and exact drawing equal to what was
       saved, clean, `can_undo`.
    7. Undo twice past the reopen (the rename, then the eye).
    8. The timer's point (2 s), then kill -9 and a restart: the offer; Restore gives the unkept
       project exactly; Save removes `recovery.json`.
    9. An edit, then SIGTERM: exit 143, a point written, `document.json` untouched; restart, the
       offer, Discard: the saved state, clean, the point gone.
  - Run.start appends to the app log across restarts; `AXIBRIDGE_RECOVERY_SECONDS=2`.
- Docs (task 16): `native/README.md` (document mode, the File menu, recovery, the check's path,
  the new answer variable); `native/BACKLOG.md` (stage-one items updated, a new "stage two: state
  after the build" section); `native/DOCUMENT.md` (H5 answered, stages 1 and 2 marked built,
  section K's status line).

## Commands run and their results

Every run of the app was the check's own: an isolated `AXIBRIDGE_CONFIG_DIR`, an isolated
projects folder, free ports (never 2942 and never 2943), the window in the back. `AxiBridge.app`
and any running "AxiBridge Native" were not touched. The bundle was built and not opened.
Afterwards `~/.axibridge` has no `untitled/` and no `recent.json`, and `~/AxidrawProjects` has
no `.axibridge` package.

| # | Command | Result |
|---|---|---|
| 1 | `cargo build --release` (app), first time | **failed**: borrow error in `prompt.rs` (scene borrowed while the prompt was held); fixed by taking the doc facts first |
| 2 | `cargo build --release` | **failed**: `METHODS: [&str; 19]` with 24 entries; fixed (this edit was the one interrupted; it had applied as intended) |
| 3 | `cargo build --release` | clean |
| 4 | `pytest -q tests/test_mcp_*.py` | 126 passed |
| 5 | check.py (document), run 1 | **1 fail, step 12 canvas select** ("empty paper clears the selection"): the stage-1 intermittent; nothing in the file code touches it; it passed in every later run |
| 6 | run 2 | **1 fail, step 14**: my assertion was wrong (the walk's earlier edits keep the document dirty); the clean-by-content check moved into 14d |
| 7 | run 3 | **1 fail, 14d**: the status ended on "renamed": Save As's rename `Changed` was shown after the save's word; the host now gives it the save's word (`saved`) |
| 8 | run 4 | **1 fail, 14d**: undo past the reopen expected the eye, but the last saved step is the Save As rename; the check now undoes twice |
| 9 | run 5 | 19 passed, 0 failed; pictures looked at (below) |
| 10 | runs 6, 7 | 19/19 each |
| 11 | run 8 | **1 fail, 14d**: `edit.undo` disabled after the reopen, because the recovery offer was open. **A real bug:** a point the 2 s timer wrote while the eye was on survived the eye going off (clean again), and the next open offered work nobody had any more. Fixed in `write_recovery_point` (a stale own point is removed once clean), with a unit test |
| 12 | runs 9, 10, 11 (final binary) | **19/19, 19/19, 19/19** (about 30 s each) |
| 13 | `check.py --engine` (final binary) | **16/16** |
| 14 | `pytest -q tests/test_mcp_*.py` (final) | **126 passed** |
| 15 | `docops.py` (final) | **17/17, "all scripts identical"** |
| 16 | `filelife.py` (final) | **26 checks, all scenarios passed** |
| 17 | `cargo test --release` (document, final) | **18 passed** |
| 18 | `native/app/bundle.sh` (final) | built `dist/AxiBridge Native.app`; `Info.plist: OK`; not opened |

**Intermittent failures, as they were:**
- One canvas-click failure (run 1, step 12) in the eleven document runs; the same step passed in
  the other ten.
- The OS-pointer counts per run (3 to 43) are focus changes as the check takes and gives back the
  keys.

## The pictures (looked at)

- **The saved document** (run 5, `16-saved-document.png`): titled "check-doc" with no unsaved
  mark, status "visibility" (the eye toggle that came back to clean), the polygon hidden as
  saved.
- **The reopened document** (`17-…`): the same layers and drawing, status "opened (26 ms)", no
  unsaved mark.
- **The recovery offer** (`18-…`): "Restore unsaved work?" — "This document has changes from
  2026-11-20 23:48:33 UTC that were never saved…", with Discard, Keep for later and Restore.
- **Failures:** run 1's `failed-12.png` showed the selection box still on Check depth after the
  empty-paper click. Run 3's `failed-14d.png` showed the save done (title check-doc, clean) with
  the status reading "renamed".

## Choices made (phase C)

1. **H5 is answered "no" from the source** rather than with a bundle opened on screen, which the
   rules exclude. The custom-delegate route is written down, not built.
2. **`--open` opens on the host after the window is up** (not before, as stage 1 did), so a
   package shows its stored drawing at once and an old folder attaches its history. The window
   shows the empty document for the moment the open takes.
3. **The 30 s timer and the offers came together** (rule 3). Command::Open is used for every app
   open; `Command::Replace` stays for compatibility but the app no longer sends it.
4. **Save As goes into the projects folder** (D2 (a)), or beside the imported folder when that
   is where it came from (D8). Its name is `folder_of(name)` as the engine's. A document file
   that exists is replaced only after the prompt asks. Saving into an arbitrary place (a save
   panel) is not built; "Other location…" is for opening.
5. **The unkept-work question:**
   - Save waits for `saved` before replacing; a document with no file goes through Save As first.
   - "Continue with recovery" writes a point (into the document's package, or the untitled store).
   - Discard also removes the document's recovery points, so it is not offered again.
6. **"Keep for later"** leaves the point; the offer comes back at the next open or start.
7. **Agents:**
   - A file command blocks the window's thread until the host is done, as `doc.apply` already did
     (anand's save is about 0.3 s).
   - `doc.save_as` with a name replaces a document of that name without asking, as the engine's
     Save with a name replaces a folder. The window's own Save As asks.
8. **Close** writes a recovery point (20 s timeout); a failure holds the close once with the
   reason, and closing again quits. **Signals:** a 10 s timeout, then exit 128 + n, as before.
9. **The old-history status word is silent** (Undo simply reaches further), so it never
   overwrites a word the user or the check is waiting on.
10. **The check's recovery timer is 2 s** (`AXIBRIDGE_RECOVERY_SECONDS`); the app's default is
    30 s.

## What Ian should try by hand

Open the app the usual way (`native/app/bundle.sh`, then open `dist/AxiBridge Native.app`); it
uses the real `~/AxidrawProjects` and `~/.axibridge`.

1. File > Open…: the list shows the projects folder's old projects marked "(old project)". Open a
   copy-worthy one (angels or teste). Edit something; the title gets the unsaved mark.
2. File > Save: it asks for a name and proposes the folder's. Save. `<name>.axibridge` appears
   beside the old folder (a folder in Finder until Launch Services knows the app), and the old
   folder is unchanged.
3. Quit, start again, File > Open Recent (or Open…, which now lists the document): the drawing
   shows at once, and Undo reaches back past the reopen into the session before it, and into the
   folder's old history.
4. Edit, wait over 30 s, then force-quit the app (Activity Monitor). Start it again and open the
   document: "Restore unsaved work?" appears. Try Restore, and another time Discard.
5. Edit a New document without saving, wait 30 s, force-quit, start again: "Recover unsaved
   document" lists it.
6. The unkept-work question on New or Open, with each of its four answers.
7. Open a document in two windows at once (start a second copy): the second says "(read-only)",
   and its Save asks for a new name.
8. Open sentinel or flat: they still open in engine mode, as before.

## What only Ian can judge

- **The words and placement** of the two recovery dialogs, the unkept-work question in document
  mode ("Replace unsaved document?"), the "(old project)" marking, and "Open Other Location…" as
  a menu item and a button.
- **Whether 30 s is the right recovery interval**, and whether a document's points should also
  be offered when it is opened from Open Recent (they are; it is the same open).
- **Save As defaults:** into the projects folder or beside the imported folder. And whether he
  wants a real macOS save panel.
- **The bundle's document type:** that Finder shows `.axibridge` as one "AxiBridge Project" file
  once he has opened the app. This was not checked, since the bundle was not opened.
- **Whether opening from Finder (H5)** is worth the custom-delegate work.
- **The D6 (a) status line** ("N layer(s) keep their saved drawing…", View > Update Drawing): it
  has only been seen in a test, never on a real module change.

## What is unverified (phase C)

- **The bundle** was built and its plist linted, but never opened. Launch Services registration
  and the Finder appearance are untested.
- **Open Other Location…** was not driven by the check. Its answer variable exists; the macOS
  panel itself is untested.
- **The read-only title and Save refusal across two app windows** was tested at the library level
  (filelife, two `axdoc session` processes), not with two app windows.
- **The untitled offer at start** was tested through the host (filelife), not in the app's
  dialog.
- **Continue with recovery and the four-answer question in document mode** were not driven by
  the check; the code path is shared with the tested Save, recovery and Discard paths.
- **Agent file commands** were tested by unit tests of the mapping, and indirectly by the check's
  agent step (no file call there). `doc.save` and `doc.open` were not run against a live window
  by an MCP client.
