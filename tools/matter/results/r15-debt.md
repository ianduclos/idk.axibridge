# r15-debt: ink that is owed, and a sheet rebuilt from its own pieces

Code: `r15_debt_lib.py` (debt), `r15_debt_bits.py` (pieces), `r15_debt_a1.py` to `_a6.py`, `r15_debt_b1.py` to `_b8.py`, `r15_debt_keep_a.py` and `_keep_b.py` (which call saved which sheet). Nine sheets in `.local/matter/out/r15-debt/all/`; dropped tries are in `work/`.

## Probe a: debt
The mechanism is sigma-delta: debt grows with what is asked and shrinks with ink. The pen lands when it owes more than a set amount and lifts when that is paid, so least stroke and least lift come by themselves. Round ends count as ink. The demand is the same all over every sheet; there is no picture behind any of them.

1. **What if the only event is a place where the pen may not land?** Expected a hole with something dark beside it. Got more: the ink comes back as a solid flag behind the hole, and the dashes after it stay shifted to the edge, in steps. **a01-what-was-refused-is-paid-later** (first result, unchanged). Drawing every second row from the other end pays on both sides; softer, reads as shading (`work/a1b`), not kept.
2. **Three pens that owe one colour together?** Real vector error: one debt in three colour channels, each pen pays what its ink can. Expected an even brown with disturbances. It is never even: yellow, red and blue make irregular stripes from a constant demand. Where one pen is refused the others pay with the wrong ink. **a02-three-pens-owe-one-colour** (first result). Passing part of the debt to the next row only softened it (`work/a2b`).
3. **Until it fails, first try: a debt on the debt on the debt.** I expected third-order loops to run away. In five settings none did; it is even grey noise (`work/a3*`). Dead end as drawing.
4. **Until it fails, second try: interest.** Not in the original algorithm. Above a certain gap a row can never catch up: it goes solid, then back over itself, and where the debt passes a limit it stops for good (400 mm of ink here). The first slits looked like a letter; replaced by a wedge. The curve where rows stop catching up is nobody's design. **a03-with-interest**
5. **Length instead of ink, the pen never lifts?** Paid back as wider waves it looked like two cards with drop shadows (`work/a5`); paid later, like a vague shadow (`work/a5b`). Both dropped.
6. **All of it in one fall?** Rows run straight and owe; at a deadline each spends its whole debt, there and back. The deadlines are chosen by hand, the depth of each fall is not. This is an accumulator emptied at a deadline, no longer sigma-delta with a feedback decision. The rate was lowered from 1.1 to 1.0, because three falls had been cut to one length by the frame. **a04-paid-in-one-fall**

**Worth going deep on?** Yes, for rows with a memory: a small local refusal that has exact, far-reaching consequences. Not for tone.

## Probe b: lossy compression
1. **A piece is 40 mm of one line, moved and turned, never bent. How few different ones are enough?** Five, or one. The body survives, but as fur, changed everywhere, nothing calm (`work/b1-*`). Asked: can the ordinary stay whole?
2. **Replace only the exceptions.** Stretches within 3 mm (rms) of the most ordinary piece stay as one unbroken line; the rest, 28 %, become that piece. Calm bands, and hay wherever it folded. **b01-only-the-exceptions-were-replaced**
3. **Video: each line is the last drawn line, cut in blocks and moved only when it is wrong enough.** On a made-up field of rows, not a round 14 sheet. Square tiles as decoration (`work/b3`). Dropped.
4. **A piece is a window with all its lines.** Cells follow the body's folds (clusters of place, ink and direction); each is filled with the most similar cloth from at least 60 mm away. Expected a collage; the seams fall where a tailor would put them. The small paper triangles come from rounding the cells; I left them. **b02-nothing-is-at-home**
5. **Copies of copies.** Five times over, each copy cut anew. The body stands, the seams collect rubble from older seams. This is the sheet where the method breaks down. **b03-the-fifth-copy**
6. **Cloth from another sheet** (a02 on the body of `r14-built` a02). Works, and is the most decorative thing I made (`work/b6-debt`). Dropped.
7. **A chain of known bends, errors carried on, a red pen for the corrections.** Lively and unsteady everywhere, 2 % of the ink above 4 passes (`work/b7-*`). Dropped, though red corrections deserve a calmer source.
8. **Only what has already arrived may be used.** Left of a line the sheet is whole, right of it everything is told with windows from the left. The best rule of the probe: calm and displaced parts each have their reason. **b04-told-with-what-had-arrived** (four rings), **b05-the-same-inside-the-cloth** (full sheet). These two are siblings in method, not in look. The 2 mm strip of paper at the line was not planned.

**Worth going deep on?** Yes, with windows as pieces and the "already arrived" rule. Single stretches of line mostly give hair.

## At the end
- **Understand least:** a02. A constant demand gives stripes that never settle, and I can't say from the rule why red gets the wide ones.
- **Next:** the "arrived" rule on a sheet of debt; a refusal in a01 that is itself an earlier flag; b04 with the seams chosen so that lines meet.
- **Paper:** b01 is the risky one, 0.4 % of the ink above 4 passes, up to 9 in the hay. b05 covers 92 % of the sheet with dark ink: 6 hours, heavy paper, up to 7 passes in spots. b02 reaches 7 passes in a few points. The others stay at 4 or less.
- **Needs an exact machine:** a02, where three pens share the same rows. a03 goes back over its own rows, with the same pen.
- **Other caution:** at cell borders in b02 to b05 lines are cut within about 0.3 mm, so the seams are slightly toothed.
- Seen by eye: every kept sheet whole and in close-ups, in the preview only. Nothing has been on paper.
