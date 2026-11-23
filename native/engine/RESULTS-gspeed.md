# Gesture Studies: what a fast mode buys (branch native/gspeed, 2026-11-23)

Ian asked for a speed experiment on the Rust Gesture Studies port: "for the non bit exactness in
gesture studies id like contact sheets". The exact port (GESTURE-PORT.md) reproduces numpy, scipy,
Accelerate and GEOS step for step and draws Python's drawings bit for bit. This file measures where
its time goes (step 1), what a fast mode behind `AXENGINE_GFAST=1` changes (step 2), and shows the
result per study, exact against fast (step 3).

**Decision (2026-11-23): the fast mode is the default.** Ian looked at the sheets and said yes.
Gesture Studies now draw fast unless `AXENGINE_GFAST=0` is set, which restores the exact path, bit for
bit. The parity harnesses pin the exact path (`parity/common.py` sets `AXENGINE_GFAST=0` before any
engine starts), so `parity/gesture.py` and `parity.py` keep checking Python's bits; the crate's unit
tests default to exact as well. `parity/gspeed_check.py` checks the fast mode against the exact one and
fails when a study drifts beyond what the approved sheets showed (see "Guarding the drift" at the end).

Machine: this Mac, shared and busy (load 10 to 16 on 12 cores during every run), so absolute times
carry noise of tens of percent; every comparison below was run back to back.

## Step 1: where the exact port's time goes

**Method.** Every built-in study that draws in Rust (30 of 31; the sampler is not ported), at its
defaults, over 8 seeds (7000 + 101 i; a study without a seed control is forked with its recipe's
seed set): `parity/gspeed_cases.py` writes the cases, `target/release/gspeed` times each once
(`src/bin/gspeed.rs`). Each study is first drawn once at seed 1, untimed, so the library is loaded
as on an open bench; a timed case then starts with the per-process memos holding other seeds' work,
as a seed edit does. (A second run of the same case hits the clothoid fit memo: shape_atlas drops
from 19 s to 70 ms, so a min-of-N timing would hide the slowest study entirely.) Python: the same
params through `GestureStudiesSource().generate`, first two seeds, one process (`parity/gesture.py`'s
`python_run`), so its first case also pays for loading. Where the time goes: macOS `/usr/bin/sample`
attached for 8 s while `gspeed --loop` draws the study's seeds in turn (`parity/gspeed_profile.py`),
self samples bucketed by symbol, idle pool threads removed. CPU is the whole process's, so a study
that already runs in parallel (the nib renderer per mark) shows CPU above wall.

### Per study (exact path, ranked by total CPU over the 8 seeds)

| # | study | Python s | Rust exact, wall median (max) | CPU median | share of all CPU | x Python | where its CPU goes (samples) |
|---|---|---|---|---|---|---|---|
| 1 | shape_atlas | 44.04 | 19.268 (20.532) | 20.583 | 63.7 % | 2.3 | clothoid fit 34%, Accelerate (BLAS / LAPACK) 30%, other: start_wqthread 12% |
| 2 | two_voices | 3.31 | 1.407 (2.760) | 2.434 | 8.6 % | 2.3 | k-NN query (regime::Knn) 36%, GEOS 30%, malloc / free / memmove 22% |
| 3 | ledger_straight | 12.13 | 1.941 (4.000) | 2.096 | 8.3 % | 6.2 | clothoid fit 31%, Accelerate (BLAS / LAPACK) 28%, other: start_wqthread 19% |
| 4 | danced_chain | 4.30 | 1.145 (1.421) | 1.936 | 6.4 % | 3.8 | GEOS 37%, k-NN query (regime::Knn) 27%, malloc / free / memmove 22% |
| 5 | merged_shadow | 0.88 | 0.562 (0.905) | 0.561 | 2.0 % | 1.6 | GEOS 64%, cKDTree port (kdtree.rs) 13%, malloc / free / memmove 13% |
| 6 | arch | 2.54 | 0.449 (0.820) | 0.477 | 1.7 % | 5.6 | GEOS 43%, malloc / free / memmove 13%, scipy ports (scipy.rs) 13% |
| 7 | limb_signs_levitation | 0.91 | 0.432 (0.622) | 0.447 | 1.4 % | 2.1 | GEOS 63%, malloc / free / memmove 18%, k-NN query (regime::Knn) 6% |
| 8 | limb_signs | 1.35 | 0.361 (0.460) | 0.393 | 1.3 % | 3.7 | GEOS 65%, malloc / free / memmove 16%, k-NN query (regime::Knn) 5% |
| 9 | annotated_page | 3.46 | 0.262 (0.313) | 0.371 | 1.3 % | 13.2 | GEOS 27%, numpy kernels (npmath) 26%, malloc / free / memmove 16% |
| 10 | conversation | 1.41 | 0.126 (0.150) | 0.251 | 0.9 % | 11.2 | GEOS 41%, malloc / free / memmove 21%, numpy kernels (npmath) 15% |
| 11 | chorus | 0.85 | 0.217 (0.250) | 0.271 | 0.9 % | 3.9 | GEOS 44%, malloc / free / memmove 17%, k-NN query (regime::Knn) 12% |
| 12 | three_voices | 0.71 | 0.066 (0.072) | 0.258 | 0.8 % | 10.7 | GEOS 46%, malloc / free / memmove 29%, numpy kernels (npmath) 4% |
| 13 | brood_gallery | 0.36 | 0.038 (0.044) | 0.248 | 0.8 % | 9.3 | GEOS 63%, malloc / free / memmove 22%, numpy kernels (npmath) 2% |
| 14 | leaf_miner | 0.18 | 0.139 (0.178) | 0.139 | 0.5 % | 1.3 | GEOS 79%, malloc / free / memmove 12%, other: std::vector<double>::insert(std::__wrap_iter<double const*>, 1% |
| 15 | listen | 0.74 | 0.072 (0.115) | 0.072 | 0.2 % | 10.2 | numpy kernels (npmath) 35%, GEOS 18%, handdrift::drift_line_full 15% |
| 16 | bold_swell | 0.13 | 0.072 (0.093) | 0.072 | 0.2 % | 1.8 | GEOS 73%, malloc / free / memmove 16%, other: std::vector<double>::insert(std::__wrap_iter<double const*>, 2% |
| 17 | swell_answer | 0.17 | 0.068 (0.090) | 0.067 | 0.2 % | 2.5 | GEOS 69%, malloc / free / memmove 15%, numpy kernels (npmath) 3% |
| 18 | swell_sentence | 0.15 | 0.058 (0.086) | 0.057 | 0.2 % | 2.6 | GEOS 60%, malloc / free / memmove 14%, numpy kernels (npmath) 10% |
| 19 | found_ground | 0.41 | 0.049 (0.053) | 0.049 | 0.2 % | 8.3 | GEOS 32%, malloc / free / memmove 22%, numpy kernels (npmath) 20% |
| 20 | river_zoom | 0.04 | 0.024 (0.025) | 0.024 | 0.1 % | 1.8 | numpy kernels (npmath) 65%, scipy ports (scipy.rs) 20%, libm 5% |
| 21 | specimen_plate | 0.32 | 0.021 (0.024) | 0.021 | 0.1 % | 15.0 | numpy kernels (npmath) 45%, handdrift::drift_line_full 15%, handdrift::Grammar::draw 14% |
| 22 | drawing_and_measure | 0.25 | 0.020 (0.022) | 0.020 | 0.1 % | 12.5 | numpy kernels (npmath) 46%, handdrift::drift_line_full 16%, handdrift::Grammar::draw 14% |
| 23 | rechain | 0.35 | 0.020 (0.021) | 0.020 | 0.1 % | 17.9 | numpy kernels (npmath) 49%, handdrift::drift_line_full 16%, handdrift::Grammar::draw 16% |
| 24 | numbered_atlas | 0.26 | 0.019 (0.022) | 0.019 | 0.1 % | 13.7 | numpy kernels (npmath) 47%, handdrift::drift_line_full 16%, handdrift::Grammar::draw 15% |
| 25 | hand_drift | 0.31 | 0.018 (0.021) | 0.018 | 0.1 % | 17.2 | numpy kernels (npmath) 49%, handdrift::drift_line_full 17%, handdrift::Grammar::draw 16% |
| 26 | morphing_belt | 0.20 | 0.013 (0.017) | 0.012 | 0.0 % | 15.5 | handdrift::drift_line_full 32%, scipy ports (scipy.rs) 24%, numpy kernels (npmath) 20% |
| 27 | margin_chart | 0.16 | 0.010 (0.012) | 0.010 | 0.0 % | 15.8 | numpy kernels (npmath) 40%, handdrift::drift_line_full 20%, handdrift::Grammar::draw 12% |
| 28 | river_taxonomy | 0.16 | 0.009 (0.010) | 0.009 | 0.0 % | 17.7 | numpy kernels (npmath) 27%, handdrift::drift_line_full 24%, malloc / free / memmove 11% |
| 29 | dance_triptych | 0.09 | 0.004 (0.004) | 0.004 | 0.0 % | 20.6 | numpy kernels (npmath) 21%, malloc / free / memmove 19%, kitnext::place_labels 13% |
| 30 | dance_atlas | 0.03 | 0.002 (0.002) | 0.002 | 0.0 % | 17.6 | malloc / free / memmove 26%, kitmeasure::index_on_drawing 19%, GEOS 11% |

### Ranked over all studies (CPU-weighted sample shares)

| # | where | share of all exact CPU | share without shape_atlas | studies it is in |
|---|---|---|---|---|
| 1 | the clothoid fit's own Rust (model columns, caches, the greedy knot search) | 24.3 % | 7.1 % | shape_atlas 89 %, ledger_straight 11 % |
| 2 | Accelerate (dsyrk Gram, dgesv solves, ddot) inside that knot search, plus its pool threads (`start_wqthread` 9.5 %) | 31.1 % | 10.7 % | shape_atlas, ledger_straight |
| 3 | malloc / free / memmove | 13.2 % | 17.4 % | shape_atlas, two_voices, danced_chain |
| 4 | GEOS (hull unions, buffers, erosions, differences) | 11.5 % | 31.7 % | two_voices, danced_chain, merged_shadow, limb_signs x2, arch, the swell trio, galleries |
| 5 | the 64-nearest query of the nib's fill attribution (`regime::Knn`) | 5.3 % | 14.3 % | two_voices 58 %, danced_chain 33 % |
| 6 | numpy kernels (introselect, pairwise sums, interp) and the line engine (`handdrift`) | 2.1 % | 5.4 % | annotated_page, arch, conversation, hand_drift |
| 7 | Pillow raster (the chain's coverage mask) | 0.8 % | 2.2 % | two_voices, danced_chain |
| 8 | scipy ports (gaussian_filter1d, morphology) | 0.7 % | 1.9 % | arch, two_voices, danced_chain |
| 9 | the cKDTree port | 0.3 % | 0.8 % | merged_shadow |

**Reading it.** The claim "only about 3 times faster than Python" holds for the heavy studies and not
the light ones: 15 of 30 studies are 8 to 20 times faster than Python, and they already take 1 to 70
ms. The slow third is slow for one of three reasons, each a numpy-faithful choice:

1. **shape_atlas and ledger_straight** (19 s and 2 to 4 s cold): every chart stroke is fitted by a
   greedy knot search that rebuilds and solves a dense least-squares system through Accelerate for
   every candidate move, one stroke after another, as Python does.
2. **The nib renderer** (two_voices, danced_chain, chorus, the limb_signs pair, three_voices,
   conversation, annotated_page; 0.1 to 2.8 s): GEOS unions of thousands of convex hulls, a chain of
   sequential `-pen` erosions, and a 64-nearest query per fill point that keeps a sorted vector
   (memmove) to reproduce cKDTree's tie order.
3. **GEOS-bound modules** (merged_shadow, the galleries, the swell trio, arch's found_play): unions
   of many small polygons and buffers, the same calls in the same order as shapely.

## Step 2: the fast mode

**The switch.** The fast mode unless `AXENGINE_GFAST=0` is in the environment, read once
(`gesture::gfast::on()`; `gfast::set` overrides it for a harness, a test or an app; unit tests default
to exact). (Until Ian's decision the default was the other way round, `AXENGINE_GFAST=1` to opt in;
every measurement above and below was made by setting the variable explicitly, so it holds either way.)
Every fast variant lives in a new
file (`src/gesture/gfast.rs`, `src/gesture/clothoid_fast.rs`) and is chosen by one `if gfast::on()`
line, or one call through a `gfast` wrapper that makes the exact call when the switch is off, at the
top of the exact function it replaces. With the switch off nothing new runs and the exact path is
byte-identical (checked below). Within the fast mode the output does not depend on the thread count:
parallel work is collected in input order, i_overlay's unions fold a tree of fixed 64-piece chunks,
and the fill levels are computed in fixed batches of 8.

**What it changes**, by where step 1 found the time (each item names the exact function it replaces):

| # | where | exact (numpy / shapely-faithful) | fast | output |
|---|---|---|---|---|
| 1 | hand-drawn charts: `kitdrawn::hand_drawn` (shape_atlas, ledger_straight, numbered charts drawn_by) | one clothoid fit per stroke, in stroke order, inside the restyle loop that also draws the stroke's random tokens | every stroke the loop will restyle is fitted first, in parallel, into `fit_stroke`'s own memo; the loop then runs unchanged and finds each fit made. A fit draws no random number, so the random stream is untouched | **identical**: same fits, same order of random draws |
| 2 | the clothoid knot search: `clothoid::Model::sse` | per candidate knot set, the dense (n, m + nf) design matrix rebuilt, its Gram by Accelerate `dsyrk`, solved by `dgesv` (n about 670 samples, about 66 unknowns on ledger_straight) | the Gram entries between the model's cached unit columns are reused from the previous candidate (a move changes a knot or two, so a few columns) and from a pair memo by column id; Cholesky in Rust; the residual formed from the columns (`clothoid_fast.rs`) | same normal equations, other rounding; a knot decision flips only when two candidates' errors are within rounding |
| 3 | the nib renderer's fill: `regime::fill_paths` | a chain of `-pen` erosions, one after another; per fill point the 64 nearest samples in cKDTree's tie order (a sorted vector, memmove per insert) | every inset level eroded from G itself (`G.buffer(-depth)`: the same region up to the arcs' vertices) in parallel batches; the rings of all levels attributed in parallel; a k-d tree with a bounded max-heap on plain squared distance (ties in any order) | levels within GEOS's arc tolerance; an attribution can pick another sample on a near tie |
| 4 | the nib renderer's hulls: `regime::hulls` | a GEOS MultiPoint of both stadium ends, `convex_hull`, per pair | Andrew's monotone chain in Rust, in parallel | the same hull, vertices in another order |
| 5 | polygon unions: `regime::geom_parts` (G and F), `penrender::touch_up` (coverage), `kitmeasure::merged_rings` (merged_shadow) | GEOS `unary_union` | i_overlay's union over a fixed tree of 64-piece chunks, in parallel (`geom::fast::union_many`, the compositor's Fast route: within ~1e-7 mm of GEOS) | rings start elsewhere, vertices within ~1e-7 mm |
| 6 | per-piece GEOS buffers: `touch_up` (each drawn path), `merged_rings` (each triangle and disc) | one by one | the same calls in parallel (read-only views), in order | identical calls |
| 7 | touch-up lanes: the tail of `penrender::touch_up` | hole after hole | each hole's lanes in parallel (the same calls), in order | identical calls |
| 8 | the gallery tube: `kitmods::trail_gallery` (leaf_miner, brood_gallery) | a GEOS disc per sample (`Point.buffer`, quad_segs 10), `unary_union` | the same 40-gons made in Rust, one i_overlay union | the tube within ~1e-7 mm, vertex order other |
| 9 | the swell sweep: `kitswell::sweep` (bold_swell, swell_answer, swell_sentence) | GEOS discs, pairwise `union` + `convex_hull`, `unary_union` | discs and pair hulls in Rust, in parallel, one i_overlay union | the same region |
| 10 | dial edits: `kitnib::nib` | every mark re-rendered | a per-mark memo of the nib's inks, keyed by a 128-bit hash of everything the renderer reads (points, r / phi / W / M, style, pen, voice role); 4 million points at most | identical to rendering again |

**Kept as they are, on purpose.**

- The line engine (`handdrift`: `Grammar::draw`'s introselect `argpartition`, pairwise sums). Its
  ORDER of the k nearest decides which token `rng.integers(k)` picks, so any faster selection gives a
  different line from the first token on: the same kind of drawing, but no longer a sibling of the
  exact one for the same seed. It is 20 ms a line anyway.
- Every random stream: no variant draws, skips or reorders a random number.
- The coarser arcs tried for the inward buffers (8 segments a quarter instead of 16) bought nothing
  measurable and were reverted.

### Dial edits

What the bench lives in: a study drawn at seed 7000, then one dial moved and the study drawn again in
the same process (`gspeed_cases.py --edits`: every numeric dial to the middle of its range, or a
quarter in when the default is the middle; every choice to its next choice; 128 edits over the 30
studies). The base draw is untimed, so the per-process memos hold what an open bench holds: the
library, the clothoid fit memo (both modes) and the nib render memo (fast only). 62 of the 128 edits
take under 50 ms exact and are not listed; the rest, slowest exact first:

| # | dial edit (seed 7000) | exact ms | fast ms | x |
|---|---|---|---|---|
| 1 | shape_atlas edit length = 4.0 | 17422 | 2244 | 7.8 |
| 2 | two_voices edit parts.0.modulators.1.scale = 0.23 | 2620 | 749 | 3.5 |
| 3 | two_voices edit parts.0.modulators.1.amount = 1.0 | 2490 | 604 | 4.1 |
| 4 | danced_chain edit parts.0.modulators.0.mass_width = 10.5 | 1189 | 340 | 3.5 |
| 5 | two_voices edit parts.1.voice.length = 4.5 | 1079 | 32 | 33.3 |
| 6 | danced_chain edit parts.0.voice.length = 4.0 | 952 | 292 | 3.3 |
| 7 | hand_drift edit regimes = timing | 696 | 249 | 2.8 |
| 8 | merged_shadow edit parts.0.modulators.0.close = 3.0 | 654 | 357 | 1.8 |
| 9 | arch edit arranger.mode = registers | 593 | 484 | 1.2 |
| 10 | arch edit arranger.pens = 2 | 585 | 444 | 1.3 |
| 11 | merged_shadow edit parts.0.modulators.0.gain = 8.0 | 534 | 260 | 2.1 |
| 12 | merged_shadow edit parts.0.modulators.0.law = speed | 510 | 259 | 2.0 |
| 13 | merged_shadow edit parts.0.modulators.0.side = outer | 509 | 238 | 2.1 |
| 14 | limb_signs_levitation edit parts.0.voice.max_glyphs = 6 | 474 | 196 | 2.4 |
| 15 | limb_signs_levitation edit parts.0.voice.spread = 0.75 | 473 | 186 | 2.5 |
| 16 | limb_signs_levitation edit parts.0.voice.host = rhand | 449 | 151 | 3.0 |
| 17 | merged_shadow edit parts.0.modulators.0.gap = 3.0 | 434 | 185 | 2.3 |
| 18 | arch edit arranger.duet = 0.5 | 420 | 182 | 2.3 |
| 19 | limb_signs edit parts.0.voice.max_glyphs = 6 | 391 | 227 | 1.7 |
| 20 | limb_signs edit parts.0.voice.seconds = 32.5 | 386 | 187 | 2.1 |
| 21 | limb_signs edit parts.0.voice.spread = 0.75 | 375 | 183 | 2.0 |
| 22 | limb_signs_levitation edit parts.0.voice.with_ = rfoot | 354 | 145 | 2.5 |
| 23 | merged_shadow edit parts.0.modulators.0.shape = strip | 350 | 138 | 2.5 |
| 24 | limb_signs_levitation edit parts.0.voice.seconds = 32.5 | 317 | 132 | 2.4 |
| 25 | annotated_page edit arranger.columns = 2 | 278 | 205 | 1.4 |
| 26 | annotated_page edit arranger.direction = ltr | 258 | 212 | 1.2 |
| 27 | conversation edit arranger.size = 0.25 | 227 | 198 | 1.1 |
| 28 | arch edit arranger.density = 0.0 | 206 | 206 | 1.0 |
| 29 | danced_chain edit parts.0.modulators.0.amount = 0.5 | 196 | 130 | 1.5 |
| 30 | chorus edit arranger.answer_to = leader | 194 | 48 | 4.1 |
| 31 | chorus edit arranger.radius = 31.0 | 184 | 36 | 5.1 |
| 32 | chorus edit arranger.listen_by = time | 180 | 41 | 4.4 |
| 33 | annotated_page edit arranger.annotate = none | 179 | 136 | 1.3 |
| 34 | chorus edit arranger.voices = 3 | 174 | 34 | 5.1 |
| 35 | limb_signs edit parts.0.voice.host = head | 171 | 88 | 2.0 |
| 36 | limb_signs edit parts.0.voice.with_ = none | 152 | 93 | 1.6 |
| 37 | conversation edit arranger.reply = echo | 137 | 152 | 0.9 |
| 38 | conversation edit arranger.turns = 9 | 132 | 94 | 1.4 |
| 39 | leaf_miner edit parts.0.voice.length = 2.25 | 123 | 68 | 1.8 |
| 40 | found_ground edit arranger.ride = 51.0 | 116 | 47 | 2.5 |
| 41 | bold_swell edit parts.0.voice.length = 0.85 | 111 | 46 | 2.4 |
| 42 | three_voices edit parts.0.modulators.0.mass_width = 4.5 | 110 | 55 | 2.0 |
| 43 | bold_swell edit renderer.dots = none | 107 | 37 | 2.9 |
| 44 | leaf_miner edit renderer.frass = wander | 102 | 50 | 2.1 |
| 45 | leaf_miner edit renderer.chamber = 1.75 | 100 | 53 | 1.9 |
| 46 | bold_swell edit renderer.profile = press | 98 | 40 | 2.4 |
| 47 | bold_swell edit renderer.dot_shape = disc | 96 | 37 | 2.6 |
| 48 | swell_answer edit parts.1.renderer.size = 15.0 | 96 | 44 | 2.2 |
| 49 | swell_answer edit parts.1.renderer.dots = none | 91 | 41 | 2.2 |
| 50 | swell_answer edit parts.1.renderer.profile = press | 90 | 41 | 2.2 |
| 51 | swell_answer edit arranger.radius = 22.0 | 89 | 43 | 2.1 |
| 52 | three_voices edit parts.0.voice.seconds = 17.0 | 89 | 55 | 1.6 |
| 53 | leaf_miner edit renderer.w1 = 4.5 | 85 | 43 | 2.0 |
| 54 | bold_swell edit renderer.tail = 32.5 | 85 | 42 | 2.0 |
| 55 | bold_swell edit renderer.size = 19.0 | 84 | 38 | 2.2 |
| 56 | three_voices edit parts.0.voice.effectors = hands | 80 | 50 | 1.6 |
| 57 | shape_atlas edit amount = 0.75 | 67 | 68 | 1.0 |
| 58 | listen edit arranger.pens = 2 | 64 | 64 | 1.0 |
| 59 | found_ground edit parts.0.modulators.0.plate = grid | 62 | 46 | 1.4 |
| 60 | swell_sentence edit renderer.swell_size = 10.0 | 61 | 37 | 1.7 |
| 61 | brood_gallery edit parts.0.voice.larva_length = 0.55 | 60 | 46 | 1.3 |
| 62 | brood_gallery edit parts.0.voice.count = 17 | 56 | 40 | 1.4 |
| 63 | listen edit arranger.river_p = 0.5 | 55 | 55 | 1.0 |
| 64 | listen edit arranger.mask_p = 0.5 | 55 | 54 | 1.0 |
| 65 | swell_sentence edit renderer.swell_profile = press | 51 | 28 | 1.8 |
| 66 | found_ground edit arranger.listen = 105.0 | 50 | 47 | 1.1 |

The nib memo is what turns two_voices' second-voice dial (#5) from a second into 32 ms: the drift
part is not touched by that dial, so its nib inks come back from the memo and only the wire voice is
drawn. A dial that moves the nib part's marks (the field, the tempo, the hands) re-renders it, at the
fast mode's 3 to 4x. Arranger dials (arch, conversation, annotated_page, listen) are bound by the line
engine and by work the fast mode leaves exact, so they gain 1.0 to 1.4x.

## Step 3: exact against fast, per study

`.venv/bin/python native/engine/parity/gspeed_sheets.py` (about 8 minutes; it rebuilds `gspeed`, draws
every case exact and fast in separate processes, and writes `parity/sheets-gspeed/`). Seeds 7000 + 101 i
for i < 8; the four studies without a seed control (limb_signs, limb_signs_levitation, dance_atlas,
dance_triptych) draw the same drawing at any recipe seed, so their 8 rows are the defaults and 7
settings of their own controls instead. Each case is timed once, cold: the fast mode's render memo is
emptied before every timed case (the dial edits above are where it counts). Python ms: the median of
the first two seeds in one Python process (`parity/gesture.py`'s `python_run`).

**Contact sheets:** `parity/sheets-gspeed/<study>.png`, one per study, 8 rows, exact left and fast
right, a green corner for a bit-identical row and a red one otherwise; `parity/sheets-gspeed/README.md`
lists the studies ordered by how much they changed, with links. The PNGs are git-ignored (as
`parity/gesture-sheets/`'s are): they are on disk in this worktree, and the script remakes them.

Ordered by how much the fast drawing moved (the median over the 8 rows of the 95th-percentile point
distance, then the stroke count change). Point distance: both drawings' ink resampled every 0.25 mm,
each point's distance to the other drawing's nearest ink, both directions pooled.

| # | study | identical | Python ms | exact ms | fast ms | fast x exact | fast x Python | strokes exact -> fast | ink | bbox moved (mm) | point distance median / p95 / max (mm) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | danced_chain | 0 / 8 | 4303 | 1248 | 418 | 3.0 | 10 | 220 -> 222 | +0.13 % | 0.002 | 0.036 / 0.114 / 0.671 |
| 2 | two_voices | 0 / 8 | 3305 | 1701 | 485 | 3.5 | 7 | 236 -> 222 | -0.04 % | 0.000 | 0.029 / 0.113 / 0.358 |
| 3 | brood_gallery | 0 / 8 | 355 | 42 | 29 | 1.4 | 12 | 57 -> 57 | -0.00 % | 0.000 | 0.000 / 0.112 / 0.125 |
| 4 | limb_signs_levitation | 0 / 8 | 913 | 308 | 153 | 2.0 | 6 | 60 -> 60 | +0.05 % | 0.000 | 0.008 / 0.109 / 0.268 |
| 5 | conversation | 0 / 8 | 1413 | 141 | 130 | 1.1 | 11 | 102 -> 108 | +0.26 % | 0.000 | 0.006 / 0.107 / 0.230 |
| 6 | limb_signs | 0 / 8 | 1346 | 368 | 197 | 1.9 | 7 | 64 -> 63 | +0.01 % | 0.000 | 0.008 / 0.106 / 0.242 |
| 7 | swell_answer | 0 / 8 | 172 | 73 | 40 | 1.8 | 4 | 24 -> 24 | +0.00 % | 0.000 | 0.000 / 0.101 / 0.391 |
| 8 | bold_swell | 0 / 8 | 131 | 76 | 39 | 1.9 | 3 | 15 -> 15 | +0.02 % | 0.000 | 0.000 / 0.097 / 0.456 |
| 9 | arch | 0 / 8 | 2539 | 468 | 349 | 1.3 | 7 | 128 -> 131 | -0.06 % | 0.000 | 0.000 / 0.097 / 0.427 |
| 10 | annotated_page | 0 / 8 | 3458 | 295 | 270 | 1.1 | 13 | 320 -> 317 | -0.03 % | 0.000 | 0.000 / 0.093 / 0.228 |
| 11 | swell_sentence | 0 / 8 | 153 | 59 | 35 | 1.7 | 4 | 64 -> 64 | -0.09 % | 0.000 | 0.000 / 0.087 / 0.304 |
| 12 | chorus | 0 / 8 | 853 | 234 | 157 | 1.5 | 5 | 116 -> 116 | -0.01 % | 0.000 | 0.000 / 0.087 / 0.304 |
| 13 | three_voices | 0 / 8 | 706 | 68 | 49 | 1.4 | 14 | 74 -> 74 | +0.05 % | 0.000 | 0.000 / 0.082 / 0.203 |
| 14 | merged_shadow | 0 / 8 | 880 | 612 | 268 | 2.3 | 3 | 32 -> 32 | -0.00 % | 0.003 | 0.005 / 0.078 / 0.126 |
| 15 | leaf_miner | 0 / 8 | 181 | 154 | 85 | 1.8 | 2 | 4 -> 4 | +0.00 % | 0.000 | 0.000 / 0.045 / 0.125 |
| 16 | hand_drift | 8 / 8 | 309 | 18 | 20 | 0.9 | 15 | 1 -> 1 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 17 | drawing_and_measure | 8 / 8 | 253 | 22 | 20 | 1.1 | 12 | 374 -> 374 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 18 | shape_atlas | 8 / 8 | 44043 | 18046 | 1875 | 9.6 | 23 | 483 -> 483 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 19 | numbered_atlas | 8 / 8 | 261 | 22 | 22 | 1.0 | 12 | 321 -> 321 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 20 | dance_atlas | 8 / 8 | 26 | 2 | 2 | 1.1 | 16 | 296 -> 296 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 21 | margin_chart | 8 / 8 | 164 | 12 | 12 | 1.0 | 13 | 200 -> 200 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 22 | ledger_straight | 7 / 8 | 12125 | 2125 | 293 | 7.3 | 41 | 276 -> 276 | +0.00 % | 0.000 | 0.000 / 0.000 / 1.795 |
| 23 | specimen_plate | 8 / 8 | 322 | 23 | 23 | 1.0 | 14 | 509 -> 509 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 24 | river_taxonomy | 8 / 8 | 162 | 10 | 11 | 1.0 | 15 | 390 -> 390 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 25 | rechain | 8 / 8 | 352 | 21 | 21 | 1.0 | 16 | 1 -> 1 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 26 | dance_triptych | 8 / 8 | 88 | 5 | 5 | 1.0 | 18 | 522 -> 522 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 27 | found_ground | 8 / 8 | 407 | 52 | 53 | 1.0 | 8 | 224 -> 224 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 28 | morphing_belt | 8 / 8 | 200 | 13 | 14 | 1.0 | 15 | 1 -> 1 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 29 | listen | 8 / 8 | 738 | 75 | 73 | 1.0 | 10 | 96 -> 96 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |
| 30 | river_zoom | 8 / 8 | 43 | 26 | 24 | 1.1 | 2 | 1 -> 1 | +0.00 % | 0.000 | 0.000 / 0.000 / 0.000 |

### What changed character and what moved by hairs (for Ian to check against the sheets)

**No study changed character.** I looked at danced_chain, two_voices, conversation, bold_swell and the
divergent ledger_straight row side by side; the fast drawing is the exact drawing.

1. **Identical, faster: shape_atlas** (8 of 8 bit-identical, 18.0 s -> 1.9 s) and **ledger_straight**
   (7 of 8, 2.1 s -> 0.29 s). The fast knot search's rounding flipped one knot decision in one chart
   stroke of ledger_straight seed 7606: one small hand-drawn glyph in the "corners/r" column wiggles
   differently (Hausdorff 1.8 mm, on that glyph only); the other 275 strokes are identical.
2. **Moved by hairs (95th percentile 0.08 to 0.11 mm, ink length within 0.3 %): every nib-rendered
   study** (danced_chain, two_voices, conversation, annotated_page, three_voices, chorus, limb_signs,
   limb_signs_levitation, arch), **the swell trio**, **merged_shadow** and **the two galleries**
   (leaf_miner, brood_gallery). This is the scale of a fill lane (fill levels are a pen width apart, touch-up lanes 0.85 of one: 0.34 to 0.4 mm at pen 0.4)
   and of a polygon union's vertex placement. The stroke counts move by a few (two_voices 236 -> 222,
   conversation 102 -> 108, median per seed) because the nib's fill and outline paths are split and
   chained where a lane starts or ends, and a lane that ends a hair earlier joins or splits a chain;
   the lines drawn are the same. The largest single distances (0.67 mm in danced_chain, 0.46 mm in
   bold_swell) are lane ends and chain joins, not a different shape.
3. **Untouched, identical (16 studies):** hand_drift and every study whose time is the line engine or
   the measure family (drawing_and_measure, numbered_atlas, dance_atlas, margin_chart, specimen_plate,
   river_taxonomy, rechain, dance_triptych, found_ground, morphing_belt, listen, river_zoom). They take
   2 to 75 ms exact already, and the fast mode leaves them exact on purpose (see "Kept as they are").

### Speed, in one line per kind

| kind | exact | fast | gain |
|---|---|---|---|
| hand-drawn charts (shape_atlas, ledger_straight) | 2 to 18 s | 0.3 to 1.9 s | 7 to 10x, drawings still identical |
| nib renderer (danced_chain, two_voices, limb_signs x2, three_voices) | 70 to 1,700 ms | 50 to 490 ms | 1.4 to 3.5x |
| nib plus the line engine (conversation, annotated_page, arch, chorus) | 140 to 470 ms | 130 to 350 ms | 1.1 to 1.5x |
| GEOS unions (merged_shadow, swell trio, galleries) | 40 to 610 ms | 30 to 270 ms | 1.4 to 2.3x |
| line engine and measure family (16 studies) | 2 to 75 ms | the same | none sought |
| dial edits that leave a nib part alone (two_voices voice 2, chorus) | 170 to 1,080 ms | 30 to 50 ms | 4 to 33x (render memo) |

Against Python, the fast mode is now 7x (two_voices) to 23x (shape_atlas) on the studies that were
2 to 4x, and the 16 light studies keep what the exact port gives them (1.8x for river_zoom, 8 to 20x for the rest).

## What was not done

1. **The line engine** (`handdrift`): kept exact on purpose (the k-nearest ORDER feeds `rng.integers`;
   changing it gives an unrelated line for the same seed). It is now the floor for conversation,
   annotated_page and arch: 40 to 60 % of their fast time.
2. **The nib renderer's remaining time** is i_overlay unions (about 37 %) and GEOS buffers (about 38 %),
   then the attribution (13 %) and the chain's Pillow raster (10 %). Next steps if wanted: unions of
   consecutive hulls along a stroke as one swept polygon instead of thousands of hulls; the chain's
   coverage test on the vector geometry instead of a raster.
3. **arch's own composer** (found_play's river calibration, contagion) and **listen** are untouched.
4. **Accelerate's thread pool**: the exact path's knot search runs Accelerate's own threads (9.5 % of
   all exact CPU in `start_wqthread`); pinning it to one thread could change its bits, so it was not
   tried on the exact path; the fast path no longer calls it in the hot loop.
5. **No app wiring, and none needed from this branch.** On this branch the app's bench still draws
   Gesture Studies through the Python door (`native/app/src/bench.rs`: `door::generate("gesture_studies",
   ...)`), so neither the exact port nor the fast mode reaches the app until the app calls
   `gesture::generate` (UI work in native/app, not touched here). When it does, it gets the fast mode
   with no registration; `AXENGINE_GFAST=0` in its environment (or `gesture::gfast::set(false)`) gives
   it the exact path. Nothing outside `native/engine` was edited.
6. **Output-identical speedups that would also help the exact path** (they are in the fast mode only,
   to leave the exact path untouched): the parallel clothoid prefetch (#1 above, identical output by
   construction), the parallel per-piece buffers and per-hole lanes (#6, #7, the same calls), and the
   heap k-nearest query with cKDTree's tie rule. Moving #1 into the exact path would take shape_atlas
   from 18 s to about 5 s with Python's bits.

## Guarding the drift

`.venv/bin/python native/engine/parity/gspeed_check.py [-v] [--seeds N] [--only TEXT]` (about 8 minutes;
shape_atlas exact is most of it) draws the sheets' cases in both modes and fails when:

1. a case draws in one mode and raises or is not ported in the other;
2. a case's 95th-percentile point distance passes 0.13 mm (approved sheets: largest 0.121 mm);
3. a study's median of it passes 0.12 mm (approved: largest 0.114 mm, danced_chain);
4. a study's median ink length change passes 0.5 % (approved: 0.26 %) or its median stroke count change
   8 % (approved: 3.6 %);
5. one of the 13 studies the fast mode leaves exact (the line engine and measure family) is not
   bit-identical. shape_atlas and ledger_straight are not on that list: their knot search rounds
   differently and may flip a knot, which the distance limits still bound.

A change meant to widen the drift needs new sheets (`gspeed_sheets.py`), Ian's look, and the limits
moved in `gspeed_check.py` with the reason.

## Checks run (after the default changed, 2026-11-23)

| # | command | result |
|---|---|---|
| 1 | `parity/gesture.py` (every slice, exact path pinned by `common.py`) | rng 51 / 51, linalg 600 / 600, tanh, eigh 1,500 / 1,500, det 30,000 / 30,000; **2,139 identical, 87 raise in both, 5 not ported (expected), 1 known divergent (slice 2's timing mass_width 30), 0 FAIL of 2,232**: `NO FAILURES`, as before this branch |
| 2 | `parity.py --no-real` | `ALL BIT-IDENTICAL`, exit 0. Not run with real projects: that reads `~/AxidrawProjects`, which this helper was told not to touch; no registered module changed (the diff is `src/gesture/`, `src/bin/gspeed.rs` and `parity/`) |
| 3 | `cargo test --release --lib` | 84 passed, 0 failed, 1 ignored |
| 4 | `parity/gspeed_check.py -v` (fast against exact) | within the approved drift: 30 studies, 240 cases |
| 5 | `gspeed` exact outputs, switch off, against the pre-branch binary's | byte-identical on all 240 cases (before the default changed; the exact code has not changed since) |
