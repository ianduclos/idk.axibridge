# Selection, Eraser and Scissor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Retouch existing linework using transient area selection, a brush
eraser, complementary live cuts/copies and a bounded Bake action.

**Architecture:** Add serialized polygon edit programs and mask-region modes
to CanvasLayer. Insert one explicit post-region/pre-occlusion edit stage in
the existing resolver, using shared line-clipping primitives and corresponding
material-mask clipping. Session operations own revision guards and atomic undo;
the browser captures geometry and renders provisional overlays only.

**Tech Stack:** Existing Python/FastAPI/Pydantic v2/Shapely 2; vanilla ES modules,
existing SVG canvas/tool broker, Vite and Playwright. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-11-02-selection-eraser-scissor.md`

**Status:** Draft for Ian's review. Planning only; no implementation work has
started. Read the spec's three explicit review decisions before execution.
An execution method has not been selected. Prefer lead-owned sequential
integration with bounded Sol/Terra support and independent review, because the
resolver/material/undo contracts cross nearly every task.

Ian subsequently proposed his brainstorm-artifact workflow. Use
`docs/reviews/sidebar-2026-11-02/BRAINSTORM-BRIEF.md` for the visual decisions
and comments first; publish through his original skill in a session with its
Artifact/db tools. No brainstorm page exists yet. Read picks only after
“answers are in,” update the spec, then approve execution.

## Global Constraints

- Sidebar redesign is separate and is not a dependency.
- No new dependency is needed.
- All coordinate scalars are finite and within ±10,000 mm.
- Bound a request to 20,000 input points/total output ring vertices, 256
  polygons and 128 edit records per layer; total stored ring vertices per
  layer is also capped at 20,000.
- Default width 5 mm, range 0.1–100 mm.
- Ellipse/brush boundary error is at most 0.05 mm in capture paper space.
- One completed drag is one undo step, regardless of pointer samples.
- No effect module reads other layers or mask metadata.
- No machine-level store or new dependency is needed. No hardware action is
  needed to implement or verify this plan.

## Review Focus

1. A filled occluder cut through its interior must retain solid coverage
   elsewhere without drawing a new cut-edge contour — Tasks 1–2, 4.
2. A grouped, rotated or scaled target must keep its cut in register through
   movement, duplication, reparenting and Bake — Tasks 2–4.
3. A pointer drag racing a slider/MCP/project edit must not mutate a stale or
   newly selected target; failed writes retain the gesture — Tasks 3, 6–7.
4. A stochastic effect must not change merely because its material was split;
   cut boundary segments get one owner — Tasks 1, 4.
5. Saved/recovered/captured masked content and rejected animation operations
   must not silently regrow ink or lose mask state — Tasks 5, 8.

## File and responsibility map

New files:

1. `axibridge/path_clip.py`: the existing shared path-clipping primitives,
   extracted without changing ordinary region/occlusion output.
2. `axibridge/masking.py`: validated mask models, region normalization,
   world/local polygon mapping, edit application and bounded memoization.
3. `axibridge/selection_api.py`: selection normalization and revision-guarded
   edit/Bake endpoints; no machine actions.
4. `axibridge/static/js/area_selection.js`: transient area state and gestures.
5. `axibridge/static/js/eraser.js`: eraser gesture, cursor and commit lifecycle.
6. Tests listed in the tasks below. They prove distinct geometry/session/UI
   contracts, not every implementation helper in isolation.

Existing integration points:

- `compose.py`: CanvasLayer/Project, shape/edit keys, resolve_project,
  OcclusionCache.mask. `groups.py`: effective placement/reparenting.
- `session.py`: mutation interruption, checkpoints, cloning, Bake, target
  validation, staging/capture blend guards. Keep one checkpoint per operation.
- `project_io.py`, `recovery.py`, `recovery_state.py`: persistence through
  existing model paths; recovery HTTP endpoints are in api.py.
- `api.py`, `app.py`: router registration and generic PATCH restrictions.
- `tween.py`: shared compatibility rejection for locally masked endpoints;
  do not implement mask interpolation in this release.
- `static/js/main.js`, `canvas.js`, `index.html`, `style.css`: existing tool
  ownership, coordinate helpers, companion bars and shortcut routing.
- `axibridge_mcp/tools_compose.py`, docs/MCP.md and MCP freshness tests.
- ARCHITECTURE.md, CLAUDE.md, docs/MODULES.md, ROADMAP.md, STATUS.md/HANDOFF.md.

Line references in the review/source map are orientation, not a license to
patch blindly: verify current definitions when implementing.

## Shared interfaces to establish once

`masking.py` exports:

```python
class MaskPolygon(BaseModel):
    exterior: list[tuple[MaskCoord, MaskCoord]]
    holes: list[list[tuple[MaskCoord, MaskCoord]]]

class LayerMaskEdit(BaseModel):
    mode: Literal["erase", "retain"]
    polygons: list[MaskPolygon]

def normalize_selection(base: list[MaskPolygon], mark: SelectionMark,
                        operator: Literal["replace", "add", "subtract"]
                        ) -> list[MaskPolygon]: ...
def map_polygons(polygons: list[MaskPolygon], matrix: tuple[float, ...]
                 ) -> list[MaskPolygon]: ...
def resolve_edits(edits: list[LayerMaskEdit], matrix: tuple[float, ...]
                  ) -> tuple[ResolvedMaskEdit, ...]: ...
def edit_paths(paths: list[Path], edits: tuple[ResolvedMaskEdit, ...]
               ) -> list[Path]: ...
def edit_material(mask: BaseGeometry | None,
                  edits: tuple[ResolvedMaskEdit, ...]) -> BaseGeometry | None: ...
```

`MaskCoord` has the finite/±10,000 bound and JSON-safe nonfinite validation.
`SelectionMark` is a discriminated model: rect/ellipse carry paper-space bounds;
polygon carries points; stroke carries points plus bounded width_mm. Reuse
polygon for lasso after capture. `ResolvedMaskEdit` is an immutable ephemeral
pair `(mode, geometry)`, never persisted. Matrix order is SVG `(a,b,c,d,e,f)`;
convert deliberately to Shapely's order. Enforce ring/budget constraints at
model and operation boundaries, including post-inverse local coordinates.

CanvasLayer gets `mask_edits: list[LayerMaskEdit] = []` and
`region_mode: Literal["effects", "erase", "retain"] = "effects"`.
Non-effects region_mode requires region=True, no effect stack and no local
mask edits. Empty mask programs leave legacy cache/output behavior unchanged.

Session methods:

```python
def apply_selection(self, *, action: Literal["erase", "crop", "cut", "copy"],
                    scope: Literal["layer", "visible"],
                    layer_id: str | None, polygons: list[MaskPolygon],
                    expected_edit_rev: int) -> dict[str, Any]: ...
def bake_masked_layer(self, layer_id: str, *, expected_edit_rev: int
                      ) -> CanvasLayer: ...
```

Mutation response keys: `affected_ids`, `created_ids`, `edit_rev`. An operation
that leaves both ink and material coverage unchanged returns empty ID lists
without changing revision/history; Crop wholly outside is not a no-op. Stale
edit revision raises RevisionConflict/HTTP 409 before any checkpoint. Other
unsupported/invalid operations use HTTP 422 and do not mutate.

### Task 1: Bounded selection geometry and shared clipping

**Files:** Create masking.py, path_clip.py,
`tests/test_selection_geometry.py`; modify compose.py imports only.

**Consumes:** Path and existing compose._dedupe/clip_paths/clip_paths_inside.
**Produces:** All masking.py pure interfaces above; compose continues exporting
its old clipping names for callers.

- [ ] Add failing geometry tests: line `(0,5)→(10,5)` cut by x=4..6 retains
  outside endpoints at 4 and 6; inside is exactly 4..6; no diagonal joining.
  Test points, empty paths, repeated vertices, exact-boundary segments,
  tangencies, closed filled rings and a donut. A boundary-coincident segment
  belongs to the inside branch; outside excludes it, so Cut has no duplicate
  ink. Filled flags remain true only for surviving closed paths.
- [ ] Add normalization tests for rectangle/ellipse, self-crossing lasso
  even-odd areas, holes, add/subtract and subtraction-to-empty. Test brush
  widths 0.1/5/100 mm and ≤0.05 mm radial boundary error. Reject NaN/inf,
  malformed rings, >20,000 vertices, >256 polygons and invalid width atomically.
- [ ] Run `.venv/bin/python -m pytest -q tests/test_selection_geometry.py` and
  confirm missing new behavior fails before implementation.
- [ ] Move the existing clipping primitives to path_clip.py, preserving
  current region/occlusion behavior; add boundary ownership as an explicit
  selection split option/helper rather than changing existing occlusion
  tangencies accidentally. Implement canonical polygon and stroke-buffer
  operations with Shapely, preflight budgets and cancellation checkpoints.
  Follow Fill's preflight pattern: at most 250,000 bbox candidate pairs and
  50,000 generated noded segments, checked before expensive unions.
  No raster mask, automatic simplification or dependency install.
- [ ] Run the new tests plus `tests/test_regions.py` and
  `tests/test_occlusion_groups.py`; all pass. Commit the geometry unit.

### Task 2: One edit stage, including material masks and caching

**Files:** Modify compose.py; create
`tests/test_mask_resolve.py`, `tests/test_mask_cache.py`; extend groups.py
only where placing/copying new fields needs it.

**Consumes:** resolve_edits/edit_paths/edit_material; CanvasLayer fields above.
**Produces:** the documented post-region/pre-occlusion resolver stage and
content-keyed mask results within the existing Session-owned cache lifecycle.

- [ ] Add a failing regression: a filled square occluder above hatching,
  erased by an interior disk, reveals only that disk below; no disk outline is
  added to the square's plotted paths. Repeat across positive/negative margins,
  holes, masks-only draw=False layers and channel-based receivers.
- [ ] Add transform tests: captured paper geometry round-trips through a
  grouped/rotated/scaled layer, follows later movement, survives reparenting
  without jumping, and rejects singular transforms. The ink and material
  mask get the same spatial edit. A region effect must not regrow erased ink.
- [ ] Add cache parity tests: warmed versus cold resolves match after mask,
  geometry, pen width, transform, group, region-mode, undo and frame changes;
  revisiting a warm frame reuses the masked path object. Old empty-mask
  fixtures remain byte-identical. Bound memory and retain strong references.
- [ ] Confirm those new tests fail; implement normal region effects as before,
  then local/global edit operations, then occlusion. Global mask regions use
  their placed source silhouette, never draw/plot/occlude, and affect only
  lower visible output. Preserve original shaped geometry for material-mask
  construction. Extend `OcclusionCache.mask(..., edit_ops=())` to include the
  compiled edit signature and clip the built material mask after its margin.
  Do not rebuild solid masks from clipped outline fragments.
- [ ] Run the new tests and existing occlusion/scrub/group regressions; pass.
  Update ARCHITECTURE.md and CLAUDE.md resolve-order descriptions in this same
  change. Commit after review of this central resolver contract.

### Task 3: Atomic local and All visible erasing/cropping

**Files:** Modify session.py, compose.py validation; create
`tests/test_selection_session.py`.

**Consumes:** canonical paper polygons, effective group/layer transforms and
the new resolve stage. **Produces:** apply_selection erase/crop, with one
checkpoint and unchanged source recipes/geometry.

- [ ] Add failing tests: erase/crop on an ordinary generated or imported layer
  survives regeneration, appends a validated local mask and creates one undo
  state; Undo/Redo restores exact source and fields. A no-change action makes no
  checkpoint; Crop wholly outside empties the layer. An erase touching only
  solid interior material still checkpoints and opens the hole.
  Race expected_edit_rev against a real intervening mutation: 409 changes
  nothing and emits no successful edit. Over-budget/singular targets likewise.
- [ ] Add All visible tests: creates one top-level erase/retain mask region;
  hides/reorders/deletes normally; layers above are unaffected; revealing or
  inserting below uses the proposed live semantics; tween frame sampling below
  is clipped without changing endpoint sources. No-op scope makes no region.
- [ ] Implement the erase/crop branches of apply_selection under `_lock` with
  `_interrupt_preview`, preflight validation and exactly one `_checkpoint()`.
  Map local mask coordinates before publishing, replace all changed containers,
  and leave original source geometry shared and untouched. New mask regions
  store exact filled rings in a baked source, avoiding Pen's anchor limit.
  Block generic update_layer
  patches from introducing unvalidated mask programs or mask-region modes.
- [ ] Run new session tests and relevant undo/recovery/group tests; pass.
  Commit the atomic erase/crop unit.

### Task 4: Complementary cuts, copies and the reviewed Bake behavior

**Files:** Modify session.py; extend test_selection_session.py; create
`tests/test_selection_bake.py`.

**Consumes:** Task 3 mutation/revision contract. **Produces:** apply_selection
cut/copy and bake_masked_layer as defined in the spec.

- [ ] Write failing Cut tests with Freehand/Ribbon randomness: pre-cut ink and
  material mask equal the union of the two branches, with no duplicated boundary
  segments. Both branches preserve the original effective effect seed. Copy
  leaves the original byte-identical. New siblings are immediately above the
  original, same group/pen, with source.file invalidated for independent save.
- [ ] Test All visible Cut/Copy across two groups and two pens: one checkpoint,
  current eligible IDs only, stable flat order, adjacent companions, no regrouping.
  A single unsupported target fails the whole operation before changes.
- [ ] Test Bake with grouped placement, masks, a filled occluder and external
  region/occlusion: same visible sheet at the current state, own recipe/effects
  frozen, exact source retained, mask programs remapped, external influences
  still live, undo restores the recipe. A dense source must not hit Pen's
  anchor cap through an implicit lossy fit.
- [ ] Confirm failures. Implement clones internally rather than calling
  duplicate_layer (which checkpoints and may reroll effects). Validate all
  targets before checkpoint, then publish the complete change. Implement Bake
  from the layer's own shaped, pre-region geometry, convert into current
  group-local coordinates, reset its transform/effects, clear generator/params
  provenance and retain/remap masks. Do not substitute resolved_document or
  silently change existing Consolidate semantics.
- [ ] Guard existing Consolidate, Merge and Gallery layer capture against
  locally masked inputs with explicit refusals; Consolidate points to Bake
  layer. Test that none captures unretouched source, loses solid-mask coverage
  or resets the mask coordinate basis. These are proposed first-release
  exclusions, not permanent product policy.
- [ ] Run selection geometry/session/Bake tests plus existing duplicate,
  animation-random-identity and undo-consolidate regressions; pass. Commit.

### Task 5: Persistence and explicit animation/capture boundaries

**Files:** Modify compose.py Project/version validation, project_io.py,
session.py and tween.py; create `tests/test_selection_persistence.py` and
`tests/test_selection_animation_limits.py`.

**Consumes:** mask-aware layer model and the spec's first-release exclusions.
**Produces:** exact save/recovery/capture behavior and actionable refusals.

- [ ] Add failing folder/ZIP/recovery/persisted-undo round trips: local masks,
  holes, global mask regions and baked masked layers reproduce the ink and
  material mask; old projects have empty masks/effect-region mode and unchanged
  geometry. New saves are version 4; future unsupported versions refuse clearly.
- [ ] Test local mutation rejection for an owned key, tween output, region and
  any referenced tween endpoint. Test creating/retargeting an animation or an
  interpolated capture batch from masked endpoints fails before checkpoint.
  Capture snapshots preserve fields; ordinary frozen sheets/export include
  masked resolved geometry. Global masks on final animated output remain valid.
- [ ] Confirm failure; implement shared compatibility/preflight checks at
  every entry point, including validated project load. Do not rely only on
  disabled UI controls. Include relevant mask/mode fields in derived cache
  dependency signatures so later state changes cannot expose stale entries.
  No geometry-path fork and no interpolation-by-accident of polygon arrays.
- [ ] Run the new persistence/animation tests, existing project I/O, recovery,
  staging and interpolation tests discovered by `rg --files tests`; pass.
  Document forward-opening limitations and deferred animation support. Commit.

### Task 6: HTTP and MCP contracts

**Files:** Create selection_api.py and tests/test_selection_api.py; modify
app.py/api.py, axibridge_mcp/tools_compose.py and MCP tests/docs.

**Consumes:** normalization and Session interfaces. **Produces:** the three
documented HTTP endpoints and a motion-free MCP `retouch` wrapper.

- [ ] Add failing HTTP tests for normalization with no project changes,
  erase/crop/cut/copy/Bake, exact result keys, one revision/undo unit, stale
  revision 409, malformed/oversized/nonfinite body 422 and no partial writes.
  Cancel superseded normalization through the existing render_cancelled scope;
  mutation commits remain atomic and are not cancellable mid-publication.
- [ ] Define body models with strict expected_edit_rev and explicit scope,
  layer_id, polygons, action. Register `/api/geometry/selection`,
  `/api/layers/selection`, `/api/layers/{layer_id}/mask-bake` on the existing app.
  Use the same async disconnect/latest-work semantics as Fill for read-only
  normalization, and established HTTP error mapping for mutations.
- [ ] Implement MCP `retouch(action, polygons, scope='layer', layer_id=None,
  expected_edit_rev=..., target='live')` forwarding to those endpoints, with
  no direct Session access. Bake has its own explicit layer target/body. Add
  freshness/forwarding/revision tests; no personal allow-list/config edits.
- [ ] Verify X-Axb-Client echo and project SSE edit_rev update after success,
  no successful edit event for a refusal, and normal preview/export/estimate
  agreement. Run API/MCP tests and commit with docs/MCP.md updated.

### Task 7: Transient selection and explicit eraser targeting

**Files:** Create area_selection.js, eraser.js,
`tests/test_area_selection_ui.py`, `tests/test_eraser_ui.py`; modify main.js,
canvas.js, index.html, style.css. Reuse geometry/coordinate helpers without
binding Draw/Pen's project-writing handlers to area capture.

**Consumes:** Task 6 endpoints, existing tool broker, project edit_rev and
machine-coordinate mapping. **Produces:** toolbar tools/companion bars, local
area state, provisional cursor/overlay and guarded commits.

- [ ] Add failing real-pointer tests: marquee/ellipse/lasso/polygon capture;
  Shift-add/Option-subtract; the same area at rotated view/zoom; no layer or
  undo changes until an action. Escape behavior and focus-aware Delete match
  the spec; drawing tools and text editing keep their existing semantics.
- [ ] Add failing Eraser tests: a drag across known paths at 5 mm, one undo
  after many pointer samples, width at both bounds, cancel before release,
  Selected layer never reuses Brush's old target, All visible names its scope.
  Deferred preview or mutation responses cannot retarget or clear a draft;
  changing the project revision gives an explicit retry rather than auto-commit.
- [ ] Implement exports `initAreaSelection()`, `activateAreaSelectionMode()`,
  `deactivateAreaSelectionMode()`, `handleAreaSelectionEscape()` and matching
  Eraser exports. main.js remains the single tool owner. Share area state
  through area_selection.js exports, not unrelated window globals. Selection
  overlay must not intercept another active tool or enter exported ink.
- [ ] Keep the target/scope/revision frozen per committing gesture; discard
  obsolete read-only responses using local sequence tokens. Show in-context
  errors and retain retryable geometry. Eraser buffers canonical geometry
  through normalization; UI-only ghosts never become plotting geometry.
- [ ] Use associated labels, native buttons/disclosures, named toggles and
  focus indication. No new shortcut letters unless collision-checked and
  agreed; toolbar activation is sufficient for this release. Do not implement
  sidebar redesign here. Run source and built browser cases plus existing
  Draw/Pen/Shape/Fill completion cases, build and typecheck; commit.

### Task 8: Integrated acceptance, documentation and activation

**Files:** Extend targeted acceptance tests; create docs/SELECTION-TOOLS.md;
update architecture/module/MCP/roadmap/status/handoff records.

**Consumes:** all prior deliverables. **Produces:** reviewable integrated
implementation and an honest native/paper acceptance handoff.

- [ ] Exercise a realistic grouped multi-pen project on an isolated server:
  generate → retouch → change params → Cut → assign another pen → copy → Bake
  → undo → save/reload/recover. Compare cached/cold resolver output with SVG,
  estimate inputs and simulated plot document at the same frame. Include the
  interior filled-occluder case and All visible over an animation.
- [ ] Run `.venv/bin/python -m pytest -q`, `npm run typecheck`,
  `npm run build`, `git diff --check`; record complete results and exact
  failures. Diagnose failures before claiming verification, retain evidence;
  do not infer a flaky cause merely from an isolated pass.
- [ ] Request independent code review focused on the five Review Focus cases
  and examine the integrated result as primary. Resolve substantive findings,
  rerun affected checks and commit a verified checkpoint. No push/merge without
  authorization beyond the project's standing local-commit permission.
- [ ] Update docs/SELECTION-TOOLS.md with exact scope, live/global/Bake behavior,
  limits, animation exclusions and undo. Update source invariants and module
  guidance. Announce the new API/project-version boundary through the shared
  change feed only when it actually ships, not for this draft plan.
- [ ] Activate only through the normal app launcher, preserving current kept
  content before restart and verifying a fresh owned backend and live metadata.
  Exercise the native tools without hardware motion, restore test edits and
  leave an explicit Ian check for hand comfort and paper output. Do not call
  screenshots or simulator tests final native/paper acceptance.

## Planning self-review

- Spec behavior maps to tasks: selection/eraser 1/6/7; local/global resolve
  2/3; cuts/Bake 4; bounded animation/persistence 5; acceptance 8.
- All new models, function names, response keys and task dependencies are
  defined above. Generic PATCH and animation entry points cannot bypass guards.
- Each Review Focus input has an explicit regression, including material mask
  parity (not just visible line fragments) and whole-operation failure.
- Proposed details remain marked as proposals. The three decisions at the end
  of the spec are the pre-execution review checkpoint; this plan does not
  convert silence into Ian's agreement.
- No test or implementation step above has been executed in this session.
- Primary self-review corrected Crop/no-op semantics, material-only erasure,
  the mask-region source anchor limit, complexity preflight and existing
  Consolidate/Merge/Gallery bypasses. An independent document review was
  attempted but did not complete because the supporting agent hit its usage
  limit; no independent plan approval is claimed.
