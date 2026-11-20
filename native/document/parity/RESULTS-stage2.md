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
