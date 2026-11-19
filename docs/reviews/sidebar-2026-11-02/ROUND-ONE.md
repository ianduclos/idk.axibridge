# UI notebook round one: answers and revised direction

2 November 2026. Decisions supplied directly by Ian in chat as the notebook's
complete text export. This note uses that supplied text; no saved-answer store
was read and no hosted picks, notes or replies were changed for this record.

Page: https://axibridge-ui-notebook.bright-toast-2286.chatgpt.site
Source, storage/version protocol and publication details: [UI-NOTEBOOK.md](UI-NOTEBOOK.md).
Original evidence: [REVIEW.md](REVIEW.md). Earlier reasoning: [DIRECTION.md](DIRECTION.md).

These answers establish a direction for a real-form workflow prototype, not
blanket acceptance of every mock control or authorization to implement the
whole redesign. Selection/eraser/scissor remains separate.

## Workspace: test the split layout first (WS1, WS3)

Ian chose **B, Split workspace**, provisionally: “Perhaps b can work in order
to free up some real estate. Feel free to push back. We would have to be smart
about the workflow.” He chose **A, Separate views** for the inspector.

This supersedes the earlier One sidebar starting hypothesis and the older
carousel interaction record. Test layers on the left, drawing in the centre,
selected properties on the right, with Source / Effects / Arrange destinations.
The names and exact control placement remain provisional.

**My pushback:** split frees vertical room for both navigation and editing;
it consumes horizontal room that currently belongs to the sheet. It does not
create more space in every dimension. A permanently wide tree at 1024 × 768
could make the drawing too small. Do not call the layout successful merely
because its controls have stopped scrolling.

**My recommendation, to test:** make the layer tree resizable and hideable,
retain its size and selection when reopened, and fit the sheet to the actual
available canvas area. Keep the selected target named above the scrolling
inspector. Do not collapse navigation automatically while Ian is using it.
The prototype must demonstrate both drawing comfortably and quickly changing
layers; repeatedly reopening a hidden tree would defeat the point.

## Creating while seeing the work: clarify before deciding (WS2)

Ian chose **MAYBE**: “That was the bench vs normal generator thing. Idk.
Sometimes i wanna see the generations on top of the work. Not sure if i
understand your suggestion fully”. This is unresolved, not approval to move
all generation into a bench, a separate screen or a blocking browser.

The proposal concerns the lifetime and target of a creation form. It does not
require changing the distinction between ordinary generators and specialized
benches. The first notebook did not make that distinction clear enough.

The existing ordinary-generator workflow already has a live preview overlay:
`compose.js` schedules `/api/generators/preview` and sends its returned lines
to `canvas.setGenPreview`; successful Create replaces the ghost with a real
layer, then the same form edits that created layer. Preserve that capability
and useful continuity. This observation is from source, not a new native test.

**My revised proposal, not Ian's settled decision:**

1. Open the module catalogue only to choose material; then return to the sheet.
2. Show the chosen source's creation controls in the inspector, clearly named
   as a new-layer draft. The current composition stays visible.
3. Allow its existing live preview over the drawing while trying settings.
   Preview is distinguishable from kept ink and does not edit another layer.
4. Create commits the layer and changes the inspector to editing that named
   layer. Starting another layer remains explicit and can retain useful settings.
5. Selecting an existing layer shows its controls without deleting an unfinished
   new-layer draft; provide an obvious way back to that draft.
6. Specialized benches retain their own workflow. Opening one is an available
   route when appropriate, not the universal destination for every source.

Show this sequence with a real ordinary generator and a bench-capable source
before asking Ian to settle WS2. Preserve the app's authoritative geometry and
preview contracts; this note does not introduce a second resolver.

**Clarification after the export:** asked whether creation controls in the
inspector, a live preview over the current drawing and optional benches fit the
intended workflow, Ian chose **“Try that workflow (Recommended)”** in the
questions UI. This authorizes testing that sequence with real controls before
committing to it. Preserve the original WS2 MAYBE as the round-one pick; the
follow-up settles what to trial, not every creation/preview detail.

## Effects: access first, space second (WS5, WS6)

Ian chose **YES** to a wider effect editor, with the qualification: “My main
problem in this regard is having to menu dive to reach effects though. But
the direction is good”. He chose **YES** to keeping the useful view per target:
“This kinda solves the previous thing”.

A bigger editor alone does not answer that complaint. **My recommendation:**
make the actual ordered stack the first content of the Effects view, with
direct effect rows. Selecting a row reveals its controls without an intervening
menu. Returning to a layer restores its last useful view, open effect and
scroll position. Keep the layer/effect target visible and do not change it
under an active gesture.

The wider editor is optional after reaching the effect. It must not become a
second discovery path or a required modal step. Preserve the ability to keep
more than one effect open where comparison needs it. An optional direct
“effects” affordance on a layer row is a trial idea, not an accepted requirement;
add it only if the real task still requires unnecessary switching.

Acceptance task: tune Contour's middle effect, switch to Measure, return to
Contour and continue at the same control; then reach another effect directly.
Do it with pointer and keyboard, including a dense real Ribbon form.

## Readable navigation and one catalogue (WS4, WS8)

Ian chose **YES** to names/groups/visibility/pens leading the layer list and
occasional actions moving into accessible menus. Visibility remains direct;
menus must not be hover-only. Keyboard focus and selected drawing are distinct.
Test real long names, nested groups, measurement siblings and animation keys.

He chose **YES** to a target-aware visual browser and fast keyboard route.
Both use the same catalogue. Show what will be added and where before applying
it. A launcher complements the workspace; it cannot compensate for hidden
existing effects.

## Presets: keep the question open (WS7)

Ian chose **MAYBE**, with no comment. No change to preset placement or management
is approved. Preserve current capabilities in the prototype. Quick Apply versus
Save/Update disclosure remains a hypothesis to inspect in an actual source and
an effect. Do not attribute my preference for secondary management to Ian.
No proposal received NO; no feature was explicitly rejected this round.

## Feedback and reversible exploration (WS9, WS10)

Ian chose **YES** to retaining the last good drawing while the newest preview
is prepared, and **YES** to one slider gesture producing one undoable change.

The product already has serialized/latest-only generator previews and coalesced
edit checkpoints. These picks endorse the visible behavior; they do not prove
that every control currently follows it, or justify replacing those mechanisms.
Use the existing paths, check the affected forms, and distinguish pending,
failed and committed edits. Keep exact values, keyboard operation, target
identity and a steady canvas. Do not invent progress percentages.

## Animation and trays: compatibility requirement

Ian's follow-up: **“make sure nothing interferes with the animations and trays”**.
This is a required constraint, not an optional visual preference. The split
layout, creation draft and per-target memory must preserve those workflows.
No layout is accepted from a static-layer demo alone.

| Check | Prototype must preserve |
| --- | --- |
| AT1 · Animation editing | Master/keyframe hierarchy and identity; chain add/remove/reorder, family duplication and undo; selecting a key still jumps to its timeline position. Existing family-shared expansion/scroll state remains shared; generic per-layer memory must not split it apart. |
| AT2 · Timeline access | Scrub, checkpoints, frame steppers and render-popup access stay reachable when the inspector scrolls or the tree resizes/hides. The bottom bar retains its own layout space and correct canvas Fit; it does not move inside a scrolling inspector. Playback stays in the existing Animation panel. Check 1440 × 900 and 1024 × 768. |
| AT3 · Scrub semantics | Scrubbing changes the view through the existing resolver, without patching the project, adding undo entries or changing saved geometry. Preserve snapping, continuous override, exact key positions and the current frame when an ordinary parameter is edited. |
| AT4 · View identity | Preserve the actual distinction between live frame, live sheet preview and frozen tray sheet. A live-sheet parameter edit refreshes that sheet in place. Existing live edits exit frozen tray preview; scrub/jump follows the existing view-switch rules. Merely opening/resizing a panel must not switch the viewed sheet or reset the frame. |
| AT5 · Tray operations | Capture/render, selecting groups/sheets, Quick A/B and tray interpolation, relayout, explicit re-bake, export and save/reload remain available. Frozen captures do not silently regenerate from live edits. Preserve multi-pen passes and existing unsupported-chain explanations. Undo re-bake restores the prior capture. |
| AT6 · Plot target | The visible view label and actual plot target continue to agree, including sheet number, tray identity and pen-pass queue. Unsaved generator ghosts must never be represented as kept tray geometry or silently enter a plot. Verify routing with the simulator; no hardware motion is part of this design trial. |
| AT7 · Concurrent work | A late generator preview or restored inspector draft cannot replace a newer animation frame/tray sheet or change a gesture's target. Preserve cancellation/current-request checks and the distinction between preview and committed edits. |

The creation-overlay trial must show what happens when New material is opened
from each view. An over-the-work preview belongs to an explicitly identified
live composition; do not draw it over a frozen tray while still labelling that
view as the frozen capture. Follow the established edit/view transitions rather
than silently changing tray semantics to accommodate the new panel.

Existing source contracts: ARCHITECTURE.md “Animation: two interpolation axes,
one resolve path”; `timeline.js`; `compose.js` familyKey/chain editing;
`main.js` refreshResolved/renderViewLabel; `plot.js` staging/view routing.
Regression coverage already exists in `tests/test_animation_family_ui.py`,
`tests/test_animation_families.py`, `tests/test_tween.py`,
`tests/test_interp_pinning.py`, `tests/test_staging.py`, `tests/test_sheets.py`
and the timeline/live-sheet/tray/plot cases in `tests/test_acceptance_ui.py`.
Run the relevant behavior checks and source/built UI coverage when product code
changes. Extend them only for uncovered interactions. The known full-run
keyframe UI failure must be accounted for, not waved away as a layout effect.

This is a source-informed compatibility plan, not a claim that an unbuilt
redesign has passed animation/tray acceptance.

## Proposed next trial

Ian endorsed trying the clarified creation sequence; the full split-workspace
trial below remains the lead's recommendation. No product implementation began:

- Use the split workspace with separate inspector destinations as the first
  candidate. Bring across real forms and a representative saved project before
  polishing more mock controls.
- Run the same sequence at 1440 × 900 and 1024 × 768: choose a layer, tune and
  bypass its middle effect, switch layers and return, preview a new ordinary
  generator over the work, create it, then return to the previous edit.
- Include ten layers in two groups, measurement siblings, an animation family,
  a live multi-frame sheet and a multi-pen frozen tray. Run AT1–AT7 above.
  Check canvas size, direct effect access, creation/selection scope, remembered
  position and keyboard access. Keep current product capabilities intact.
- Ian agreed to try the clarified WS2 sequence. Assess it visibly before final
  acceptance; leave WS7 unchanged until its real
  controls can be compared. Then write the bounded product specification.

No application code changed for this response. No new source push/publication.
Prior unrelated full-suite failures remain unresolved; this documentation does
not clear the existing commit gate. The separate selection-tools plan remains
a draft with its own open choices.

## Exact picks and supplied comments

| Handle | Pick | Ian's comment |
| --- | --- | --- |
| WS1 | B | Perhaps b can work in order to free up some real estate. Feel free to push back. We would have to be smart about the workflow. |
| WS2 | MAYBE | That was the bench vs normal generator thing. Idk. Sometimes i wanna see the generations on top of the work. Not sure if i understand your suggestion fully |
| WS3 | A | |
| WS4 | YES | |
| WS5 | YES | My main problem in this regard is having to menu dive to reach effects though. But the direction is good |
| WS6 | YES | This kinda solves the previous thing |
| WS7 | MAYBE | |
| WS8 | YES | |
| WS9 | YES | |
| WS10 | YES | |

All three general-note fields were blank in the supplied export. No additional
requirements are inferred from them.
