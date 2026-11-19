# Selection, eraser and scissor

2 November 2026. **Draft for review; planning requested, implementation not
started.** The implementation plan lives beside this under `../plans/`.

## Intent and authority

Ian wants to retouch generated and drawn material: erase lines on one layer or
across the drawing, and divide a layer into separate layers. His 1 November
decisions were live masks with a Bake action, exact boundary cuts, brush-drag
marking and Photoshop-style selection. The recorded proposed actions are
Delete, Crop, Cut to new layer and Copy to new layer, with selected-layer or
All visible scope. On 2 November he requested a plan for this work.

Everything below that refines those decisions is the lead's proposed design,
not an additional preference attributed to Ian. Approve this full description
before execution. Sidebar redesign is separate and is not a dependency.

## User behavior

1. Keep the existing **Select** tool for selecting and transforming whole
   layers. Add **Select area** for rect/ellipse marquee, lasso and polygon.
   It creates one transient paper-space area, never a layer or project undo
   entry. Plain gesture replaces; Shift adds; Option subtracts. Polygon closes
   at its first point, double-click or Enter. Lasso closes on release.
2. The area has Delete inside, Crop outside, Cut to new layer and Copy to new
   layer actions. The toolbar names the scope: **Selected layer** or **All
   visible**. Default is Selected layer. With no eligible selected layer,
   show the reason and disable the action; never fall back to a prior brush
   target or silently broaden scope.
3. Add a distinct **Eraser** tool. Dragging its circular cursor subtracts a
   buffered stroke at the chosen width. Default width 5 mm, range 0.1–100 mm.
   One completed drag is one undo step, regardless of pointer samples. Escape
   cancels an unfinished drag. Existing Brush paint/erase retains its current
   shape-source behavior; it is not silently repurposed.
4. Actions clip crossing paths exactly at the boundary. They do not move whole
   paths, introduce straight connectors or draw the cut boundary as new ink.
   A completely erased layer remains an empty live layer, available to reseed
   or undo. An action that changes neither ink nor masking material makes no
   project edit or undo entry. Crop completely outside intentionally empties
   the layer; an interior erase can affect an occluder's material without
   touching its outline ink.
5. Successful actions leave the area visible for further actions. Cut/Copy
   select their new output, while retaining the paper-space area. Escape first
   clears an existing area or unfinished gesture; a subsequent Escape returns
   to Select. During Select area, Delete erases inside only when focus is not
   in an input, editable text or modal; otherwise retain native editing keys.
6. The selection is anchored to the sheet while the user changes targets. View
   rotation and zoom are display-only. Opening/loading a project clears it.
   Project undo does not undo the area itself; it undoes committed edits.

Preview is provisional; only successful server mutation changes the drawing.
Retain drafts on a failed write. A stale-target/revision response retains the
area/eraser stroke for explicit retry, with its target named. No automatic
retry onto a different layer. Pending writes block another committing gesture.

## Local masks, coordinates and exact clipping

Store each layer's ordered `mask_edits` as erase/retain polygon operations,
including explicit polygon holes. Capture the user's area in paper millimetres,
then map it through the inverse of that layer's effective group+layer placement
before storage. At resolve, map it back through the current effective placement
and clip the finished geometry in paper space. Thus cuts survive reseeding,
follow moves/rotation/group placement, and scale with the object. The brush's
width is measured on paper at capture, not in screen pixels. A singular
placement refuses the operation before mutation.

**Proposed resolve insertion, requiring Ian's review:**

`occlusion(edit_masks(regions(effects(transform(source)))))`

The existing stages keep their order. Edit masks operate after all ordinary
region effects and before occlusion, so later region effects cannot regrow ink
inside a retouched gap. This adds an explicit stage; it must be documented in
ARCHITECTURE.md and CLAUDE.md during implementation, not slipped in as an
incidental helper. No effect module reads other layers or mask metadata.

Ink and masking material are related but distinct. Preserve intact closed
filled paths and their holes. An open clipped fragment is unfilled. Build an
occluder's original shaped material mask using the normal pen-width/margin
rules, then apply the same edit operations to that mask. Do not infer its
remaining solid coverage solely from the newly opened ink fragments. An
erased hole must open through a filled occluder without adding an ink contour;
the rest of the occluder's interior must remain solid. Apply edit operations
after the normal signed-margin mask build so margin cannot refill the erased
hole. This changes no PathDocument hole representation.

## All visible scope

**Proposed live behavior:** Delete/Crop/Eraser creates an ordinary, visible,
non-plottable region layer at the top of the flat stack, named Erase below or
Crop below, carrying the area's frozen polygons and its operation. It clips
currently visible rendered layers below it, including tween output. Existing
effect regions retain their old behavior. Hiding/removing/reordering this mask
layer uses normal project operations. Store its polygon rings as exact frozen
`baked` source geometry, with filled closed paths in its ordinary local frame,
rather than converting through Pen's 2,000-anchor limit.

Because it is live and position-based, revealing a hidden layer or inserting a
new layer below it also subjects that layer to the mask. Explain that near the
scope control: **Live mask affects layers below.** New layers above the mask
are unaffected. This detail is a proposed interpretation of All visible,
not a settled statement from Ian. If he wants only the current layer IDs,
change the spec before coding; do not silently make a hybrid.

Cut/Copy over All visible is a different operation: snapshot the currently
eligible drawing layer IDs at commit, and split/copy each in one atomic edit.
Preserve pens, flat z-order, existing group membership and each companion's
position immediately above its original; do not collapse a multi-pen drawing
into one layer or regroup non-contiguous material. No future layers are copied.
Any unsupported target aborts the whole operation with an actionable reason.

## Cut and Copy

Selected-layer Cut retains the original outside the area and adds its inside
as a sibling immediately above. Copy adds the inside sibling without altering
the original. Copy all layer settings, current source geometry and existing
mask program, then append complementary erase/retain operations as needed.
Use the same effective effect seed in both branches: ordinary Duplicate can
reroll a stochastic effect, which is wrong for a split. Independent branches
retain equal recipes initially; they are not newly linked generator nodes.
Changing one branch later changes only that branch.

The union of a Cut's branches must match the pre-cut ink and material mask
within geometric tolerance, with no invented connectors, and their interiors
must not overlap. Tangencies and segments on the exact cut boundary have one
deterministic owner; do not double-plot a coincident segment. Copy deliberately
duplicates the selected ink. One Undo restores the original layer population,
order, parameters, masks, geometry and effect identity.

## Bake: proposed bounded meaning

The current Consolidate action bakes the selected layer's own placement and
effects, excluding external regions and occlusion. Do not silently redefine
it as a capture of the complete visible sheet.

Recommend **Bake layer** for a retouched ordinary layer: freeze its own source,
placement and effects into exact stored line geometry, remove generator
regeneration provenance, and retain/remap its polygon edit program as frozen
data. External regions and occlusion remain live. Keeping those masks is
necessary to preserve solid occlusion without inventing cut-edge strokes or
adding a new IPR hole field. Bake therefore freezes the recipe; it does not
promise to delete every mask record from the project file. The UI must explain
that scope. One Undo restores the live recipe.

Use the existing `baked` source with exact geometry, not a lossy refit into the
Pen source's 2,000-anchor cap. Ian's phrase “pen layer” is interpreted here as
frozen line material; if he expects editable Bézier anchors or full post-region
capture, settle that before implementing Bake. Global mask-layer flattening or
Bake visible is outside this plan.

## Animation and first-release boundaries

To keep this first release bounded, propose local mask edits, Cut/Copy and
Bake only on ordinary drawing layers that are neither owned keyframes, tween
masters, region layers nor referenced tween endpoints. Reject atomically with
a reason. Also reject creating/retargeting animation or interpolated capture
batches using locally masked endpoints; never silently drop their masks.
Existing animations stay usable, and an All visible live mask can clip their
final output at every sampled frame through the same resolver.

Direct frame-follow generators remain supported: a fixed mask clips each
sampled frame. Static captures, frozen staging sheets and SVG export must
include what the resolver actually shows. Mask interpolation, editable animated
mask regions and auto-splitting animation families are deferred explicitly.
This scope limit is the lead's recommendation, not an existing user ruling.

Existing Consolidate, Merge and Save to gallery must not bypass or silently
drop a local edit program. In this first release, recommend refusing those
actions for locally masked layers, naming the reason; offer Bake layer for
source/effect freezing instead of Consolidate. Merge and gallery capture of
masked layers remain explicit follow-ups. Ordinary unmasked actions are
unchanged. Review this boundary with the other proposed scope limits.

## Data, limits, persistence and interfaces

- New data models: `MaskPolygon(exterior, holes)`, `LayerMaskEdit(mode,
  polygons)`; modes `erase|retain`. All coordinate scalars are finite and
  within ±10,000 mm. Rings are closed, at least four vertices. Canonical
  polygons are valid with explicit holes; self-crossing lasso/polygon input
  is normalized using even-odd area semantics, never rasterized.
- Bound a request to 20,000 input points/total output ring vertices, 256
  polygons and 128 edit records per layer; total stored ring vertices per
  layer is also capped at 20,000. Limits are proposed engineering defaults,
  not artistic simplification settings. Refuse a new operation before mutation
  if it exceeds them; do not simplify silently. Ellipse/brush boundary error
  is at most 0.05 mm in capture paper space.
  Before noding self-crossing input, bound bbox candidate pairs to 250,000
  and generated noded segments to 50,000, following the Fill preflight pattern;
  an input vertex cap alone does not bound intersection work.
- Read-only `POST /api/geometry/selection` normalizes a new mark plus an
  existing area and replace/add/subtract operator. It returns canonical paper
  polygons and no project edit. Client sequence tokens discard stale responses;
  use existing cancellable preview scopes/checkpoints and return the established
  `render_cancelled` response for superseded work.
- `POST /api/layers/selection` performs erase/crop/cut/copy using a paper-space
  region, explicit scope/target and strict `expected_edit_rev`. The server
  validates every target and budget under the session lock, then checkpoints
  exactly once. Returns affected/new layer IDs and resulting `edit_rev`.
- `POST /api/layers/{layer_id}/mask-bake` uses the same revision guard. Ordinary
  generic PATCH cannot bypass mask validation. New mutations use the preview
  interruption wrapper and the existing project SSE revision announcement.
- New mask fields enter shape/edit/occlusion cache signatures; cached and cold
  results agree. Retain strong references wherever a cache key uses list IDs,
  replace geometry wholesale and scale budgets with AXIBRIDGE_CACHE_BUDGET.
- Old projects default to no mask edits and ordinary effect-region behavior.
  Save masked projects as version 4, preserve versions 1–3 loading and reject
  unsupported future versions in the new loader. Older app binaries currently
  accept arbitrary versions and may ignore new fields; no claim of safe
  forward-opening is possible. Document using a current build for masked files.
- Round-trip through project folders, ZIP, recovery, persisted undo and capture
  snapshots. No machine-level store or new dependency is needed. Update MCP
  wrappers, documentation and API freshness checks in the same implementation.

## Explicit review decisions before execution

Ian proposed his `brainstorm-artifact` workflow for the next review on
2 November. Use the [page brief](../../reviews/sidebar-2026-11-02/BRAINSTORM-BRIEF.md):
visual options, per-item picks and comments/questions, then dated decisions
folded back into this spec. Do not read answers until he says “answers are in.”

1. Does All visible remain a live mask over anything subsequently below it,
   including layers later revealed, or only the current set of drawing IDs?
2. Accept the final-retouch stage after ordinary regions, and masks following
   the object's complete placement rather than staying fixed on the sheet?
3. Accept the proposed first-release animation exclusions and Bake scope/data
   retention, or expand the plan before building?

The remainder is routine implementation detail. Do not reopen the settled
choice of live masks, exact clipping and selection/brush marking.
