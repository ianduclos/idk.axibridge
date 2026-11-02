# Compose sidebar: making editing bearable

2 November 2026. Review and proposals for discussion; no product changes.

## Judgement

The sidebar makes the maker navigate the implementation's inventory. Creation,
the selected source, placement, occlusion, effects, presets and layer management
all compete in one narrow strip. The recurring cost is finding the right place
again after a selection or an edit. Smaller type and more collapse controls
cannot, on their own, establish a useful order.

My recommendation is to give layer navigation a stable home, give the selected
object one explicit inspector, and make creation an intentional action. Preserve
the warm paper, Flexoki housing, millimetre controls, reversible edits and the
specialized benches. The uncertainty is where the two persistent areas should
live; the mockups explore that question rather than assuming the answer.

## Evidence and limits

Current native app inspected after a normal owned-backend restart. Editing
journeys exercised in a separate server on port 2967 with isolated config and
five disposable layers; the middle layer has Freehand, Hatch and Ribbon. This
is a deliberately ordinary interaction fixture, not an artistic example or a
latency benchmark. Browser evidence is at 1440 × 900. No physical plotting,
VoiceOver session or long-session comfort test. The recommendations remain
provisional until Ian tries them.

### 1. Creation takes precedence over the selected drawing

**Observed, high.** At 1440 × 900 the Compose scroll area is 568 px high. Its
contents measure 1,634 px with three collapsed effects, or 2,087 px with Hatch
open. Even this simple source leaves its full 297 px creation panel above the
selected object's details. The effect picker starts at page y=1,092, below the
visible inspector. To change an existing effect, the user passes creation,
placement, occlusion and effect-creation actions first.

**Proposal:** creation gets a visible New material action opening the existing
library/bench workflow. Selecting a layer gets a single inspector immediately.
It must be equally easy to keep making new layers; a new design must not hide
creation behind deselection or steal an unfinished creation draft.

**Principle:** [Layout: essential information and visual hierarchy](https://developer.apple.com/design/human-interface-guidelines/layout).

### 2. The edit target scrolls away

**Observed, high.** The selected name is a heading inside the long scroller.
After opening Hatch, the viewport starts in Effects and the name, source and
pen have disappeared. The layer list remains, but its names are truncated.
Source-confirmed: the top form also has a distinct latched editing state;
New material can become Source controls, while other selected layers have a
Generator section near the bottom. These are valid mechanisms whose visible
relationship requires remembering how the layer was reached.

**Proposal:** a persistent selected-name/pen header; one source editor per
target; explicit New versus Edit scope. Source, Effects and Arrange are
candidate inspector destinations, not three more open form stacks. Retain
selection and source-edit semantics deliberately; do not silently retarget a
draft when selection changes.

**Principle:** [Focus and selection: identifying the interaction target](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection).

### 3. Layer management spends space before showing layers

**Observed, high.** The 260 px layer dock spends roughly 93 px before the
list begins: title, Expand list, two action rows and a standing explanation.
The default 330 px sidebar compresses short names among an eye, swatch,
duration, occlusion, duplicate and delete controls. Five layers already require
scrolling the dock. Enlarging the dock trades away the inspector needed to
edit those same layers.

**Proposal:** more of each row belongs to its name and pen identity. Keep
visibility and selection direct. Put occasional Duplicate/Delete/Group/Move
verbs in an explicitly labelled action menu, keyboard shortcuts and a context
menu; do not make hover the only way to reach them. Give the tree a stable
allocation and remember its position independently of properties.

**Principle:** [Layout: grouping, alignment and progressive disclosure](https://developer.apple.com/design/human-interface-guidelines/layout).

### 4. A control's existence decides its prominence

**Observed, medium/high.** Placement and the full occlusion/channel machinery
precede the effect being edited. Within Effects, Add, Consolidate, Save to
gallery and Animate precede the existing stack. Every open effect introduces
another preset picker and management disclosure. In the inspected state,
occlusion channel banks are visible even when the layer is not an occluder.

**Proposal:** start with the working stack. Open one effect's editor adjacent
to its row, with its active settings summarized when closed. Give Save to
gallery/Animate/Bake their own layer actions. Show mask/channel details when
requested or relevant. Defaults should reduce navigation without making the
experimental controls inaccessible. Preserve multiple open editors if practice
shows that comparison needs them.

**Principle:** [Layout: logical sections and essential information](https://developer.apple.com/design/human-interface-guidelines/layout).

### 5. Discovery is split across parallel entrances

**Observed, medium.** A generator or effect can be found through a long native
select or Browse all. The latter already provides a library; this is not a
missing-gallery problem. A new layout should not add a third competing list.

**Proposal:** one browser reused by New material and Add effect, retaining
tags/stars/presets; a future Cmd-K launcher is its fast route, with a clearly
named target. Decide separately whether the selects remain useful shortcuts.

**Principle:** [Searching: recognizable, efficient access](https://developer.apple.com/design/human-interface-guidelines/searching).

### 6. Core navigation has keyboard and accessible-name gaps

**Source-confirmed risk, high; not a VoiceOver reproduction.** A bounded Sol
mechanical review found plain clickable div layer rows without keyboard
selection (`compose.js:986–997`, `1119–1138`); effect disclosure is a clickable
span without button semantics or expanded state (`2028–2035`). Its enable
checkbox lacks a programmatic name (`2025–2027`). Generated form labels are
siblings of the control container without `for` associations (`forms.js:123–132`,
`315–350`, `436`). Native accessibility inspection also exposes some effect
checkboxes as only “1”. Pointer resize handles have no keyboard equivalent.

**Proposal:** native disclosure buttons, named toggles, associated field labels,
and keyboard-selectable layer navigation with clear selection state. Provide a
keyboard way to adjust or reset panel sizes. Do not replace the canvas nudge
shortcuts with tree navigation globally: arrows belong to the focused area.
Ordinary layer/effect buttons do have 24 px minimum dimensions; the review did
not substantiate a blanket claim that every button is too small.

**Principle:** [Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility)
and [Focus and selection](https://developer.apple.com/design/human-interface-guidelines/focus-and-selection).

## Three layouts to test

1. **One sidebar — my starting recommendation.** Layer list above; a fixed
   selected-layer header and Source / Effects / Arrange editor below. New
   material opens a browser rather than occupying an idle form. Preserves
   canvas width and changes fewer spatial habits. Risk: the two vertical
   allocations still compete; test a larger real layer population and a
   complex generator before accepting it.
2. **Split workspace.** Layer tree at the left, properties at the right.
   Strongest separation of choosing and editing; both can stay visible.
   Risk: two side columns reduce sheet size, especially at 1024 px. Collapsing
   the tree must be deliberate and keyboard-accessible.
3. **Bottom workbench.** Layer list at the right; the selected source/effect
   opens below the canvas in a wide editor. Accommodates dense controls and
   side-by-side values. Risk: steals vertical sheet area and needs a careful
   relationship with the timeline and existing benches. It must collapse
   without losing state and must never obscure the sheet at Fit.

These proposals can share the same domain behavior. They do not require a new
frontend framework or a decision about node editing.

## The trial that would settle this

Use the same project in each layout: ten layers in two groups, a three-effect
stack, one Gesture Studies layer and an animation family. Select a layer;
change its source; tune the middle effect; toggle it for comparison; assign a
pen; duplicate and move it; create another source; return to the earlier
effect. Judge finding, switching and seeing, at 1440 × 900 and 1024 × 768.
Record what was hidden or forgotten, not just clicks or a screenshot preference.

The inline mockups are layout studies with local simulated interactions. They
cannot establish generator performance, native focus, undo, persisted state or
long-session comfort. Their illustrative ink is not generated by axibridge.

## Captures

![Selected layer overview at 1440 × 900](overview.png)

![Hatch editing after scrolling; target heading has left the viewport](effects.png)

Layout studies: [One sidebar](one-sidebar.png),
[Split workspace](split-workspace.png), [Bottom workbench](bottom-workbench.png).
These are proposals, not captures of shipped behavior.
