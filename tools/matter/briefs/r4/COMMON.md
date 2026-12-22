# Matter, round 4: common brief (2026-12-22)

Read this, then `tools/matter/ink.py`, then your own question in this folder. Don't read `VECTORS.md`, the round
reviews, or the other helpers' questions.

## What this is
Ian is an artist who makes line drawings with code. Matter is open research into what a drawn line, and now a whole
drawn page, can be made of. The last round went wrong in a useful way: helpers were asked for finished generators, so they
settled early and printed hundreds of siblings. **This round is research.** Find out things nobody here knows yet, and
let the drawings be what the finding-out leaves behind. Many of the best images so far were never meant as pieces.

## The method
1. **Begin outside your own head.** Look at real things first: the material named in your question, papers, crafts, trades,
   manuals, odd corners of other fields. You may search and read the web. Look at scans with your own eyes (Read) and measure them.
   An idea you could have had without looking is probably the idea everyone has.
2. **One question at a time**, one whose answer you truly can't predict. Write down what you expect *before* you run it.
   Build the smallest code that could answer it. Look at the image at full size. Write what happened, above all where it
   differed from what you expected. The next question comes out of that difference, not out of a list.
3. **Follow the anomaly.** When something odd appears, drop the plan and go after it. If the results are what you
   expected twice in a row, you are illustrating, not researching: change the question, the source or the unit.
4. **A question gets three images at most.** Then a different question: a different kind of drawing, not another setting. Never a seed
   run, a parameter sweep or a sheet of variants. No generators this round; that comes later, from what Ian chooses.
5. **Save the first honest result**, before you improve it. Diagnostics, measurements, maps and failures are images too if they show something.
6. Go deep in between. Tokens are plentiful; Ian's attention is not. 15 to 25 images in all, each a different kind of thing.

## Two wishes that run through every question
- **Larger compositions.** Not one object in the middle, not a motif on an even ground, not a pattern to every edge. More going on, over more
  paper, with emptiness that is as deliberate as the ink, and a balance that is strange. Use any sheet size. Keep the pen at real
  size (about 0.3 to 0.5 mm), and pass `px=3200` for sheets over 500 mm.
- **Shapes and fills that belong to each other** without being forced: not a finished outline coloured in afterwards.

These are directions to discover something in, not boxes to tick. A small ugly test that teaches something is worth more than a big page that doesn't.

## Materials already made (use, break, or ignore)
`solids_gen.py` (cut plates seen as clean contour), `solids_sewn_gen.py` (sewn cloth hung and flattened to contour), `surface2_gen.py`
(rows with more line than room), `mechanism_gen.py` (parts and the room they need), `context_gen.py` (rows deforming over things not drawn),
`fill_silt_gen.py`, `fill_poured_gen.py`. Each has `generate(seed, **params) -> (strokes, size)`. If you use one, take it apart; don't just place its output.

Scans on this disk, in `.local/gesture/corpus/`: `matisse`, `hokusai`, `ingres`, `artists` (Noll, Cohen and others), `calligraphy`, `dance` (motion
capture), `earth` (rivers, insect trails, braids), `animal` (GPS tracks), `print`. What they are: `docs/research/gesture-corpus/`.
Take a source's behaviour, structure or logic, never a copy of its forms. Calligraphy may hold Qur'anic or devotional text: measure only, never draw from it.

## Rules
- Run from the repo root with `.local/gesture/.venv/bin/python` (numpy, scipy, shapely, numba, skimage, PIL, matplotlib).
- **Download and install nothing.** Reading web pages is fine. If a dataset or set of images would really open something, write it in your log under
  "Wanted" with name, source and size; Ian decides. Never put Ian's name, the project or any file from this disk into a search or a request.
- You may read anything in the repo, `tools/gesture/` included. You may only create: `tools/matter/r4_<you>_*.py`,
  `tools/matter/results/r4-<you>.md`, `.local/matter/out/r4-<you>/`. Never edit other files, `ink.py` included.
- **Images go through `ink.save("r4-<you>", name, strokes, ...)`**, names starting with the question number: `q03-short-name`. Put quick looks and
  crops for your own eyes in `.local/matter/out/r4-<you>/work/`. Never delete a saved image.
- Everything is polylines a pen could draw. No readable text or letters in any script. No faces or bodies on purpose.
- One heavy process at a time, at most two cores, none left running. Nothing longer than about two minutes without a reason.
- No git writes, no other agents, no plotting, no live app.

## The log: `tools/matter/results/r4-<you>.md`
Kept as you go, plain and short. For each question: what I looked at (with links) / the question / what I expected / image names / what happened / what it made me ask.
At the end: the three things you now know that nobody here knew; the image you understand least; what you would do with another day; Wanted.

## Halfway stop
After your first four or five questions (8 to 12 images), send the lead one short message with `hc send <lead>`: your most surprising finding and
where it pulls you. Then **end your turn and wait**. The lead looks at everything and answers, sometimes with a finding from another helper. Then go on.
When finished, send "DONE" with one sentence, end your turn and stay open. If blocked, say so.
