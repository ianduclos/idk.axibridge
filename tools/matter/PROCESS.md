# Matter: how the work is run

Matter asks what a drawn line could be made of. Separate from the gesture bank, and later its own bench.

## What counts as a result (Ian, 2026-12-22)

**Code that generates endlessly, offline, with parameters.** "im not interested in agents
drawing. im only interested in creating code to drive endless generations offline, even
better if parameterized." Images are evidence of what a generator can do. Agents may place
marks themselves only if it serves that: building a corpus, or standing in for Ian at a point where
he can step in later. No model calls while generating (the Mac's built-in viewer is local, so it is fine).

Each thread hands in `tools/matter/<thread>_gen.py`: `generate(seed, **params) -> (strokes, size)`,
deterministic, with a `PARAMS` dict (default, min, max or choices, one plain sentence each) of about
4 to 10 parameters that change what the picture *is*, plus a command line
(`--seed N --count K --set name=value`).

## The loop
1. **Briefs** (`briefs/`): one common brief, one short brief per thread. Threads share only `ink.py`.
2. **Helpers**: Opus 5.6 through `hc`, one per thread, side by side. They sketch in loose Python,
   look at their own images, change course, and write `results/<thread>.md` and a `DONE` file.
   Watch with `tools/matter/watch.py <threads>`.
3. **The lead looks at every image**, not only the finals, and writes its read before seeing Ian's.
4. **Review page**: `results/roundN.json` (read, picks, comments) + `review.py` -> a private artifact
   with every image, marks and notes.
5. **Ian marks and writes.** Notes live in the page's database, collection `notes`, id `<thread>__<image>`.
6. **Compare first**: `results/roundN-review.md` says where the lead was wrong, and `VECTORS.md` is updated.
7. **Next round** from the notes. What Ian keeps goes to Rust later, judged by eye, not bit parity.

## Rounds
| Round | Threads | Outcome |
|---|---|---|
| 1, 2026-12-22 | rope, fold, edge, tool, almost, errand, wild | 467 images. Tool and rope lead; the discarded solids and the contraptions were the surprise; wild and fold stopped. `results/round1-review.md` |
| 2, 2026-12-22 | xray, fill, contraption, liquid, nottext, volume, loose, outsider (Fable, same open brief as loose), vectors | running |

## Lessons
- Helpers dropped things Ian loved because they looked like exercises. So: raw probes count as results.
- A lead's ban ("no machine words") removed what Ian wanted. Prefer warnings to bans.
- Show everything. About half of what Ian kept in round 1 was not in anyone's finals.
- The page: pack contact sheets into one JSON per thread, not hundreds of files.
- Keep/drop is too coarse (Ian). New marks are being discussed with him.
