# Native app UI review, round one (2026-11-23)

The review page Ian decides the native app's UI on: https://claude.ai/artifact/M2ECgeNLi85L2MXVMtbPSz
(private; four tabs with handles W, J, Q, Z). Built with the `brainstorm-artifact` skill from the
merged build's screenshots (`shots/`, 19 of the scripted check's pictures at 1400 px).

- Source: `content.js` (the blocks), `page.css`, `build.py` (assembles `index.html`). To update the
  same page, rebuild and republish `index.html` with its `shots/`.
- Answers live in the page's own store (collection `picks`, one document per handle). They are read
  only after Ian says "answers are in"; the design note that follows goes in `docs/design/`.
- Not tested when published: saving on the live page; the pen sketch with a real Cmd key.
