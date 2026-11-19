# Sidebar direction: an instrument you can stay inside

2 November 2026. Discussion record, not an approved product specification.

**Current direction:** Ian supplied round-one answers; see
[ROUND-ONE.md](ROUND-ONE.md). Split workspace (B) is now the first candidate,
with separate inspector views (A). WS2 creation and WS7 presets remain open.
Ian agreed to try the clarified creation-controls/overlay-preview sequence,
with optional benches, before final WS2 acceptance. Direct effect access and
per-target memory matter more than editor size alone. Ian explicitly requires
that animation and tray workflows remain intact; the compatibility checks in
ROUND-ONE.md (AT1–AT7) are part of acceptance.

## Ian's response and what it means

Ian called the sidebar “kind of a huge pain to use” and asked for a review
and brainstorm. He asked the lead to identify what is wrong before showing
mockups. After seeing the three studies: “not sure how these would reflect on
the app but it feels much better.” He then asked to preserve the thinking and
a handoff so we can continue later.

The earlier carousel interaction had **One sidebar** selected. Ian's later
explicit notebook pick **B, Split workspace** supersedes that starting hypothesis.
He qualified it with “Perhaps” and asked for pushback on the workflow; it is a
candidate to test, not acceptance of every control or of a complete redesign.

## My diagnosis

The sidebar's central cost is repeated orientation. The user needs to choose
some material, see what is selected, alter a source or an effect, compare the
result, then move to another part of the drawing. The interface instead makes
them find that activity among a vertical inventory of everything the layer can
do. This is particularly expensive in an exploratory instrument: changing a
setting and looking at the sheet should be a short, repeatable movement.

The [review](REVIEW.md) contains the measurements and six findings. At
1440 × 900, a five-layer fixture with three effects had 568 px of inspector
viewport for 1,634 px of content even before opening an effect. Opening Hatch
raised that to 2,087 px. The creation panel consumed the first 297 px. While
editing Hatch, the selected layer's name was no longer visible. The layer
dock simultaneously spent much of its own allocation on management actions.

This is why shrinking controls or adding collapsible sections is insufficient.
Those can reduce volume, but they do not give selecting, editing and creating
a stable relationship. Much of the existing styling is already coherent.

## What I would keep

1. The warm paper against the quiet Flexoki housing, with the sheet retaining
   visual priority. Keep the instrument's identity and restrained color roles.
2. The distinction between a live recipe, an ordinary kept layer and a bench.
   Gesture Studies, Synthesis and the other working benches deserve their
   space; a generic inspector should not replace their specialized workflows.
3. Physical units, exact numeric entry, quick slider exploration, one undo per
   gesture and the single authoritative preview/estimate/export/plot resolver.
4. The existing module browser, tags, stars and starting presets. The review
   is not a request to invent another library or to lose these facilities.
5. Canvas selection and direct manipulation. The inspector should agree with
   them and improve their clarity, rather than become the sole route to edits.

The drawing in the mockups is illustrative ink. It is not evidence about
axibridge's aesthetics, generation, performance or plotting.

## The common structure behind all three studies

**Layers is navigation.** Make names, hierarchy, visibility and pen identity
readable. Keep a clear selected row. Occasional Duplicate, Delete, Group and
Move commands can live in accessible menus and shortcuts; they do not all
need permanent row width. Do not make actions hover-only. Selection must also
work from the keyboard, with focus distinguished from the selected drawing.

**The inspector belongs to the current target.** Keep its name and pen visible
while its properties scroll. Multiple selection, a group, an animation family
and no selection each need an honest scope; do not display the first child's
properties as if it were the whole selection. A mask-only region also needs
to identify what it affects. Target identity matters more than section titles.

**Creation is explicit.** New material opens the existing browser or prepares
a creation draft. It should not occupy the top third of an inspector when the
user is tuning an existing layer. Nor should selecting something else erase
an unfinished creation draft. Creation needs a clear route back to the canvas,
the ability to create several variants quickly, and the existing bench route.

**Source, Effects and Arrange are candidate destinations.** Source edits the
recipe; Effects presents the actual ordered stack and its chosen editor;
Arrange contains placement and mask/occlusion details. These names and the
three-tab division are proposals. A combined Source + Effects view might prove
better for frequent alternation. Test that instead of treating the sketch as
an immutable menu specification.

**Effects should begin with the existing stack.** Each row can summarize its
most informative active settings and its enabled state. Editing one effect
should not require passing Add, Bake, Gallery and Animate first. A browser
or Cmd-K can add a new step. A second open editor may be useful for comparing
related settings; do not impose an accordion without testing that workflow.

**Advanced controls remain available.** Occlusion channels, receiving masks,
regions, interpolation and effect fine tuning are real capabilities. Move them
to a relevant place or disclose them on demand, preserving explicit access.
Do not automatically turn controls off merely because they are hidden.

**Preset management is a secondary activity.** Quick Apply may remain near
the current module. Saving/updating presets need not be a repeated block above
every open effect. Preserve the difference between applying starting settings
and recalling saved geometry or a complete bench recipe.

## The three spatial choices

1. **One sidebar — my original recommendation, superseded by Ian's B pick.** Layers above, selected
   inspector below, creation through New material. It preserves canvas width
   and requires the fewest new spatial habits. Its unresolved weakness is the
   shared vertical budget. Five short names are not a substitute for a real
   project with groups, measurements and animation keys. Test resizing both
   areas, remember their sizes, and provide keyboard reset/expand controls.
2. **Split workspace.** Full-height layers on the left, full-height properties
   on the right. Strong separation and room for long projects. Its cost is
   sheet width, particularly around 1024 px. If tested, include a deliberate
   hide/show tree action and fit the actual available sheet area correctly.
3. **Bottom workbench.** Layers on the right, wide properties below the canvas.
   Dense effects gain horizontal room and related values can sit together.
   The sheet becomes smaller vertically; this was visibly the greatest cost
   in the study. The relationship with the timeline, tray and existing benches
   is unresolved. A docked editor must collapse without losing its draft or
   clipping the Fit view; a floating editor would trade that cost for occlusion.

These are layout studies, not three products to build. The next prototype
should answer a workflow question. Combining every attractive part of all
three would likely recreate the original clutter.

## What the mockups do not settle

1. **Real forms.** The study has a few controls; real Synthesis, Ribbon,
   occlusion and image modules have conditional fields, assets and many more.
2. **Draft versus selection.** The current top form can latch onto a created
   layer, whereas an independently selected layer has source controls elsewhere.
   A replacement must explicitly model new-draft and selected-edit lifetimes.
3. **Async edits.** Slider release, coalesced undo, stale server responses,
   cancelled previews, failed commits and external MCP edits must not change
   the target underneath an active gesture or clear a useful draft.
4. **Hierarchy.** Groups, nested transforms, independent measurement layers,
   animation families and multi-selection need real navigation and properties.
5. **Per-layer memory.** Restore useful effect expansion, chosen section and
   scroll positions without reviving a stale target. Animate A/B siblings
   already share some form state; preserve that contract deliberately.
6. **Search.** Decide how the existing browser and a future Cmd-K share their
   catalogue, target and handoff. A command launcher alone will not repair the
   inspector's hierarchy.
7. **Keyboard and accessibility.** The source review found gaps in layer
   selection, effect disclosure, field names and resize handles. Correct
   semantics belong in the real prototype, alongside pointer comfort.
8. **Window sizes.** Mockups reflow at small sizes so they can be viewed in
   chat; that is not a proposed phone version of AxiBridge. Native desktop
   acceptance must include 1440 × 900 and 1024 × 768, preferably Ian's normal
   actual window and display scaling as well.

## How I would continue

The private [UI notebook](https://axibridge-ui-notebook.bright-toast-2286.chatgpt.site)
is published. Ian supplied its full round-one export in chat; the decisions and
my revised recommendations are in [ROUND-ONE.md](ROUND-ONE.md). No saved-answer
store was read for that response. Publication/storage details are in
[UI-NOTEBOOK.md](UI-NOTEBOOK.md).

Start the next real-form trial with **Split workspace**, separate inspector
views, direct effect rows and per-target return memory. Creation should preserve
previewing material over the work; the exact draft workflow needs clarification.
Keep preset behavior available while WS7 remains MAYBE. Bring over real forms
and a real project before refining styling. Do not install a framework or turn
this into a general annotation/type-system project.

The practical trial: ten layers in two groups, a three-effect layer, a Gesture
Studies layer with measurements and an animation family. Select a layer,
change its source, tune and bypass its middle effect, assign a pen, duplicate
and move it, create something new, then return to the earlier effect. Repeat
at both window sizes. Watch where Ian loses his place, reaches for a control
that disappeared or needs simultaneous controls that the tabs separate.

Then agree the structure and write the product spec. A successful visual
reaction warrants that trial; it does not yet establish a complete redesign.
The selection/eraser/scissor work can use the existing shell and shared tool
broker; it should not be blocked on this redesign or smuggle one into its plan.

## Durable references

- [Evidence and findings](REVIEW.md)
- [Working layout studies](layout-studies.html)
- [Editable study fragment](layout-studies.fragment.html)
- [Focused next-session handoff](HANDOFF.md)
- [Round-one decisions and revised recommendations](ROUND-ONE.md)
- [Brainstorm artifact page brief](BRAINSTORM-BRIEF.md)
- Existing app: `axibridge/static/index.html`, `static/style.css`,
  `static/js/compose.js`, `forms.js`, `main.js`, `canvas.js`,
  `module_library.js`, `group_ui.js`.
- Previous holistic review: `docs/reviews/ui-review-2026-09-07/REVIEW.md`.
  Read its historical state as history; several of its issues have shipped.

No product layout code was changed in this session. The local interactions in
the studies only illustrate intent; they do not model the real resolver or undo.
