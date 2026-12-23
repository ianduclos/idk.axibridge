# Synthesis log (2026-12-23)

## What I added (nothing existing was changed, nothing committed)

- `tools/matter/real_pen.py`: the honest pen preview. Assumptions are named at its top.
- `tools/matter/synthesis_measure.py`: runs every marked sheet through it at A2. Not asked for; needed to get
  verdicts for 265 sheets the same way.
- `tools/matter/synthesis_spread.py`: the same sheets with a tight and a soft pen. Added after the lead asked how
  the answer moves with more spread.
- `tools/matter/synthesis_remakes.py`: the remake proofs.
- `tools/matter/SYNTHESIS.md`, `REMAKES.md`, `results/catalogue.json`, this log.
- Pictures and numbers in `.local/matter/out/synthesis/`: `real/` (whole sheets), `pair/` (old picture beside
  real pens, at the place they differ most), `remake/`, `measure.json`, `spread.json`.

## What I looked at

- Read: the brief (twice), PROCESS, VECTORS, IDEAS, the thirteen round reviews, the round 13 lead read, the Matter
  part of HANDOFF, `between.py`, `ink.py`, the head of `r13_machine_press.py`, `r12_lib.py`, `r12_meet.py`.
- All 1,129 notes, printed and read.
- Pictures: all 137 loved or kept, as contact sheets; rounds 4 to 13 loves also one by one, old picture beside
  the real-pen sheet with a close-up. About 130 refused or lukewarm sheets as contact sheets (rounds 1 to 3 in
  part, 5 to 12 no and meh, 50 of round 13's no, the goods of 5 to 13).

## What I skipped

- The makers' own logs (`results/<thread>.md`) and round captions (`roundN.json`). The verdicts do not rest on them.
- `docs/UUNATEK.md`, `round3-lead-notes.md`, `round4-lead-notes.md`.
- Rounds 1 to 3 loves were not viewed one by one through the real pen, only measured. Their numbers do not move.
- Not every refused sheet. Roughly a third.

## How verdicts were measured

Each sheet is fitted to A2 (594 x 420, 15 mm margin). Every width is snapped to a pen that exists. Lines that
change width are cut into one-width pieces. Then per pen: metres, lifts, hours (40 mm/s, 0.45 s a lift, 2 minutes a
pen change); how many passes each bit of paper takes; the share of strokes shorter than two pen widths; and the
tone of the real-pen sheet against the picture Ian judged, on 3 mm cells.

The verdict is a rule, in `catalogue.json`:

- **not as drawn**: a swelling line with more than 6,000 pieces; or more than a fifth of the ink over 4 passes;
  or `r12 c02` (set by eye: its colours stack).
- **works with changes**: darker than judged by more than 0.06; or a soft pen closes 10 % more of the sheet; or
  some paper takes over 20 passes or 3 % is over 4; or over 30 % dots; or over 5 hours.
- **works**: none of these.
- **not measured**: 22 loved sheets with no stroke file (13 round 1 finals, 9 picked seeds).

The thresholds are mine. They sort; they do not prove.

## What I am unsure of

1. **Everything about ink is assumed.** Spread, how fast overlaps darken, 4 passes as the paper's limit, the blot
   at a landing. No pen has been measured. One afternoon with the real pens on the real paper would replace most
   of this file's doubt. The first thing to measure is the real line width of each pen.
2. **Speed.** 40 mm/s is the old figure. The UUNA's acceleration is unknown, and short strokes are where it will
   be slow. Hours for sheets with many lifts are probably too low.
3. **Not modelled**: a pen running dry, skipping at speed, wet ink smearing under the next pen, paper cockling,
   colour order beyond "light first", register error between pens. Register matters most for kind D and for the
   lane remakes, where pens must land within about 0.2 mm of each other.
4. **`between-d__d12`** shows plaid bands in my preview. I believe they are a true beat between its two grids,
   since they stayed after I fixed a pixel problem in the preview, but I cannot rule out the screen.
5. **The code column.** For 115 of 287 entries I could name only the thread's files, not the one file. The
   stroke file beside each image holds the seed and parameters and is the better record.
6. **Class boundaries.** Seven kinds is my cut. `tool`, `almost`, `r13-photo` and others sit in two.
7. **The order in SYNTHESIS section 2 and in REMAKES** is my reading of Ian's notes, not Ian's ranking.
8. **The lane remakes** leave visible borders where the line count steps. Whether that is a flaw or a finish is
   Ian's call from the pictures.
9. The first full measure ran before I fixed false bands in the preview. It was re-run; the old numbers are kept
   as `measure-v1.json` and are not used.

## Advice taken

The lead pointed out that `r13-photo__n01` is crowding lines, not dashes, and that "A B C D hold" was too strong.
Both were right. The spread test is the answer: A and B do not move, C and D partly do.

## Corrections by the lead (2026-12-23)
- `r13-open__n12`: four pens, not one; its verdict changed from "works" to "works with changes", because the preview's own close-up shows gaps closing. The rule compares tone over 3 mm cells, so it can miss this in other sheets marked "works".
- All loves of kind E are from rounds 8 to 10. Pronouns for Ian are they/them. All 62 quotes were checked against the notes.
