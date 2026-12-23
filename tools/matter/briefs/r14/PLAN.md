# Round 14: agreed with Ian on 2026-12-23 ("sure go ahead"), not started

Ian asked to wrap up before it began. No helper was launched and no code written.

## The five parts
- **A. n12, built up** (`r13_open_f.py` `f5`/`s12`, `r13_open_pegs.py`). Ian: "great it kept up. wanna see if the curves can be smoother, remove the stray lines. also try building more, even see it go beyond the limits and crop. this is kinda wild". The curves are faceted: 13 % of the line is straight pieces over 1.2 mm at A2; `soften` rounds corners with 5 points each. The stray lines are the ones running to the sheet's edge.
- **B. c02's mixing.** Ian: "real pens wins. this one i liked the mixing most". New sheets where stacked transparent inks make the colour. Code `r12_lib.py` (`black`, `glow`, `crowd`), `r12_meet.py`. Layers pulled apart: `.local/matter/c02-layers.png` (shown to Ian, no answer yet).
- **C. Melting fields made for real pens.** Dashes and patches on purpose, no swelling lines. Ian preferred the uncorrected real-pen version of `between-f__f01` and `under3__seed-009` ("artifacts give it something it was missing"); the whole-line remake of `under__seed-005` was "not as good".
- **D. Early solids with layered fills.** Unanswered since round 1, `edge__a-solids-6b`: "these type of things, then some crazy layered fills would go so hard". Loved solids and fills: `results/catalogue.json`, classes A and C.
- **E. Second look.** About 20 refused sheets that change most through `real_pen.py`; the lead does this one.

## How
- Proposed: one Opus 5.6 helper each for A to D through `hc`, room to explore, no steering halfway; the lead does E, looks at every image and writes a read before Ian's. Not started, so it can still change.
- First build one shared save step (`r14_lib.py`) that refuses a sheet unless it is A2, uses only pens in `real_pen.REAL` and has no `v`, and that renders only through `real_pen.picture`. Same function for quick looks.
- Give helpers Ian's words only for the request they are answering, not Ian's taste in general.
- Read first: `SYNTHESIS.md` sections 3, 4, 6; `results/synthesis-review.md`; `briefs/r13/COMMON.md` as the model for a common brief.
- Transparent ink, light to dark. No lines to the edge that only the construction needs. "really good straight out of the box".

## Open with Ian
- 11 machine sheets of round 13 (b01 to b10 among them) have no note: skipped, or not loaded?
- "yeah you know what i think of these right?" on the dropped sheets was read as: the old marks stand.
- A test sheet with real pens would replace the assumed ink numbers. Offered, not asked for.
- Consecutive H2O film frames: asked once, no answer.
