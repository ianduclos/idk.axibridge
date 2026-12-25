---
project: idk.axibridge
updated: 2026-12-24
entries: 42
---

### Matter: Finishes bench merged, waits for Ian's hand — opened 2026-12-22, updated 2026-12-24, owner: ian
- done: 13 rounds reviewed with Ian, then a synthesis of all 1,129 notes and an honest pen preview (`tools/matter/real_pen.py`). Synthesis page: https://claude.ai/artifact/D7zJBAzgko89CVhcKkwAEZ, reviewed in `tools/matter/results/synthesis-review.md`. Pages of every round are linked in `PROCESS.md`; all notes are in `results/all-notes.json`.
- round 14: 69 new sheets and 20 refused ones redrawn with real pens. Page: https://claude.ai/artifact/MbKWMNNBDs6podNsNKte8V (slug `a6c17755-08c7-4271-bdaa-bebf022ad81e`, collection `notes`). The lead's read: `tools/matter/results/round14-lead-read.md`.
- round 15: 28 sheets from six borrowed algorithms. Page: https://claude.ai/artifact/NYTkniegAuUbVuUEYVGvfX (slug `ae747502-41d5-4b34-ba61-8d66156fee66`, collection `notes`). The lead's read: `tools/matter/results/round15-lead-read.md`.
- round 15 reviewed (`tools/matter/results/round15-review.md`): 0 love, 19 no; asked for the fine-row finish crossed with the logic of Gesture Studies. Four trials: https://claude.ai/artifact/AVP9WY9mWrV8rMxKsVDo1F (slug `4cd8b8ce-287b-49e6-9dae-bf07596fc966`, collection `notes`), code `tools/matter/r16_cross.py`.
- round 16 trials reviewed (`results/round16-review.md`). Round 17, "more sexy", steered live by Ian: 67 sheets, 13 chosen. Page: https://claude.ai/artifact/UrEvLbs1qW4b9KhvmosuqU (slug `e186c44e-5438-4331-87a0-faa785eca3bb`, collection `notes`). The lead's read: `tools/matter/results/round17-lead-read.md`.
- round 17 reviewed: 4 love, 2 good of 13 (`results/round17-review.md`). Round 18, compositions of 3 to 5 shapes with four pens: briefs `briefs/r18/`, helpers `matter-r17-cover`, `-skin`, `-swell`, `-free` go on in their old terminals, thread names `r18-*`.
- round 18 so far: three plates of flat layouts missed; back to the method of the loved sheets. `r18-cover` a01 the blade caught: "i like it a lot". `cover` and `skin` explore for an hour (`briefs/r18/HOUR.md`).
- round 18 page: https://claude.ai/artifact/LFebNGX4tCn9wtVUMw6VZh (slug `9be936ec-0611-411d-bc4a-f07819d801c0`), 30 sheets; notes with `db_list`, collection `notes`. Lead's read: `results/round18-lead-read.md`. Helpers `matter-r17-cover` and `matter-r17-skin` are idle and keep their context.
- round 18 reviewed: 7 love, 9 good of 30 (`results/round18-review.md`). Round 19: seven raw sheets on directions Ian named (`briefs/r19/`), by the same two helpers, output `.local/matter/out/r19-*`.
- round 19 made, seven sheets in `.local/matter/out/r19-{cover,skin}/all`, lead's read `results/round19-lead-read.md`; opened for Ian raw, no page.
- Ian's words on round 19: `results/round19-review.md`. Round 20: cheaper fills compared on one picture, one lamp with bulging curves, damp with the older finish, wax without cracks (`briefs/r20/`, output `.local/matter/out/r20-*`).
- round 20 made, ten sheets in `.local/matter/out/r20-{cover,skin}/all`, lead's read and Ian's numbering (1 to 6, A to D) in `results/round20-lead-read.md`; opened raw.
- Ian's words on round 20: `results/round20-review.md`. Round 21: five compositions in the style of waxed never bent, two with gesture-like shapes, a thin shape, mould (`briefs/r21/`, output `.local/matter/out/r21-*`).
- round 21 made, nine sheets in `.local/matter/out/r21-{cover,skin}/all` (skin: use d03b and d05b), Ian's numbering and the lead's read in `results/round21-lead-read.md`; opened raw.
- Ian's words on round 21: `results/round21-review.md` (seven of nine go on). Round 22 pushes the waxed family, the thin shape and the mould (`briefs/r22/`, output `.local/matter/out/r22-*`).
- round 22 made, twelve sheets in `.local/matter/out/r22-{cover,skin}/all`, numbered by file (1 to 6, 11 to 16), lead's read `results/round22-lead-read.md`; opened raw.
- Ian on round 22: thin shapes are the favourites, and he wants these finishes on his own shapes. Trial worked: `results/round22-review.md`, `tools/matter/r22_lead_own.py`.
- Finishes bench (native app, Rust): design `docs/design/2026-12-23-finishes-bench.md`, branch `native/finishes`, worktree `../idk.axibridge-finishes`, helper `finishes-bench` (the Mac froze twice, 23 December 15:20 and 24 December 03:20: its comparison script took 70 to 100 GB; cause fixed, `tools/memory_guard.py` runs beside it in the terminal `finishes-guard`; resume it from its own session `e43f4e8b`), signals in `.local/matter/out/finishes/`.
- Finishes bench finished, reviewed and merged (`d1b6419`), bundle rebuilt 24 December. Report: `native/app/RESULTS-finishes.md`. The helper is closed; the worktree and branch `native/finishes` remain until Ian says to remove them.
- hits page answered 24 December: decisions, order and the first trial (Mould and Worn surface on foreign outlines) in `docs/design/2026-12-24-matter-next-benches-ideas.md`; page https://claude.ai/artifact/MsUV7d3BTKQMniAKJRrAfm (slug `a902e656-f84f-4c1a-8550-b06488e15bd4`, collection `picks`). Mould and Worn surface built and merged the same day (`native/app/RESULTS-finishes.md`, second half); the helper `finishes2` is closed.
- next: Ian tries the bench by hand and rules on the words, the starting depth and the mark size. For Mould and Worn surface the questions are in the report's last section. Round 23 (Waxed on curve divisions, slits as a melting ground) is judged (`tools/matter/results/round23-review.md`): Waxed 1 to 8 good enough, slits 9 to 12 refused. Next is the design of the whole-sheet bench, starting with Waxed alone. The waxed family finds its divisions by itself (96 tried, 5 kept), so it is now a second candidate for the bench trial. After that a trial for a Matter bench, agreed with Ian: vary the numbers of `r18_cover_15.py` (one beam), show a plate; a bench only if most hold up. Ideas set aside and open questions: `briefs/r15/PLAN.md`, `briefs/r14/PLAN.md`.
- blockers: none. All ink figures are assumed, nothing has been plotted. Notes on the synthesis page are not in `all-notes.json` (that file holds the rounds only).
- context: `tools/matter/PROCESS.md` (read first), `SYNTHESIS.md`, `REMAKES.md` (its ranking is overtaken by Ian's answers), `VECTORS.md`, `results/catalogue.json`. Images are local only, in `.local/matter/out/`. A separate Matter bench and the Rust ports are later and undecided.

### UUNA TEK 3.0 preparation: built, hardware bring-up pending — opened 2026-11-26, updated 2026-12-11, owner: ian
- done: on `main` through `28bc931` (pushed 27 November): G-code backend `uunatek`, bed and envelope per machine, `Project.bed` in both engines with native Plot > Document controls, 2-opt and cross-layer sorting, finer default tolerances. 11 December (`1e5962a`, not pushed): mechanical home (off by default), UUNA auto-connect, pen-height ladder, MCP jog per bed, Z heights in the native Pens list. Details: STATUS.md's 26 November and 11 December blocks.
- next: Ian checks Plot > Document by hand (`native/app/RESULTS-docbed.md`, "For Ian to check by hand"). When the machine arrives: the bring-up checklist in `docs/UUNATEK.md`, step by step, before any real plot; every machine fact in the code is second-hand until then.
- blockers: the machine (expected about late January 2027). Open: UI tests error under load in full runs and pass on rerun; one UI test (`test_effect_category_chips_describe_input_geometry`) fails every time, pre-existing. Ian's calls: auto-connect pinging unknown CH340 devices; origin cleared after `G28`.
- context: `docs/UUNATEK.md`, `docs/research/uunatek-3-a2-2026-11-23.md`, `native/app/RESULTS-docbed.md`, `tests/test_uunatek.py`, `tests/test_project_bed.py`.

### Native app: UI wave and engine ports merged; hand test pending — opened 2026-11-19, updated 2026-11-24, owner: ian
- done: on `main` through `969819c`: everything in STATUS.md's 24 November block, including the fixes after Ian's first hand test (bench picker, New layer menu, parameters in the list, hand-drawn tweens, status bar). Main session's last run: `check.py` 41 of 41 on `dfc8a93`; the merging helpers ran cargo tests, parity, docops, door and MCP 136 on the same tree. Bundle rebuilt from `dfc8a93` (app code unchanged since): `native/app/dist/AxiBridge Native.app`.
- next: Ian tries the bundle by hand; open offers to him: a movable window with every parameter, a large preview in the effect browser, a disk cache for Linedraw v3 and Mosca previews; then the timeline redesign (W4, W12 in `docs/design/2026-11-23-native-ui-ideas.md`).
- blockers: none. Not verified anywhere: hardware (Plot has only met the simulator); power loss. 2026-12-18, to free disk at Ian's go: all 33 merged `native/*` worktrees and branches, both `codex/` worktrees and branch `codex/fill-tool` were removed; branch `codex/split-workspace` (2 unmerged commits) is kept. The `native/*/target` build folders were cleared (release binary kept, first rebuild is slow), and every helper screenshot folder went with them, including `shots-uipen` and `shots-linedraw` (lost, never copied; no Time Machine backup reachable). Local tag `pre-engine-merges` exists. Working method that held: a helper per area in its own worktree; `git merge --no-ff --no-commit` in the main checkout, the helper resolves and proves it there, the main session reruns the check and commits, one merge at a time. Rust needs `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, toolchain 1.100 (do not change). Never port 2942 or `~/AxidrawProjects` in checks.
- context: `native/app/RESULTS-*.md`, `native/engine/RESULTS-*.md`, `native/engine/PORTING.md`, `native/BACKLOG.md`, `native/DOCUMENT.md`, `docs/design/2026-11-23-native-ui-ideas.md`, `docs/research/uunatek-3-a2-2026-11-23.md`.

### Native app: Ian's hands-on verdicts pending — opened 2026-11-20, owner: ian
- done: list inspector, layer operations and file basics, canvas selection, GPU lines; each passes the scripted check. Bundle: `native/app/bundle.sh`, then `open "native/app/dist/AxiBridge Native.app"`.
- next: Ian tries it and rules on what scripts cannot judge: dragging an effect row to reorder, the feel of the accordion, rotate from the corner band, the small jump on release for layers with paper-anchored effects, round line ends, the rename prompt, the footer's unused buttons.
- blockers: none.
- context: `native/BACKLOG.md` "Known gaps" and the per-item notes.

### Sidebar direction: documented for later — opened 2026-11-02, owner: ian
- done: Ian asked for a review/brainstorm because the sidebar is painful, and asked the lead to diagnose it first, then show mockups. Current native app inspected; isolated five-layer/three-effect fixture reviewed at 1440×900. Compose has 568 px usable height versus 1,634 px content (collapsed effects), 2,087 px with Hatch open. Six findings include competing creation/editing scope, lost target context, cramped layers, weak action hierarchy, duplicate discovery routes and keyboard/name gaps. Bounded Sol source review substantiated accessibility risks; no VoiceOver reproduction.
- response: Ian supplied the UI notebook export. B Split workspace (provisional) and A separate inspector views; YES to WS4–6 and WS8–10; MAYBE to WS2 creation/preview and WS7 presets. [Round-one record](docs/reviews/sidebar-2026-11-02/ROUND-ONE.md) preserves exact comments and the lead’s recommendations. This supersedes the older One sidebar carousel selection.
- next: Prototype the split candidate with real forms/projects, direct effect rows and per-target memory; Ian agreed to try inspector creation controls with an overlay preview and optional benches; assess that sequence before final WS2 acceptance. Preserve preset behavior while WS7 remains open. Published owner-private notebook and source/storage details: [UI-NOTEBOOK.md](docs/reviews/sidebar-2026-11-02/UI-NOTEBOOK.md). Answers were processed from Ian’s pasted export without reading the live store or changing hosted replies. Required by Ian: preserve animations and trays; run ROUND-ONE.md AT1–AT7, including family-shared inspector state, timeline, live/frozen sheet semantics and plot routing. Selection/retouching is separate; no product layout implementation begun.
- blockers: real-form workflow acceptance remains open, particularly WS2 and narrow-window canvas space. The notebook picks establish direction, not a complete product spec.
- context: `docs/reviews/sidebar-2026-11-02/HANDOFF.md`, `DIRECTION.md`, `REVIEW.md`, portable `layout-studies.html` and editable `layout-studies.fragment.html`, plus evidence PNGs. Mock interactions are local simulations, not the real resolver/undo system.

### Bench status bar, maximize, Fill style, Pi Stop home: activated, two UI verification failures — opened 2026-11-01, updated 2026-11-02, owner: claude
- done: 3d15ee3 (pi_ssh `goto` = axicli `walk_home` + relative walk; Stop return-home now works on the Pi), 29caf03 (window opens at `screen().visibleFrame()`), c681351 (Fill `fill_effect`/`outline` chosen before click; FillBody validator), 546bd02, 4692a8f (bench status bar + `X-Axb-Task` progress tagging; Gesture Studies/Synthesis stage progress via app-side wrappers, frozen kits untouched), a72a528 (expanded bench head clears the traffic lights; test fails without it). Focused tests green per commit; `npm run build` done. Full suite NOT rerun after 4692a8f. Nothing pushed.
- activation: Ian authorized 2 November. No shell was open; orphan 89048 held empty clean untitled content. State/project/recovery metadata and a valid project ZIP backed up before SIGTERM. Normal launcher owns shell 25712 → backend 25921. Live state/OpenAPI and native Fill controls verified; a temporary Hatch-only face committed/resolved and two undos restored identical clean empty content. Tagged live generator SSE received. App left open in Select; no hardware action. Backup in STATUS.
- verification: Full suite completed: 2616 passed, 2 failed, 3 skipped in 2101.13 s. `test_keyframe_sublayers_share_collapse_state_and_scroll_on_ab_switch` passed its state assertions but recorded HTTP 409 `/api/compose/resolved` with a Chromium getResponseBody protocol error; response body unavailable, cancellation attribution unproven. It passed alone (14.26 s). `test_knife_shift_snaps_the_cut_to_15_degrees` measured 0.123505° versus <0.001° from a 15° multiple. Typecheck passed. No product/test changes attempted; independent support hit a usage limit, primary recovered the completed full log directly.
- next: Diagnose the two failures using durable logs in `docs/reviews/sidebar-2026-11-02/verification/` (`full-suite.log`, `keyframe-probe.log`, `knife-probe.log`). Knife also passed alone (5.93 s); neither isolated pass establishes the full-run cause. Ian checks native comfort and Pi Stop return-home on hardware.
- blockers: Pi walk_home remains unverified on hardware. Full verification is not green; project wrapup skill prevents another commit until addressed or Ian overrides that gate.
- context: `axibridge/backends/pi_ssh.py`, `tests/test_pi_ssh.py`, `launch/axibridge_app.py` (`maximize_window`), `docs/FILL-TOOL.md`, `docs/MODULES.md` "Bench status bar", `tests/test_bench_status*.py`. Known limits: Mosca 2 and Territory benches not wired to the bar; a few kit stages sit on one percentage for 7–15 s.

### Gesture Studies measurement roles as separate layers: activated, Ian's check pending — opened 2026-11-01, updated 2026-11-02, owner: ian
- done: 99982d7. Keep splits a study's built-in measurement by kit `measure_role` into "Measure · Chart / Numbers / Answer / Shadow / Re-chain" layers beside the drawing (hidden selector `measure_role`; null = whole sheet, so older kept layers are unchanged). Splits: specimen_plate, numbered_atlas, dance_atlas, margin_chart, ledger_straight, river_taxonomy (chart+numbers), dance_triptych (+re-chain), drawing_and_measure and Sampler's annotate (chart). Not split: merged_shadow, rechain (one kind only); found_ground (its renderer drops the tag; the frozen kit was not edited). Composes with device layers (one per device) and voices. Full suite 2618 passed, 3 skipped (agent run); 14 role tests rerun green by the lead. Frozen kit diff empty.
- next: Activated with the 2 November owned-server restart above; Ian keeps Specimen plate / Dance atlas and checks the layers. Voices + measurement path is validated but untested (no built-in study combines them). Scalebar marks stay with the drawing.
- blockers: Ian's native check.
- context: `tests/test_gesture_studies_measure_roles.py`, `axibridge/sources/_gesture_studies/engine.py` (`role_of`), `docs/MODULES.md` "Gesture Studies bench".

### Selection / eraser / scissor: spec and task plan drafted — opened 2026-11-01, updated 2026-11-02, owner: ian
- done: Ian's decisions recorded in ROADMAP.md "Near term — selection, eraser and scissor": live masks plus a Bake button; cut exactly; brush eraser plus a Photoshop-style transient selection (marquee/lasso/polygon) with Delete / Crop / Cut to new layer / Copy to new layer, scope selected layer or all visible.
- planning: Ian requested a plan on 2 November. Draft spec and eight-task plan define bounded polygon geometry, a post-region/pre-occlusion edit stage, separate ink/material-mask clipping, atomic Session/revision/undo operations, Cut/Copy with preserved effect seed, proposed Bake semantics, persistence/version 4, explicit animation exclusions, API/MCP and real-pointer acceptance. No product code or plan tests have been implemented.
- next: Use brainstorm-artifact and the prepared page brief to review the spec's explicit decisions (live All visible versus current IDs; final-retouch stage and object-following masks; first-release animation/action limits and Bake). Wait for Ian's “answers are in,” fold decisions back into the spec, then choose execution method and begin in an isolated worktree/fresh chat. Sidebar redesign is separate.
- blockers: full proposed description and execution approach are not approved yet; do not reopen settled live/exact/brush/selection decisions.
- context: `docs/superpowers/specs/2026-11-02-selection-eraser-scissor.md`, `docs/superpowers/plans/2026-11-02-selection-eraser-scissor.md`, ROADMAP.md. Source integration map was checked against compose/session/tween/groups/project_io and the tool broker; clipping outlines alone does not preserve filled occluder material.

### Draw pointer release: ready for Ian's check — opened 2026-11-01, owner: ian
- done: Fixed the stale `commitStroke` call in `draw.js`'s pointer-release handler to use the shared `commitDrawStroke`. The function rename originated in the Shape-line integration; existing coverage exercised Shape lines but missed actual freehand release. A browser regression reproduced `commitStroke is not defined` before correction.
- verification: 31 related browser/source checks passed, covering new and selected empty drawing layers, Fill→Draw switching, two real strokes on one layer, one-stroke undo after exiting Draw, Pen/Shape completion and Shape's shared line committer. Build/typecheck/diffcheck passed; bounded Sol review found no blocking defect. Full suite not rerun for this one-line correction; the prior 2,587-pass run did not cover freehand release.
- activation: Normal app reopened with `index-DI0oVDlk.js`; a native stroke saved to Ian's existing drawing layer and rendered, then was undone. The current unsaved one-layer untitled draft was recovered, compared to its pre-restart snapshot (only saved source-file references normalized), and checkpointed again. Backup: `/var/folders/5m/fcghkvmx6zs4c2lmlgm4y3g00000gn/T/axibridge-draw-fix-dt807nb9/`. Current backend is simulator/disconnected; no hardware action.
- next: Ian retries Draw. Escape returns to Select before keyboard undo under the existing shortcut policy; this correction does not broaden tool shortcuts.
- blockers: Ian's native acceptance only.
- context: `axibridge/static/js/draw.js`, `tests/test_drawing_tool_completion.py`; red `/tmp/axibridge-draw-red-20261101.log`, green `/tmp/axibridge-draw-green-20261101-r2.log`.

### Gesture Studies device layers: native check pending — opened 2026-10-31, owner: ian
- done: Keep splits nonempty measuring devices into named layers inside the study group. Full device list/library/placement remains on every member, with a hidden device selector applied after full-sheet fitting; legacy combined Measure layers still render. Under-devices go below the drawing; same-colour devices initially share a pen, independently assignable per layer. Resuming any member opens the full measured study. Relevant Gesture Studies generator/browser and MCP regression checks: 233 passed, two slow-control checks skipped; build/typecheck passed. Additional selected-device Hand Drift partition check passed.
- next: Activated 31 October after Ian closed the app. Try keeping a study with multiple devices, then hide or assign pens to individual device layers. Existing combined Measure layers remain combined.
- blockers: Ian's native check. Saved `gest-3-incomplete` restored with three layers; unkept bench history was not restored after Ian closed the app.
- context: `tests/test_gesture_studies_devices.py`, `tests/test_gesture_studies_bench_ui.py`, `docs/MODULES.md` (Measure).

### Fill activated: native/paper acceptance pending; Pen/Hand accepted and merged — opened 2026-10-22, updated 2026-10-31, owner: ian
- done: Pen v2 and Hand accepted by Ian and fast-forwarded into local main through `8d62de5`. Fill implemented/reviewed on `codex/fill-tool` (`/Users/ianduclos/worktrees/codex/fill-tool/idk.axibridge`), including atomic revision-guarded refits and per-client/disconnect cancellation. Focused 145 server checks and 68 source/built Fill UI cases passed; typecheck/build passed. API/MCP and usage guide are documented. Ian then explicitly authorized the merge; [PR #1](https://github.com/ianduclos/idk.axibridge/pull/1) merged into main as `87dd6a2` on 28 October and the local main checkout is synchronized. Final verification and native activation completed on 31 October; Ian owns native/paper acceptance.
- verification: 31 October full suite at `d50eace`: **2,587 passed, three expected skips** in 1408.54s; typecheck/build/diffcheck passed. Gallery card loading was reproduced with a one-second delayed response (red before, green after readiness wait). Fill's external-refit/undo test now awaits `/api/undo`; browser-server diagnostics no longer use an unread pipe. These test-only changes received bounded Sol review. An initial repaired-gap browser timeout remains unexplained; 20 repetitions, all 68 source/built Fill cases, and the fresh full suite subsequently passed. Historical stalled-run cause remains unproven. Fresh log: `/tmp/axibridge-fill-final-20261031-r2.log`.
- activation: Normal launcher started shell PID78538 with owned backend PID78542 on2942, serving `index-BXmCiNp7.js`. Native Fill capture, Hatch and Cmd-Z exercised on temporary content; all test edits undone and only that recovery removed. Saved `gest-3-incomplete` restored clean with matching recipes/transforms/pens/settings and byte-identical saved geometry. Pre-restart backup: `/var/folders/5m/fcghkvmx6zs4c2lmlgm4y3g00000gn/T/axibridge-fill-activation-79j5t9gw/`. The saved project remains at `/Users/ianduclos/AxidrawProjects/gest-3-incomplete`; do not restore obsolete historical untitled checkpoints over it.
- next: Ian checks Fill with gaps, holes, Detail and undo, then on paper. Keep the feature worktree's ignored recovery ledger until its archival content is accounted for. Existing Pen follow-ups remain: moved-layer draw/brush appends and Escape during a pen drag.
- blockers: No remaining implementation/activation gate. Native/paper acceptance remains Ian's. Pi SSH is reachable, but serial enumeration currently has only ttyAMA ports and no USB plotter. Earlier pen-lift failure remains unresolved; no plot or motion commands were issued during activation.
- context: [Fill guide](https://github.com/ianduclos/idk.axibridge/blob/main/docs/FILL-TOOL.md), [results/rulings](https://github.com/ianduclos/idk.axibridge/blob/main/docs/superpowers/plans/2026-10-27-fill-tool-RESULTS.md), [approved plan](docs/superpowers/plans/2026-10-27-fill-tool.md), [spec](docs/superpowers/specs/2026-10-22-pen-fill-hand-design.md), [Pen results](docs/superpowers/plans/2026-10-22-pen-v2-RESULTS.md), [Hand results](docs/superpowers/plans/2026-10-22-hand-effect-RESULTS.md).

### Synthesis bench: S4 built — ready for Ian's check — opened 2026-10-19, owner: ian
- done: Ian's S4-start answers (plan "Decisions at the start of S4"): palettes around locked pens, a ripple setting (all / direct / none), S0″ before the freeze. S0″ (73a2465): side-specific wildcard filters, `budget_group`, a relation's own `seed`. Lock fixes found while testing holds (0515835, a66c6a5): a pin now holds a layer as grown + its final lines at full precision, so locking alone changes nothing and ripple `none` moves only the edited layer (before, locking one listen layer changed others by up to 35%). S4 (682862c + follow-up): `tools/synthesis/freeze.py` (separate kit copy, shared library), the `synthesis` generator, keep as a group / replace, `/api/synthesis/*`, MCP tool `synthesis`, bench UI by Codex Sol 6.1 (reviewed; layout fixes by the lead). Ian's ask mid-session: no line through the middle of a swell — `swell` renderer `line: outside`, used by arch's swell in the writer (071aea1); Ian approved it for every swell: bold_swell, swell_answer, swell_sentence and arch are version 2 (Gesture Studies refrozen from c712045; only those four fixtures changed). Goldens: round 16 112/112; S2 writers 34/34 except arch 15045 (the swell change, re-recorded).
- next: Ian relaunches AxiBridge.app and tries Compose → Synthesis → Bench: gallery (listen / arch / ccolour / studies as sealed layers), edit a hand with each ripple setting, lock + Recompose, Measure, Keep and reopen a kept member (Replace group). Then annotate the S2 review page (still no notes; Ian chose to build on and record later) and write `tools/gesture/results/s2-review-2026-10-19.md` per GESTURE-BANK-PROCESS §8.
- blockers: Ian's native check. Lead's read of the bench (before Ian's): the arc diagram is legible at 6–15 layers but the five awareness relations all land on one "all" node, which hides who meets whom. Fixed 2026-10-22 on main: relation params carry `when` and the bench dims inactive ones (6f96418, 6515270); pins store each line once (d5ccd75, 332b24e). Still open from S2: overlapping writer regions, a dst-renderer read for relations, the list-src cap of 8.
- context: [contract + usage](docs/SYNTHESIS.md), [plan + decisions](docs/superpowers/plans/2026-10-19-synthesis-bench-build.md), [S2 record](tools/gesture/results/s2-2026-10-19.md), review page https://claude.ai/artifact/NtcsSUmoqrurwjYM4HSutR, tests `tests/test_synthesis.py`, `tests/test_synthesis_bench_ui.py`, `tools/gesture/tests/test_kit_synth_s0dprime.py`.
### MCP server + live sync: native acceptance and follow-ups — opened 2026-10-13, owner: ian

- done: `axibridge_mcp/` (26 tools, live/sandbox targets, motion tools live-only and always prompted, revision-guarded plot, call_api motion blocklist, dev tools, freshness guards) and live sync (`edit_rev`, `project` SSE event, UI refetch) merged to main as 069e11b. Full suite on the merged result 1,954 passed; build/typecheck clean. Live app relaunched on it 2026-10-13 and `/api/project` carries `edit_rev`. `.mcp.json` registers the server.
- next: Load the MCP in a fresh Claude Code session here (approve the project server), then try it against the live app: `state`, `see`, an `add_layer` while watching the window follow, ⌘Z of an MCP edit. Then decide the two parked follow-ups in the review record (focus-latched live sync; host/port writable via call_api) and the open product question: should a deliberately cancelled render answer HTTP 409 at all (Chromium logs it as a console error)?
- blockers: none. Unverified by tests: live sync in the real WKWebView window (incl. the context-menu release fix) and any plot through the MCP on hardware. Observed 31 October after a native Fill-effect popup/undo: external project restoration changed the header before the canvas/layer list; an ordinary pointer click released the pending update. Mechanism unproven; no production fix attempted.
- context: [usage + safety + residuals](docs/MCP.md), [review record: rulings, parked, deferred minors](docs/reviews/mcp-server-2026-10-12.md), [spec](docs/superpowers/specs/2026-10-12-mcp-server-design.md), [plan](docs/superpowers/plans/2026-10-12-mcp-server.md). Allow-list written 2026-10-13 in the gitignored `.claude/settings.local.json` (19 tools; see docs/MCP.md Safety).

### Integrated branches: native activation and archive retirement — opened 2026-10-08, owner: ian

- done: Mosca 2, recovery/groups/Assets and the Territory02 study source/history are integrated locally. The three branches are retained; the old vault worktree folders are gone. Territory02 remains a separate study, without production renderer convergence.
- verification: Final isolated suite: 1,819 passed, one native-launch skip (376 s); typecheck/build passed. Twelve Territory02 revisions replayed byte-identically. Narrow-header wrapping and a Gallery test save race were corrected; an initial bench preview timeout passed on rerun. Existing Starlette and NumPy deprecation warnings remain.
- next: Activated 2026-10-13: AxiBridge.app relaunched on merged main (069e11b, includes this integration), app-owned backend verified. Check recovery, groups, Assets and Mosca 2 in the native app; paper acceptance remains. Not pushed. Pi clone sync is outside the active workflow (Ian clarified 2026-10-27: Pi receives plot jobs only).
- archives: Four AxiBridge full archives (1,193,667,789 bytes) remain in `/Users/ianduclos/worktrees/codex-archives/2026-10-08-01-projects-cleanup`. Their Git commits are on main, but local notes, ignored study output and two modified comparison PNGs still need preservation before full-archive retirement. See `axibridge-backup-retirement-preview.json` in that folder. Never infer that merging alone preserves ignored or uncommitted content.

### Mosca × Territory composition instrument — opened 2026-10-05, owner: Codex

- done: Native Mosca 2 source/bench implemented on `codex/mosca2-bench`,
  locally integrated on 8 October; the original worktree is archived and removed.
  Six starting pieces, seven original flowing drawings, Territory generation,
  part transforms, live fresh-brain bouts, cancellation, history and portable
  Keep/Resume are connected through the ordinary source/resolve pipeline.
  Actual page-contact on/off changes motor output with identical brain weights.
  Astra reviewed the runtime/sensing contract; historical inspection now blocks
  Run so displayed and submitted pages cannot differ.
- verification: Full run 1,730 passed, one skipped and one stale expected
  bench list; corrected list plus final Mosca 2/orientation/UI checks: 57 passed.
  Typecheck/build passed. Actual browser Run/Keep/Resume and generation/editing
  were exercised. Keep's physical placement now remains identity in both views.
  Current normal-app project `yoyomah` (three layers) has a read-only ZIP backup
  at the study lab's `mosca2-delivery/normal-app-before-mosca2.zip`; its backend
  on 2942 was idle and connected to the Pi when checked. Recheck before activation.
- next: Activate through the normal app only after preserving its project and
  checking the backend is idle; do not restart an active plot. Then compare a
  matched local-passage intervention and contact-off, followed by paper.
- blockers: User/native/paper acceptance remains. Brain-led composition is
  experimental, not established intelligence or learning. A new Run resets
  neural state; Resume only restores the composed page and recorded history.
- context: [Native bench usage](docs/MOSCA2.md),
  [implementation plan](docs/plans/2026-10-05-mosca2-bench.md),
  [preserved studies and evidence](docs/MOSCA-TERRITORY-STUDIES.md).

### Environment audit after experiment dependency refresh — opened 2026-10-05, owner: Codex

- done: An earlier `uv run` executed inside this checkout refreshed `.venv`.
  NumPy 2.5.3 broke nine existing tests; returning to 2.2.6 restored the non-UI
  suite. Other refreshed dependencies remain; no source workaround was made.
  Full wrap-up result is in STATUS.md.
- next: Compare against any trustworthy prior environment record before changing
  more packages; resolve or explicitly bound depth-pro's declared NumPy <2
  conflict. Use an isolated scratch cwd and `--no-project` for future uv studies.
- blockers: the original complete package list was not captured, so exact
  restoration cannot be claimed. depth-pro imports but model inference was not
  rerun as part of this art study.
- context: [Incident location and scope](docs/MOSCA-TERRITORY-STUDIES.md#environment-follow-up).

### Recovery, groups and Assets: native/paper acceptance — opened 2026-10-01, owner: ian

- done: Detached kept-project recovery, 30-second changed checkpoints, atomic fallback archives, startup/older recovery choices, safe replacement and close/restart guards. Version 3 nested affine groups, atomic editing and reparenting preserve plotting order, visibility and live interpolation reference frames. Assets is separate; generators stay first in Compose. Taller dock, shortcuts, seed dice and preset management disclosure are included.
- verification: Full hardware-free suite: **1,786 passed**, one existing Starlette deprecation warning. Focused recovery crash/race/close/restart checks and group multi-frame/effect/visibility/reference checks pass. Typecheck/build pass. Seven integrated screenshots cover 1024×768 and 1500×950; native interaction remains provisional.
- next: Try native recovery close/relaunch and older project restore; edit nested groups and Animate chains, nudge/duplicate and move between groups, and check Assets/Gallery selection. Judge actual overlap and fixed millimetre effects on paper. At 1024×768 the layer name is compressed and Depth Pro requires scrolling.
- state: Locally integrated on 8 October; `codex/recovery-groups-usability` is retained and the old worktree archived/removed. Native activation and push remain separate. Unkept bench drafts are intentionally outside recovery.
- context: [Group contract](docs/LAYER-GROUPS.md), [recovery contract](docs/RECOVERY.md), [visual evidence](shots/recovery-groups-0930/README.md), [execution ledger](docs/superpowers/plans/2026-09-30-recovery-groups-usability-progress.md).

### Territory02: direction after independent curve studies — opened 2026-10-05, owner: ian

- done: Three separate Sol makers, three frozen rounds, thin 0.1 mm matched sparse/full populations, independent aesthetic reviews, comparison viewer and report. Third round tests explicit unequal Bézier controls and tighter selected returns. Mechanical geometry and viewer checks passed.
- brainstorm: [Multidimensional brainstorm](docs/reviews/territory02-brainstorm-2026-10-05.html) responds to the rejection of boring new work. Ten dimensions, six cross-dimension probes, combination risks and an alternative agent loop. Bounded second-eye disagreement retained. Discussion only; do not infer permission to implement all proposals or converge them.
- next: Follow the [adopted agent loop](docs/reviews/territory02-agent-loop-2026-10-05.html) for the next drawing study. Three makers edit two shared actual drawings; separate Sol review; eight-cell HTML contact sheet before round two. [Round one is complete](tools/territory02/editor-loop/index.html): twelve saved edits, six selections, two controls; all histories retained. Ian responds before round two. Makers all concentrated material with peripheral smooth paths; broader grammar remains unproven. Connections branch implies continuation without literal endpoint exchange. Geometry replay and page checks recorded in editor-loop/evidence. Preserve branches; no automatic convergence.
- rupture: Primary-generated open constructions/folded bodies, bounded Sol mechanical support and independent calibrated review. Development13/24/47; source frozen before fresh1151/1213/1277. All main courses new, no old thorn/slash/base layers emitted; actual d-grow fragments cropped/warped on finite chord frames. V1 moving-normal collapse archived. Remaining texture can still repeat angular combs; no general grammar or aesthetic success claim. Geometry/viewer evidence and reproduction in `tools/territory02/takeover/rupture/NOTES.md`.
- coexistence: Two bounded Sol makers, primary-owned smooth paths and independent branch, neutral calibrated Sol review. Development 13/24 and fresh 1009/1061 each span opening/pressure/unravelling: sixty final drawings, 120 in-memory viewer images. Frozen source/hash manifest preceded fresh generation; no subsequent geometry tuning. Input purity, repeatability, finite/bounded geometry and independent rough-prefix preservation passed. Material provenance in the two interacting branches is inferred, not exact. Source and limits in `tools/territory02/takeover/coexist/NOTES.md`.
- probe: New contact/continuation regime consumes actual earlier-pass courses. Failed trials and current frozen source retained; fresh seeds 107/173/227/281 follow the latest freeze. Thirty geometry cases and 60 viewer images passed. Screen only; no interactive or paper acceptance. Implementation/reproduction limitations in `tools/territory02/takeover/NOTES.md`.
- fill: Shared bands and hatched pockets use identical base curves, course-derived paired boundaries and strict new-fill ink allowances. Source frozen before fresh 113/179/233/293; 80 geometry cases and 160 in-memory viewer images passed. Ordinary filled Territory is a reference with different curves and recorded nominal-budget overshoot. Blind Sol review and primary disagreement retained. Pair connectivity alone does not explain coherence (13/179 already share a principal course). Automatic security blocked local file navigation; own-artifact in-memory rendering verified controls/layout. Limits/reproduction in `tools/territory02/takeover/fill/NOTES.md`.
- texture: Actual original density/texture code and nominal60m full recipe restored, original output identical. Two regrowth probes retain identical takeover base curves; one retains prior activity/history, the other rebuilds those guides from actual earlier/current courses. Forty cases and 80 in-memory viewer images passed. Source frozen before fresh331/389/419/463; no tuning after viewing. Texture returns but can seed from secondary continuations away from principal new courses; seed389 bare detail is genuinely empty, not a loading fault. Screen only, not paper/interaction/IAB navigation acceptance. Panel fills now explicitly rejected. Limits/reproduction in `tools/territory02/takeover/texture/NOTES.md`.
- material/grammar: Three Sol makers, one bounded opening revision and independent calibrated review. Both studies have 50 geometry cases and 100 in-memory image states. Material frozen before 521/587/631/683; grammar frozen before 739/797/853/911. No tuning after fresh populations. Failed sources, matched frames, causal event crops and reports retained. Original baseline parity rechecked. No paper/IAB-navigation acceptance; source and reproduction in each NOTES.md.
- state: Study sources/history locally preserved on main on 8 October; `codex/territory02` is retained and the old worktree archived/removed. Production renderer and original prototype are unchanged. Some historical event geometry deliberately disagrees with reshaped curves; those limitations must be resolved if a mechanism moves into production. All six seeds were available by the later three-maker rounds; those rounds make no fresh generalization claim. The takeover probe has its own fresh screen population, without paper/interaction acceptance.
- context: `tools/territory02/README.md` documents reproduction. Neutral PNG evidence and source snapshots are retained; large SVG/HTML copies are reproducible and ignored. No push, merge, running app, hardware or Pi action.

### Territory bench: native and paper acceptance — opened 2026-09-29, owner: ian

- done: Meander rounds 3–5 and publication of the prototype artifact as Version 10. The port into axibridge: the `territory` source, the bench adapter with a worker engine, and the Grown / Version 8 planes fill. Tests and docs are done. Integrated on `main` on 30 September, along with the stable Compose sidebar.
- next: Restart AxiBridge.app and try Generate → Territory → Bench. Native and paper acceptance remain; pushing is a separate follow-up.
- blockers: none. The server must restart to register the new source.
- context: [MODULES.md "Client-engine benches"](docs/MODULES.md), [bench evidence](shots/territory-bench-0929/README.md), [meander 5 plan and notes](docs/plans/territory-meander-round-5.md), [prototype README](tools/territory-prototype/README.md), [reviews](docs/reviews/meander-sonnet.md).

### Linedraw v3 native and paper acceptance — opened 2026-09-28, owner: ian

- done: Production integration with six executable drawing styles, automatic
  editable face ellipses, local inference, cancellable draft jobs, Keep/Apply,
  portable saved geometry and atomic failed regeneration. Generic research
  kernels now live in `axibridge/linedraw`; research imports remain compatible.
  Added reference Light support and regional form, ownership/detail polygon
  editing, category switches, optional automatic redraw and shared drawing status.
  Latest extension: contour/form/core switches, opt-in tonal/direction treatments,
  Smoothen, white-paper bench and Keep separate layers (frozen, one undo).
- verification: Latest component extension: 44 focused backend tests and 12 UI
  tests passed; typecheck/build passed. Desktop/mobile screenshots inspected.
  Two cached-photo comparison populations retain exact default geometry;
  independent Sol review supports opt-in treatment, not a universal new default.
  Reference extension: 55 focused tests, typecheck/build and private
  real-model runs passed. Full suite was not repeated at Ian's request. Prior
  checkpoint full suite: 1,649 passed, one existing Starlette warning. Native app owns the worktree backend;
  real local-model Analyze, Keep, reopen, Redraw, Apply and undo passed. MPS first
  drawing 13.52 s; warm redraw 1.06 s. Typecheck/build passed. No hardware used.
- next: Check the revised bench at native window sizes, compare tonal/original
  treatments and Smoothen, and assign different pens to separate layers.
  Then try unfamiliar photographs and face corrections; compare all four
  styles plus the two reference choices, then judge spacing on paper. Dense
  shadow boundaries can be ragged. Regional legacy cues are close, not identical.
- state: App open from `codex/linedraw-v3`, original checkout unchanged. Local
  model profile installed externally; no model weights or private derivatives
  in Git. Original empty project restored; bundled public example asset retained.
- context: [Usage](docs/LINEDRAW.md), [approved design](docs/superpowers/specs/2026-09-28-linedraw-v3-design.md),
  [research findings](docs/research/linedraw-v3.md). Ignored
  `.local/linedraw/HANDOFF.md` locates the private studies.

### Plot optimization activation — opened 2026-09-16, owner: ian

- done: Mandatory 0.01 mm plot-pass simplification for existing and new
  projects; native estimates use offline driver timing and effective pen
  settings. Source recordings and editable geometry remain intact.
- next: Once the physical plot finishes, save its project, activate through
  the normal app launcher and verify the live backend and next paper plot.
- blockers: Do not restart the backend or interrupt the active plot to deploy.
- verification: 1,576 tests passed across full-suite and browser rerun, one
  native-launch skip. The first browser server timed out at 30 s under load;
  rerunning its 101 tests with 120 s startup allowance passed, together with
  16 focused tests. Typecheck/build and isolated native-estimate UI smoke passed.
- context: Branch `codex/plot-optimization-estimates`, now contained in `main` (pushed 2026-09-29). The previous 900k-point
  Mosca job hit native 1 ms move minimums: about 393 s of planned ink motion
  versus the generic estimate's 70 s, excluding USB overhead.

### Mosca native acceptance — opened 2026-09-16, owner: ian

- done: Recording browser, play/scrub/sample stepping, gap-preserving prefix
  geometry, repeated Keep, Resume and portable recording assets are implemented.
  Large-history browser smoke exercised 55% and Keep at 1280×900/1024×768.
  Full suite: 1,561 passed; typecheck/build passed. Normal app launched with
  auto-connect disabled; its owned backend exposes Mosca and 108 recordings,
  with a read-only 50% masked preview verified. Empty project unchanged.
- next: Check the native browser, stopping points and layering workflow.
- blockers: none for code; human visual/interaction acceptance remains.
- verification: Final wrapup after thinning preview lines to 0.07 frame units:
  1,560 tests passed, one native-launch skip because the app is running;
  typecheck/build and isolated browser smoke passed.
- context: [Mosca bench contract](docs/MOSCA-BENCH.md). Integrated on `main`;
  no Pi deployment. Refresh the native view for the finer preview lines.

### Module browsers and presets native acceptance — opened 2026-09-10, owner: ian

- refinement: persistent SVG cache, larger selected preview, generator/effect
  category chips, personal ratings, usage/recency sort and Enter-to-box tags.
  Usage records successful tool actions; reorder/removal/preview do not count.
  Activated after finding an idle orphaned backend while the app was closed.
  Recovery: `before-browser-activation-20260910-040525-31f4a4`. The normal app
  launcher now owns the backend, auto-connect was disabled, and the drawing
  was restored. Live category filters passed without changing project state.
  CLAUDE.md records the deployment/ownership check. Verification: 1538 passed,
  1 skipped, one existing Starlette warning; typecheck/build passed. Both
  browsers inspected with loaded identifiers at 1024×768 (generators also at
  1440×900). Native interaction remains for Ian.
- done: separate generator/effect browsers with fixed identifiers, search,
  personal stars/tags and named starting-settings presets. Presets have no
  previews. Browser Use only prepares controls; existing-layer Apply is one
  undo checkpoint. All editable benches load drafts; Watch remains read-only.
- contract: presets retain seeds/settings, omit source images and captured
  interaction state, and preserve compatible current inputs when loaded.
  Magnetic arrangement corners and Second Reading histories reset. Module
  identifiers render actual examples in isolated bounded workers.
- verified: 27 focused module/browser/bench tests and all 52 registered
  identifiers; typecheck and build passed. Full hardware-free suite: 1517 passed,
  1 skipped, one existing Starlette deprecation warning.
- next: check the reopened native app: category
  chips, ratings, usage sorting, tag boxes, stars and tool
  handoff, save/load/update/rename/delete presets, and original-layer undo.
  Judge the compact controls and identifiers in the native window.
- original deployment (before these refinements): backend updated with empty project preserved/restored in
  `before-module-library-20260910-030127-18912f`; simulator disconnected/idle.
  No page reload, push, Pi deployment or hardware operation.
- deferred: live comparisons, preset thumbnails, effect chains, source-image
  bundles, sync and command launcher. See docs/MODULE-LIBRARY.md and ROADMAP.md.

### Asset gallery native acceptance — opened 2026-09-10, owner: ian

- done: local library of frozen line geometry, layer/all-bench save actions,
  contact-sheet browser with search/filters/metadata, independent centered
  insertion, portable project snapshots and precise SVG coordinate storage.
  Tag inputs now create removable boxes on Enter, with Most used suggestions.
  Derived Line-based / Shape-based / Mixed metadata and filtering cover old
  assets too. Preview on canvas provides a temporary original-size centered
  overlay, opacity/hide controls and a compact panel. No preview undo entry.
- verified: full suite 1,489 passed, one intentional lifecycle skip and one
  existing Starlette warning; final stroke-padding correction passed all 18
  focused gallery tests. Typecheck/build passed. Browser checks include
  nested dialogs, stale replies, failed saves, safe insertion refresh retry,
  deletion, complete preview containment, Enter/comma/draft tag handling,
  suggestions, the actionable older-backend 405 message, geometry filtering,
  transient overlay cleanup, opacity/hide/show, matching insertion placement,
  late/failed previews and tiny-asset stroke containment.
- next: reload and check geometry filters and Preview on canvas comparison;
  save a drawing from a bench and a treated layer,
  tag/search it, and insert into another project. Judge thumbnail readability,
  save/recall feel and original-size placement in the native window.
- deployment: replaced the detached pre-gallery backend and verified live
  prepare HTTP 200. Restored the empty untitled project from recovery
  `before-gallery-reload-20260910-005643-00dcc8`. The service is detached from
  its helper, with hardware auto-connect disabled to retain simulator state.
  Updated again for geometry/preview endpoints, preserving the empty project
  in `before-gallery-overlay-20260910-011636-831727`. No page reload, push,
  Pi deployment or hardware operation was made.
- contract: docs/ASSET-GALLERY.md. Folders, sync, recipes, multi-layer capture
  and bulk management are deferred in ROADMAP.md.

### Animation families and drawing tools acceptance — updated 2026-09-09, owner: ian

- done: persisted master/keyframe ownership, inseparable ordering/copying,
  safe child deletion, distinct master Delete and Un-animate, master occlusion;
  Pen/Shape auto-Select with Repeat, Enter commit and Escape cancel/exit.
- verified: full suite 1,455 passed, one intentional native lifecycle skip;
  typecheck/build and 28 final focused checks passed. Coverage includes dock/tool flows,
  ownership save/load, undo and animated masking.
- next: restart the app, then check deleting A/B/C, dragging collapsed families,
  occlusion controls and one-shot/repeated Pen/Shape drawing in the native UI.
- deployment: local changes only; no app/backend restart, push or Pi deployment.
  Use matching builds for project interchange: old builds do not enforce ownership.
- deferred: nested layer groups with shared transforms/visibility and unchanged
  layer occlusion; agreed direction is recorded in ROADMAP.md.
- contract: ARCHITECTURE.md, “Owned animation families”.

### Ribbon gentle curves acceptance — updated 2026-09-09, owner: ian

- follow-up: Pen and Shape Pen defaults are now 0.05 mm; curve controls explain
  lower=smoother. Final full suite: 1,428 passed, one lifecycle skip; typecheck
  and rebuilt browser checks passed. Backend defaults were
  verified after reload. Explicit stored tolerances remain unchanged.
- done: interpolate the offset-direction field across gentle source segments;
  original spine, crest profiles and point budget stay intact. Sharp corners
  and the hidden fractured trial retain their treatment.
- verified: 1,428 passed, one lifecycle skip; backend reloaded with the current
  empty project preserved. Native appearance remains unverified.
- evidence: docs/reviews/ribbon-curve-sampling-2026-09-09/README.md and comparison.png.
- next: check the pictured choppy region in the original drawing. The isolated
  two-anchor Bézier reproduction improves; the exact screenshot source was not
  available in the open project. Coarse input may still show its own facets.

### Heavy drawing updates acceptance — updated 2026-09-09, owner: ian

- done: new edits restart elapsed timing, coalesce pending layer patches and
  suppress stale drawing/plan/sheet responses. Deletion cancels queued edits
  and signals active read-only rendering before waiting for the session lock.
- limit: activity is indeterminate, and cancellation waits for any current
  native geometry/optimization call to return. Source regeneration commits
  and plotting/export remain atomic. True percentage progress is deferred.
- deployment: backend reloaded with the three-layer animation restored; live
  render exceeded the 30-second verification timeout. Refresh the window.
- next: check heavy Ribbon edits and mid-render deletion in the native app;
  geometry fixtures and browser/concurrent API checks are provisional evidence.
- evidence: docs/reviews/render-cancellation-2026-09-09/README.md.

### Magnetic field corners acceptance — updated 2026-09-09, owner: ian

- done: Ian accepted the first bench and requested this extension on main.
  Four saved A/B/C/D arrangements blend with X/Y sliders (position, rotation,
  strength); indexed objects, frame and canonical sizes are preserved.
  Scatter strength ranges and scatter-only locks are saved with the recipe.
  Optional pole spacing removes whole crowded routes; default zero preserves
  the previous treatment. Keep/Resume retains corners and editor settings.
- verified: 1,387 passed, one intentional native-app lifecycle skip, one
  existing Starlette warning. Typecheck and isolated unbundled smoke passed.
  Final count-display correction covered by a rebuilt magnetic browser run.
- next: Refresh the app window for native review. The backend was subsequently
  reloaded during the Ribbon/curve follow-ups; no hardware action. Check storing and
  recalling four corners, XY gesture feel, locks and paper lift economy.
- limits: Field routes regenerate during a blend, so path counts can change.
  Pole spacing is sampled near-pole thinning, not global clearance; large
  values can lose long sweeps. Body fitting may temporarily reduce dimensions
  in a small frame, without changing their stored canonical size.
- context: docs/reviews/magnetic-corners-2026-09-09/README.md and
  docs/reviews/magnetic-bench-2026-09-09/README.md. Original study is preserved.

### Mac visual and icon acceptance — updated 2026-09-08, owner: ian

- done: Whole-app precision and all five cosmetic sheen touches are installed;
  Ian approved the preview direction. The selected geometric scaffold appears
  in both the web favicon/touch icon and the separate Mac application icon.
  The app was opened on request; the live server serves the selected favicon.
  Working benches remain Venation, Homeostat and Second Reading only.
- next: Check native Mac appearance/input feel and the displayed app icon.
  The Pi never runs the UI and is excluded from visual acceptance.
- blockers: none for implementation; native appearance is not yet confirmed.
- context: docs/plans/ui-precision-IMPLEMENTATION.md,
  docs/reviews/ui-precision-2026-09-08/report.html and
  docs/reviews/ui-sheen-2026-09-08/index.html. Both reports retain their original
  fixtures. Final suite: 1,289 passed, one lifecycle skip because the app is open;
  typecheck and isolated source smoke passed. No push or hardware action.
  Durable recovery and future bench
  services remain separately deferred.

### Interactive drawing machine: Second Reading — updated 2026-09-06, owner: ian

- done: First recovered from prior tool output; all 30 original geometry/decision
  fixtures match with historical replay enabled. Responsive is now the default;
  thick reinforcement stacks are removed from ordinary readings. Shape and
  Relation experiments preserve baseline choices while varying geometry and
  optional wider relationships. Attention/Departure/Scale are experimental.
- boundaries: Clip, Turn inside, Overshoot + fit element. Boundary is a new-drawing
  choice; capture frame stays fixed, raw events replay exactly, one whole-element
  affine produces the kept document, and source frame placement fits the bed in
  portrait and landscape. Layers can still be manually moved/scaled afterwards.
- review: bounded Sol neutral populations + calibration variants + sequences;
  lead kept the small original cusp and removed repeated sampling-dependent
  hooks. Terra prepared an iteration sheet from actual recorded bench exchanges.
- latest user fixes: visible smoothing with live preview, Randomize seed, persistent
  pending new-drawing fields, explicit active boundary and nominal sheet outline.
  Turn inside now reflects inward with a rounded turn. Agent protocol in AGENTS.md.
- judgement: First remains available for response-policy comparison. Relations has some useful openings, not
  demonstrated overall superiority. Containment can press runs against edges;
  whole-fit keeps proportions but a broad excursion may diminish an older knot.
- next: alternate at the bench and compare the offers, including ignored inputs.
  No paper test yet. Start with `docs/reviews/second-reading-0906-lead.md` and the
  final iteration/alternating sheets. No hardware or running user app touched.
- verification: 1,262 passed, 1 skipped; build/typecheck and independent final Resume/placement browser check passed.
- context: `docs/plans/second-reading-next-session.md` retains the agreed brief;
  `docs/plans/second-reading.md` records current contracts. Old unversioned recipes
  are historical evidence; explicit `reading` now selects the retained engine.

### Bench + paper: the homeostat (A2) — opened 2026-09-04, owner: ian

- done: pass 4's **A2** shipped and pushed — `sources/homeostat.py` +
  `sources/_homeostasis.py`. A pen whose handwriting is rerolled blindly when
  an essential variable leaves its viable range; four variables (crowding,
  coverage, tangle, and **surprise** — the pen's own prediction error about its
  own next turn, so becoming predictable is itself a crisis); **ultrastability**
  (`escalation`: a reroll that FAILED widens the space the next hand is drawn
  from, a viable passage narrows it — the drawing gets an arc); and 1-6
  **coupled units** sharing one occupancy grid with no concept of each other,
  which also closes **A4 (the seam)**. Suite 1121 -> 1182. Ian ran the bench on
  2026-09-04 and kept four highlights (`shots/homeostat-bench-0904/`).
- next:
  - **Plot one.** Still nothing from pass 4 has touched paper — not the
    homeostat, not venation, not the cymatic fill. The homeostat's output is a
    single continuous stroke, which should plot unusually cleanly.
  - Try `measure = surprise` (band ~0.30 +- 0.20) against the default
    `crowding` on the same seed — that is the change that alters what the
    drawing is ABOUT, and it wants an eye, not a test.
  - Turn on `escalation` 0.4 with `variety` STARTING low (~0.35) and watch the
    variety trace in the bench. From 0.8 there is nowhere to escalate to.
  - Two or three `pens` is the sweet spot; four and six fill the sheet (that is
    Ashby's own result, see the ledger). Duplicate the layer at one seed, set
    `unit` 0/1/2 and give each a pen to plot the ensemble in colour.
- blockers: none — shipped, green and pushed; this is eyes, hands and paper.
- context: `docs/plans/homeostat.md` (design), `-IMPLEMENTATION.md` (plan),
  `-RESULTS.md` (what the design got wrong, what a review caught, and the
  ensemble finding), `shots/homeostat-bench-0904/README.md` (what Ian's own
  runs showed that the renders did not), `shots/homeostat-coupled-pens.png`,
  `shots/homeostat-surprise-arc.png`. The six criticisms of this module —
  where the ceiling actually is — are section 6 of `docs/BRIEF-new-generator.md`.

### Watch/scrub/rehearse/plot: time as a param (A1) — opened 2026-08-21, updated 2026-09-04, owner: ian

**2026-09-04:** the substrate is no longer unseen — Ian drove the bench for the
homeostat and it held up (play, scrub, tune, create at the step on screen). The
A1.5 question is still formally open, but nothing about the session argued for
direct manipulation over a recorded score. **Venation itself is still unwatched
and unplotted**, which is what the rest of this entry is about.

- done: generators can declare a time axis; `ProcessModule` yields step-by-step
  process output; a trajectory cache runs a process once so scrubbing is a
  free prefix slice; `venation` (space-colonisation growth) is the first real
  process generator; a popup plays and scrubs any layer with a time axis;
  Rehearse stamps several moments of one process onto the sheet in one undo
  step, at nearly no extra cost because the trajectory cache shares across
  moments. Suite 1080 → 1115, verified only through pytest/simulator —
  nothing here has touched paper, and nobody has watched it on a real screen
  yet either. `docs/plans/time-as-a-param-RESULTS.md` has the full ledger.
- next:
  - **The question this whole round exists to make answerable: now that
    there is something to watch, does poking a running process want to be
    direct manipulation, or a recorded score?** The design deliberately
    deferred interaction (A1.5) because it is the single most likely thing
    here to force a redesign, and it cannot be settled from a desk — it
    wants a hand actually on the scrub slider while venation is growing.
  - Watch a venation layer play in the popup. It requests one step every
    40ms, but each request is a full HTTP round trip — check by eye whether
    it holds anywhere near that rate, or reads as choppy.
  - Scrub it by hand — does landing on an arbitrary step ever look "wrong"
    (a half-grown branch, a stalled tip) in a way that argues for smarter
    snapping.
  - Rehearse one — does a pencil-then-ink pass on a growth process actually
    read as rehearsal, or does the nesting need something like fading pen
    weight per moment to sell it.
  - **Plot one.** Nodal-free continuous growth lines should plot unusually
    cleanly — no crossing hatch, no fill boundary, just branching strokes —
    and that claim has never met a pen.
- blockers: none — it's shipped and green, this is eyes/hands/paper only, and
  the A1.5 question above is the input the next round (A2, the homeostat)
  needs before it can be designed.
- context: `docs/plans/time-as-a-param.md` (design, with the interaction
  decision and its reversal path spelled out), `docs/plans/time-as-a-param-
  RESULTS.md` (what shipped and what the design got wrong), `axibridge/
  sources/venation.py`, `axibridge/process.py`, `axibridge/trajectory.py`,
  `axibridge/static/js/process.js`. ROADMAP's A2 (homeostat) is the item most
  directly waiting on this answer.

### Eye-check: eigenfunction (cymatic) fill — opened 2026-08-21, updated 2026-08-21, owner: ian

- done: new effect **Eigenfunction fill (cymatics)** — every closed+filled
  path in a layer becomes a vibrating membrane and gets filled with its own
  nodal lines, so the pattern is produced by the boundary rather than laid
  over it. Mode changes density *and* character on one scrub; Mix sweeps the
  family of figures a symmetric shape shows at one frequency (a square: the
  straight line at 0, the two diagonals at ±1); an image can weigh the
  membrane so lines bunch where it is dark. **Second round the same day,
  after Ian saw the first output and called it boring — correctly**: it drew
  only the nodal set, which Courant's theorem caps at ~n curves, so it was a
  partition of the shape rather than a fill (2 strokes on his shape). It now
  traces a whole family of level sets (`levels`, `level_bias`), can contour
  stillness instead of displacement (`field=sand`), and can ring across a
  band of modes (`spread`). Suite 1049 → 1075, all analytic
  (rectangle spectrum in closed form, Courant's nodal-domain bound) rather
  than golden files. Verified end to end through the real API — PATCH, resolve,
  stats, undo — and rendered to PNG contact sheets, but never on paper and
  never in the actual browser UI.
- next:
  - Look at the defaults first — Mode 6, 9 levels, bias 0.6. Then **drag
    Level bias from 0 to 1** on a mid mode: 0 shades every lobe alike, 1
    piles the contours onto the nodal figure. That is the tonal control and
    the one most likely to be tuned wrong.
  - **`field = sand`** is the other look worth an early opinion — it is the
    physically honest one (ink where the surface is still) and much denser.
  - Add a filled `polygon` layer, stack the effect, and **drag Mode**. The
    first drag step pays for the eigensolve (~80 ms on a 120 mm pentagon),
    every step after is ~10 ms from the cached basis. If that ever feels slow,
    the honest fix is a coarser Detail, not a smaller cache.
  - Set the polygon to 4 sides and **sweep Mix from −1 to +1** — that is the
    detail the whole item was for, and it is the one thing a test can only
    check is *different*, not whether it is *right*.
  - Push Mode past ~60 on an irregular shape (a `shape` layer, or text_fill
    glyphs) for the tangled Berry regime, then plot one. Nodal lines are
    smooth and non-crossing, so it should be an unusually clean plot — that
    claim has never met a pen.
  - Try it on `text_fill` glyphs: each letter is its own membrane with its
    counters as real holes, which is the case with no precedent to compare to.
- blockers: none — it is shipped and green, this is eyes-and-ink only.
- context: `axibridge/effects/eigen_fill.py` (docstring states the physics
  honestly: clamped membrane, NOT a free Chladni plate),
  `axibridge/effects/_eigenmode.py` (solver, cache, degenerate-basis
  reasoning), `tests/test_eigen_fill.py`, `docs/IDEAS-pass4.md` §B2.

### Eye-check + paper: colour separation — opened 2026-08-17, owner: ian
- done: image generators can sample a colour plate instead of only luminance
  (CMYK / RGB / luma, with a black-generation knob), plus tonal-band
  separation, plus a ⌗ Separate row that turns one image into N ordinary
  generator layers with a pen each, in one undo step. A plate may carry its
  own generator, so cyan can be halftone dots and magenta squiggles. Suite
  990 → 1048 including three acceptance tests that drive the real UI end to
  end. An HSL mode (hue/saturation/lightness) landed the same day for fun.
  Separately: seed rolling now covers effects and every server-side creation
  path, which it never did before. Note the behaviour change that comes with
  it — two layers of the same generator, or the same effect stacked twice, no
  longer come out identical unless you pin the seed.
- next:
  - Work through **CHECKME.md's 2026-08-17 section** — the screen half first
    (black generation, effects on one plate, per-plate generators, tone
    bands), then paper.
  - **The paper half is the actual deliverable and no test reaches it**: does
    cyan-over-magenta give you a real third colour, does separating with
    `halftone` moiré badly (four dot grids at one angle — if it does, the
    roadmapped per-plate screen angles become worth building), and does the
    `slop` misregistration read as charm or as a mistake.
  - Two decisions are yours once you have seen ink: whether the subtract GCR
    form lays the right amount of ink (the divide form is the textbook
    alternative and roughly doubles it), and whether `tone_rescale` should
    default on. Both are one-line changes documented with their alternatives.
- blockers: none.
- context: `docs/plans/channel-separation.md` is the design doc — it carries a
  decision table of every judgment call, its alternative, and the exact change
  that reverses it. `axibridge/channels.py`'s docstring has the polarity
  contract everything rests on. ROADMAP's colour-separation follow-ons (spot
  colour, HSV/Lab, the N-pen solve, screen angles) say what was deliberately
  left for later.

### Eye-check: text_fill + two orientation fixes — opened 2026-08-13, owner: ian
- done: new "Text (filled)" source (real font outlines, closed/holed shapes,
  system-font discovery, drag-in upload) plus two bug fixes found and closed
  in the same session — a layer left un-rotated after toggling the view
  (affects every `orientation="geometry"` source, not just text_fill), and
  grid-sheet frame order ignoring portrait. Everything verified via
  Playwright against the real UI and the full suite (990 passed), but per
  standing rule that's provisional until you've clicked through it yourself.
- next:
  - Try the actual fonts you care about — a real system font (Helvetica/
    Arial/Times New Roman if installed), the bundled Recursive variable
    font's four sliders, and drag a `.ttf` file onto the canvas.
  - Toggle portrait/landscape on a text/text_fill layer created in the
    *other* view and confirm it reads right, then check a grid-sheet bake
    (any cols×rows) in portrait for natural reading order.
  - Nothing here has touched paper — this is screen/geometry-level only.
- blockers: none.
- context: `axibridge/sources/text_fill.py` + `_fontglyph.py` module
  docstrings carry the font reasoning; `session.py`'s `set_view` and
  `_grid_place` docstrings carry the orientation-fix derivation; STATUS.md's
  top entry has the commit-by-commit summary.

### Bench + hardware check: E-batch, timeline v2, staging/plot rework — opened 2026-08-11, owner: ian
- done: ~15 commits, suite 843 → 947, all simulator/headless-verified only —
  nothing in this round has had Ian's eyes or real hardware on it yet.
- next:
  - **Bench eye-check** everything in CHECKME.md's new 2026-08-11 section
    (chains, the bottom timeline bar, trays, sheet crop modes, the render
    popup, the E1-E6 fixes) — delete that section once cleared.
  - **Hardware pass on the multi-pen swap queue**: run one real multi-pen
    sheet, confirm "swap to pen, then ▶ continue" holds pen state correctly
    mid-job and that Stop actually clears the queue rather than leaving it
    primed. Nothing about this has touched a real AxiDraw yet.
  - **One bench look at whether held-queue-survives-view-change is right** —
    the plot-flow ruling made it deliberate, not an oversight, but it's
    exactly the kind of call that wants a real "did that surprise me" check.
- blockers: none.
- context: `docs/plans/timeline-v2.md`'s plot-flow ruling section for why the
  queue behaves this way; `axibridge/static/js/plot.js` for the queue itself;
  CHECKME.md for the full eye-check list.

### Eye-check: Fast marching topo — opened 2026-08-10, owner: ian
- done: `fast_marching_topo` ships as a native image-driven generator: seeded
  Eikonal/Fast Marching travel time, compiled marching-squares iso-lines,
  shared image tone/frame/rotation controls, mm smoothing, 0.25×..2×
  resolution and transparent-PNG clipping. Default 800px generation measured
  1.3s on Mac; eleven focused tests plus the full suite are green (800).
- next: try one real tonal portrait and one transparent PNG in the app. Check
  whether 200 contours / speed offset 0.1 are useful defaults, whether moving
  the seed reads as an intentional compositional control, and whether alpha
  clipping leaves objectionable short pen strokes at the silhouette. Put one
  result on paper only if the screen result earns it; plot-pass simplify is
  available if the default ~128k-point output is too literal.
- blockers: none.
- context: `axibridge/sources/fast_marching_topo.py` is params/plumbing;
  `_fast_marching.py` is the solver/tracer; `tests/test_fast_marching_topo.py`
  pins the contract. ROADMAP keeps the older direct N-brightness-threshold
  contours idea open because it is a different field, not an unfinished part
  of this generator.

### Eye-check: taller bed, finer sliders, Smoothen — opened 2026-08-08, owner: ian
- done: three unrelated asks, all committed to main (`d74f357`), suite 743.
  (1) ~20px of dead height above the canvas reclaimed by tightening the header
  band and the paddings around the tool row — `#canvas-wrap` top 93 -> 75,
  measured in both shell modes; no markup changed. (2) Shift fine-tune resolves
  below the coarse step at last: `forms.js` now derives a `fine` quantum
  (`step / 10`, 1 for integers) and quantizes to *that*, so a span > 20 field
  commits tenths instead of whole millimetres and shift+arrow finally differs
  from a plain arrow. Placement's four hand-written boxes got the same by hand.
  (3) `effects/smoothen.py`, Catmull-Rom — interpolating, so it passes through
  the points it was given; `relax` is the averaging behaviour, opt-in.
- next: Ian looks at the **2026-08-08 section of `CHECKME.md`**. The three
  questions only he can answer: is the tighter header still comfortable to
  grab and drag the window by; are the 10x slower number-box arrows an
  irritation (that is the one trade the finer quantum cost); and does Smoothen
  at `resolution` 0.5mm cost too much plot time on a real sheet. Smoothen also
  wants one filled shape under an occluder, on paper.
- blockers: none.
- context: `axibridge/effects/smoothen.py`'s module docstring carries the full
  reasoning for interpolating over averaging. The fine-quantum change is the
  comment block at `forms.js`'s `const fine = ...`. Two fine-tune gaps were
  left on purpose and are NOT oversights: canvas guide drags still snap to
  whole mm (`canvas.js`) and transform/pen-anchor handles have no fine
  modifier at all — direct manipulation is a different problem from slider
  resolution. The bigger space win (hoisting the tool row into the header
  band, ~50px) was offered and declined this round; it is still there.

### Layers panel + eye-check of the finished Slice 4 — opened 2026-08-07, owner: ian
- done: **Slice 4 of `docs/plans/ui-redesign.md` is complete, a through g.**
  Toolbar is one fixed row of tools; View and Machine menus hold what left it;
  machine state + Pause/Resume/Stop live in the always-visible status line;
  Plot tab 10 panels -> 5 (the machine ones went to Settings); plot targets
  accept `pen:<id>`; layer list drags to reorder, renames in place, and the
  occlusion channels are two segmented groups. The app shell's macOS menu is
  DERIVED from `#menubar`'s markup (`axibridge/menu_spec.py`), merged into
  pywebview's own Edit/View, showing checkmarks and greying what it cannot do.
  Suite 727, 26 acceptance tests.
- next: **Ian eye-checks. `CHECKME.md` at the repo root is the list**, grouped
  by how likely each thing is to be wrong (shell-only paths first — those are
  verified only against fakes and need a full relaunch). Delete it when done.
  `docs/plans/layers-panel.md` is BUILT: the layer list is now a persistent
  collapsible/resizable dock at the foot of the sidebar, on all four tabs, one
  list in the DOM, `＋ empty layer` left in Compose. Its third slice was
  dropped on the measurement rather than built — reorder+resolve is 0.2-2.1 ms
  across everything up to 100 layers / 72k points, so a progress indicator
  would have been decoration. The caveat is written into the plan: I could not
  reconstruct the 430 ms occluder-over-hatch case at a representative size, so
  that is "could not construct a slow reorder", not "none exists".
- blockers: none. Two decisions are flagged inside the plan for when there is
  something to look at (does the box scroll or grow; should the plot target
  follow the selection — probably not, plotting the wrong layer costs paper).
- context: `docs/plans/layers-panel.md` (the plan, with Ian's words verbatim).
  **Ian has NOT eye-checked the 4c-4g round** — the Machine menu's greying is
  verified only against real AppKit objects and a faked bridge, and the status
  strip only against the simulator. When anything shell-only misbehaves read
  `~/Library/Logs/axibridge-shell.log` FIRST, and route any new main-thread
  work through `axibridge_app.on_main()` — a block that returns a value kills
  the app. Editing `#menubar` in `index.html` now changes the macOS menu too.
  The jog question is ANSWERED (2026-08-08): out of the UI, endpoint kept.

### Bench eye-check: offset_fill (+ v2) + brush — opened 2026-07-27, updated 2026-08-09, owner: ian
- done: both modules built, merged and screen-verified only — `offset_fill`
  via rendered PNG sweeps across square/circle/donut/dumbbell/star/L/two-holes
  and a `round_center` 0→1 grid; `brush` via Playwright against the real UI
  (4 strokes, erase bite and repaint bulge both visible, no console errors).
  23 + 17 tests respectively.
- next: put ink on paper — (1) `offset_fill` spacing vs pen width, the one
  thing only real ink settles (does 2mm read as fill or as stripes at a 0.3mm
  pen?); (2) whether `medial_tail` slivers read as intentional or as noise;
  (3) `round_center` ~0.5 on a shape with real corners; (4) a brush mass with
  `offset_fill` stacked on it — the module docstring claims rings suit a
  painted mass better than hatching does, which is an aesthetic bet, not a
  tested fact.
  Added 2026-08-09: **`offset_fill_v2`** ships beside v1 (v1 untouched) and
  plots the same fill as ONE continuous spiral — 61 strokes becomes 1 on a
  120mm square at 1mm spacing. It needs the same ink test and two of its own:
  (5) does an unbroken spiral read better on paper than concentric rings, or
  does the seam show; (6) is `blend` 0.5 the right default — it trades seam
  visibility against how close consecutive turns run, and the bound is
  `(1 - blend) x spacing`. Ian called it "good enough for my use" on screen;
  none of it has been plotted.
- blockers: none.
- context: `axibridge/effects/offset_fill.py`, `offset_fill_v2.py` and
  `axibridge/sources/brush.py` module docstrings carry the full reasoning —
  v2's `_spiral` has the lockstep/drift argument, `_arcpoly.py` has the
  arc-engine one and why it is not the default. ROADMAP "Offset rings" and 0c.

### Bench eye-check of the 07-16→19 wave — opened 2026-07-19, owner: ian
- done: generator v2 (misremembered scribble masses + tone dial, glyphgram
  coherent-field + continuity), bench latch with coalesced undo, draw tool
  + response brushes all merged (main, suite 430); screen-level eye-checks
  passed via rendered PNGs and Playwright acceptance.
- next: plot on paper — (1) misremembered v2 on a real photo (tone ≈ 0.35,
  compare mass_style scribble vs blob), (2) glyphgram continuity 0.6 vs 1.0
  at pen width, (3) a response-brush stroke (watch dash density: ~174 lifts
  per stroke; a sparser dash variant is the queued tune), (4) velocity tube
  now ships WITHOUT centerline by default — confirm that reads right.
- blockers: none.
- context: docs/plans/draw-mode-RESULTS.md,
  docs/plans/response-brushes-RESULTS.md, ROADMAP 0a–0c.

### Bench eye-check of the URGENT round — opened 2026-07-13, owner: ian
- done: all 11 URGENT items merged to main (`16fc350`), suite 382,
  12/12 automated live checks passed.
- next: Ian verifies at the bench the four behavior changes machines can't
  judge: (1) image output now centers on the bed — does it feel right with
  stacks/regenerate? (2) image_threshold band select on a real photo,
  (3) portrait "Width (mm)" now means on-paper visual width, (4) the
  viewAxis fader fix — one fader's drag direction deliberately flipped in
  portrait (correct per the rotation math; revert candidate if it feels
  wrong: see the feat(view) commit).
- blockers: none.
- context: ROADMAP.md URGENT section (struck through, with notes);
  `tests/test_view_coherence.py` locks resolve view-independence.
