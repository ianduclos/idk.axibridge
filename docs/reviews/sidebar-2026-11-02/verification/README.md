# Activation verification — 2 November 2026

Full hardware-free command: `.venv/bin/python -m pytest -q`.

Result: **2,616 passed, two failed, three skipped**, 1107 NumPy deprecation
warnings, 2101.13 s. See [full-suite.log](full-suite.log).

1. `test_keyframe_sublayers_share_collapse_state_and_scroll_on_ab_switch`:
   expected collapse/scroll state assertions completed, but the browser error
   collector recorded an HTTP 409 `/api/compose/resolved` whose response body
   Chromium could not retrieve. Missing body prevents reliable attribution
   to render cancellation. [Isolated probe](keyframe-probe.log): 1 passed,
   14.26 s. No code/test change.
2. `test_knife_shift_snaps_the_cut_to_15_degrees`: measured 0.123505° versus
   a tolerance of 0.001° from a 15° multiple. [Isolated probe](knife-probe.log):
   1 passed, 5.93 s. No code/test change. Full-run cause remains unproven.

`npm run typecheck` and `git diff --check` passed. The normal launcher rebuilt
the frontend before starting its owned backend; native window/Fill controls
and live Fill/progress were smoke-checked. No hardware motion or paper test.
No product or test code changed during this review/planning work.

The full run was started by bounded Sol support. After that agent hit its
usage limit, the primary inspected the completed process/log directly and ran
the knife probe. No independent plan review was completed; the lead's plan
self-review is documented in the plan itself.

The project wrapup skill's full-suite gate is not green. New planning and
handoff documents remain uncommitted; the prior activation/review checkpoint
is 87f4a54. Resolve or explicitly override that gate before the next commit.
