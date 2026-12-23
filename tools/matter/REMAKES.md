# Remakes: loved sheets that cheat or do not fit

In order of worth **(my ordering: how strongly Ian loved it, times how much the real pen takes away)**.
The proofs are small tests, not finished sheets. They were rendered with `real_pen.py` into
`.local/matter/out/synthesis/remake/` by `synthesis_remakes.py`. None has touched paper. Finished remakes wait
for Ian's read.

Honest previews of every loved sheet as it stands: `.local/matter/out/synthesis/real/<key>.jpg`, and a close-up
beside the picture Ian judged: `.local/matter/out/synthesis/pair/<key>.jpg`.

## 1. `r12__c02-roads-open-the-slits` ("This is really amazing")

- **What was impossible.** The pale pink, grey and blue bands. They were three colours of thin line in the same
  slit, which the old picture averaged into a soft tint. Real ink stacks them: dark red-brown, and near black where
  three meet. Also 838 metres, 13,800 pen lifts, 7.7 hours, three quarters of the sheet inked.
- **If merely corrected.** It becomes a dark sheet with red-brown roads. The light inside the black is gone, and
  that light is the piece.
- **Way A, tested: lanes.** Each colour gets its own lane inside the slit, side by side with paper between, so
  colours mix in the eye and never on the paper. Slits meant to be open are never narrower than 0.6 mm. Black is
  one 0.7 mm felt tip, colours are 0.3 mm pens. Result: 387 metres, 2,661 lifts, 3.2 hours, at most 6 passes.
  The bands stay pale and separate. Proof: `remake/c02-lanes.jpg`, close-up `remake/c02-lanes-close.jpg`.
  What it loses: the colours are paler and a little more orange than the picture Ian loved, and the lanes can be
  seen from near.
- **Way B, not tested.** One colour per slit, changing from row to row. Simpler, coarser.
- **Way C, not tested.** Thick pens: a 3 mm black marker and 1 mm colours, rows 12 mm apart. Fewer, bolder rows.

## 2. `r11-layers__q03-read-through-slits` ("super nice. lets explore this more")

- **What was impossible.** Colour is drawn over the whole sheet and black on top: 3,875 metres, 27 hours, and a
  twentieth of the paper takes 38 passes or more. The slits are hairlines that ink spread would shut.
- **If merely corrected.** Nothing readable is left: a black sheet.
- **Way.** The same as 1A: draw colour only inside the slits. `r12_lib.glow` already does this, so 1A is the
  proof for both. Not rendered separately for q03.

## 3. The melting fields: `under__seed-003/005/006/012`, `under2__seed-008`, `under3__seed-001/009/012/014`, `between-f__f01`, `f04`

Eleven loves. "good shit. lets keep pushing the direction is great". Ian's own doubt, round 10: "how are you pulling
off the line thickness? remember this is for a pen plotter".

- **What was impossible.** Every line swells and thins. One pen cannot. Cut into one-width pieces, a sheet is
  11,000 to 46,000 short strokes and 4 to 9 hours. The soft fade to white becomes a spray of dashes, and wide parts
  become flat solid patches.
- **If merely corrected.** The middle still reads. The edges and every soft transition turn to noise.
- **Way A, tested: weight as whole lines.** One pen per colour, 0.3 mm. Weight becomes the number of lines side by
  side: one, two or three. Where the line was gone, the pen lifts. No piece is shorter than 6 mm.

  | Sheet | as it stands | whole lines |
  |---|---|---|
  | `under__seed-005` | 24,604 lifts, 5.1 h | 1,508 lifts, 2.5 h |
  | `under3__seed-009` | 12,764 lifts, 5.7 h | 1,656 lifts, 3.6 h |
  | `between-f__f01` | 11,051 lifts, 4.2 h | 1,214 lifts, 3.3 h |

  The moiré (the wavy bands) and the drawing inside survive well. Proofs: `remake/<sheet>-lanes.jpg`, with
  `-dashes.jpg` for the sheet as it stands.
  What it loses, plainly: the fade to white is now a hard stepped edge, and where the count changes from one line
  to two there is a visible border, like a stain with an outline. On `f01` and `seed-009` these borders make
  patches that were not in the picture. They need smoothing or need to be made part of the drawing.
- **Way B, tested: two or three pens per colour** (0.2, 0.4, 0.8 mm). Looks closest of all, but doubles or triples
  the pens: 6 for `seed-005`, 12 for `seed-009`. Proofs: `remake/<sheet>-pens.jpg`.
- **Way C, not tested.** Fade by spacing: keep one width and let neighbouring lines drift apart or end one by one.

## 4. The finest dense sheets: `between-d__d12-vertigo`, `d13`, `d03`, `d05`, `between-e__e06`, `r13-photo__n04`, `n05`

- **What is at risk.** Nothing is impossible here. They are plain one-width pens. But they sit on the edge: with a
  tight pen they hold and come out darker; with a soft felt tip a fifth to a third of the sheet closes to solid
  and the hidden drawing sinks.
- **Way.** Pick the pen first, measure its real line on the real paper, then set the spacing. Until then these are
  "works with changes". `between-e__e06` also needs its 19 pens cut to one width per colour (7 pens).
- Not tested beyond the two spreads in `synthesis_spread.py`.

## 5. `r13-marden__n03` and `n14`

"is this even possible with the plotter?" Yes for the look: both hold through the real pen. The cost is the
problem: 33,000 to 38,000 lifts, 6 to 7 hours, because the cover-up is made of short separate dashes.
**Way, not tested:** join the dashes into one line that turns back at each end.

## 6. `r13-oehlen-polke__n10-what-it-met` ("push further")

Two thirds of its marks are shorter than two pen widths. Square in the picture, round dots on paper. It still
reads, differently: softer, more like beads. **Way, not tested:** either accept the dots, or keep every mark at
least three pen widths long.

## 7. `r13-photo__n01-all-through-the-bolt`

Continuous 0.3 mm lines that crowd. Tight pen: holds, darker (0.35 to 0.43). Soft pen: the dark parts that were
already closed grow from 18 % to 29 % of the sheet. It needs a truly fine pen (0.2 to 0.3 mm), or the rows spread out.

## 8. Rounds 1 to 5 at A2

They hold, but they were drawn small. At A2 they grow by about 1.8. Either take fatter pens (a 0.3 mm line
becomes 0.5) and keep the look, or keep the pen and get an airier sheet. That is a choice per sheet, not a fault.

## Not remade

`r13-open__n10-thin-over-thick` (not loved, "has something to it") is drawn with opaque pens and a paper colour.
It would need a new idea built light to dark, as Ian said in the note.
