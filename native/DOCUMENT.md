# The document in Rust: design

Design note, 2026-11-20. Nothing here is built. It says what "the document in Rust" means, how to
build it in stages that each leave a working app, and which choices are Ian's (section I). Read
with `native/BACKLOG.md` ("Project file: direction"), `native/engine/PORTING.md` and
`ARCHITECTURE.md` ("Undo, duplication, consolidation", "Persistence").

Citations are `file:line` at the time of writing. `native/engine/src` is being changed by another
agent (exact/fast switch, parallelism, a caching `Resolver`); where this note depends on that work
it says what it needs from it, not how it is built.

## 0. Where things stand (the facts the design rests on)

- **The document lives in Python today.** `Session` (`axibridge/session.py:265`) owns one
  `Project` (Pydantic, `axibridge/compose.py:298-313`), the per-layer source geometry
  (`session.py:277`), uploaded SVG text, staged documents, and the undo/redo stacks
  (`session.py:292-301`). Assets sit in a process-wide store (`axibridge/assets.py:49`), pens in a
  machine library (`axibridge/stores.py:139-160`).
- **The native app owns nothing.** Every edit is one HTTP request, after which the worker refetches
  the whole project and the whole resolved drawing as JSON (`native/app/src/server.rs:522-525`). On
  `anand` (1.36M vertices) that is tens of megabytes of JSON per edit.
- **The Rust engine can already load and resolve.** `project::load` reads a project folder exactly
  as Python does (`native/engine/src/project.rs:153-182`) and `LoadedProject::resolve` resolves it
  (`project.rs:224-254`): 24 of 26 real projects resolve with every coordinate identical
  (`PORTING.md:649`). It never writes, has no caches, and keeps the project as a JSON `Value`
  (`project.rs:32-43`); its `compose::Project` is a read-only projection of that JSON
  (`compose.rs:133-137`).
- **The Rust engine knows module params but not module forms.** A ported module exposes field
  names, types, defaults, bounds and choices (`params.rs:98-105`), but no labels, titles, groups,
  `format: asset`, view tags or descriptions. The app's inspector renders from the JSON Schema that
  Python's `/api/state` sends (`server.rs:170-189`). Without Python today the inspector would be
  empty.
- **Saving is not atomic and history is huge.** `project_io.save_project` writes files in place,
  then prunes (`project_io.py:90-174`); history is up to four full JSON copies of every layer's
  geometry (`project_io.py:197-211`). Measured on 2026-11-20: `~/AxidrawProjects` is 930 MB, of
  which the `history/` folders of six projects are 611 MB; `anand/history/undo_00.json` alone is
  164 MB against 38 MB of snapshot SVG.

## A. Scope and stages

"The document in Rust" means: the native app holds the open document in its own process, edits
it, keeps its undo history, resolves it with the Rust engine, and saves it in a new file format.
Python stays the lab (decision 7): it is reached through a narrow door for modules Rust lacks, and
it keeps plotting (decision 9).

Each stage leaves an app Ian can open and use by hand. Until stage 4 the app keeps today's HTTP
path as a fallback ("engine mode") for projects the Rust document cannot handle yet, so no stage
takes a feature away.

### Stage 1: the document in memory

**Built 2026-11-20** (`native/BACKLOG.md` "stage one").

A `Document` type in a new crate, the edit operations the app performs today (section B, table
B3), undo/redo with Python's semantics, in-process resolve on a worker thread, a module catalog
so the inspector renders without Python. Opened by importing an old project folder; never saved.

- Without Python afterwards: open any old project whose visible layers resolve in Rust (24 of 26),
  edit every property the inspector shows, add layers from ported generators, regenerate ported
  generators, group, reorder, duplicate, delete, move on the canvas, undo and redo.
- Still Python: saving (the app says so plainly: "this build does not save; use engine mode to
  keep work"), plotting, layers whose generator or effect is not ported (their source params are
  read-only; the layer shows its frozen geometry), and the two projects that do not resolve in
  Rust (`sentinel`, `flat`), which open in engine mode.
- Verified by: the document-operation parity harness (J step 4: the same edit script replayed on a
  Python `Session` and on the Rust `Document`, project JSON and geometry compared bit for bit after
  every step); `check.py` running its one broad path against the in-process document; resolve
  parity on copies of all 26 real projects through the document, not just the loader.

### Stage 2: the file

**Built 2026-11-20** (section K, phases A to C; report: `native/document/parity/RESULTS-stage2.md`,
state and open items: `native/BACKLOG.md` "stage two"). Not done from the list below: opening
from Finder (H5).

The package format (section D): New, Open, Save, Save As, the unkept-work question, recovery points
inside the document, the recovery offer, import of old projects as new documents, the last
resolved drawing written on save.

- Without Python afterwards: everything in stage 1, plus keeping work. A document opens without
  resolving at all (it shows its last resolved drawing first).
- Still Python: plotting, unported modules, `sentinel` and `flat` (engine mode).
- Verified by: save/open round trip (every field and every coordinate identical, undo stack
  included); a kill loop (save, `kill -9` at random points, reopen: always the previous or the new
  version, never a mix); size and time measured on copies of the 26 real projects; `check.py`'s
  file scenario rewritten for documents.

### Stage 3: versions

Undo history persisted in the file, recovery points and snapshots browsable (form per D4), a
version restorable as an ordinary undoable edit, garbage collection of unreferenced pieces, module
revisions recorded and acted on (D6, D7).

- Without Python afterwards: as stage 2, plus history across sessions.
- Verified by: GC property tests (no reachable piece ever deleted; unreachable ones gone after
  save), restore parity (restoring a version gives exactly that version's state), a check scenario
  that saves, edits, reopens and undoes past the reopen.

### Stage 4: the Python door

A stateless Python worker (section F) for modules Rust lacks: their schemas in the catalog, their
generation and effect application on request, results frozen into the document. Engine mode is
retired at the end of this stage.

- Without Python afterwards: everything; layers that need Python show their frozen or last
  resolved geometry and say what is waiting for Python.
- Verified by: door parity (a layer made through the door equals the same layer made by the Python
  `Session`, bit for bit); a check scenario with an unported generator and an unported effect, run
  once with the worker and once with the worker made unavailable.

### Stage 5: plotting handoff

The app sends the drawing it shows to the Python engine to plot (section G). The plot arrangement
of the window is a separate build, with Ian present (decision 9).

- Without Python afterwards: unchanged; plotting needs the Python engine by decision.
- Verified by: the plot document Python builds from the handed-over drawing equals
  `Session.plot_document()` on the same project loaded from its old folder (reloop off, since it is
  nondeterministic: `PORTING.md:519-525`).

## B. The document model

### B1. Types

A new crate, `native/document` (`axibridge-document`), sits between the engine and the app. The
engine stays a geometry library; the document crate owns state, history, files and threads.

```rust
/// One immutable state of the document. Cloning is cheap: every field is shared.
#[derive(Clone)]
pub struct State {
    pub meta: Arc<Meta>,                       // name, guide, view, pens_used, backend_params, plot_options, note
    pub layers: Vec<Arc<Layer>>,               // drawing order, bottom first, as Python
    pub groups: Vec<Arc<Group>>,
    pub geometry: HashMap<LayerId, Geo>,       // source geometry, layer-local frame
    pub svg_files: HashMap<String, Piece>,     // uploaded SVG text, verbatim
    pub staging: Arc<Staging>,                 // capture groups + staged documents, carried, not edited yet
}

/// A layer's geometry block: never mutated, replaced wholesale (the engine's purity contract).
pub type Geo = Arc<GeometryBlock>;
pub struct GeometryBlock {
    pub paths: Vec<engine::Path>,
    pub points: usize,
    pub hash: OnceLock<Hash>,                  // content address, computed when first needed
    pub made_with: Option<MadeWith>,           // who generated it (section C2)
}

pub struct Layer {                             // CanvasLayer, field for field
    pub id: LayerId, pub name: String, pub group_id: Option<GroupId>,
    pub visible: bool, pub inherited_visible: bool, pub draw: bool,
    pub source: Source, pub transform: Affine, pub effects: Vec<EffectStep>,
    pub effect_seed: Option<u32>, pub pen_id: Option<String>,
    pub occluder: bool, pub receives_occlusion: bool,
    pub occlude_groups: Vec<Channel>, pub receives_groups: Vec<Channel>,
    pub region: bool, pub region_boundary: Boundary, pub occlusion_margin_mm: f64,
    pub frame_offset: f64, pub frame_follow: bool,
    pub animation_owner_id: Option<LayerId>,
    pub tween_input_transform: Affine,
    pub tween_reference_transforms: BTreeMap<LayerId, Affine>,
    pub tween_reference_baselines: BTreeMap<LayerId, Affine>,
    pub extra: serde_json::Map<String, Value>, // fields this build does not know, kept verbatim
}

pub struct Source { pub kind: SourceKind, pub generator: Option<String>,
                    pub params: Option<serde_json::Map<String, Value>>,
                    pub svg_layer: Option<i64>, pub quantization_mm: f64 }
pub struct EffectStep { pub effect: String, pub enabled: bool, pub params: serde_json::Map<String, Value> }
pub struct Group { pub id: GroupId, pub name: String, pub parent_id: Option<GroupId>,
                   pub visible: bool, pub inherited_visible: bool, pub transform: Affine }

/// The open document: the current state, its history, and what is outside history.
pub struct Document {
    state: State,
    history: History,                          // B4
    rev: u64,                                  // B5
    assets: AssetTable,                        // name -> Piece; outside undo, as in Python
    file: Option<FileHandle>,                  // package path, saved state id, lock (D)
    resolved: Option<ResolvedDrawing>,         // last resolve: per layer, with its inputs' fingerprint
}
```

Pens are not document state beyond `pens_used`: the machine pen library is read from
`CONFIG_DIR/pens.json` (`stores.py:139-142`), merged over `pens_used` exactly as `Session.pens()`
does (`session.py:488-494`), and a pen is copied into `pens_used` whenever a layer starts using it
(`session.py:496-500`). Stage 1 read the library only. Since 2026-11-22 the native app edits it too
(File > Pens…, `app/src/pens.rs`, `document/src/pens.rs`): through the engine's pen routes while an engine answers
on the app's port, else by an atomic re-read-and-replace of the file; a changed file is re-read and handed to the
document (`Command::SetPens`), which refreshes its `pens_used` copies outside history as `upsert_pen` does.

The canvas view (zoom, pan) is not document state: it goes into an unversioned `window.json` in the
package (D1) and never makes the document dirty. The project's `view` (portrait or landscape) is
document state, because changing it re-orients layers (`session.py:663-717`).

### B2. What stays as Python has it, and what changes

Kept unchanged, so that import, parity checks and an export back stay trivial:

- every field of `Project`, `CanvasLayer`, `LayerSource`, `EffectStep`, `LayerGroup`, `PaperGuide`,
  `PlotOptions`, `Pen` (`compose.py:96-313`, `stores.py:27-46`), with the same names and defaults;
- module params and effect params as JSON objects, never typed structs: Python distinguishes `3`
  from `3.0` and the output depends on it (`PORTING.md` rules 8 and 29), and a `serde_json::Value`
  keeps that distinction;
- layer ids (8 hex characters), the drawing order (bottom first), group membership as `group_id`
  over a flat layer list (`ARCHITECTURE.md:667-675`);
- the resolve contract: the document hands the engine the same project JSON and source geometry
  `Session.resolved()` hands `compose.resolve_project` (`session.py:3257-3263`).

Changed:

- **Geometry is identified by content.** A layer's source geometry is a `GeometryBlock` with a
  hash, not an SVG file reference; `LayerSource.file` exists only on import and export.
- **Provenance is recorded** (`made_with`, section C2) outside the Python-shaped fields.
- **Validation happens before the checkpoint.** Python's `update_layer` checkpoints before it
  checks the patch keys (`session.py:1030`, then `KeyError` at `1049-1050`), so a refused patch
  leaves an undo entry that changes nothing and still bumps `edit_rev` (`app.py:151`). The
  document builds the candidate first and commits only a valid one. This is a deliberate
  divergence; the parity harness must not test for the empty step.
- **Assets are bytes by content**, outside history as in Python (`server.rs:396`), but each saved
  version records the asset table it had (section D6).

### B3. The edit API

Every mutation the app performs today, from the request it sends to the document operation that
replaces it. "One" means one undo step, taken from the `_checkpoint()` call in the Python method.

| # | App call site | Request today | Python method (checkpoint) | Document operation | Undo |
|---|---|---|---|---|---|
| 1 | `edits.rs:84-87`, `server.rs:509` | `PATCH /api/layers/{id}` (name, visible, pen, effects, transform, occlusion, region, frame fields) | `update_layer` (`session.py:1030`) | `patch_layer(id, LayerPatch)` | one |
| 2 | `edits.rs:54,89`, `server.rs:510-513` | `POST /api/layers/{id}/regenerate` `{params, coalesce: false}` | `regenerate_layer` (`session.py:904`, key `252-259`) | `regenerate(id, Option<params>, Coalesce)` | one; coalesced when a key is given |
| 3 | `edits.rs:39`, `server.rs:539` | `POST /api/layers/{id}/effects/preview` | `preview_layer_effects` (`session.py:965-981`, read-only) | `preview_effects(id, steps)` on the resolver | none |
| 4 | `ops.rs:195` | `POST /api/layers/generate` | `add_generated_layer` (`session.py:754`) | `add_generator_layer(module, params)` | one |
| 5 | `ops.rs:209` | `POST /api/layers/delete` (a lone keyframe) | `delete_layers` (`session.py:1200`) | `delete_layers(ids, cascade)` | one |
| 6 | `ops.rs:212` | `POST /api/compose/selection/delete` | `delete_selection` -> `delete_layers` (`group_session.py:206-214`) | `delete_targets(targets)` | one |
| 7 | `ops.rs:223` | `POST /api/layers/{id}/duplicate` (a lone keyframe) | `duplicate_layer` (`session.py:2630`) | `duplicate_layer(id)` | one |
| 8 | `ops.rs:226` | `POST /api/compose/selection/duplicate` | `duplicate_selection` (`group_session.py:15`) | `duplicate_targets(targets)` | one |
| 9 | `ops.rs:238` | `POST /api/compose/groups` | `create_group` (`group_session.py:15`) | `group_targets(targets, name)` | one |
| 10 | `ops.rs:249` | `POST /api/compose/selection/ungroup` | `ungroup_selection` (`group_session.py:15`) | `ungroup_targets(targets)` | one |
| 11 | `ops.rs:263` | `PATCH /api/layers/{id}` with `transform` | `update_layer` (`session.py:1030`) | `patch_layer` | one |
| 12 | `ops.rs:267`, `canvas.rs:19` | `POST /api/compose/selection/transform` | `transform_selection` (`group_session.py:15`) | `transform_targets(targets, delta)` | one |
| 13 | `ops.rs:275,294` | `PATCH /api/compose/groups/{id}` (name, visible) | `update_group` (`group_session.py:15`) | `patch_group(id, GroupPatch)` | one |
| 14 | `ops.rs:318` | `POST /api/layers/order` | `reorder_layers` (`session.py:1239`) | `reorder_layers(ids)` | one |
| 15 | `ops.rs:339` | `POST /api/compose/selection/reparent` | `reparent_selection` (`group_session.py:15`) | `reparent_targets(targets, parent, before)` | one |
| 16 | `server.rs:515-516` | `POST /api/undo`, `/api/redo` | `undo`/`redo` (`session.py:430-457`) | `undo()`, `redo()` | moves between stacks |
| 17 | `server.rs:501-505` | `POST /api/assets` | `asset_store.put` (`api.py:568-585`) | `put_asset(name, bytes)` | none (outside history) |
| 18 | `file.rs:110` | `POST /api/project/new` | `_replace_project` (`api.py:2450-2472`) | `Document::new()` | history starts empty |
| 19 | `file.rs:111`, `server.rs:517` | `POST /api/project/load` | `load_project` + `restore_history` (`api.py:2374-2384`) | `Document::open(path)` / `import_folder(path)` | history from the file |
| 20 | `file.rs:122,127` | `POST /api/project/save` `{name?}` | `save_project` (`api.py:2344-2366`); a new name checkpoints (`2348-2350`) | `save()`, `save_as(path)` | Save none; Save As with a new name one, as Python |
| 21 | `file.rs:140,226-227`, `engine.rs:136` | `/api/recovery/{ack,checkpoint,restore,discard}` | `api.py:2475-2510,2583` | `recovery_offer()`, `restore_recovery()`, `discard_recovery()`, `write_recovery_point()` | replaces the document |
| 22 | `server.rs:518-519` | none (Reload, Sync refetch) | none | Reload re-reads the current state; Sync disappears (no other client edits this document) | none |

What each operation must carry over from Python, beyond the checkpoint (the parity harness tests
each):

- `patch_layer`: `visible` also sets `inherited_visible` (`session.py:1021-1022`); `group_id` is
  refused (`1023-1024`); an animation keyframe refuses `visible` and occlusion fields (`1027-1029`);
  a transform on a tween moves its keyframes instead (`1032-1043`); effects pass through
  `_completed_effects` (`1044-1046`, identity for every ported effect: `registry.py:303-312`);
  the pen is copied into `pens_used` (`1055`); a `frame_offset` change on a live time-axis
  generator regenerates it in the same step (`1066-1073`).
- `add_generator_layer`: the seed roll for an integer `seed` field (`session.py:2883-2904`), the
  module's `complete_params` (`2845-2852`, identity for ported sources), the opening transform
  (`_placement_transform`, `622-661`: frame fit, centring of image generators, the portrait
  quarter-turn for `orientation == "geometry"` with the slide back onto the bed),
  `frame_follow` defaulting on for clip-backed layers (`555-567`), the module label as name.
- `regenerate`: generate against the candidate before committing; a baked layer returns to live
  (`session.py:908-909`); the time axis folded with `frame_offset` (`525-552`).
- group operations: `groups.py` and `group_session.py` ported literally, including
  `_preserve_frames` for tweens (`group_session.py:54-69`) and the pruning of empty groups
  (`group_session.py:162,213`).
- `delete_layers`: animation families and the tween cascade (`session.py:1188-1227`), then
  `normalize_animation_order` (`compose.py:356-369`).

Python has more mutations than the app uses (project settings and view, shape ops, face fill, SVG
upload, tween and keyframe editing, animate, rehearse, consolidate, merge, split hatch, staging and
capture, the interrupted-plot baker, lineart and separation stacks, gallery insert, backend
params). The document carries their data unchanged (unknown fields in `extra`, staging as is);
each operation is ported when the app gains the feature, with a row added to the parity harness.

### B4. Undo

Two designs:

1. **Snapshots that share structure** (recommended). Undo stores whole `State` values; because every
   field is an `Arc`, a snapshot costs the vectors of pointers plus whatever the edit replaced.
   This is exactly Python's model (`session.py:353-386`: deep-copied `Project`, geometry shared by
   reference), so behaviour carries over one to one: two stacks rather than a cursor
   (`session.py:292-301`), a real edit clears redo (`339`), undo and redo reset the coalesce key
   (`438,451`), a checkpoint with the same coalesce key as the last one adds nothing (`340-345`),
   trimming by count (50, `session.py:61`) and by geometry (oldest undo first, then furthest redo,
   never the last undo step: `407-417`). It also gives versions (stage 3) for free: a version is a
   `State`.
2. **An operation log** (inverse operations replayed). Smaller in memory for geometry-replacing
   edits, but every operation needs an exact inverse, including the group operations that
   recompute tween frames and the delete cascade; a wrong inverse corrupts the document silently.
   Rejected.

Memory on `anand` (3 layers, 1.36M source vertices): a snapshot after a non-geometry edit (a
transform, an effect slider, an eye) holds three `Arc<Layer>` pointers, one new `Layer` of a few
hundred bytes, and a three-entry map: well under 1 KB. Fifty such steps are under 50 KB, against
Python's measured ~29 KB per step on a 16-layer project (`session.py:47-51`). A regenerate of one
of its layers (about 450k vertices) pins the old block: 16 bytes per point plus about 25 bytes per
path, so about 7.3 MB, against about 58 MB in Python at its measured 130 bytes per point
(`session.py:52-56`). The geometry budget is kept in bytes at Python's figure (about 64 MB, i.e.
about 4M retained points instead of Python's 500k: `session.py:63`), so `anand` keeps about eight
regenerate steps of its largest layer and the full 50 of everything else. Assets stay outside
history, as in Python (`_restore` never touches the asset store: `session.py:376-386`).

### B5. Revisions and change notification

`rev` is a `u64` bumped exactly where Python bumps `edit_rev`: every committed operation (including
a coalesced continuation, `session.py:338`), undo and redo (`443,456`), New and Open
(`recovery_state.py:147`). After each, the document publishes:

```rust
pub struct Changed {
    pub rev: u64,
    pub state: State,                 // the new current state (cheap clone)
    pub what: &'static str,           // status-bar word, as Outcome::Project carries today
    pub touched: Touched,             // Layers(ids) | All
    pub select: Option<Vec<String>>,  // the app's Pick, decided by the operation
    pub can_undo: bool, pub can_redo: bool, pub dirty: bool,
}
```

The UI keeps the latest `State` and repaints. `touched` lets the canvas rebuild GPU buffers
(`lines.rs`) only for layers whose resolved geometry changed; it compares block identities, so a
missed `touched` costs speed, never correctness. "Dirty" is computed the way Python's fingerprint
works (`recovery_state.py:40-94`): the current state's content id against the saved one, so undoing
back to the saved state makes the document clean again, as it does today.

### B6. Threading, cancellation, previews

Three kinds of thread:

- **The UI thread** holds an `Arc` to the current `State` and never waits on geometry. It sends
  commands to the document host the way it sends `Change`s to `server::Worker` today
  (`server.rs:558-576`): keep that enum and that queue shape so the UI code changes little.
- **The document host** (one thread) owns `Document`, runs operations in order, and generates
  for ported modules (a regenerate can take hundreds of milliseconds: `flowfield` 238 ms,
  `misremembered` 477 ms, `PORTING.md:279-302`). Python generates before checkpointing so a failed
  generation changes nothing (`session.py:894-904`); the host does the same.
- **The resolver** (one coordinator thread, using the engine's parallelism inside) resolves the
  newest state only. Each resolve carries the `rev` it was asked for; a newer state makes it
  stale. Cancellation is cooperative, as Python's `render_work.checkpoint()` between stages
  (`compose.py:418,426`, `ARCHITECTURE.md:645-662`): the resolver checks an atomic "wanted rev"
  between layers and between effect steps and abandons a stale resolve. A GEOS call already running
  finishes first (the same limit Python has). The engine's compositor has no such hook today
  (`compose.rs` has no checkpoint); the caching `Resolver` being built must accept one
  (`should_stop: &dyn Fn() -> bool`) and must key its memo on block identity or content hash, which
  `GeometryBlock` provides.

Slider drags keep the web app's contract (`edits.rs:1-3`): while the pointer is down the inspector
sends previews, latest wins (`server.rs:466-472`); on release one operation commits, one undo step.
In-process, the preview is the engine's `transform_paths` plus `apply_effect_stack` on that one
layer (`compose.rs:262,267`), paper space, before occlusion, as today. Once the caching resolver is
in, a whole-drawing preview of the candidate state (occlusion included) is possible when it is
cheap; that is a later improvement, not stage 1.

Exactness (decision 8): interactive resolves run `Fast`; when nothing has changed for about a
second, the resolver runs `Exact` and that result is what is saved and plotted. The two differ by
under 0.05 mm on polygon modules only, which decision 8 accepts for what the canvas shows. No
switch is shown.

The engine's asset store is one process-wide object (`engine/src/image/assets.rs:66-68`) and its
README says one resolve per thread (`PORTING.md:711-714`). In stage 1 the host serialises asset
changes against running resolves (an upload waits for the resolver to be idle). The real fix,
an asset set passed into each resolve, is an engine change listed as risk H4.

## C. Geometry and generation

### C1. When geometry is generated, frozen, regenerated

The rule Python already follows stays: a document never runs a generator to open
(`PORTING.md` rule 26). Source geometry is generated only when:

- a layer is added (`add_generator_layer`);
- Ian regenerates, or edits a source param (which regenerates on release: `edits.rs:19-20,89`);
- a `frame_offset` change folds into a time axis (`session.py:1066-1073`);
- transiently, for a resolve at a master `t`: clip-follow generators and tween endpoints
  (`session.py:3265-3319`, `project.rs:270-305`). That geometry is never stored.

Generated geometry is frozen at once: it becomes the layer's `GeometryBlock`, with `made_with`.
Effects are never frozen into the layer; they run at every resolve, with the caching resolver
making that cheap. Consolidate (bake) stays the explicit way to freeze effects into the source.

### C2. Module versions

Nothing in either engine has a version today. Proposed:

- **A Rust module** declares `const REV: u32` on its `SourceModule` / `EffectModule` impl
  (`registry.rs:16-35`; a trait constant with a default of 1).
- **A Python module** declares `output_rev: ClassVar[int] = 1` on its class (`registry.py`). This
  is a small additive change to the lab; the web app's format does not change.
- **The rule:** a module's REV changes when, and only when, its output changes for some input. A
  port has the REV of the Python version it reproduces; the parity harness checks the two agree.
  To catch a forgotten bump, `parity/golden.json` holds, per module, its REV and the SHA-256 of its
  output on three fixed cases; output that changes under an unchanged REV fails the harness. The
  compositor has a REV of its own (occlusion and regions change drawings too).
- **What a layer records:** `made_with = {engine: "rust" | "python", module, rev, build}`, where
  `build` is the engine crate version and git commit (informational; REV decides). Imported layers
  get `{engine: "python", module, rev: 0, imported_from: "<folder>"}`: Python kept no record, so
  "0" means "made before revisions were recorded".
- **What the last resolved drawing records:** the REV of every effect module and of the compositor
  it ran with, and the exactness.

How a layer made by an older version behaves:

- It opens with its frozen source geometry, always (nothing is regenerated).
- Its effects run with today's modules. If an effect's REV differs from the one recorded with the
  last resolved drawing, today's drawing may differ from the saved one; what then is D6.
- Regenerating, or editing a source param, uses today's module: the drawing may change beyond the
  edited param. Whether and how that is said is D7.
- Old module versions are not kept runnable. If that is ever wanted, the Python door could run an
  old commit of the lab in a worktree; out of scope.

### C3. The cache and what persists

The caching `Resolver` (other agent) is a pure accelerator, as Python's caches are
(`PORTING.md:562-564`): nothing it holds is document state. What the document needs from it: memo
keys built from block identity or content hash plus the layer's own inputs, a cancellation hook,
and per-layer results with their identities, so the canvas and the save can tell which layers
changed. As of this writing the work in progress keys geometry by a 128-bit content hash of every
coordinate (`engine/src/cache.rs:1-18`); `GeometryBlock` should then carry that key, computed once
when the block is made, so a resolve does not rehash 22 MB of `anand` each time. That hash is not
the file's SHA-256 (D3); the two serve different purposes and both are computed once per block.

What persists in the file is the **last resolved drawing**: per layer, the final resolved geometry
(after occlusion and regions), the inputs' fingerprint (a hash over the state manifest, pens'
diameters and asset hashes), the module REVs and the exactness. It is written on Save from the
latest exact resolve. On open it is shown at once; a background resolve then checks it. Identical
(the normal case): nothing happens. Different: D6.

## D. The file format

### D1. Package layout

```text
anand.axibridge/                    a folder; Finder shows one file once the type is registered
  document.json                     the current state, readable; written last, it is the commit point
  pieces/
    3f/3fa9...e1.geom               layer geometry, binary (D3)
    a0/a07c...44.json               a version manifest, the versions index, a staging snapshot
    c1/c1d2...9b.jpg                an asset, verbatim, with its own extension
    77/77ee...02.svg                an uploaded SVG, verbatim
  recovery.json                     present only while a recovery point exists (D7)
  window.json                       zoom and pan; never versioned, never makes the file dirty
  .lock                             advisory lock of the app that has it open
```

The free-text note (decision 5) is a field of the description, not a file of its own, so it travels
with versions. A second app opening a locked document opens it read-only.

### D2. The description

`document.json` is JSON (`serde_json`, with `float_roundtrip` as the engine requires:
`engine/Cargo.toml` comments). JSON because the description must be exactly Python's
`model_dump` shape for parity, import and export, because it keeps `3` apart from `3.0`, and
because both sides already parse it identically. TOML was considered and rejected: no null, and the
nested effect stacks read worse. It is pretty-printed with one rule that keeps it readable: arrays
of numbers stay on one line. That matters because some generators keep their geometry in params
(`brush` strokes, `territory`, `drawing`): `angels/project.json` is 1.2 MB today, most of it
indentation around single numbers (its layers' params total about 340 KB of compact JSON).

```json
{
  "format": "axibridge-document",
  "format_version": 1,
  "written_by": {"app": "axibridge-native 0.1.0", "engine": "0.1.0+374da86"},
  "saved_at": "2026-11-20T14:03:11Z",
  "note": "",
  "project": { "...": "Project.model_dump(mode='json') minus source.file and staging snapshots" },
  "geometry": {
    "9491fce0": {"piece": "3fa9...e1", "paths": 812, "points": 451230,
                 "made_with": {"engine": "python", "module": "fast_marching_contours", "rev": 0,
                               "imported_from": "anand"}}
  },
  "svg_files": {"sources/upload-a.svg": "77ee...02"},
  "assets": {"clip#0000.jpg": "c1d2...9b"},
  "staging": {"snapshots": {"<group id>": "a07c...44"}, "documents": {"staging/x.svg": "..."}},
  "resolved": {"exactness": "exact", "inputs": "5e1b...", "compositor": 1,
               "modules": {"coherent_jitter": 1, "freehand": 1},
               "layers": {"9491fce0": "88aa...10"}},
  "versions": "a07c...44"
}
```

Schema versioning: `format_version` is an integer. A reader refuses a higher version than it knows,
with a plain message. Additive changes (a new optional key) do not bump it: unknown keys are kept on
read and written back (`extra`). A change that alters meaning bumps it and comes with a migration
function `vN_to_vN+1` and a test that opens a fixture of every earlier version. The `project` object
keeps Python's own `version: 3` (`compose.py:299`), untouched.

### D3. Binary geometry

One piece per layer geometry block, little endian (both the Mac and the Pi are):

```text
magic     8 bytes  "AXGEOM\0\x01"
flags     u32      bit 0: body compressed (reserved; 0 in format 1)
n_paths   u64
n_points  u64
counts    u32 x n_paths        points per path
filled    ceil(n_paths / 8) bytes, a bitset, then zero padding to a multiple of 8
xy        f64 x 2 x n_points   x, y interleaved, raw IEEE-754
```

Precision is f64 and exact: the engine is bit-identical to Python, and a stored drawing must plot as
it was resolved. Closure is not stored; it is first point equal to last, as everywhere
(`geom.rs:41-43`). Integrity is the content address itself: the file name is the SHA-256 of its
bytes (the engine already has SHA-256: `src/sha256.rs`; its speed on 22 MB is to be measured, H9),
checked when a piece is read, and in full by `axengine doc verify`. A piece is never modified.
Compression is left out of format 1 deliberately: f64 coordinates compress poorly without a
byte-shuffle step, and the sizes below do not need it; the flag reserves the door.

### D4. Content-addressed storage and garbage collection

Every piece is named by its hash, so identical content is stored once: a duplicated layer, an undo
state that did not touch a layer, a version that kept an asset, a resolved layer equal to its
source. A **state manifest** is a JSON piece with the shape of `document.json` minus `versions`
and `resolved`; the **versions index** is a JSON piece listing state manifests:

```json
{"undo": ["<manifest>", "..."], "redo": ["..."],
 "saves": [{"state": "<manifest>", "at": "2026-11-20T14:03:11Z"}],
 "snapshots": [{"name": "before the red pass", "state": "<manifest>", "at": "..."}]}
```

What `saves` and `snapshots` hold, and how they are shown, depends on D4 and D5. GC is mark and
sweep after each successful save: roots are `document.json`, `recovery.json` and everything the
versions index reaches; every piece not reached is deleted. GC runs on the document host, after the
commit, never concurrently with a write; a crash during GC only leaves extra pieces for the next one.

### D5. Atomic save and crash safety

1. Write each piece not already present to `pieces/tmp-<random>`, `fsync` it, rename it to its
   hashed name. Pieces are immutable, so an existing name is skipped.
2. Write the state manifest and the versions index the same way.
3. One `fcntl(F_FULLFSYNC)`: on macOS a plain `fsync` does not flush the drive's cache, and the
   commit below must not reach the disk before the pieces it names.
4. Write `document.json.tmp`, `F_FULLFSYNC` it, `rename` it over `document.json`, `fsync` the
   package folder. This rename is the commit.
5. GC.

A crash before step 4's rename leaves the previous `document.json` and some unreferenced pieces; a
crash after it leaves the new one. Python's `_JsonStore` uses the same write-and-rename idea for the
pen library (`stores.py:127-132`); `project_io` does not (`project_io.py:101-174` writes in place).
The kill loop in stage 2 tests this.

### D6. Assets

Assets are stored verbatim as pieces, keeping their extension (decoding must see the exact bytes:
`PORTING.md` rules 14-20). The description maps asset name to piece (`assets`). A frame sequence is
what it is today, assets named `<prefix>#NNNN.<ext>` (`assets.py:26-29`): `anan` has 241 of them,
20 MB. A large image costs its own size once, however many versions keep it. Uploading an asset is
not an undo step, as in Python; each saved state manifest records the asset table, so restoring a
version restores its images (this is new: Python's history ignores assets).

### D7. Autosave and recovery

Python's "unkept work" is: changed since the last save, by fingerprint (`recovery_state.py:124-136`);
a 30-second task writes a recovery ZIP to `CONFIG_DIR/recovery` when dirty (`app.py:63-77`), and
one more on shutdown (`app.py:81-83`); the app offers recoveries at start (`file.rs:209-231`) and
asks Save, Continue with recovery, Discard or Cancel before replacing unkept work
(`api.py:2435-2447`, `file.rs:170-192`).

In the document, by decision 3, recovery points live in the file:

- Every 30 seconds while dirty, and on SIGTERM, SIGINT, SIGHUP (`engine::stop_on_signals` today),
  the host writes the current state's pieces and a `recovery.json` pointing at its manifest and at
  the undo stack. `document.json` is not touched, so what opens as "saved" does not change.
- On open, a `recovery.json` whose state differs from the saved one is offered: Restore (the
  recovered state becomes current, dirty, with its undo stack) or Discard (the file is removed;
  its pieces go at the next GC).
- Save removes `recovery.json` after the commit.
- The unkept-work question keeps its four answers; "Continue with recovery" writes a recovery point
  and then replaces the document.
- A document never saved has no package yet. It is kept in `CONFIG_DIR/untitled/<id>.axibridge`
  (machine-level, as today's recovery folder: `recovery.py:61-62`) and offered at the next start
  with the existing dialog. Saving moves it to its chosen place.

Whether recovery points become browsable versions is part of D4.

### D8. Size estimates for his projects

Format 1 stores source geometry and the last resolved drawing at 16 bytes per point, plus assets
verbatim. Source point counts below are estimated from the snapshot SVG sizes at the 28 bytes per
point measured on `anand` (38 MB of SVG for its 1.36M points); resolved counts are from
`PORTING.md:654-679`. Nothing here is measured on the new format yet.

| # | Project | Today | Source | Resolved | Assets | New file (no history) |
|---|---|---|---|---|---|---|
| 1 | anand | 195 MB (156 MB history) | about 22 MB | about 22 MB | 0.7 MB | about 45 MB |
| 2 | anan | 147 MB (119 MB history) | about 5 MB | 1.2 MB | 20 MB | about 26 MB |
| 3 | mudra1 | 96 MB (90 MB history) | about 3.5 MB | 2.2 MB | 0.2 MB | about 6 MB |
| 4 | alar3 | 78 MB (45 MB history) | about 12 MB | 1.0 MB | 11 MB | about 24 MB |
| 5 | angels | 13 MB (10 MB history) | about 0.4 MB | 0.8 MB | 1.4 MB | about 3 MB |

History adds only what changed: a description edit adds a manifest of a few kilobytes (more for
layers whose params are geometry); a regenerate adds the new block (about 7 MB for one `anand`
layer). How much of that a file keeps is D5.

### D9. Inspectable by hand

- `document.json` is the whole current description, readable in any editor.
- Text pieces are `.json`, assets keep their extension, so Quick Look opens them from "Show Package
  Contents".
- `axengine doc` subcommands (the engine CLI already exists: `src/bin/axengine.rs`): `info FILE`
  (layers, sizes, versions), `cat PIECE --svg | --json` (a geometry piece as SVG or JSON),
  `verify FILE` (every hash, every reference), `versions FILE`, `gc FILE --dry-run`, and
  `export-folder FILE DIR` (section E3).

### D10. Extension and document type on macOS

`bundle.sh:14-38` writes a minimal `Info.plist`. Registration adds `UTExportedTypeDeclarations` (an
identifier such as `local.axibridge.project`, conforming to `com.apple.package`, with the
extension) and `CFBundleDocumentTypes` (role Editor, rank Owner, `LSTypeIsPackage`). Until the app
is registered with Launch Services the package simply shows as a folder, which is harmless. The
extension and the kind name Finder shows are Ian's: D1. Whether the app receives a document
double-clicked in Finder depends on the framework passing macOS's open-file event through winit;
that is unverified (H5).

## E. Import and coexistence

### E1. Importing an old project folder

Import reads the folder with the engine's loader (`project::load`, identical to Python on 107 of 107
layers' source geometry: `PORTING.md:634-639`), then builds the typed state from the normalised JSON
(the loader already applies Python's load-time migrations: `project.rs:70-139`). It also reads:

- the persisted history (`history/undo_*.json`, up to four entries), which Python restores on load
  (`api.py:2470`); content addressing makes them cheap to keep, but parsing `anand`'s 164 MB entry
  takes seconds, so it runs after the drawing is shown;
- staging: capture snapshots (`staging/snapshot-*.json`) and staged SVGs, carried as pieces;
- assets, verbatim; pens from `pens_used`.

Every imported layer gets `made_with` with `rev: 0` and `imported_from`. Nothing is written into the
old folder, ever.

**What cannot be imported fully yet.** A layer whose generator is not ported keeps its frozen
geometry and its Python provenance; it resolves (loading never generates), but its source params
are read-only until stage 4. A layer with an enabled effect that is not ported blocks that layer's
resolve in Rust. At import, if a Python engine is reachable, the importer can ask it once for the
project's resolved drawing and store it as the last resolved drawing, so the document opens
looking right; without Python such a project opens in engine mode until stage 4. Today that is
`sentinel` and `flat` (`PORTING.md:685-689`); every other real project imports fully.

### E2. The projects folder and its siblings

`~/AxidrawProjects` holds 41 folders: 26 projects and 15 dated siblings (`before-…`,
`…-recovery-…`, `ribbon-…-repaired-…`) made before risky changes in September. What happens to
them is D9; nothing in stages 1-3 touches them.

### E3. Exporting back for the web app

Decision 6 makes import one way and leaves the web format alone; whether a document can still be
handed to the lab is D10. If yes, the export is simple because the description keeps Python's
shape: write `project.json` from `project`, one `sources/gen-<id>.svg` per generator, baked and
tween layer with the snapshot writer's exact format (`project_io.py:51-74`, 17 significant
digits, real fills), uploaded SVGs and assets verbatim, no history. The result loads in the web app
with identical geometry (the snapshot round trip is already exact: `PORTING.md:640-642`).
Provenance and versions do not survive the trip.

### E4. Living beside the web app

Today both apps edit one project through one engine and follow each other (`server.rs:290-309`,
`app.py:143-161`). A document owned by the native app is invisible to the web app and to the MCP's
"live" target, which edits whatever the Python engine has open (`docs/MCP.md`). The web app keeps
its own projects in its own format; that is decision 6. What agents should be able to do with the
native app's open document is D11.

## F. The Python door

### F1. What exists

- `POST /api/generators/preview` (`api.py:384-427`) is stateless (no layer, no lock, no undo) but
  rounds every coordinate to 0.01 mm and thins the drawing to 60,000 points
  (`_preview_payload`, `api.py:430-439`). Good for a quick preview, useless for freezing.
- `POST /api/layers/{id}/effects/preview` (`api.py:446-459`) applies a candidate stack to a layer of
  the engine's own open project (`session.py:965-981`): bound to that session, so not usable on a
  layer the engine does not hold.
- The MCP's `try_generator` and `try_effects` call exactly these two
  (`axibridge_mcp/tools_modules.py:63-100`), so they inherit both limits.
- `GET /api/state` lists every module with its JSON Schema, defaults, label and categories
  (`api.py:143`, read by `server.rs:325-339`): the catalog the door needs.

### F2. What to add on the Python side

A worker process, not new endpoints on the web server: `python -m axibridge.door`, started by the
app from the repo's `.venv` (the same discovery `engine.rs` already does), talking over its
stdin and stdout. Reasons: Python's asset store and generate memo are process-wide singletons
(`assets.py:49`, `gencache.py:56-57`), so a door request handled by the web server would swap the
web session's images; a separate process has its own; and the app needs no port, no lock and no
change to the web API. The worker is stateless apart from caches.

Its wire format is the one the parity harness already speaks: `AXEN0001` requests with raw
little-endian f64 coordinates (`engine/src/io.rs:1-18`, `parity/common.py:72-112`), framed with a
length prefix. Commands:

- `hello`: Python build, `output_rev` of every module.
- `catalog`: the `modules` part of `/api/state`, plus fonts and the Gesture Studies hands
  (`server.rs:340-354`) for the pickers.
- `generate {module, params, keep, assets}`: validates, and when `keep` applies the seed roll and
  `complete_params` as a kept layer would (`session.py:738-739`); returns the completed params,
  the full-precision document (every layer, names and colours) and the module's REV.
- `apply {effect, params, ctx, paths, assets}`: one effect step; `ctx` is the full
  `EffectContext` (layer id, translation, seed, page, line diameter: `compose.py:404-413`), so
  effects that depend on placement or seed match a Python resolve.
- `complete_effect {effect, params, previous}`: `complete_params` for kept effect steps (the Hand
  effect pins its hand: `registry.py:303-312`).
- `assets` is a map of name to piece path inside the package; the worker loads changed ones into
  its own store (same machine, so paths suffice).

Python side, about 200 lines in `axibridge/door.py` plus the encode/decode helpers promoted from
`native/engine/parity/common.py`. The web app does not change.

### F3. How door results enter the document

- **Generators:** the returned document becomes the layer's `GeometryBlock`
  (`made_with.engine = "python"`), the completed params are stored, one undo step, exactly like a
  Rust generation.
- **Effects:** the resolver runs a stack step by step; a step whose module is not in Rust goes
  through the door. Results are kept in a **door memo** inside the document, keyed by the SHA-256
  of (input block hash, effect id, canonical params, ctx, REV) and pointing at a geometry piece.
  The memo is saved, so a document reopened on a machine without Python still resolves as long
  as the inputs of those steps did not change. Regions use the same path for their stacks.
- **Tweens and clip-follow** over unported generators (`sentinel`, `flat`) call `generate` per
  frame, memoised by params; slow, but correct.
- **While dragging** a param of an unported module, the preview may use
  `/api/generators/preview`-style thinning on the worker side; the stored result on release is
  always full precision.

### F4. When there is no Python

The worker is started lazily, in the background, as soon as an open document contains a module
Rust lacks, so its import time (H7) is spent before it is needed. If it cannot start (no `.venv`,
a crash):

- the document still opens, shows its last resolved drawing, saves, and edits everything Rust can;
- a layer that needs Python and has no memo hit keeps its last resolved geometry, marked as
  waiting for Python, and its unported parts are read-only;
- nothing is ever regenerated or re-resolved with a guess; the status bar says which layers wait.

## G. Plotting handoff

The Python engine plots `Session.plot_document()`: the resolved drawing, flattened per layer with
pens, pen-offset compensated, then optimised (crop, merge, simplify, sort, reloop:
`session.py:3448-3456,3479-3521`), with motion params from `effective_params`, through the manager
that owns the serial port and the Pi path (`api.py:2144-2165`).

Two ways to hand it a Rust document:

1. **Hand over the drawing** (recommended): a new `POST /api/plot/document` that takes what the canvas
   shows (per-layer exact resolved geometry, layer ids, names, pens and their `pens_used` entries,
   `plot_options`, `backend_params`, the target) and runs the same `flatten_to_document`,
   `_pen_offsets`, `_optimize` and `effective_params` code on it, then `manager.start_plot`. One
   resolve (the canvas's), one plotting path (Python's): "Plot plots what the canvas shows" holds
   by construction. The endpoint is motion: it goes into `tools_api._MOTION`, as the MCP rule in
   `CLAUDE.md` requires.
2. Export an old-format folder and load it into the engine's session. Rejected: it replaces
   whatever the web app has open (with the unkept-work guard in the way: `api.py:2450-2472`),
   writes SVG for every plot, and makes Python resolve again, a second resolve path.

The document design does not block this: the exact resolved drawing is already kept (C3), and pens
and plot options are document state. Estimates (`/api/plan`) follow the same pattern later.

## H. Risks and unknowns, ranked

1. **The document operations drift from Python's.** The edit semantics are spread over
   `update_layer`, the group mixin, animation families and tween frames; a small difference
   (a missed `inherited_visible`, a different seed on duplicate, an order normalisation) silently
   makes the two engines disagree about what a layer is. Retire first: the document-operation
   parity harness (J step 4) before the app uses any operation.
2. **Linking the engine into the app changes the engine.** The app enables serde_json's
   `preserve_order` (`app/Cargo.toml:21`); the engine is built and tested without it, and Cargo
   unifies features, so inside the app every JSON map iterates in insertion order instead of
   sorted. At least one engine path iterates a map's keys to build output (`tween.rs:313`). Also,
   the engine's release profile (`lto = "fat"`, `codegen-units = 1`) is ignored when it is a
   dependency. Retire before stage 1 lands: run the whole parity suite with `preserve_order` on
   and with the app's profile, and give the app the engine's profile settings.
3. **No module forms without Python.** The inspector needs JSON Schemas the Rust engine does not
   have. Retire in stage 1: a generated catalog (J step 5) with a freshness check in the parity
   harness, and the door's `catalog` for unported modules in stage 4.
4. **Process-wide engine state.** One global asset store, GEOS contexts per thread, "one resolve per
   thread" (`PORTING.md:711-714`): concurrent fast, exact and preview resolves plus an upload can
   interfere. Retire: serialise in stage 1, then an asset set passed into each resolve (engine
   change), with a test of concurrent resolves on two documents.
5. **Opening a document from Finder.** Whether the Craft framework's winit fork delivers macOS's
   open-file event is unknown. Retire with a one-day spike at the start of stage 2; the fallback is
   File > Open only, which still works.
   **Answered 2026-11-20 (stage 2 spike, time-boxed, from source):** it does not. The pinned winit
   (`storytold/winit@a517b38`) has no open-file or open-URL event; `src/platform/macos.rs` says
   winit registers no application delegate and shows how an app registers its own with
   `application:openURLs:` (objc2 `declare_class!`, `NSApplication::setDelegate`), "you _might_
   have to bundle your application". Neither the Craft libraries nor the egui fork register a
   delegate, so that route is open; it was not built: it needs objc2/objc2-app-kit as direct
   dependencies and can only be proved by double-clicking a document in Finder, which this build
   could not do without opening the app on Ian's screen. File > Open (and Open Recent) is the way
   in. The bundle declares the document type (`bundle.sh`), so Finder shows a package as one
   file once Launch Services knows the app.
6. **Exact resolves are slow on a few projects.** `anan` 5.0 s, `teste` 1.2 s, `stone` 1.2 s
   (`PORTING.md:673-678`), all GEOS. Save writes the exact drawing; a save right after an edit must
   not wait 5 s. Retire: save writes the latest exact result it has and marks the drawing as
   needing a refresh if it is older than the state, finished in the background; measure with the
   caching resolver.
7. **The door's start time.** Importing axibridge with numpy, scipy, shapely and the research kits
   may take seconds. Retire: measure `python -m axibridge.door` to its `hello`; start it at open.
8. **Crash safety on real disks.** `F_FULLFSYNC` cost, iCloud Drive or Time Machine touching a
   package mid-save. Retire: the stage 2 kill loop, run on the projects folder's real volume.
9. **Hash and write speed.** The engine's SHA-256 was written for seeds, not 22 MB blocks. Retire:
   measure on `anand`; hashes are computed once per block and off the UI thread anyway.
10. **The old folder and the new document diverge.** After import, the web app may keep editing the
    old folder. That is the accepted cost of one-way import; the import records its source so
    nothing pretends otherwise.

## I. Decisions for Ian

Each is a real fork in how he works with the tool or what happens to his files. The first option is
the recommendation.

**D1. The file's name on disk.** What the extension is and what Finder calls the file.
(a) `.axibridge`, shown as "AxiBridge Project": unambiguous, keeps the word he uses today.
(b) `.axb`, "AxiBridge Project": short, but three letters collide more easily with other software.
(c) `.plot` or another word of his: reads as what it is, but says nothing about which app opens it.

**D2. Where documents live and how Open looks.** (a) New documents are saved in `~/AxidrawProjects`
by default, and Open shows that folder's documents as a list (as today), with "Other location…" for
the macOS panel. (b) Documents live anywhere; Open is the plain macOS panel plus Open Recent.
(c) A separate new folder for documents, leaving `~/AxidrawProjects` to the web app.

**D3. Saving.** (a) Explicit Save, as today; recovery points kept inside the file between saves and
offered when the file opens. (b) macOS-style: every change is kept automatically, there is no Save,
and "keeping a version" is the deliberate act. (c) Explicit Save now, revisit (b) once versions
exist. Recommended (a), since it matches how he works now; (b) becomes cheap after stage 3 if he
wants it.

**D4. How versions are browsed.** (a) Both, kept apart: named snapshots he makes on purpose ("Keep
this version…", never trimmed) plus a dated list of saves and recovery points that thins out over
time (hourly for a day, daily for a month, then gone). (b) Named snapshots only; saves leave no
trail. (c) A dated list only, every save kept, like Time Machine. (d) No browser yet: undo across
sessions only.

**D5. How much history a file keeps.** (a) The whole undo stack of the last session (up to 50 steps)
plus whatever D4 keeps, with history never allowed to make the file more than twice the size of
the drawing alone; the oldest steps go first. (b) The last few undo steps only (Python keeps four:
`project_io.py:207`). (c) Everything, unbounded.

**D6. When today's engine draws an old piece differently.** On open the saved drawing shows at
once; if re-resolving with today's modules gives something different (a module changed since):
(a) keep showing the saved drawing, mark the layers that would change, and update them only when he
says so or edits them. (b) Show today's drawing and say that it changed, with a way back to the
saved one. (c) Show today's drawing silently.

**D7. Editing a layer made by an older version of its generator.** Editing one param regenerates
the whole layer with today's generator, which may change more than that param. (a) A quiet marker
on the layer ("made with an older version of X"); the edit goes ahead; undo returns to the old
drawing. (b) Ask once per layer before the first such edit. (c) Say nothing.

**D8. How old projects come in.** (a) Opening an old project creates a new untitled document named
after it; the first Save writes it beside the old folder, which is left untouched. (b) A one-time
command converts every project into a new document at once. (c) Both.

**D9. The 15 dated sibling folders** (`before-…`, `…-recovery-…`). (a) Leave them untouched;
import only what he opens. (b) Import each as a named snapshot of the project it was copied from
(read from its `project.json` name), then he can delete the folders himself. (c) Move them into an
`Archive` subfolder.

**D10. Sending a document back to the web app.** (a) An explicit "Export for the web app" command
writing an old-format folder, without history and provenance, when a piece needs the lab.
(b) None: one way only. (c) Write the old format beside every save.

**D11. Agents and the open document.** Today an agent (the MCP's live target) and the web app see
and edit what he has open in the native app; once the document is in Rust they no longer do.
(a) Accept that for now: agents work in the web app or the sandbox; revisit when he wants an agent
on a native document. (b) The native app serves a small local API (see, compose, tune) for agents,
built alongside stage 2. (c) Keep the old shared-engine way as an option in the native app.

## J. First-stage task list

Order matters: parity first, app last. Each step ends green before the next starts. Commit at each
verified step (conventional style).

1. **Crate skeleton.** `native/document/Cargo.toml` (`axibridge-document`, standalone `[workspace]`
   like the engine; dependencies: `axibridge-engine` by path, `serde` with derive, `serde_json` with
   `float_roundtrip` and `preserve_order`). `src/lib.rs` with the modules below. Copy the engine's
   release profile into `native/app/Cargo.toml` (`codegen-units = 1`, `lto = "fat"`, keep
   `debug = 1`).
2. **Engine under app conditions (H2).** Build `axengine` with `preserve_order` and the app's
   profile and run `parity.py --compose --project --tweens` and the module suites against it. Any
   difference is fixed in the engine (sort explicitly where Python sorts) before step 3.
3. **Model and import.** `src/model.rs`: `State`, `Layer`, `Source`, `EffectStep`, `Group`, `Meta`,
   `GeometryBlock`, `MadeWith`, with `to_python_json()` producing exactly `Project.model_dump(mode
   = "json")` and `from_python_json()` (unknown fields into `extra`). `src/import.rs`:
   `import_folder(dir) -> Document` on top of `engine::project::load`, plus history entries,
   staging and assets. `src/resolve.rs`: `resolve(&State, master_t, exactness, should_stop)`
   bridging to `compose::resolve_project` / `LoadedProject`'s path through the JSON form (the
   bridge costs kilobytes per resolve; optimise later). Test: for each of the 26 real projects
   (scratch copies, `AXENGINE_SCRATCH`), `to_python_json()` equals Python's `model_dump` after
   `load_project`, and the document's resolve equals `axengine resolve` bit for bit.
4. **History and operations, with the parity harness.** `src/history.rs`: `History { undo, redo,
   coalesce_key }`, `checkpoint(Option<CoalesceKey>)`, `undo`, `redo`, trimming by 50 entries and a
   byte budget. `src/groups.rs`: `groups.py` and `group_session.py` ported. `src/placement.rs`:
   `_placement_transform`, `_fit_frame_placement`, `_orientation_turn`, `_nudge_onto`,
   `_centering_transform`, `_sequence_driven`, `_rolled_seed` (with a seedable RNG so the harness
   can pin it). `src/ops.rs`: the operations of table B3 rows 1-16, each validate-then-commit.
   `native/document/parity/docops.py`: a script format (`[{"op": "patch_layer", "id": …,
   "patch": …}, {"op": "undo"}, …]`), replayed against a Python `Session` (isolated
   `AXIBRIDGE_CONFIG_DIR`) and against the Rust document through a small CLI
   (`src/bin/axdoc.rs replay SCRIPT FOLDER`), comparing after every step: the project JSON, every
   source block's coordinates as raw bits, `can_undo`, `can_redo`, and rev deltas. Scripts: one per
   row of B3, the special cases listed under B3, coalesced runs, undo past a coalesced run, redo
   cleared by an edit, budget trimming, and a long random script on copies of `angels`, `earlobe`,
   `teste` and `anim test` (groups, occluders, tweens).
5. **Module catalog.** `native/document/tools/catalog.py` writes `native/document/data/modules.json`
   from the Python registry (each module's entry of `/api/state`: schema, defaults, label,
   description, `available`, `listed`, `library_categories`, plus `orientation`, `time_axis` and
   the Rust REV once C2 lands), for ported modules and, marked unported, for the rest. The parity
   harness gains `--catalog`, failing when the file is stale. `src/catalog.rs` loads it at build
   time (`include_str!`).
6. **The host and the resolver threads.** `src/host.rs`: `Host::start(document, wake) -> Handle`
   with `change(Command)`, `preview(Preview)`, `poll() -> Vec<Event>`, mirroring `server::Worker`
   (`server.rs:474-584`); `Event::Changed` (B5), `Event::Resolved { rev, layers }`,
   `Event::Preview`, `Event::Failed`. Latest-wins resolving with the cancellation flag; fast while
   busy, exact when idle (once the engine's switch exists; exact only until then). Asset changes
   wait for the resolver to be idle (H4).
7. **The app on the document.** `native/app/src/backend.rs`: a `Backend` with two
   implementations, `server::Worker` (engine mode, unchanged) and `local::Worker` (the host).
   `native/app/src/local.rs` turns `Event`s into the existing `Outcome`s, so `main.rs` keeps its
   match (`main.rs:183-268`). Opening: `--open NAME` and the Open dialog import the folder into a
   document when it resolves in Rust, else fall back to engine mode with a status line saying why.
   Save, Save As and the recovery offer report "not in this build" in local mode. Pens from
   `CONFIG_DIR/pens.json`; the catalog for modules; assets uploaded into the document.
8. **The scripted check.** In `native/app/src/control.rs`, add `doc.state` (the project as
   Python-shaped JSON, `rev`, `can_undo`, `can_redo`, `dirty`, `backend`) and `doc.resolved` (per
   layer: point count and a SHA-256 of the coordinates' bits). In `native/app/tools/check.py`, the
   `Engine` helper (`check.py:135-177`) gains a `Local` twin reading those methods; `one_step`
   (`check.py:519-522`) compares `rev` deltas the same way. The fixture stays as it is built today
   (`build_project`, `check.py:535-569`, through a Python engine on a temporary port), is saved to
   the isolated projects folder, and the app opens it in local mode; after the walk, the check
   replays the walk's stored operations on the Python engine and compares `doc.state` with
   `/api/project` and `doc.resolved` with `/api/compose/resolved`. One broad path, as Ian prefers:
   `check.py` runs local mode by default once this lands; `--engine` runs the old path. Pictures as
   today; look at them.
9. **Bundle and hand test.** `native/app/bundle.sh`; tell Ian what to try (open `angels` and `teste`,
   drag effect sliders, regenerate a ported generator, group and undo across it, move on the canvas
   in portrait), what cannot be done in this build (save, unported params, `sentinel`, `flat`), and
   the screenshot paths.

Stage 1 is done when the parity harness is green on every script, `check.py` passes in local mode,
resolve parity holds on the 24 resolvable projects through the document, and Ian has tried it.

## Rulings (Ian, 2026-11-20)

Asked through the questions box after this note was written. These override the recommendations
above where they differ.

- **D3 Saving:** explicit Save, with recovery points kept inside the file.
- **D4 Versions:** named snapshots plus an automatic dated list that thins out.
- **D8 Old projects:** opening one creates a new document beside it; the old folder is never
  changed.
- **D11 Agents: keep agents in from the start.** This differs from the recommendation. The native
  app must expose its open document to agents (read the project, see the drawing, edit layers,
  undo) before the Rust document replaces the HTTP path. Consequence for stage 1: an agent-facing
  surface on the app (the control channel already exists; the MCP in `axibridge_mcp/` needs a
  target for it) is part of the stage, not a later item. The web app seeing native documents was
  not asked for; export covers that (D10).
- **D1, D2, D5, D6, D7, D9, D10:** the recommended options stand unless he objects (he was shown
  the list and did not).

## K. Second-stage task list (the file)

Written 2026-11-20 at the start of stage 2. Three phases; each ends green and is reported to the
main session, which reviews and commits before the next starts. The design is section D with the
Rulings; where they differ, the Rulings win. Stage 1's code is the base: `native/document`
(`ops.rs` `Document`, `history.rs`, `host.rs`, `import.rs`) and `native/app` (`local.rs`,
`file.rs`, `control.rs`).

Scope line against stage 3: stage 2 writes the versions index (undo, redo, a `saves` entry per
Save) so a round trip keeps the undo stack, and reads it back on open. Browsing versions, named
snapshots, thinning the dated list, the size cap of D5 and garbage collection are stage 3. Until
then unreferenced pieces stay in the package; nothing deletes a piece in stage 2 except Discard of
a never-saved untitled document, which removes its whole package.

### Phase A: the format, as a library

1. `src/pieces.rs`: the content-addressed store. `put(bytes, ext) -> Hash` (tmp file, fsync,
   rename; an existing name is skipped), `get(hash) -> bytes` with the hash checked, the geometry
   codec of D3 (`encode(&Block) -> Vec<u8>`, `decode`), JSON pieces. SHA-256 from the engine
   (`engine/src/sha256.rs`); measure it on `anand`'s largest block (H9) and replace it with a
   faster implementation only if a save would wait on it.
2. `src/package.rs`: the layout of D1. `write(dir, &Document, resolved: Option<&Drawing>)` in the
   order of D5 (pieces, manifest and versions index, `F_FULLFSYNC`, `document.json.tmp`, rename,
   fsync the folder) and `read(dir) -> Document` (state, undo and redo stacks, asset table, the
   last resolved drawing, `made_with`). `document.json` as D2: pretty, arrays of numbers on one
   line, unknown keys kept. A higher `format_version` is refused with a plain message. `.lock`
   (advisory; a locked package opens read-only), `window.json`.
3. `made_with` on blocks (C2): imported layers get `rev: 0` and `imported_from`; layers generated
   in Rust get `engine: "rust"`, the module and `rev: 1` (the REV trait constant and the golden
   file of C2 are stage 3; write 1 for now).
4. `axdoc`: `save FOLDER PACKAGE` (import an old folder, write a package), `info`, `verify`
   (every hash, every reference), `cat PIECE --json|--svg`, `export-state PACKAGE` (the state as
   Python-shaped JSON plus per-layer coordinate hashes, for the tests below).
5. Tests. Round trip: for a scratch copy of each real project that imports, import, apply a
   short edit script (so undo and redo are not empty), write, read, and compare every field of
   the state, every coordinate as raw bits, both stacks, the asset table and the resolved
   drawing. Kill loop (`parity/killloop.py`): a child process saves version B over version A and
   is `kill -9`ed at a random moment, a few hundred times; every reopen passes `verify` and
   equals A or B exactly. Run it on the scratch dir and once on the real projects' volume in a
   new temporary folder outside `~/AxidrawProjects`. Sizes and times: a table for the 26 projects
   (old folder size, package size, save time, open time to state, open time to first drawing),
   written to `native/document/parity/RESULTS-stage2.md`.

### Phase B: the document's file life

6. `Document` gains a file: `open(package)`, `save()`, `save_as(path)`, `dirty()` by content id
   against the saved state (undoing back to the saved state is clean, B5), the lock. Save writes
   the latest exact resolve the host has; if it is older than the state, the save records that
   and the host rewrites the resolved part when the exact resolve lands (H6). A save never waits
   on a resolve.
7. Open shows the stored drawing first: the host publishes the last resolved drawing at once,
   then resolves in the background; identical is silent, different follows D6 (a): keep the saved
   drawing for the layers that would change, mark them, update when Ian edits them or asks.
8. Recovery (D7): a recovery point every 30 s while dirty and on SIGTERM, SIGINT, SIGHUP
   (`recovery.json` plus pieces; `document.json` untouched); the offer on open (Restore, Discard);
   Save removes it. A document never saved lives in `CONFIG_DIR/untitled/<id>.axibridge` and is
   offered at the next start. `CONFIG_DIR` honours `AXIBRIDGE_CONFIG_DIR`, as Python's does.
9. Old projects (D8): opening an old folder imports it as a new untitled document named after
   it, including its stored `history/undo_*.json` (parsed after the drawing is shown) and
   staging; the first Save proposes `<name>.axibridge` beside the old folder; the old folder is
   never written.
10. Host: `Command::{Save, SaveAs, Open, New, RestoreRecovery, DiscardRecovery}` and the matching
    events, with `dirty`, the file path and the recovery offer in what it publishes. File work
    runs on the host thread, never the UI thread.

### Phase C: the app, agents, the check

11. Spike first, one sitting (H5): does the Craft winit fork deliver macOS's open-file event?
    Record the answer in this note. If not, File > Open is the only way in and that is fine.
12. File menu in document mode: New, Open, Save, Save As, the unkept-work question with its four
    answers, the recovery offer, Open Recent. Open lists `.axibridge` documents and old project
    folders of the projects folder (default `~/AxidrawProjects`, D2 (a)), with "Other location…"
    for the macOS panel. The title bar shows the name and the unkept mark. Remove the "this
    build does not save" lines (`main.rs`, `local.rs`).
13. `bundle.sh`: the document type in `Info.plist` (D10; extension `.axibridge`, kind "AxiBridge
    Project", D1 (a)).
14. Agents (ruling D11): control methods `doc.save`, `doc.save_as`, `doc.open`, `doc.new`,
    `doc.file` (path, dirty, recovery offer); the MCP's `native` target (`axibridge_mcp/native.py`)
    maps `save_project` and project load onto them; `docs/MCP.md` and `tests/test_mcp_*` follow in
    the same change.
15. `check.py`: the file scenario rewritten for documents in document mode: open the fixture
    (an old folder), edit, Save As into the isolated folder, quit, start again, open the document,
    compare `doc.state` and `doc.resolved` with what was saved, undo past the reopen; then edit,
    kill the app, start again and take the recovery offer. One broad path, not one per control.
16. Docs: `native/README.md`, `native/BACKLOG.md` (a "stage two: state after the build" section
    with choices made and what is unverified), this note's stage list.

Status 2026-11-20: tasks 1-16 built; task 11 answered "no" (H5). The rest of this paragraph's
conditions are met except Ian's own save and reopen of a real project, which is his to do.

Stage 2 is done when the round trip and the kill loop are green, `check.py` passes in document
mode with the new file scenario, `docops.py` and the MCP tests still pass, and Ian has saved and
reopened a real project by hand.

## L. Third-stage task list (versions)

Written 2026-11-22 at the start of stage 3. Three phases; each ends green and is reported to the
main session, which reviews and commits before the next starts. The design is "Stage 3" in
section A, C2, D4 to D7 and the Rulings (D4: named snapshots plus a dated list that thins out;
D5 (a); D6 (a), already built; D7 (a)). Stage 2's code is the base (`native/document/src/
package.rs`, `pieces.rs`, `file.rs`, `host.rs`).

Garbage collection is the first code in this project that deletes stored drawing data. Its rule:
a sweep runs only after a commit, only on the host thread, only when the package's lock is held,
and only after the mark phase read every root and every manifest without an error; any doubt
(an unreadable manifest, a root that does not parse, a reference to a missing piece) cancels the
sweep and leaves every piece in place.

### Phase A: versions and garbage collection, as a library

1. Versions index: `saves` becomes the dated list (Save and recovery points that were restored
   or saved over), `snapshots` the named ones. `Document::keep_version(name)` (never trimmed),
   `versions()` (both lists, newest first, with date, name, layer count and whether its drawing
   pieces are present), `restore_version(id)` as one ordinary undoable edit (the current state
   goes on the undo stack; assets follow the version's table, D6 "Assets").
2. Thinning of the dated list (D4): at most one entry per hour for the last day, one per day
   for the last month, older ones gone. Applied at Save. The newest entry and
   every named snapshot always stay. A pure function of (entries, now), unit tested with fixed
   clocks.
3. The size cap (D5 (a)): the persisted undo stack is the session's (up to 50), trimmed oldest
   first until history adds no more than the drawing alone weighs (pieces reachable only from
   undo, redo and the dated list, against pieces reachable from the current state and its
   resolved drawing). Named snapshots are outside the cap. In-memory undo is not trimmed by
   this; only what is written.
4. `gc(package)`: mark from `document.json`, `recovery.json`, the versions index and every
   manifest it names; sweep unreached pieces and stray `tmp-*` files older than the current
   save. `axdoc gc PACKAGE [--dry-run]`, `axdoc versions PACKAGE`. Save runs it as D5 step 5.
5. Tests. Property test (seeded, a few thousand rounds): random sequences of edit, undo, redo,
   save, keep version, restore version, recovery point, restore, discard, reopen; after every
   save, `verify` passes, every state still in the index reads back equal to what was recorded
   in memory, and no unreferenced piece remains. Kill loop with GC on: killed anywhere, the
   package reads as A or B and `verify` passes (extra pieces allowed, missing ones never).
   Restore parity: restoring a version gives exactly that version's state and drawing. Sizes:
   the 26 projects with old history imported, before and after the cap, in
   `native/document/parity/RESULTS-stage3.md`.

### Phase B: module revisions

6. `REV` (C2): a trait constant on the engine's source and effect modules (default 1) and on the
   compositor; `output_rev: ClassVar[int] = 1` on Python's module base classes (additive; the
   web app's format does not change). `parity/golden.json`: per ported module its REV and the
   SHA-256 of its output on three fixed cases; the parity harness fails when output changes
   under an unchanged REV, and when the Rust and Python REVs of a ported module differ.
7. The document records them: `made_with.rev` from the module, `resolved.modules` and
   `compositor` from the engine, the catalog (`data/modules.json`) carries each module's REV.
8. Acting on them. D6 (a) is built on drawing comparison; add the cheap path: when every REV in
   `resolved` equals today's and the inputs fingerprint matches, the stored drawing is trusted
   and the check resolve is skipped. D7 (a): a layer whose `made_with.rev` is older than its
   module's REV (or 0, imported) is marked in what the host publishes ("made with an older
   version of X"); the edit goes ahead; undo returns to the old drawing. Tested by bumping a
   module's REV in a test build.

### Phase C: the app, agents, the check

9. File > Versions…: one list, named snapshots first, then the dated list; "Keep This
   Version…" (asks for a name), Restore (undoable), Delete for a named snapshot (asks first).
   A first form for Ian to judge, not a designed browser. The D7 marker as a quiet line in the
   layer's inspector.
10. Agents: `doc.versions`, `doc.keep_version`, `doc.restore_version` on the control channel;
    the MCP's `native` target and `docs/MCP.md` follow, with tests.
11. `check.py`, added to the one broad file path: keep a version, edit, save, reopen, restore
    the version, undo the restore; the package verifies and holds no unreferenced piece.
12. Docs: `native/README.md`, `native/BACKLOG.md` ("stage three: state after the build"), this
    note's stage list.

Stage 3 is done when the property test, the kill loop and restore parity are green, the engine's
parity suite passes with the golden file, `check.py` passes in document mode, and Ian has kept
and restored a version by hand.
