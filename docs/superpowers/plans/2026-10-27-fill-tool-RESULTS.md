# Fill tool — results and decisions

Implemented on `codex/fill-tool` from `8d62de5`, after Ian accepted Pen v2 and Hand and authorized their local integration. Published to GitHub and subsequently merged into main via [PR #1](https://github.com/ianduclos/idk.axibridge/pull/1) as `87dd6a2` on 28 October, explicitly authorized by Ian. Verified and activated in the native app on 31 October. No plot or motion commands were issued during activation.

## Delivered behavior

Fill captures the enclosed face under the pointer from the existing resolved drawing, including effects, visibility, nested placement, occlusion and the current timeline time. The hover shows holes. Exact faces support a quick single click; repaired faces require a visible preview before confirmation. The result is a frozen ordinary Pen layer in paper coordinates, with editable anchors and no automatic fill effect.

The latest result has Detail refitting while Fill retains ownership. None, Hatch, Offset, Offset v2 and Cymatic use ordinary effect controls, including outline. Leaving the tool, selection changes, undo and unrelated edits end raw-boundary ownership. Drag union, subtraction and source-linked fills remain future work. [Usage and limits](../../FILL-TOOL.md).

## Verification status

The production fix `8186bce` passed its scoped re-review: an atomic optional expected revision protects newer edits, and per-client/disconnect cancellation stops obsolete searches. Independent original probes preserved external geometry and cancelled all abandoned searches; the following project read fell from 4.51 s to 0.041 s.

Focused checks: **145 server/regression tests**, **68 source/built Fill browser tests**, typecheck/build and diffcheck passed. Earlier drawing/Pen regression run: 147 passed. Isolated visual checks at 1440×900 and 1100×740 retained holes and Hatch; these are provisional software evidence.

**31 October final verification: 2,587 passed, three expected skips in 1408.54 s.** Typecheck, frontend build and diffcheck passed. Test corrections are committed as `d50eace`. The full run used ordinary pytest collection plus failure-only request/pointer tracing for the repaired-gap case; log `/tmp/axibridge-fill-final-20261031-r2.log`, diagnostic runner `/tmp/axibridge-fill-full-probe.py`. Existing 1,107 NumPy deprecation warnings and the Vite bundle-size advisory remain.

Before this completion, at `60c0942`, the full suite finished with **2,584 passed, three skipped, one failed in 1465.26 s**. The single Gesture Studies setup failure lost a 409 response body during navigation. `f9a7c58` removes redundant reload and a legacy broad error filter, observing existing live sync instead; its exact regression passed and all eight bench UI tests passed in 103.37 s. A fresh scoped review approved that test-only change.

The subsequent full run at `f9a7c58` reported `tests/test_gallery_ui.py::test_gallery_browses_filters_and_remembers_search` failing, then stalled near 33% and did not respond to normal SIGINT. At Ian's wrap-up request, only that owned test process tree (21 processes) was terminated; the run ended143 and did not produce a traceback. On 31 October, delaying Gallery's GET response by one second reproduced its immediate-card-count race; waiting for loaded cards turned that same probe green. The historical stall's cause remains unproven. The acceptance server's unread stdout pipe was replaced by a retained temporary log file as a preventive correction. No production change followed the clean final review.

The first 31 October full run stopped at 686 passes with a timeout in `test_quick_click_with_gap_requires_review_and_second_click[built]`. It then passed alone, in 20 repetitions, in all 68 source/built Fill cases and in the fresh full suite. Its cause remains unproven; do not describe it as fixed. A separate source-case diagnostic exposed the external-refit test checking undo before its asynchronous request completed. Waiting for `/api/undo` status200 corrected that assertion race; bounded Sol review found no defect in this test-only change.

The three skips in the completed run were the native spawn test because port2942 already had the real app backend, and two explicitly opt-in slow Gesture Studies control tests (`shape_atlas`, `ledger_straight`). Existing NumPy warnings and Vite size advisory remain.

## Harness corrections and handoff

The original Pen/Hand baseline had 2,444 passed, three skipped and two browser failures. One uncaptured HTTP409 had no retained body, so cancellation attribution is unproven; the other raced library-card readiness. The reviewed test-only correction ignores only exact `detail.code=render_cancelled` responses and retains malformed/read-failed/genuine conflicts and JavaScript errors.

The first Fill full run also exposed a lifecycle gap: a bare TestClient inherited a closed singleton event-bus loop from an earlier app lifespan. `60c0942` runs the real lifespan and detaches only its own closed loop. The reproduced ordering case passed63 checks; lifecycle-adjacent run passed59; scoped task review approved.

**Native activation completed 31 October**, after Ian closed the app and authorized implementation. The idle orphan backend was retired after confirming the saved three-layer `gest-3-incomplete` matched its backup. The normal launcher started shell PID78538 and owned backend PID78542 on2942, serving `index-BXmCiNp7.js` with all Fill API routes present. Native capture, Hatch and Cmd-Z were exercised on a temporary blank project. All test edits were undone, only its recovery discarded, and the saved project restored. Recipes, transforms, groups, pens, view, plot settings and staging match the pre-restart snapshot; saved source SVGs match the ZIP byte for byte. Save/load populates the generated layers' previously-null `source.file` cache references; this is the only payload normalization.

The native window was then inspected with the actual restored drawing, three original layer names and Fill controls visible. Pi SSH was reconnected without motion; its serial inventory currently has only ttyAMA ports and no USB plotter. Backup: `/var/folders/5m/fcghkvmx6zs4c2lmlgm4y3g00000gn/T/axibridge-fill-activation-79j5t9gw/`; saved project: `/Users/ianduclos/AxidrawProjects/gest-3-incomplete`. Ian's native/paper acceptance remains pending. The Pi receives print jobs only.

Native live-sync observation retained for the existing follow-up: after the native effect popup/undo sequence, external project restoration updated the header before the canvas/layer list. An ordinary pointer click released the pending update; the final window showed the restored drawing correctly. No mechanism was established or production fix attempted.

Ian explicitly requested wrap-up and GitHub publication, then authorized merging the published draft. PR #1 is merged into main; verification and activation are complete, with user/paper acceptance pending. Keep the feature worktree's ignored recovery ledger until its archival content is accounted for. The historical publication ruling below records the decision before that later merge authorization.

## Rulings made by the primary

Copied exhaustively from the execution ledger in decision order, including costs if wrong.

1. Add pure POST /api/geometry/face/fit accepting bounded raw rings and detail, returning subpaths via fit_face; Task 3 uses it for latest-result Detail refits — the agreed live-refit behavior must validate topology without re-reading changed page geometry — costs one small API endpoint and validation surface if wrong.

2. Use Sol 6.1 for bounded implementation and task reviews; retain primary integration and final acceptance. Whole-branch review uses the most capable reviewer per the execution skill — costs a broader review seat, keeps central architecture with primary.

3. fit_face validates topology and bounded boundary deviation, rather than requiring the fitted polygon to cover every point of the original — valid curve fits can move inward within tolerance; Task 2 checks clicked-point containment separately — costs a clear refusal for clicks closer to the boundary than the fit error, instead of globally rejecting curved fills.

4. exclude targets reachable within Gap along existing linework before nearest gap connector selection — avoid dense bent-line shortcuts as well as exact retraces while preserving true ring closure — costs bounded graph traversal and may refuse a gap on a shape whose whole existing route is shorter than Gap.

5. increase helper raw capacity to 20,000 segments, noded capacity to 50,000, with STRtree bbox candidate preflight capped at 250,000 pairs before native union — current real drawing exceeds initial cap; bounded intersection work is safer than raw count alone — costs explicit rejection of some drawings with heavily overlapping bboxes plus a spatial-index pass. Review before Task 3.

6. densify fill-boundary edges to at most0.5mm before shared fitting, preserve original vertices, cap expanded samples20k, retain existing topology and error checks — rounded square sparse fit bulged1.93mm between samples at Detail1 — costs additional bounded fitting work and possible sample-limit refusals; avoids changing legacy pen fitter behavior.

7. Gap0 single-click intent waits for/reuses the exact face preview and commits only if click point/options/revision/master_t/lifecycle stay current; Gap>0 retains already-visible-preview requirement — F1 one-click creation governs ordinary exact faces, while repaired faces need prior visible review per anti-goal — costs a short asynchronous create delay and an extra review click only for an unpreviewed repaired face.

8. add backwards-compatible expected_revision on ordinary regenerate, checked under existing Session lock, and use captured pre-fit revision from Fill — local state can lag SSE and checking after write cannot protect external edits — costs one optional API field/conflict path; omitted clients keep existing behavior.

9. use per-client fill-preview replacement scopes plus disconnect cancellation before Session lock acquisition; retain mutation cancellation and other-client/render isolation — aborting fetch alone leaves obsolete synchronous work queued — costs narrow async request coordination and cancellation bookkeeping; wrong isolation could cancel another reader, covered by targeted tests.

10. correct only Fill API test fixture to run actual app lifespan and clear its own closed loop reference after teardown; verify against preceding lifecycle tests before fresh full rerun — isolated tests never started lifespan, hiding cross-test state — costs real per-test startup/shutdown and test-only cleanup of singleton state; production contracts remain unchanged. This is bounded integrated-test repair, not another production final-review fix wave.

11. remove redundant navigation and legacy broad409errorfilter from the single GestureStudies test setup; observe the existing external-edit SSE row update before resuming — avoid destroying response evidence during a test unrelated to navigation while retaining strict errors and recipe assertions — costs dependence on the already-shipped live-sync contract; if wrong, setup wait fails visibly. Test-only bounded worker repair, production unchanged.

12. honor explicit wrapup/publication by pushing the reviewed branch as a draft with failed/incomplete verification prominent, rather than treating it as accepted — user requested publication to close the session; publishing a draft preserves the work without merging — costs a draft requiring follow-up diagnosis; final readiness is explicitly withheld.

## Known limits and deferred judgments

1. Conservative geometry budgets can refuse complicated drawings: 20,000 raw segments, 50,000 noded segments, 250,000 bounding-box candidate pairs before each union, two million gap comparisons, 20,000 ring vertices/expanded fitting samples and 2,000 output anchors. Refusal is explicit; boundaries are not silently simplified.
2. Gap repair closes eligible dangling endpoints by nearest bounded connections. Some dense or locally connected shapes remain open rather than risk shortcuts. Fitting preserves ring/hole topology and bounds boundary deviation; a click too close to a fitted boundary can be refused.
3. Raw rings are transient. Saved projects contain normal Pen geometry and ordinary effects; old fills remain editable with Pen but do not regain Fill Detail ownership.
4. Existing invalid-escape/NumPy warnings and the Vite chunk-size advisory remain unrelated maintenance. A historical TDZ browser failure lacks enough retained evidence to assign a cause; later serial runs passed.
5. Native interaction, artistic preference and physical plotting require Ian's check. The Pi only receives resolved plot jobs and needs no app deployment or checkout sync.
