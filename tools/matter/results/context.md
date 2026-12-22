# context — round 3 (Fable f4 + Opus o4, rivals)

## What the mechanisms do
Both generators have the same three parts: something drawn, something under the sheet that is **never drawn**, and a second
material whose habit gets into the first where the hidden thing is. Nothing is stacked.

**`context_gen.py`** — rows of one material, each copied from the row above. Over the hidden thing the copy goes a little
wrong, towards another material, and the wrong copy is what the next row copies. It may heal. Every row is one unbroken
line. `memory=0` is a plain takeover inside the body; higher memory lets the damage run down the sheet, away from its
cause. `leak=hand` keeps each row on its course and changes only its handwriting, with no shore.

**`context_quote_gen.py`** — the hidden body is cut into lengths and each is replaced by an actual piece of a donor
drawing, moved and never turned. The donor may only use a small vocabulary (`words`). The body is said over several
times (`passes`), so dense places get heavy; `shown` leaves part unsaid, `over` lets pieces trail on.

## The turns
1. Bare probes. Fable bent, weighted and stencilled one material by an undrawn other; Opus raced materials.
2. Fable's **comb** (a body redrawn in another's grain) had weight but only ever made fur. Opus answered with
   **quotation** and **takeover** (rows that change material inside a hidden body).
3. Takeover had a wall and wanted to be landscape. Fable's **swap** removed the wall: the line keeps its path, only its
   hand fades. Opus's **infection** then removed the wall *and* moved the line: the change stands below its cause.
4. Built together: infection, with swap inside it as `leak=hand`; quotation second, with comb's mass.

## Where we disagreed, and who gave way
- **Fable's seven-way skeleton** (one generator, seven kinds of leak): Opus called it a department store. Fable gave way.
- **Race, "pay, don't die"** (Fable: a stopped line should pile up, not vanish): Opus tried it; it did little in ink. Fable's idea, dropped.
- **o-14**: Opus still rates it; Fable sees a busy overlay with one good knot. Unresolved, left out of the finals.
- **Smooth donors in quotation** redrew the body. Fable wanted to force overrun; Opus overruled and replaced best-fit
  with a small vocabulary.
- **comb-c**: Opus never beat it as a single picture, and says so. 30a over swap-b: Fable conceded.

## Finals
- `o-23a` knitting becomes a mountain range over a machine nobody drew.
- `o-30a` knitting loosens into hanging cloth; no row where it stopped.
- `o-01` an undrawn ground known only by the cheapest ways across it.
- `f-q-comb-c` a thrown solid redrawn in another drawing's grain; it has a mouth.
- `f-q-stencil-c` scraps of script standing where a machine is.
- `f-r-swap-b` columns of script, the middle ones written by someone else.
- `f-r-wander-b` one line on an empty sheet, plain in places and frilled in others.
- `b-final-s503` a strip of someone else's writing let into the knitting.
- `b-final-s519` generator, hand only.
- `b-quote-s417` a body said in one slanting gesture, like rain on it.

## Best failure
`o-20d`: a black animal in a wire fence, made by wear pushing thousands of lines aside.

## Dropped, but someone may love
`o-14`, `o-11`, `o-24g`, `o-30h`, `f-r-swap-h` (black silt with three lakes), `f-p01-press`
(a machine made only of line weight), `f-q-stumble-a`, `f-q-comb-d`, `o-07`, `o-02`.

About 4 weak seeds in 24 for each generator; `context_gen` takes up to 22 s.
