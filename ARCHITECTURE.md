# Architecture

Why axibridge is shaped the way it is. Module authoring lives in
[docs/MODULES.md](docs/MODULES.md); agent-facing operational notes in
[CLAUDE.md](CLAUDE.md).

## The machine dictates the design

The AxiDraw V3 is **open-loop**: steppers without encoders, no limit
switches, no homing. Usable travel **300 × 218 mm** — physically landscape;
A4's long edge only fits along machine X, so an A4 sheet always lies rotated
on the bed. Consequences that run through everything:

1. **Position is dead reckoning.** Wherever the carriage sits at connect is
   (0,0); commanded position *is* physical position until a raw command or a
   skipped step desynchronises it. Hence: origin is a software offset
   ("set origin" can bind the frame to the paper-guide corner), and the raw
   console warns that it stales the reckoning.
2. **Nothing stops you driving into the frame.** Soft limits are enforced
   centrally in `MachineManager` — uniformly for every backend, and
   *toggleable*, because pushing the envelope is experimentation, not error.
   The raw trapdoor bypasses them by design.
3. **All intelligence is host-side.** The EiBotBoard executes timed moves;
   the planner lives in the host stack — which is why execution is layered
   with a raw-EBB trapdoor *underneath* the planner.
4. **No homing ⇒ multi-pen registration is human-in-the-loop.** The machine
   cannot find a datum itself; the A4 guide + set-origin give the human a
   repeatable one, and the pen-offset compensation (below) removes the
   *systematic* part of pen-swap misregistration.

## v2 in one sentence

v1's linear source → pipeline → plot became a **layer compositor**: layers
are first-class objects (provenance, affine transform, effect stack, pen
reference, occlusion properties) composited on a canvas that *is* the
machine bed; the compositor flattens to the v1 `PathDocument`, and the
entire execution column consumes that exactly as before.

```
 sources (generators / uploaded SVG layers)
    │ per layer
    ▼
 CanvasLayer ── transform (affine) ── effect stack (paper space) ──┐
                                                                   ▼
                    occlusion across layers (design frame, shapely) │ compose.py
                                                                   ▼
                resolved geometry  ←— THE single source of truth
                 │            │                │
                 ▼            ▼                ▼
              canvas      per-layer        plot pass (target = all | layer)
              preview     estimates          │ pen-offset compensation
                                             │ plot-pass optimisation (vpype; ≥0.01 mm simplification)
                                             ▼
                                        PathDocument  →  unchanged v1 execution:
                                        machine.py → backends (native/sim/saxi)
                                        SSE events ← progress
```

### The resolve invariant

Preview, per-layer time estimates, and plotting all read from **one**
server-side resolve (`session.resolved*()` → `compose.resolve_project`).
"Plot this layer" means plot its *resolved* geometry — clipped by whatever
occludes it — never its raw source. If preview and plot ever disagree the
tool is worthless; this is the invariant everything else defends. (The
canvas applies a client-side *delta* matrix during a drag for instant
feedback, then commits and re-fetches the authoritative resolve.)

### Resolve order (deliberate, user-confirmed)

`resolved = occlusion(regions(effects(transform(source))))` — transform
**first**, so effects operate in paper space: 0.5 mm of jitter is 0.5 mm on
the sheet no matter how the layer is scaled. Noise effects sample their
field at `point − layer translation` (layer-anchored), so dragging a layer
doesn't reshuffle its wobble. The canvas handles edit the same six matrix
numbers the server bakes (`<g transform="matrix(…)">` ⇄ `Affine`) — no
impedance mismatch by construction.

**Region layers** (`layer.region`, July 2026) are the adjustment-layer model:
the layer's *placed* silhouette (transform only — its effect stack is the
payload, never applied to itself) becomes a mask, and that stack shapes the
layers *below it in z-order*, clipped to the region (inside pieces run the
stack with the region's own EffectContext; outside passes through
untouched). Regions apply bottom→top so an upper region sees a lower one's
output, after per-layer effects and before occlusion — so region output
(bitmap blocks, tubes) still occludes normally. A region layer itself never
draws, plots, or occludes; the canvas shows its silhouette dashed
(display-only paths in the resolved payload). Since regions are ordinary
layers, they transform, tween, and follow the master timeline for free.

`region_boundary` (July 2026) picks the seam behavior: `cut` (default)
splits paths at the boundary — a pen lift at every crossing; `continuous`
stitches each path below back into ONE path, outside sections verbatim and
inside sections replaced in travel order by their effected geometry, the
seam a drawn connection wherever the effect moved the ends. The honest
limitation: continuous mode runs the region's stack once *per clipped
piece* (pieces must stay identifiable to be stitched), so seeded effects
sample differently than cut mode's single whole-inside run, and an effect
that emits several paths for one piece (fat_tube, bitmap blocks) is
concatenated into the stitch — connected is the promise, not pretty.

### Occlusion (shapely, not occult)

Per layer, two independent flags: **occluder** (masks layers below) and
**receives occlusion** (may be exempted from masks above) — a mid-stack
layer can be both. Masks are built from the occluder's *shaped* geometry:
filled closed paths become polygons (`Path.filled` is set from the actual
SVG fill at ingestion, or by generators); stroke-only paths become a swept
band at the pen's line width. Nested filled paths use even-odd parity, so
threshold holes cut out of the mask instead of occluding as islands. Each
occluder's signed **margin** buffers its mask: positive opens a negative-space
gap, negative deliberately bleeds lower layers into it. Masks come from
*pre-clip* geometry — like physical opaque sheets, a partially-hidden occluder
still masks fully. A layer can also turn **draw strokes** off while remaining
visible/occluding, making it a mask-only construction layer.

**Pen-invariance:** occlusion is computed once, in the design frame. The
per-pen nib offset is applied later, as a plot-time toolpath compensation
that brings every pen's ink *to* the design position — so the one mask is
correct for every pen, and offsets are never folded into mask geometry.

Why shapely and not vpype-occult: occult has no signed margins, no
per-layer occluder/receives flags, and no stroke-band masks; shapely (already
a vpype dependency) provides polygon/buffer/difference directly.

**Caching (2026-08-07).** Occlusion is the expensive stage — with an occluder
over a dense layer, ~87% of a resolve sits inside shapely's `difference`, and
it used to run in full on every preview refresh. `compose.OcclusionCache`
(session-owned, passed into `resolve_project`) memoises the built masks, the
channel unions and the per-layer clip. It is **content-keyed, not
invalidated**: geometry is identified by object identity — legal because
modules are pure and geometry lists are replaced wholesale, never mutated —
alongside the occluder's pen diameter, margin and groups, and the receiver's
flags. `id()` reuse cannot bite because every entry keeps a strong reference
to each list its key names, so a cached id always belongs to a live object.
Passing no cache produces byte-identical output; `tests/test_occlusion_cache.py`
pins that equivalence across every mutation that can move a mask. The known
gap: a visible **region** layer replaces the shaped geometry of everything
below it on every resolve, so those layers miss the cache every time — slow,
never wrong.

**Pen-dependent effects (2026-09-08).** `EffectContext.line_diameter_mm` carries
the assigned mark width into normal, region and tween effect stacks. Shape and
tween materialization keys include it when enabled effects can observe it, so
editing a pen recomputes Ribbon's automatic strand density. Effect-free cache
keys retain their previous representation. Width reads stay in resolve/session;
effect modules remain pure and never access pen stores themselves.

**Many frames, not one (2026-08-11).** Every per-layer cache in the resolve
path — the session's `_shaped_cache`, `_tween_cache` and `_clip_cache`, and
all three maps inside `OcclusionCache` — held ONE slot per layer with the
master-timeline value folded into the key, so an animated project evicted
frame *t* the moment frame *t′* was resolved: scrubbing back, or looping,
recomputed everything. They are now multi-entry, bounded by point/coordinate
budgets (all scaled by `AXIBRIDGE_CACHE_BUDGET`, the same env multiplier
`gencache` reads) instead of by "one". `OcclusionCache.end()` accordingly
prunes only entries belonging to layers that no longer exist, then evicts to
budget — it no longer drops whatever the current resolve did not touch.
Eviction is **random** for the tween/clip pair (playback is cyclic; LRU at
capacity evicts precisely the frame about to be reused — `gencache`'s
argument) and **LRU** for the shaped and occlusion caches, where scrub
locality dominates. The chain only pays off because each layer hands back the
*same object*: a tween cache hit returns the same paths list, which keeps the
`id(src)`-keyed shape key stable, which returns the same shaped list, which
keeps the `id(shaped)`-keyed mask and clip keys stable. Multi-entry also makes
the strong-reference rule above load-bearing rather than incidental — with one
slot per layer a stale id was overwritten before it could lie, so every entry
whose key embeds an `id()` now pins that object explicitly (`_ShapedEntry.src`,
`_TweenEntry.refs`, `_MaskEntry.shaped`, `_ClipEntry.subject`/`refs`,
`_UnionEntry.refs`). `tests/test_scrub_caches.py` pins both halves: cached
resolves equal cold ones frame by frame, and a revisited warm frame builds no
mask, runs no clip, shapes nothing and generates nothing.

### Pens & diameter-driven registration

The pen library is **global** (`~/.axibridge/pens.json` — the physical
drawer); projects snapshot the pens they use so a moved folder still knows
what drew it. The V-cradle holder self-centres every barrel on the vee's
bisector, so a pen's nib offset is one fixed direction scaled by barrel
diameter: `offset = holder_vector × ⌀`. The holder vector is measured once
(two pens, two plotted marks, calipered displacement ÷ ⌀ difference) and
stored machine-level; cataloguing a new pen is then just calipering its
barrel. Compensation translates each pass by `−offset`; the constant part of
seating error is common to all pens and absorbed by the origin. A zero
vector disables compensation — deliberately available when raw seating
misregistration is wanted as an artifact. Pen presets may carry pen-down/up
height overrides, applied when that pen's layer is plotted singly (the
manual multi-pen unit of work).

### Plotting — manual multi-pen

A selector (all / one layer / one pen) and a Plot button; swap pen, pick next
layer, plot again. No homing means the human owns paper registration, and the
tool's job is to make each pass land registered (resolved geometry + pen
compensation) rather than to pretend it can choreograph pen swaps.

**▶ Plot obeys the view label (2026-08-11)** — a deliberate semantic change.
Plot routes off the same state the canvas's view label prints, so it plots
exactly what is on screen: the live frame, the live sheet, or the selected
tray sheet. The live view is unchanged; on a sheet or tray view the target
picker greys out ("sheet passes carry their pens"), and zero passes refuses
out loud rather than silently falling back to the live project. Multi-pen
sheets run as a **guided pass queue** — client-side sequencing over the same
per-pass calls, holding between passes with "swap to <pen>, then ▶ continue",
cleared by an error or by Stop (which stays live during a hold so a half-run
can be abandoned). Still no automation: the queue asks, waits, and the human
swaps. The trade Ian accepted is that Plot means "what's on screen" rather
than "the live project", with the adjacent label as the mitigation.

Plot-pass **optimisation** (linemerge/linesort/
reloop, vpype-backed, preceded by per-path Shapely simplification) runs on the resolved geometry of each pass —
it replaced v1's user-arranged pipeline because creative reshaping moved
into per-layer effect stacks, leaving optimisation as a property of the
*pass*, not the artwork. Every pass has a mandatory 0.01 mm simplification
tolerance, including old projects with simplification disabled. The optional
control selects a coarser tolerance; source recordings and edit geometry are
unchanged.

### Plotting path, and the native app's handoff (2026-11-22)

Everything between a resolved drawing and `manager.start_plot` (flatten per
layer, pen-offset compensation, the plot-pass optimiser, backend params with
pen height overrides, pen-pass order) lives in `axibridge/plotting.py` as
plain functions of a `Project` and its resolved geometry. The session's
`plot_document`, `_optimize`, `effective_params`, `params_for`, `pens` and
`_grouped_pass_ids` delegate to it; nothing else may copy it.

The native app plots through the same functions: `POST /api/plot/document`
(`axibridge/plot_handover.py`) takes what its canvas shows (per layer, in
drawing order, the exact resolved geometry as base64 of `door.encode_paths`,
plus pens, plot options, backend params, guide, target), builds a transient
`Project` of baked layers, and runs `plotting.plot_document` on it with the
native canvas's own resolve: one resolve, one plotting path, and the
session's project and undo history are never touched. A `pen:<id>` target is
one pass of the guided queue and wears its pen's heights, as sheet and tray
passes do; the reply lists the drawing's passes. On top of the soft envelope
it refuses any point outside the 300 x 218 mm bed (with the machine origin),
whatever the soft-limit toggle says. `POST /api/plan/document` is its
estimate. Wire format and choices: `docs/reviews/plot-handoff-2026-11-22.md`.

### Module library

Generators and effects have separate selection browsers backed by a local
module library, independent of projects and gallery geometry. Presets retain
starting settings, not captured input or interventions. Resolution preserves
compatible current image inputs and validates against the module schema.
Explicit application uses existing project mutation paths; browser handoff
only prepares a draft. Identifying thumbnails render in isolation from the
live asset store and persist as content-keyed atomic SVG files across restarts.
Ratings and usage are local preferences, independent of project undo. Usage is
recorded after successful API mutations; failures in bookkeeping cannot fail a
project edit. Accounting snapshots enter the preview-cancellation mutation scope
before acquiring the session lock. Effect usage compares settings multisets so reorder/removal does
not count. See [Module library](docs/MODULE-LIBRARY.md).

### Undo, duplication, consolidation

**Asset gallery (2026-09-10):** finished line material persists outside projects
in `CONFIG_DIR/gallery/`, owned by `gallery.py` and `gallery_api.py`. Layer
capture reuses clip/tween evaluation plus `shape_layer`, before regions and
occlusion; its ephemeral tween overlay never replaces stored source geometry.
Bench capture uses the exact completed recipe through `generate_cached`, not
the simplified wire preview. A bounded temporary capture freezes geometry
while the user names it. Atomic versioned JSON records retain full paths and
descriptive provenance without generator dependencies. Insertion adds an
independent baked layer with one undo checkpoint, centered by translation;
ordinary project snapshots carry it thereafter. Geometry type is derived from
filled/closed flags, including for existing records. A read-only SVG overlay
shares insertion's placement helper and lives in a separate canvas display
group; it never enters resolved or plotted geometry.
See [Asset gallery](docs/ASSET-GALLERY.md).

The session keeps an undo deque capped two ways (`UNDO_DEPTH` = 50 entries,
plus `UNDO_GEOMETRY_BUDGET_POINTS` ≈ 65 MB of pinned geometry — the oldest
entries are trimmed when the budget is exceeded, never the newest). It used
to be a flat 8. The two caps exist because entries are not the same size,
measured 2026-08-07 on a 16-layer project with 59k source points: an ordinary
edit (drag, param, visibility, pen, reorder) retains only the deep-copied
`Project`, ~29 KB — 50 of them is 1.3 MB — while an edit that REPLACES
geometry (bake, regenerate, draw, brush, shape ops) pins its own copy of that
layer's paths at ~130 bytes per point, so 50 bakes of a 1200-path import is
~110 MB. A checkpoint costs 0.4 ms either way, and the persisted history is
capped separately at 4 entries in `project_io`.

**Redo** (2026-08-07) makes history a pair of stacks rather than a cursor:
`_history` holds the states behind you, `_redo` the states you stepped out
of. `undo()` moves the current state from one to the other, `redo()` moves it
back, and any real checkpoint clears `_redo` — editing after an undo abandons
the branch it would have returned to, which is what every editor does and the
only rule that can't surprise. Both stacks are counted by the geometry budget,
and trimming always drops the end furthest from now (oldest undo first, then
furthest-future redo). A coalesced run is one entry in both directions, so a
slider drag that undid in one ⌘Z comes back in one ⇧⌘Z. Snapshots are cheap by
construction:
the `Project` model is deep-copied, but geometry lists are shared by
*reference* — safe because the module contract forbids in-place mutation
(lists are only ever replaced wholesale). The same discipline covers
**staging** (2026-07-19, after the invariant had silently broken when
capture snapshots moved inside the Project model): the checkpoint's deep
copy excludes `staging` and shares capture groups, their snapshots, and
staged documents by reference — which is why every staging mutation must
*replace* objects wholesale, never edit them in place (`rename_capture_group`
builds a new group; an in-place rename would rewrite history). Capture
snapshots share geometry lists with the live session for the same reason —
regenerate replaces the list, the snapshot keeps the old one. Every mutating
`Session` method checkpoints once under the lock; bulk operations
(multi-delete) are one checkpoint so one ⌘Z restores the lot. **Coalesce** (`regenerate_layer`'s
`coalesce=True`) is the latched-live-edit exception: consecutive checkpoints
carrying the same key (e.g. `("regen", layer_id)`) collapse into the run's
first entry instead of stacking one per intermediate value, so dragging a
slider or a pen/brush anchor is one ⌘Z, not a hundred; any other checkpoint
in between resets the key. `coalesce` may also be a short string token (key
`("regen", layer_id, token)`): the pen sends a fresh token per drag, so two
drags back to back on one layer are two ⌘Z, not one. **Consolidate** bakes a layer's
transform + effect stack into its source geometry (resolved output is
bit-identical; the layer's `source.type` becomes `"baked"` but keeps
generator provenance, so *regenerate* explicitly reverts the bake).
**Duplicate** copies a layer sharing the same source-geometry list.

### Animation: two interpolation axes, one resolve path

Motion has two independent instruments, and neither adds a second geometry
path — both flow through `session.resolved(master_t=…)`.

**Canvas tween (per-layer, live)** — a `tween` layer (`tween.py`) morphs an
ordered list of sibling keyframes: generator params, effect params, and
decomposed transform lerp continuously; non-blendable fields (bools, enums,
mismatched stacks) step at t=0.5. Equal explicit seeds, including zero, stay
fixed; differing seeds request deterministic per-frame variation. `follow_master`
binds its `t` to the master timeline (`?t=` on `/compose/resolved`);
`sweep > 1` stamps fixed in-betweens; `frame_follow` on a clip layer advances
a frame-sequence asset as the timeline scrubs. Windows and the pingpong curve
are advanced sub-knobs (folded away in the UI), not separate systems.

**Owned animation families (2026-09-09)** — Animate persists each keyframe's
`animation_owner_id`, pointing to its master tween. Ownership is independent
of names, selection, visibility and dock collapse. The project remains a flat
bottom-to-top stack for the compositor; owned keyframes are normalized into
reverse playback order immediately below their master. The dock renders them
as children. Master moves and duplicates carry the whole family; child moves
only reorder playback, and child duplication inserts another owned keyframe.
Manual tweens retain independent sources and cannot borrow owned keyframes.

Deleting a child removes that key; one remaining key becomes an ordinary
layer at the master's position with its occlusion settings. Master Delete
removes the family. Explicit `POST /api/layers/{id}/unanimate` keeps A instead;
external tween references to the master follow the surviving source. These are
single undo entries. Consolidating a master bakes it and removes its owned
sources atomically. Merge refuses owned keys; split-hatch requires leaving the
animation first. The master's occlusion settings apply to materialized output;
owned keys never participate separately in compositing or expose mask controls.

Project validation adopts legacy families only when every source is hidden,
uniquely referenced, has the master's name plus a keyframe-letter suffix, and
has no explicit ownership field. Ambiguous/manual relationships remain ordinary
references. Explicit ownership is validated on load; saves retain the field.
Capture interpolation steps ownership with relationship changes at the midpoint.
Older app versions do not enforce this contract; use matching versions when
moving animation projects between machines.

**Keyframe chains (2026-08-11)** generalise that pair to N without a second
code path. `TweenParams.keys` (≤ 24; empty ⇒ the classic A/B, and a chain
shrinking to two normalises back to empty) is reduced *inside*
`tween.materialize` / `effective_generator`: a global `u` maps to
`(segment, local t)` at isometric spacing — `[k/(N-1), (k+1)/(N-1)]`, derived
rather than stored — and the existing pair machinery runs on that segment's
two endpoints. The session is unchanged on the resolve path, because the value
it already computes (window+curve-mapped master) is simply read as `u`. Easing
is **per segment**, so motion settles at every checkpoint; curves whose meaning
is global (`cosine_pingpong`) stay global. Two consequences worth stating: the
effect stack, transform, pen and occlusion flags are the *layer's* — they
always were — so nothing is per-segment except the pair being blended; and the
snap that makes `u = k/(N-1)` reproduce key `k` exactly is load-bearing beyond
fidelity, since seed reproduction is gated on an exact 0/1 and float error
would otherwise roll per-frame seeds silently. Chains are *not* sugar over N−1
windowed tweens: outside its window a tween holds its endpoint and keeps
drawing, and hiding the inactive ones would make visibility a function of
`master_t` — the one thing a scrub may not write (`docs/plans/timeline-v2.md`
F1/F2).

**Tray A⇄B (whole-project, the variant axis)** — the staging tray
(`session.py`, `CaptureGroup`/`StagedSheet`) freezes a rendered output — a
grid sheet, a frame, a plot — as per-pass SVG geometry plus a *source
snapshot* (the whole project state). `interpolate_captures` blends two
same-kind captures' snapshots across N steps → one staged sheet per step; for
*sheet* captures the result is one group holding A's and B's own states as its
endpoints with the blends between them (2026-08-11), which is the 2D frame
matrix Ian means — frames along one axis, parameters along the other. Captures
containing a keyframe chain are refused by name (video pairs still blend), so
the tray's blend core never has to learn chains. So
a grid capture already runs the animation's own timeline *across* each sheet
(frames in cells), and interpolating two of them adds a second, orthogonal
axis: the same A→B morph re-rendered as it drifts from variant A to variant B
— the XY instrument. `relayout_capture` re-paginates a capture (or re-runs a
batch from its sources) at a new grid without recapturing. Trays stay
**frozen** by design; ↻ re-bake (2026-08-11) is the escape — one checkpointed
act re-running a group's own format against live state under the same group
id, so undo restores the previous bake byte-for-byte.

Both instruments share **one per-layer blend core** (2026-07-19): the
"given two versions of a layer, produce the in-between" semantics —
`structures_match` / `lerp_paths` / `blend_generator_params` /
`blend_effect_stacks` — live once in `tween.py`, and
`session._interpolate_layer` composes them. The non-lerpable rule is
uniform: schema-typed floats/ints lerp; bools, refs and enums step at 0.5;
equal seeds stay fixed and differing seeds vary deterministically per frame; a
stack's identity is its FULL step list (`enabled` is just a bool that
steps — disabling a step never changes compatibility). Caller policy stays
with the callers (frame-follow folding, sweep positions and ctx-seed
stepping are tween-side; warnings, one-sided midpoint stepping and
snapshot regeneration are tray-side). `tests/test_interp_pinning.py` pins
the semantics of both paths — any future interpolation feature (an XY pad,
a third variant axis) should compose this core, never re-implement it.

Neither instrument mutates stored geometry under a scrub: `master_t` drives an
*ephemeral* overlay dict layered over `source_geometry` for one resolve, so
the undo history and saved bytes stay identical. The **preview** for a
transient sheet/staged doc (`/api/preview/sheet`) returns the same per-layer
payload shape as `/compose/resolved`, so the centre canvas renders it through
the ordinary path with a banner — the durable frames→editable-layers hatch is
capturing a sheet and "insert as layers" (one undo step; the old
`bake_contact_sheet` was removed for it).

### Image assets (depth maps, threshold sources)

`assets.py` holds a module-level store (name → bytes, with cached
grayscale-at-blur-radius and alpha decodes) — a singleton, like the pen
stores, so effects (which only see paths+params) and the session (which owns
save/load) reach it without import cycles. Modules reference assets by name
through a string param tagged `json_schema_extra={"format": "asset"}`; the
form renderer turns that into a dropdown over uploaded assets with an inline
upload button. `show_map` params ghost the image on the canvas — preview
only, computed client-side in `main.js mapGhosts()`, which currently
special-cases the module ids that have placements (a known wart: a new
image-driven module wanting a ghost must add a case there). Brightness
sampling is bilinear over a Gaussian-blurred copy (the `smoothing` param, in
paper mm), then non-destructive brightness/contrast/gamma/levels from the
shared "Image processing" group are applied to grayscale samples only; alpha
masks and depth background values stay separate.

## Persistence

A **project is a folder**: `project.json` (the `Project` model,
pretty-printed, diff-able — capture snapshots' geometry is externalized to
`staging/snapshot-<group>.json`, one compact file per capture, so a loaded
tray doesn't turn the manifest into megabytes; legacy inline snapshots
still load) plus `sources/*.svg` — uploaded files verbatim,
generated *and baked* layers snapshotted as SVG (exact geometry survives
generator-code drift; generator id+params stay in the manifest for
re-editing) — plus `assets/*` (image assets, verbatim). Zip
export/import wraps the folder. Machine-level state stays out of projects:
pen library and settings (holder vector, estimator constants, projects root,
host/port) live in `~/.axibridge/`. A subtle but load-bearing detail: the
SVG reader divides by *svgelements'* mm constant (3.7795296 ≠ 96/25.4) so
mm→SVG→mm round-trips are exact and a reloaded project resolves
bit-comparably; snapshots also write real `fill` attributes (a tiny custom
writer) because vpype's writer would drop them and fills are mask input.

## What v1 established (still true)

- **`PathDocument`** — polylines, mm, machine frame, draw order = list
  order, pen-up travel implicit; the geometry⇄execution contract. v2 added
  one field: `Path.filled` (compose-side metadata; execution ignores it).
- **Capability advertising** — backends declare feature flags + their own
  Params model; the UI renders exactly what the active backend honours. No
  dead knobs: native has the raw trapdoor but no cornering field, saxi has
  cornering but no trapdoor, the simulator has everything plus time-scale.
- **Port arbitration** — `MachineManager.select_backend` always runs
  `old.deactivate()` (close serial / kill the saxi subprocess) before
  `new.activate()`.
- **saxi via CLI** — the stock saxi server's `POST /plot` takes a
  pre-computed plan (planning happens in its browser UI), so the supported
  SVG-in path is `saxi plot file.svg` as a subprocess.
- **SSE, not WebSockets** — progress is one-way; commands are POSTs;
  EventSource reconnects itself across Tailscale roaming.
- **Threads in the hardware layer** — pyaxidraw is blocking; one plot
  thread + `JobControl` events; the manager's lock serialises interactive
  ops against jobs.
- **`estimate.py` is an estimator, never a planner** — trapezoid + junction
  model for timing only; backends do their own planning. v2 moved its
  calibration constants into Settings. Native estimates instead use an isolated
  preview-only pyaxidraw planner (`native_estimate.py`), including native speed,
  motor-step and millisecond quantization and servo timing. It never connects
  or borrows the live backend. USB/host overhead and pauses remain excluded.
  Estimates use the same optimized document and effective pen settings as plots.
- **Streaming seam** — a future look-ahead backend implements the same
  `plot(doc, params, control, emit)` signature, feeding the EBB
  incrementally; nothing above it changes.

## Stack

FastAPI + Pydantic v2 (one type system = contract + validation + UI schema;
sync handlers in the thread pool so serial I/O never blocks the loop);
vanilla-ES-module frontend built by Vite (the only "framework" is ~80 lines
of schema→form rendering and a ~400-line SVG canvas editor — fabric/konva
were rejected as canvas-based, heavy, and build-chain-y); shapely for
occlusion; svgelements for fill-aware SVG reading; vpype for optimisation
ops and SVG export.

**Frontend build (2026-08-07, replacing the zero-build invariant).** Ian's
call, after the invariant had been revisited twice; the reasoning and what it
bought are in ROADMAP.md "UI revamp — RESOLVED". The shape of it:

* **The source did not move.** `axibridge/static/` is still where you edit,
  still plain ES modules, still view-source debuggable. `vite.config.js`
  points `root` at it and writes the bundle to `axibridge/static_dist/`
  (gitignored).
* **One switch, in `app.frontend_dir()`:** the server serves the BUILT output
  when it exists and the SOURCE when it does not. No env var, no third mode.
  The fallback is load-bearing, not a nicety — it is what keeps a machine
  with no Node toolchain (the Pi) serving the UI exactly as before.
* **The trap that creates:** a stale `static_dist/` shadows your edits to
  `static/`. `create_app()` logs which frontend is live, so "I changed the JS
  and nothing happened" is one line away from an answer.
* **TypeScript is a lint pass, not a compile step**: `allowJs`, `checkJs:
  false`, `noEmit`, nothing renamed. `npm run typecheck` is the whole
  surface, and files tighten one at a time as they're touched anyway.
* `npm run dev` is the fast edit loop (Vite + HMR, `/api` proxied to a real
  axibridge on 2942). It listens on `localhost:5173` — IPv6, so
  `127.0.0.1:5173` will refuse the connection.

**The menu bar is one definition (2026-08-07).** The app has two menu
surfaces — the in-page bar (the only menu a browser tab has) and the macOS
menu (the only one the app shell shows, since `[data-shell="native"]` hides
the in-page one). They were two hand-written lists, and they drifted: an Edit
menu with Undo/Redo and a View menu with orientation existed in the page and
never reached the native bar, so from the app the work looked undone. The old
defence — "every native item proxy-clicks a real control, so it cannot drift"
— is true of BEHAVIOUR and silent about MEMBERSHIP.

So the native menu is no longer written. `axibridge/menu_spec.py` parses
`#menubar` out of `index.html` into `(label, selector, kind, shortcut)` and
the shell walks it: **add an item to the page and it appears in both bars.**
The parse is a pure function over HTML text — no browser, no server — so the
one surface headless tests cannot look at is covered by the ordinary suite.
Consequences worth knowing before editing the markup:

* **`#menubar`'s markup is a contract.** Editing it changes the macOS menu.
* An item may carry `data-target="#some-control"` to drive a control living
  elsewhere (the Machine menu's Pen up is the button in Settings). Checked
  before the item's own id, or the parser derives that and the item clicks
  itself.
* Ours merge INTO pywebview's own Edit and View rather than sitting beside
  them under invented names. `menu_title()` reads the SUBMENU's title, not the
  item's: pywebview titles only the submenu for its own menus, and an item
  built with plain `init` carries the literal string `"NSMenuItem"`, not an
  empty one.
* State is pushed by the page, never pulled: `evaluate_js` from inside a
  `js_api` handler the page is awaiting is a bridge deadlock, and a deadlock
  is indistinguishable from a silent no-op.
* **Every main-thread call goes through `on_main()`.** A block that returns a
  value makes PyObjC raise an uncaught ObjC exception that terminates the
  process, and `NSMenu` autoenables its items unless told not to — both
  failures are silent, which is why the shell writes
  `~/Library/Logs/axibridge-shell.log`.

**Environment pinning:** the launchers hard-code the venv interpreter
because the classic failure is pyaxidraw installed into a different Python
than the server runs from. Backend `available()` diagnostics therefore name
`sys.executable` in the error — an environment mismatch reads as "pyaxidraw
not importable in /path/.venv/bin/python", not as a mystery.

**Binding:** default `0.0.0.0:2942` ("AXI2"), configurable in Settings.
**There is no authentication** — a deliberate v2 choice for the
single-operator LAN/Tailscale workflow, documented so it's a decision, not a
surprise.

## Known sharp edges (documented, not hidden)

- Soft limits measure from the **user origin**; re-binding origin to the
  guide corner shifts the guarded window accordingly.
- After raw motion commands, host position is stale — re-set origin.
- Native plotting hands each polyline to pyaxidraw's `draw_path` (the real
  planner, with lookahead and cornering across vertices). Never replace it
  with per-segment `lineto`: interactive mode plans each command as an
  isolated stop-start move — unusably slow on flattened curves, and the
  serial flood can wedge the EBB. Consequence: pause/stop land at *path*
  boundaries.
- The playback/travel overlay draws the *commanded* (pen-compensated) path;
  with a calibrated holder it sits `vector × ⌀` away from the ink position.
  Zero calibration ⇒ identical.
- saxi flags (`--no-sort-paths`, etc.) assume a current saxi;
  `SaxiBackend._build_cmd` is the single place to touch if they drift.
- pyaxidraw's numeric options must be **ints** (`_apply` casts); a float
  leaks into EBB command strings, the firmware errors, and the stray reply
  permanently desynchronises plotink's one-command-one-response reads —
  presenting as "USB connection lost" on a healthy link. Belt-and-braces:
  `_flush_stale()` drains the receive buffer before each command sequence.
- The path model has no holes: a traced hole (image_threshold) is its own
  closed filled loop. `hatch_fill` reassembles nesting even-odd, but
  occlusion masks union filled paths — holes read as solid to layers below.
- `POST /api/server/restart` re-execs the process in place (same argv/env);
  the in-memory project does not survive it.

### Bounded element placement (Second Reading, 2026-09-06)

`SourceModule.placement_frame(params)` optionally declares a guaranteed source
frame. `_placement_transform` fits that whole frame uniformly to the physical
bed, including its portrait quarter-turn; `_fit_frame_placement` is shared by
creation and relative view-toggle transforms. Unlike the ordinary nudge, it can
handle a frame wider than the portrait bed. Default sources retain their existing
placement. Second Reading opts in: its overshoot workspace stays private to
replay; `document()` fits all visible ink together, and the stored layer affine
then places that document. Resolve/estimate/plot still consume the same geometry.
Manual transformations/effects remain unconstrained authoring operations.


## Bench presentation and adapters (8 September 2026)

The module catalogue resolves an optional versioned `bench` descriptor independently
of time-axis identity; see `docs/MODULES.md`. Frontend `bench_registry.js` selects
local adapters. `bench_host.js` owns popup/expanded presentation, focus, compact
controls, origin/return, and local errors. It does not interpret drawing events.
The initial adapters are process, Homeostat (a domain-owned form hierarchy over
process), and Second Reading (local alternatives, capture, undo, exact Keep).

Existing mutation callbacks remain authoritative. Generic parameters retain their
Compose object; Watch remains read-only. Preview installs require current intent
and exact recipe identity. A pending Create also retains its opening view identity,
so completing a write cannot dismiss a later view. Uncertain writes have no automatic
retry. Second Reading comparison pins output plus recipe and draws both against
one union frame; capture exits comparison before mapping pen coordinates.

Project New/Load/Import clears return targets and separates in-memory draft keys by
project epoch. Closing a popup retains same-page working state; expanding changes
presentation only. Unkept drafts remain memory-only. Durable recovery, a unified
unsaved-work guard, server revision/mutation reconciliation, and the full future
service/factory API in the design proposal remain separate work. No new saved
project format or route to hardware is introduced.

The visible working-bench list was first curated to Venation, Homeostat and
Second Reading (Ian, 8 September); sources now join it by declaring
`library_bench = True` (Magnetic field, Mosca, Mosca 2, Linedraw, Territory,
Gesture Studies since 2026-10-17). Hand Drift joined the same day and left it
again for Gesture Studies, where it is the first study: a source may declare
`listed = False` (catalogue field `listed`) to stay registered, so its layers
resolve and resume in their bench, while leaving the generator dropdown,
quick selectors and browser. Time-axis compatibility remains available for
ordinary layer Watch; it does not place other generators in the Benches category.

A source may also implement `complete_params(params) -> params`, which
`Session` applies to what a layer KEEPS (creation and regenerate, never a
preview): Gesture Studies uses it to pin its frozen-library snapshot and the
content hash of every entry the study names, so a later refreeze never
changes a kept layer.


### Animation random identity (2026-09-09)

`CanvasLayer.effect_seed` is optional, bounded 32-bit metadata. A null value
retains the historic hash-of-layer-ID seed, so older independent layers render
unchanged. Animate B and appended keyframes store their source key's effective
seed; the original A is not modified. Ordinary duplicates, split hatch layers
and exploded baked frames reset the override to null. Both `_layer_ctx` and
tween materialization use `layer_effect_seed`; shaped/tween caches include it
when effects can observe it. Independent authored keyframes can still have
different fields; their identities step at the midpoint for endpoint fidelity.
Snapshot interpolation likewise steps an explicitly changed identity. Existing
animations are repaired explicitly, not guessed from their names at load time.

Generators never receive layer identity: their stored params own randomness.
Equal seed zero is deterministic throughout an animation, matching generator
execution. Module endpoint params are schema-normalized before interpolation
on effect, generator, nested and tray routes. This prevents whole-number JSON
encoding from turning continuous sliders into discrete jumps.

## Preview cancellation (2026-09-09)

`Session.render_work` tracks interactive read scopes with a separate short-held
lock and context-local cancellation events. An edit signals existing readers
**before** waiting for the project lock. Readers arriving while a mutation is
pending start cancelled, preventing queued obsolete renders from delaying an
edit. Only the read-only resolved, effect-preview, plan, sheet and raster API handlers enter
these scopes; they hold the project lock through geometry and metadata capture
so the response describes one snapshot. Plotting and transactional mutation
bodies do not enter a scope.

Compositor stages, tween stamps, generator progress and Ribbon geometry loops
cooperate through `checkpoint()`. Completed pure cache entries remain reusable;
cancelled stage results are not inserted. Occlusion cache finalization runs in
`finally`. The HTTP boundary translates the dedicated cancellation signal into
409 / `render_cancelled`; the browser rejects stale responses separately,
because cancelling HTTP alone does not stop a worker thread. A native geometry
call already in progress must return before cancellation takes effect.


## Nested editing hierarchy and recovery (September 2026)

Project format 3 keeps flat drawing order and animation ownership while adding
nested group metadata. `groups.py` owns world matrices, common reference frames,
visibility and contiguous-block validation; `group_session.py` validates detached
candidates and commits one undo checkpoint. Group placement precedes millimetre
effects in the existing resolver. Linked interpolation factors common ancestry
out of endpoints, then applies output placement once; persisted frame adjustments
preserve live relationships through reparenting/Ungroup. Normal consolidation
bakes world output back into the surviving parent frame. See
[Layer groups](docs/LAYER-GROUPS.md) for the model and editing contract.

`recovery_state.py` observes persistent Session semantics, excluding derived
tween geometry, scrub overlays and serializer provenance. Detached snapshots
carry kept sources/assets/sheets and existing saved-history depth. `recovery.py`
writes per-session atomic archives with previous-valid fallback below CONFIG_DIR.
Save and recovery writes serialize, while revision checks prevent concurrent
edits being marked clean or replaced. App lifecycle supplies the 30-second task;
native close and restart require the final checkpoint. See
[Recovery](docs/RECOVERY.md). Unkept bench drafts are intentionally excluded.

Compose retains generators first; `assets_tab.js` owns the separate Assets tab.
`group_ui.js` provides typed targets/context and injects existing rich layer rows.
`main.js` bridges canvas selections and atomic API operations; `recovery_ui.js`
handles startup and replacement choices. Shortcut guards defer to input fields,
active drawing tools and visible modal editors.

Nested generator interpolation carries the extra hierarchy placement relative
to its legacy parameter-morph frame. Structural edits retain per-reference
baselines as well as input/reference adjustments, so reparenting an ordinary
endpoint cannot move an external nested tween. Shared placement factors out
before interpolation; a reflected midpoint does not require inverting a
collapsed reference frame. The ungrouped cache key remains byte-compatible.
