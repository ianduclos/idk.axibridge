# RESULTS-rsperf: speed in the Rust engine (2026-11-23)

Branch `native/rsperf`, from `main` at 2dc1c67 (no port branches merged). Two gain sources
were asked for: (1) pure-Rust polygon work instead of GEOS in the hot paths, (2) running
across cores. Decided with the orchestrator: **every new route is Fast-only** (the app's
live drag path: `native/document` resolves Fast while a dial moves, Exact about a second
after). **Exact stays GEOS and bit-identical to Python**, so plotting, estimates and the
parity harnesses are unchanged and nothing is marked `cases.APPROXIMATE`.

Switches: `AXENGINE_GEOS=1` (or `all`) turns every route here off, so Fast uses GEOS again.
A comma list turns off single routes: `occlusion`, `hatch_fill`, `offset_fill`.
`AXENGINE_PROF=1` prints the compositor's phase timings (and the tween pass) on stderr.
Code: `src/geom/rpoly.rs` (the routes and switches), `src/geom/fast.rs`
(`EdgeMask::new_any`), `src/compose.rs` (`build_mask_lazy`, `Mask::Lazy`, `Cancel`),
`src/tween.rs` (`materialize_all_memo`).

## Step 1: what was slow, and where the time went (measured before any change)

All cores, 12-core Mac under a load average of 3 to 12. `parity/bench_perf.py` (every module:
Python / Rust 1 thread / Rust all cores / Rust Fast) and `parity/bench_resolve.py`. Profiles
were taken with macOS `sample`, bucketed per GEOS C-API entry point.

| # | what | Rust (all cores) | where the time goes | gain that applies |
|---|---|---|---|---|
| 1 | Fast compositor, occluded documents (live drag) | anan 337 ms, teste 156; occluder edit 216 / 132 ms | GEOS `unary_union` of each mask's stroke bands, plus the serial chain of channel unions (i_overlay). Threads were ~11% busy | (1): no unions at all (lazy masks) |
| 2 | Exact compositor | anan 2.2 s (1.9 s channel unions), occluder edit 1.8 s | serial GEOS channel-union chain | none allowed (bit-identical). The app's resolver ran this pass to the end even after a new edit; fixed by cancelling it (below) |
| 3 | tween materialisation (anan) | 78 ms of every 153 ms Fast resolve | regenerating the tween's image source and effect stack on every resolve | neither (a memo); taken since it is in the live path |
| 4 | `hatch_fill` 200k | 590-720 ms (Python 690-1170) | 85% GEOS `symmetric_difference` fold of the input shapes | (1) |
| 5 | `offset_fill` 200k / real (stone) | 390-680 ms / 390 ms | synthetic: the same fold (65%); real: GEOS erosions, already parallel per level | (1) for the fold only |
| 6 | `invert` 200k | 2.5 s Exact, 0.53 s Fast | GEOS `unary_union` (Exact), i_overlay union of 200k-point bands (Fast) | not taken: real calls are 1.5 ms |
| 7 | `ribbon` 200k | 1.2 s | GEOS `unary_union` per path, serial | not taken: real call 0.01 ms |
| 8 | `fat_tube` solid 200k | 230 ms | per-path buffers (parallel) and one `unary_union` | not taken (synthetic only) |
| 9 | `misremembered` (teste) | 489 ms | pure Rust, one thread, not GEOS | not looked at (a source, not edited live) |
| 10 | `flowfield` 400x400 | 253 ms | one thread; each streamline depends on the ones before | not applicable |

Everything else measured 10-900x faster than Python already (bench_perf table in the
step-1 report; most image and loop modules run in single milliseconds).

## What was done

### A. Lazy occlusion masks (Fast compositor), `occlusion`

An occluder's mask is now its fill polygon plus every stroke band, kept as separate
polygons and **never unioned**. The clipper (`EdgeMask::new_any`) counts parity per
polygon, and a point is inside when it is inside any of them. A channel is a list of masks,
and a receiver is clipped by each mask in turn (line − A − B = line − (A ∪ B): a line only
changes state where it enters or leaves the union). No polygon union runs anywhere in Fast
occlusion. A nonzero occlusion margin falls back to building the union as before, because
a negative margin is not a per-piece buffer. The GEOS fallback for self-touching paths
unions only the nearby pieces.

- Output: **closer to Exact than the old Fast route**. Every real project is within
  1.2e-13 mm of Exact, with no unmatched pieces (the old Fast route was up to 2.8e-6 mm off).
- Speed, Fast full resolve: anan 337 → 121 ms, teste 156 → 92, mudra1 47 → 44.

### B. `hatch_fill` (Fast), `hatch_fill`

- The scan rows come from one edge-bucketed sweep (`rpoly::scan_rows`) instead of a GEOS
  `intersection` per row. A row passing exactly through a vertex asks GEOS, as Exact does
  (GEOS's boundary rule decides there).
- When the filled shapes cross each other a lot (`rpoly::crossing_heavy`: more pairs with
  partly overlapping boxes than max(64, shape count)), the even-odd region is built by one
  i_overlay overlay (64-bit grid, collinear vertices kept, OGC output) instead of the
  quadratic `symmetric_difference` fold. Otherwise the fold is cheap and stays GEOS's, so
  `connect_strokes`' greedy joins see GEOS's rings.
- The inset `buffer(-inset)` and the centroid stay GEOS.
- Speed (Fast): 200k defaults 626 → 46 ms (Python 693 ms: 15x, was 1.2x); cross + connect
  701 → 56 ms; spacing 0.3 737 → 44 ms.
- Output: `parity.py --fast`, 61 cases, all identical or within, worst 1.3e-13 mm.
- Tried and dropped: i_overlay for the inset and a Rust centroid. They shifted the rows
  slightly, and a stroke near `min_stroke` or a greedy join then flipped (1 to 2 mm, 4 cases).

### C. `offset_fill` (Fast), `offset_fill`

The same `crossing_heavy` rule decides between one i_overlay overlay and the GEOS fold for
the region; the erosions, the opening and ring simplification stay GEOS.

- Speed (Fast): 200k defaults 713 → 162 ms (Python 1084 ms: 6.7x, was 1.7x); round_center
  777 → 172; spacing 0.5 / 80 rings 834 → 223. The real stone call is unchanged (≈ 460 ms,
  all GEOS erosions).
- Output: within tolerance on every harness case. Below the threshold the region is GEOS's,
  so it is identical.
- Why the threshold: ring simplification depends on where a ring starts, and i_overlay starts
  rings elsewhere. On stone (72 nested image contours) the one-overlay region moved
  simplified rings by up to 0.56 mm (171 pieces past 0.05 mm) and saved no time. On anan's
  `offset_fill` it moved medial-tail tips by 0.17 mm.
- Tried and dropped: i_overlay's polygon offset for the erosions, 3-40x **slower** than GEOS's
  buffer (round_center: 29 s against 0.7 s). Per the orchestrator, erosions stay on GEOS.

### D. Tween memo (both modes, identical output)

Each tween's materialised geometry is kept in the Resolver's LRU store (`Kind::Tween`). Its
key covers everything materialisation reads: the tween and every layer of its reference
closure (JSON and parsed effects, transform, group and seed, plus current geometry), groups,
page, times, pen diameter and asset version. An edit to a tween's endpoint misses;
`bench_resolve.py` now checks that edit too.

### E. Cancelling a stale Exact pass (`native/document/src/host.rs`, the one change outside the engine)

The resolver thread ran the idle Exact pass to completion even when a new edit or drag
arrived, then discarded its drawing as stale, so the next preview waited (anan: up to 2 s).
`ResolveOptions.cancel` (`compose::Cancel`) now stops a resolve at its next check: between
phases, per layer, per channel merge and per receiver clip. A GEOS call already running
finishes first. `post_job` sets the flag only when the running Exact pass is of another
revision, i.e. exactly when its result would be discarded anyway.

- Plot and estimates read only `Published::exact_current`, the newest revision's exact
  drawing, and never a Fast or stale one.
- Test: `host::cancel_tests` makes an Exact pass slow, edits during it, and checks that the
  edit's preview arrives at once, the old revision's exact drawing never lands, and the new
  one's does. Without the cancel it fails ("the preview waited 3.0 s").

## Live numbers (one-parameter edit after a warm resolve, `bench_resolve.py`, min of 5)

| project | edit | Fast before | Fast after | Exact (unchanged) |
|---|---|---|---|---|
| anan | occluder | 216 ms | **26 ms** | 2.0 s (now cancellable) |
| anan | mid-stack | 23 ms (45 under load) | **22 ms** | 24 ms |
| teste | occluder (under a region) | 132 ms | **74 ms** | 345 ms |
| mudra1 | occluder | 22 ms | 19 ms | 76 ms |
| stone | its only layer (`offset_fill`) | 359 ms | ≈ 440 ms (unchanged route, noisy machine) | 432 ms |

Full Fast resolve, load + resolve: anan 359 → ≈ 150 ms, teste 145 → 91 ms. Every edited
resolve is byte-identical to an uncached one.

## Proof

- Exact: `parity.py offset_fill hatch_fill invert fat_tube` all bit-identical; `--compose`
  0 projects differ; `--tweens` 160 identical.
- Fast: `parity.py --fast` (now also runs `hatch_fill` and `offset_fill`). Modules: 139 cases,
  0 FAIL, worst 2.4e-6 mm (invert, unchanged). Synthetic projects: 40 cases, 0 FAIL, worst
  6.4e-14 mm. Real projects: 24 cases, 0 FAIL, worst 8.6e-14 mm. No case exceeded 0.01 mm, so
  no pictures and no contact sheets were needed (`parity/sheets-rsperf/` not created).
- `cargo test --release` (engine) and the document suite in release pass. In a debug build,
  2 gesture tests trip an underflow in `gesture/handdrift.rs`; `main` already has that fix
  (d12c91e) and this branch predates it.
- `axengine stress anan 10 --fast`: 1 distinct output. Parallel parts keep ordered joins and
  no shared RNG.

## Not done

- Exact-mode speed: the channel-union chain (anan 1.9 s) and GEOS clips must stay
  bit-identical. Only cancellation was changed.
- Erosions and buffers (`offset_fill` levels, mask stroke bands, `fat_tube`, `invert` bands):
  i_overlay is slower than GEOS here; Clipper2 (clipper2-rust) was not tried (orchestrator:
  leave erosions on GEOS).
- An i_overlay fill fold inside masks (60 ms against GEOS's 55 on teste) and row-sorted ray
  casting in the clipper (identical output, but clips 64 → 84 ms): measured slower, reverted.
- `invert` / `ribbon` / `fat_tube solid` union cost: synthetic-only; real calls are milliseconds.
- The port branches (`native/rsfx`'s `offset_fill_v2` and bitmap blocks, `native/rsgen`'s
  `text_fill`) are not on this branch. `offset_fill_v2` would take the same region switch once
  merged.
- teste's remaining Fast time: the fill depth-rule fold in its large mask (≈ 50 ms, GEOS) and
  its region mask union.
