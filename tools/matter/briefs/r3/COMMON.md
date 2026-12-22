# Matter, round 3: common brief (2026-12-22)

Read this, then `tools/matter/ink.py`, then your theme's file in this folder. Don't read `VECTORS.md`, the
round reviews or the other themes: last round everyone read the same description of Ian's taste and made the same picture.

## What this is
Ian is an artist who makes line drawings with code. Matter is open research into what a drawn line can be made
of. Two rounds made 1400 images. Ian wants uncharted territory and strangely intentful results, and wants you to
**experiment**; leaving the script when your intuition calls is encouraged. **The result is a generator**: code that
makes endless drawings offline, with parameters. Nobody wants pictures an agent placed by hand.

## You are half of a pair
Your partner is another model, in another terminal; your prompt names both. Your theme file says how you work together.
- Shared notebook: `.local/matter/out/<theme>/talk.md`. Append only, signed. Short and frank. Disagree when you do:
  two eyes that agree by politeness are one eye. Say what the picture does to you, not only how it is made.
- Hand over with `hc send <partner> "..."` as your LAST action, then end your turn. You are woken when they answer.
  Never sleep, poll or loop to wait. Don't end a turn owing your partner a message, or you both stop for ever.
- Only one of you edits a given file at a time. Whoever holds the turn holds the code.
- At least four real handovers. If your partner is silent after two messages, finish alone and say so in the notes.

## How to work
1. Begin with bare probes, differences of kind and not of setting. Twice now Ian loved the first plain
   probes that their makers had thrown away as exercises, and passed over the worked-up finals.
2. Look at your images one by one with Read, full size, and write what the eye does. Not what the code does.
3. One strong decision per sheet. Before adding something, try taking something away.
4. Push what is alive further than feels sensible. A third of your images should be ones nobody asked for.
5. Tokens are plentiful. Go deep: 80 to 140 images for the pair, more if they keep teaching you something. Never
   make near-copies to fill a number.
6. Before finishing, go back through what you dropped.

Worn out for now (a warning, not a ban; have a reason): a chart of one small figure changing by degrees
in rows and columns; evenly spaced contour lines wrapped over a form; wireframe boxes; a loose tangle floating mid-sheet;
blobby organs; glitch; a scene that tells a little story.

## Rules
- Run from the repo root with `.local/gesture/.venv/bin/python` (numpy, scipy, shapely, numba, skimage, PIL,
  matplotlib). Install and download nothing. No model calls inside a generator.
- Your files only: `tools/matter/<theme>*.py`, `tools/matter/results/<theme>.md`, `.local/matter/out/<theme>/`.
  Read or import any older `tools/matter/*.py`; never edit them, nor `ink.py`. Don't use `tools/gesture/` or `axibridge/`.
- **Every image goes through `ink.save("<theme>", name, ...)`.** Ian sees all of them. Never delete one. Start
  file names with your letter: `o-` for Opus, `f-` for Fable.
- Everything is polylines a pen could draw. No readable text or letters.
- One heavy process at a time each, none left running; ten helpers share 12 cores.
- No git writes, no other agents, no plotting, no live app.

## Hand in, together
- `tools/matter/<theme>_gen.py` (a second one, `<theme>_<word>_gen.py`, if you truly found two): `generate(seed, **params) ->
  (strokes, size)`, deterministic, under about 30 s a drawing. `PARAMS`: dict of `name: dict(default, min, max or choices,
  help="one plain sentence")`, 4 to 10 that change what the picture *is*. Command line `--seed N --count K --set name=value`.
- Run 24 seeds you have not chosen. If most look like brothers, or most fail, it isn't finished.
- `.local/matter/out/<theme>/final/`: 6 to 10 images, bare probes welcome, plus `<theme>-run.jpg` (12 consecutive unpicked seeds).
- `ink.sheet("<theme>")`.
- `tools/matter/results/<theme>.md`, under 600 words, plain: what the mechanism does; the turns and why; **where you two
  disagreed and who gave way**; one line per final image; the best failure; what you dropped that someone else may love.
- When you both agree, one of you writes `.local/matter/out/<theme>/DONE` with one sentence. Then stop; stay open. More may come.
