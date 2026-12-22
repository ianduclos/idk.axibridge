# Matter, round 1: common brief (2026-12-22)

Read this whole file, then `tools/matter/ink.py`. Your prompt names your thread.

## What this is

Ian is an artist who makes line drawings with code (eventually for a pen
plotter; here only images matter). An earlier project learned the "hands" of
artists, rivers and dancers and composed them. It ended in excellent work and in
a habit: every line is a path with curvature, laid on blank paper. **Matter
starts over by changing what a line is made of.** It is a new, separate thing:
don't import or read the old code (`tools/gesture/`, `axibridge/`). Write small loose
Python scripts. No framework, no tests, no app work.

## What we are after

Ian's words: "uncharted territories and really interesting and strangely
intentful results". "Going outside the script is encouraged if your intuition
calls you somewhere."

So: a drawing that looks as if something in it knew what it was doing, though
nobody could say what. Potent abstraction. Associations can hover but never land.

Look at these two before you start, for their level, not their look (a line that
becomes a river, becomes a graph, then goes its own way; a void that some layers
respect and others cross, so you can't tell what is in front):
- `tools/gesture/results/oehlen_found-1-piece.jpg`
- `tools/gesture/results/ccolour-3-4507.jpg`

And this one for what we are leaving behind (good lines, one wire texture):
- `tools/gesture/results/integ16-1-population.jpg`

## What Ian's eye has said over sixteen rounds

- He keeps: long contiguous lines; parts that are aware of each other, subtly;
  cohesion with one perceptual trick in it; large differences of scale and
  character on one sheet; "failures" where the process shows its own
  behaviour; intricate wonky documents.
- He drops: hatching used as tone; stains; one signal mapped to line width; tidy
  demonstrations of a mechanism; chaos with no direction; near-empty sheets;
  sausage-shaped masses; the same layout with a different line in it.
- Optimising to a score collapsed everything into one style. Sample widely.
- You may break any of these if the picture earns it. Don't imitate the
  references, and don't illustrate your own concept: **the mechanism should be
  felt, not explained by the image.** If a viewer's first thought is "that is
  a rope simulation", it is not finished.

## How to work

1. **Probe** (roughly 12 to 20 cheap images). Make the mechanism real, not faked with
   noise: the strangeness must come from actual consequences. Try variations
   that differ in kind, not in parameter values.
2. **Look.** Open your images with the Read tool, one by one at full size, and
   write one honest line on each: what does the eye do? What is dead?
3. **Turn.** Drop what is dead and follow the most surprising thing you saw, even if it
   leaves this brief. Say so in your notes. Do this at least twice.
4. **Finish** 3 to 6 images: complete sheets with composition, not specimens. Vary
   format, scale, density and number of lines. Colour only if it is structural.
5. Show one unpicked run of consecutive seeds of your best process, so
   Ian sees its range.

Stop when the last few images stop teaching you something. Depth over count: about 60
images in total is plenty.

## Rules

- Interpreter: `.local/gesture/.venv/bin/python` from the repo root (numpy, scipy,
  shapely, numba, skimage, PIL, matplotlib). Install and download nothing.
- Your files only: `tools/matter/<thread>*.py`, `tools/matter/results/<thread>.md`,
  `.local/matter/out/<thread>/`. Never edit `ink.py` or another thread's files.
- **Every image goes through `ink.save`** so it is logged with its seed and
  geometry. Ian sees all of them, duds included. Never delete one.
- Everything is polylines a pen could draw. Solid black only as real line work.
  Text and letters: none that can be read.
- Deterministic from the seed.
- At most 2 processes at once (seven threads share 12 cores), none left running.
- No commits, no git writes, no agents, no plotting, no live app.

## Hand in

- Copy your finished images to `.local/matter/out/<thread>/final/` as
  `<thread>-1.jpg` … in your order of preference, plus `<thread>-run.jpg` (the
  unpicked run on one sheet).
- Call `ink.sheet("<thread>")` for the contact sheets.
- `tools/matter/results/<thread>.md`, under 500 words: what the mechanism really does; the
  turns you took and why; one line per finished image, naming its source image;
  the most interesting failure; what you would do next. Plain words.
- Last, write `.local/matter/out/<thread>/DONE` containing one sentence.
