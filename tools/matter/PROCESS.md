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
| 2, 2026-12-22 | xray, fill, contraption, liquid, nottext, volume, loose, outsider (Fable, same open brief as loose), vectors | 939 images, 16 generators, 192 unpicked seeds. Page: https://claude.ai/artifact/WfJUan9B1xMKwPYF1QL3Uu. Fill leads (14 of 24 loves), xray's clean contours next; volume killed, outsider and loose stopped. `results/round2-review.md` |

## Lessons
- Helpers dropped things Ian loved because they looked like exercises. So: raw probes count as results.
- A lead's ban ("no machine words") removed what Ian wanted. Prefer warnings to bans.
- Show everything. About half of what Ian kept in round 1 was not in anyone's finals.
- The page: pack contact sheets into one JSON per thread, not hundreds of files.
- Keep/drop is too coarse (Ian). New marks are being discussed with him.
- **Round 2, making the page.** Asking for generators changed the work: the lead could run twelve seeds nobody chose from each, and the finals flattered several generators. Those unpicked seeds are now a fixed part of the page (`unpicked.py`). The lead put 27 images back that helpers had left out of their finals.
- **Round 2, the page.** One-tap reactions, boxes drawn on an image, opened images remembered, the lead's comments closed until Ian reacts, ten near twins, ten round 1 sheets shown again to test the surprise measure. Desktop only (Ian, 2026-12-22). Large files go up in two uploads (64 MB each at most).
- **A shared habit to watch.** Five of nine helpers separately arrived at "the cause is hidden, the consequence is drawn". Good now, a formula if round 3 repeats it.
- **Round 2, after the notes.** 4 of the lead's 34 picks were loved. The lead still favours finished-looking sheets: pick from the first probes first.
- **Don't quote Ian's taste in the common brief.** One quoted line about repetition produced the same specimen grid in most threads. Give each thread its own material, and the shared brief only rules and method.
- **Five marks from round 3**: Ian asked for a step between love and something here, because "theres something here, but its not a piece yet". Now love, good, something in it, meh, no.
