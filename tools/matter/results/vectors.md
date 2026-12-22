# vectors

Two things came out: a cautious reading of Ian's eye, and a generator built from the one measure that held up.

## What his keeps share

I measured all 467 sheets with 30 descriptors (`vectors.py`) and compared his keeps with the rest of **their own thread**, so that liking tool more than wild doesn't count as evidence. After removing duplicates there are 30 keeps.

**Holds up: the line surprises itself, close up.** Reading a line a millimetre at a time and guessing its next turn from its recent habits, his keeps are harder to guess. On average they beat 68% of their own thread, and the lean is the same way in all five threads with several keeps. Shuffling the marks matches this about once in a hundred, even allowing for 30 tries. It survives leaving out the makers' finals, the solids, or differences in amount of ink.

**Probably: more kinds of line on one sheet.** Nearly the same measure seen from another side.

**Hints only:** finer pens, fewer loose ends, less plain straight line.

**Doubts.** Sheets he wrote *anything* about also score high, so this may be what stops his eye, not what wins it. `p1-wheel_boxes` is among the most predictable lines of all and he loves it. The solids' score is partly wobble from their edge tracer.

## Near-twins

- **tool-4 against fold's pages.** Both repeat. In fold, what returns is nearly the same; in tool-4 it returns changed (95th percentile against 42nd). Fold also uses far heavier pens.
- **Rope against wild.** My theory, and the lead's, was that rope's variety lives *inside* one line and wild's *between* lines. **It isn't in the numbers** (map 4). What differs is plainer: wild's lines are long, smooth and heavy, and keep their habits. rope-1 is surprising even at 15 mm; `r109` isn't.

## What does not show up

Symmetry, balance on the sheet, evenness, emptiness, one joined body or many, how gradually a line changes. Nothing here sees "clearly something, barely recognisable".

## The maps (`final/vectors-1` to `-5`)

1. Pen weight against self-surprise. Start here: wild's drops line the top.
2. What returns, and how changed it is.
3. The seven threads, each in order of surprise.
4. The theory that failed.
5. Twelve sheets with the surprise drawn in red.

## The generator: a line retold

`vectors_gen.py`. A line invents its own habits. Then it is told again and again to a listener who remembers. What the listener could have guessed is skipped, and the pen goes straight to the next thing. What it couldn't is told larger. Ink is limited, so each telling must be both surprising and brief. If a telling is too like the last, the teller loses patience and exaggerates.

It places tellings as rows, a page like writing, scattered, or on top of each other. Eleven parameters; about a hundredth of a second a sheet. I tried 442 seeds and extremes: no errors, nothing off the paper. `cut()` gives any existing drawing one telling.

**Turns.** A line that only avoids boredom (`a1`–`a8`) is mostly fidgeting: surprise alone is not interesting. Rows that borrow from their neighbours (`b`) became hills. Then I removed the predictable parts of round 1 drawings (`c`), and that was alive. Retelling is that, repeated.

## Finished

1. `run2-202`: a row of loops and spikes comes apart downwards.
2. `run2-210`: a staircase sign turns into a box, over a page.
3. `g-rows-lean-45`: rows narrow into a seam; one side has a more forgiving listener.
4. `run2-211`: one contraption told several times.
5. `run2-203`: long arms with a box at each end.
6. `run-112`: calm ground breaking into pleats.
7. `c2-cut-inherit`: tool-4 with its predictable parts removed.
8. `run2-212`: rows interrupted by one loud telling.

`vectors-run`: seeds 201–212, unpicked. 205 is thin, 208 is close to a spirograph, and 207 comes too close to handwriting.

**Best failure.** `f-rows-deep`: told sixty times, every line collapsed into the same trunk. The rows now unroll when they get too thin.

**Dropped, but someone might love:** `a1` (a garland of stars nobody asked for), `c3` (rope with its fuss removed), `c5` (only the surprises, like stains), `f-object-many-47`.

**Weak spots.** Some rows still look like terrain. Pages can stumble on a letter or digit. Images named `d`, `e`, `f` and `run-108` came from earlier code and may not redraw; their geometry is saved. About 60 small tuning previews of the generator were looked at and not logged.

## Proposed changes to VECTORS.md

- **New: a line that can't be guessed from its own last few millimetres.** For: 30 keeps, inside five threads. Against: wheel_boxes; `a1`–`a8`, which have plenty and are dull.
- **V5:** repetition works when what returns has *changed*. Exact return is where fold sits.
- **V3, open question on rope and wild:** mark the "one continuous thing" guess as tested and not supported.
- **Heavy lines:** a weak pull towards finer pens, mostly wild's doing.
- **Note for all:** 30 keeps from one afternoon. Treat every line as a guess.

## Next

Two lines that retell each other. A listener trained on Ian's own drawings, so what gets skipped is what *his* hand would have done. And ask him to mark ten very surprising sheets he passed over (`h-noose-2`, `s1-two_columns`): the cheapest way to prove this wrong.
