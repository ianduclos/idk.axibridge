# Next review: a brainstorm artifact

2 November 2026. Original brief; superseded for this UI/UX round by
[UI-NOTEBOOK.md](UI-NOTEBOOK.md). The separate retouching round is still pending.

Ian: “in claude I made a skill called brainstorm-artifact, where claude creates
a html artifact with proposed features and I comment on them there. We did
this for the gesture studies. This could be the way”.

Use that workflow to continue this design. Its authoritative instructions and
starting shell are on this Mac:

- `~/.claude/skills/brainstorm-artifact/SKILL.md`
- `~/.claude/skills/brainstorm-artifact/shell.html`

The skill was found and read in this session. Its private claude.ai Artifact
publication and `db`/ArtifactData tools are not exposed in this Codex session.
No page has been published and no picks collection has been read or created.
The local layout studies are durable illustrations, not that comment store.
The current continuation uses a private Sites notebook with D1 instead;
see UI-NOTEBOOK.md for exact source, publication state and answer protocol.

## Page structure

Use two tabs, **Sidebar** and **Selection and retouching**. Keep one topic deep
in each. Begin with Ian's dated words, what is already decided and necessary
groundwork that requires no pick. Bring real current-app screenshots alongside
the layout studies; clarify which views are shipped and which are proposed.
Every idea gets a stable handle, a cost tag, a short pitch, a visual and
You do / You see / What it takes notes. Technical implementation details belong
in the linked spec, not in the choice labels.

Each item has YES/MAYBE/NO or lettered choices and one combined notes/questions
box; each tab also has general notes. Include live answered count and Copy as
text. Show the lead's leaning with an arrow, **never a preselected answer**.
Names introduced by the page are provisional, not attributed to Ian.

Use the app's Flexoki palette from `axibridge/static/css/flexoki.css`. No sound
toggle is needed for these visual topics. Preserve the original skill's real
saved-answer contract and a clear warning if the current view cannot save.

## Sidebar tab: proposed first-round items

1. **WS1 — Where layers and properties live.** A: One sidebar, B: Split
   workspace, C: Bottom workbench. Lead leans A. Reuse the three studies, but
   show the same real project and meaningful form density in all of them.
   Cost: UI only. Trade sheet width/height against simultaneous navigation.
2. **WS2 — New material opens explicitly.** Separate creation from the selected
   inspector, preserving an unfinished creation draft when selection changes.
   Show new-draft and existing-layer states. Cost: UI only.
3. **WS3 — How to move between source and effects.** A: Source / Effects /
   Arrange destinations, B: Source and effects together with placement/details
   separately. Lead's initial A is a hypothesis; frequent source/effect
   alternation may favor B. Cost: UI only.
4. **WS4 — Layer rows prioritize names and pens.** Keep visibility direct;
   move occasional actions into accessible menus/shortcuts. Compare a real
   long name, group, measurement layer and animation key. Cost: UI only.
5. **WS5 — Dense effect editing.** A: edit in the inspector, B: optional wider
   modeless editor with the sheet still visible. Show real Ribbon/Hatch forms,
   not three decorative sliders. Cost: UI only.
6. **WS6 — Keep your place per target.** Remember useful section, expansion
   and scroll state when returning, including animation siblings. Show the
   same task before/after a layer switch. Cost: UI only.
7. **WS7 — Preset application versus management.** Keep Apply close; disclose
   Save/Update management on request rather than repeating it above every
   effect. Cost: UI only.
8. **WS8 — One library and its fast route.** Existing Browse for visual
   discovery, optional Cmd-K for known names/tags, both explicitly targeted.
   This complements the inspector rather than substituting for layout work.
   Cost: UI only.

Already decided/groundwork: keep the app's physical units, experimental
capabilities, specialized benches, authoritative resolver and reversible edits.
Correct keyboard access, field names and target identity are groundwork, not
optional beauty choices. Do not ask Ian to approve removing capabilities.

## Selection and retouching tab: remaining design choices

These refine the [draft spec](../../superpowers/specs/2026-11-02-selection-eraser-scissor.md)
and [plan](../../superpowers/plans/2026-11-02-selection-eraser-scissor.md).
Illustrate operation sequences on actual line/filled-mask examples. The page
can use a clearly labelled local sketch; it must not claim unbuilt tool behavior
was tested in the app.

1. **RT1 — What All visible stays attached to.** A: live mask over layers
   below, including newly revealed/inserted ones; B: only the currently affected
   drawing IDs. Lead currently proposes A. Show hiding/revealing a layer and
   adding one after erasure. Cost: Engine work.
2. **RT2 — Where a cut stays when the drawing moves.** A: follows the object,
   its scaling and group placement; B: stays on the sheet. Lead proposes A.
   Show a cut, then move/scale/reparent. Cost: Engine work.
3. **RT3 — Retouch after a region effect.** Proposed final-retouch stage means
   later region shaping cannot grow ink back inside the erased area. Show the
   resulting drawing and an alternative where erasure happens upstream.
   Cost: Engine work. Explain the visible difference without resolver jargon.
4. **RT4 — What Bake promises.** Draft: freeze own source/effects exactly,
   retain frozen mask data and keep external influences live. Alternatives
   include a full visible snapshot or editable Pen anchors; these have
   different consequences for material masks and dense geometry. Show those
   consequences before asking for a preference. Cost: Engine work / Wild for
   the expanded alternatives. Do not present these as equally small changes.
5. **RT5 — First release boundaries.** The draft excludes local animation
   endpoint edits, masked Merge/Gallery and ordinary Consolidate on masked
   layers; global live masks can still affect animated output, and Bake layer
   freezes a local recipe. Show the disabled action/reason and ask whether
   that bounded first release is useful or should be expanded before build.
   Cost: Engine work. No technical refusal should be hidden until mid-use.

Already decided, no pick needed: live edits with Bake available, exact cuts,
brush drag and Photoshop-style area selection. Preserve pens, undo and paper
geometry; never add an ink connector at a cut, silently reroll a stochastic
effect or flatten several pens into one. Those are correctness obligations.

## Saved answers and decision handoff

Follow the original skill: collection `picks`, one document per stable handle
with `tab`, `handle`, `title`, `pick`, `note`, `reply`, `updated`; general notes
use `general-<tab>`. Do not add a separate question box.

Wait for Ian to say **“answers are in”** before reading the answer store. Then
answer his questions in the page's reply fields with version-checked writes,
discuss the unresolved points, and update the dated design records by topic.
Quote his words where they decide behavior; identify the lead's own calls.
Do not convert blank picks, carousel selection or a positive general reaction
into approval of all proposed details.

The next artifact's URL, exact source path and answer-store read instructions
belong in the focused/root handoffs when it is actually published. Refresh
the same page in later rounds, with the new round first, as the skill directs.
