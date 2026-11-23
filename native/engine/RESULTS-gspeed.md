# Gesture Studies: what a fast mode buys (branch native/gspeed, 2026-11-23)

Ian asked for a speed experiment on the Rust Gesture Studies port: "for the non bit exactness in
gesture studies id like contact sheets". The exact port (GESTURE-PORT.md) reproduces numpy, scipy,
Accelerate and GEOS step for step and draws Python's drawings bit for bit. This file measures where
its time goes (step 1), what a fast mode behind `AXENGINE_GFAST=1` changes (step 2), and shows the
result per study, exact against fast (step 3).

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

**The switch.** `AXENGINE_GFAST=1` in the environment, read once (`gesture::gfast::on()`;
`gfast::set` overrides it for a harness or a test). Off by default. Every fast variant lives in a new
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
| 9 | the swell sweep: `kitswell::sweep` (bold_swell, swell_answer, swell_sentence, chorus) | GEOS discs, pairwise `union` + `convex_hull`, `unary_union` | discs and pair hulls in Rust, in parallel, one i_overlay union | the same region |
| 10 | dial edits: `kitnib::nib` | every mark re-rendered | a per-mark memo of the nib's inks, keyed by a 128-bit hash of everything the renderer reads (points, r / phi / W / M, style, pen, voice role); 4 million points at most | identical to rendering again |

**Kept as they are, on purpose.**

- The line engine (`handdrift`: `Grammar::draw`'s introselect `argpartition`, pairwise sums). Its
  ORDER of the k nearest decides which token `rng.integers(k)` picks, so any faster selection gives a
  different line from the first token on: the same kind of drawing, but no longer a sibling of the
  exact one for the same seed. It is 20 ms a line anyway.
- Every random stream: no variant draws, skips or reorders a random number.
- The coarser arcs tried for the inward buffers (8 segments a quarter instead of 16) bought nothing
  measurable and were reverted.
