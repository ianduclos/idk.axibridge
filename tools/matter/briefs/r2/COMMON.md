# Matter, round 2: common brief (2026-12-22)

Read this whole file, then `tools/matter/ink.py`, `tools/matter/VECTORS.md` and
`tools/matter/results/round1-review.md`. Your prompt names your thread.

## What this is

Ian is an artist who makes line drawings with code. Matter is open visual research into
what a drawn line can be made of. Round 1 made 467 images in seven threads, and Ian wrote
notes on 79. He wants "uncharted territories and really interesting and strangely
intentful results", and he wants you to **experiment**: "going outside the script is
encouraged if your intuition calls you somewhere".

His notes lean towards things that are "clearly stuff but barely recognizable":
schematics, contraptions, luggage x-rays, not-quite-text. Then he added: "a bit narrow, it's
not a rule, just the vibe that caught me more". He also loves far more abstract work. So
VECTORS.md is there to know him better, **not a target**. A picture that pleases it and
surprises nobody is a failure. A picture that contradicts it and is alive is a find.

## What round 1 taught us

- Many of the images he loved were bare early probes that their makers dropped as "exercises".
  **A raw probe can be the result.** Don't dress things up. Don't compose for its own sake: a
  single strange object on a sheet, or one field edge to edge, is a full answer.
- What he dropped whole looked like tasteful abstract painting. Elegance alone is not enough.
- He likes it when stiff turns organic, when a rule can be felt and not worked out, when repetition
  slowly goes somewhere, and when a seductive passage sits against a confusing one.
- Several threads began with ruled rows, square spirals and frames and wrecked them. Find other beginnings.
- Heavy lines were often too heavy. Over about 1.2 mm on a 300 mm sheet needs a reason.
- You may use round 1's code in `tools/matter/*.py` (copy, don't edit) and look at its images in
  `.local/matter/out/<thread>/`. Don't use `tools/gesture/` or `axibridge/`.

## How to work

1. **Probe widely** (about 20 cheap images), with differences of kind, not of parameter value.
2. **Look** at your images one by one with Read. Write one honest line on each: what does the eye do?
3. **Leave the path.** At least a third of your images must be ones this brief did not ask for:
   follow accidents, misuse your own tool, combine it with something foreign.
4. **Push** the two or three most alive things much further than feels sensible, then once more.
5. Before you hand in, go back through everything you dropped and rescue what is stranger than your favourites.

About 60 to 80 images. Stop when they stop teaching you something.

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
- One heavy process at a time (nine threads share 12 cores), none left running. A slow idea is fine at small size first.
- No commits, no git writes, no agents, no plotting, no live app.

## Hand in

- **The generator is the main result.** `tools/matter/<thread>_gen.py`: `generate(seed, **params) -> (strokes, size)`,
  deterministic, offline, no model calls, no hand-placed one-off pictures. A `PARAMS` dict (default, min and max or
  choices, one plain sentence each) with about 4 to 10 parameters that change what the picture is. Command line:
  `--seed N --count K --set name=value`. It must keep surprising over many seeds. If you found two unlike
  generators, hand in both.

- Copy your 4 to 8 strongest images (raw probes welcome) to `.local/matter/out/<thread>/final/` as
  `<thread>-1.jpg` … in your order of preference, plus `<thread>-run.jpg` (8 to 12
  consecutive seeds of your most alive process, unpicked, on one sheet).
- Call `ink.sheet("<thread>")` for the contact sheets.
- `tools/matter/results/<thread>.md`, under 500 words: what the mechanism really does; the
  turns you took and why; one line per finished image, naming its source image;
  the most interesting failure; what you dropped that
  someone else might love; what you would do next. Plain words.
- Last, write `.local/matter/out/<thread>/DONE` containing one sentence.
