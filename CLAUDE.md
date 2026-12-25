# CLAUDE.md — operational context for working in this repo

axibridge: full-stack layer-compositing control surface for an AxiDraw V3
pen plotter. FastAPI + Pydantic v2 server owns the serial port; zero-build
vanilla-ES-module frontend; SSE for one-way progress. Design rationale lives
in `ARCHITECTURE.md`; module authoring in `docs/MODULES.md` — read those
before structural changes.

## Run / test

```bash
.venv/bin/python -m axibridge          # serves on 0.0.0.0:2942
.venv/bin/python -m pytest -q          # hardware-free suite (simulator)
npm run build                          # bundle the frontend (~260 ms)
npm run dev                            # Vite + HMR on localhost:5173, /api proxied to 2942
npm run typecheck                      # tsc --noEmit; a lint pass, never a compile step
```

- The venv at `.venv/` is the pinned interpreter — it has `pyaxidraw`
  installed (NOT on PyPI; see `launch/axibridge.command` for the install URL).
  Never "fix" an import error by switching interpreters. The `[fast]` extra
  (`scikit-fmm`) is installed here but optional everywhere: the pure-Python
  Eikonal solver is the tested reference; it remains usable without the extra.
- **Frontend: edit `axibridge/static/**` — that is still the source.** The
  server serves the BUILT output (`axibridge/static_dist/`, from
  `npm run build`) when it exists and the SOURCE when it doesn't. One rule,
  in `app.frontend_dir()`, no env var, no third mode; the source fallback is
  what keeps source-only installations working without Node. **The trap:
  a stale `static_dist/` shadows your edits.** If a JS change does nothing, either re-run the build
  or delete it — `create_app()` logs which frontend is live at startup.
- Tests isolate machine-level stores via `AXIBRIDGE_CONFIG_DIR`
  (set in `tests/conftest.py` before any axibridge import — keep it first).
- **UI acceptance tests are part of the same suite**:
  `tests/test_acceptance_ui.py` drives the real UI in headless chromium
  against a real server on a temp port. They need the browser once per
  machine — `.venv/bin/python -m playwright install chromium` — and skip
  cleanly without it, supporting headless test environments. They assert
  what the user sees, never how it is built; keep them that way or they
  will fight the next redesign instead of protecting it.
- Driving the UI with Playwright: use `wait_until="domcontentloaded"`; the
  SSE stream keeps connections open so `networkidle` never fires. `<option>`
  elements are never "visible", so wait on a counting `wait_for_function`,
  not `wait_for_selector`. And keep `sync_playwright()` **function-scoped**:
  its asyncio loop runs on the main thread for as long as the context is
  open, and a session-scoped one makes every later `asyncio.run()` in the
  suite raise "cannot be called from a running event loop".
- **"I restarted it and nothing changed" = check for a stale server first.**
  A server outlives its own source directory (modules are already in memory),
  so one left over from before a move keeps serving from a path that no longer
  exists — 500s on everything that touches disk. Worse, a stale process bound
  to `127.0.0.1:2942` **silently shadows** a new one bound to `0.0.0.0:2942`:
  both start cleanly, the new one logs no requests, and the browser talks to
  the corpse. Diagnose with `lsof -nP -iTCP:2942 -sTCP:LISTEN` and read the
  path in `ps -p <pid> -o command`; if it isn't this directory, kill it.
  (Happened 2026-08-07 with a process from the pre-`02_Areas` layout that had
  been running since 26 July.)

- **Desktop delivery must verify the live backend, not just build files.**
  When frontend and backend change together, check the running `/api/state`
  metadata/endpoints and exercise the feature against that server before
  calling it ready. Publishing a new build against an old process is an
  incomplete deployment. `AxiBridge.app` attaches to a pre-existing server
  and leaves it running on close; HTTP responding does not prove the window
  is open. Check the shell process and the listener's parent. After the app
  is closed, recover any needed project from an idle orphan before retiring
  it, then use the normal app launcher so the shell owns its backend. Do not
  replace it with another standalone server on the user port. Test servers
  belong on temporary ports with isolated config. The normal owned-server
  close path is in `launch/axibridge_app.py`.

## Where things live

| Concern | File |
|---|---|
| IPR (geometry⇄execution contract) | `axibridge/model.py` (`PathDocument`) |
| Layer model + compositor (resolve, occlusion masks) | `axibridge/compose.py` |
| One open project + the resolve pipeline + undo history | `axibridge/session.py` |
| Image assets (depth maps, `clip#NNNN` frame sequences) | `axibridge/assets.py` |
| Hand Drift bench (frozen copy of the gesture research's drift line + regimes; frozen hands; never reads `tools/` or `.local/`). Unlisted since Gesture Studies (its first study); kept layers still resolve and resume | `axibridge/sources/hand_drift.py`, `sources/_hand_drift/`, `static/js/hand_drift_bench.js`; refreeze with `tools/hand_drift/freeze.py`; `docs/MODULES.md` "Hand Drift bench" |
| Gesture Studies bench (saved research pieces, each a frozen kit recipe + its few controls; frozen gesture kit + EVERY generative library hand/tempo/trail, content-addressed, kept layers pin entry hashes; saved studies in the machine-level store) | `axibridge/sources/gesture_studies.py`, `sources/_gesture_studies/` (`kit/` frozen, `library/`, `studies/`, `studies.py`, `engine.py`, `frozen_library.py`), `gesture_studies_store.py`, `gesture_studies_api.py`, `gesture_studies_session.py` (chorus, and drawing + Measure layer, kept as a group), `sources/_gesture_studies/devices.py` (measuring devices, an optional layer), `static/js/gesture_studies_bench.js`; refreeze (adds new hands to every study) with `.local/gesture/.venv/bin/python tools/gesture_studies/freeze.py`; `docs/MODULES.md` "Gesture Studies bench" |
| Local line-asset gallery (frozen geometry across projects) | `axibridge/gallery.py`, `gallery_api.py`; workflow in `docs/ASSET-GALLERY.md` |
| Module registry (Source / Effect / Transform) | `axibridge/registry.py` |
| Module browsers, starting-settings presets and stars/tags | `axibridge/module_library.py`, `module_library_api.py`; workflow in `docs/MODULE-LIBRARY.md` |
| Layer interpolation (tween layers, param/affine lerp; keyframe chains — `TweenParams.keys`, one layer, isometric segments, per-segment easing; the master timeline scrubs `follow_master` tweens via `session.resolved(master_t=…)`) | `axibridge/tween.py` |
| Content-keyed `generate()` memo; all cache budgets scale with the `AXIBRIDGE_CACHE_BUDGET` env float (default 1.0). Multi-frame tween/shaped/occlusion caches: ARCHITECTURE.md "Caching" | `axibridge/gencache.py` |
| Generators / effects / plot-pass ops | `axibridge/sources/` `effects/` `transforms/` |
| Backends (native / simulator / saxi / pi_ssh / uunatek) + port arbitration; bed and soft envelope per physical machine (`manager.machine_bed()`, `manager.limits`) | `axibridge/backends/`, `machine.py` |
| UUNA TEK 3.0 G-code backend (GRBL/FluidNC; written before the machine arrived, fake-port tested only) | `axibridge/backends/uunatek.py`, `grbl_link.py`, `tests/fake_grbl.py`; bring-up checklist in `docs/UUNATEK.md` |
| Pen library & machine settings (global JSON stores) | `axibridge/stores.py` |
| Roadmap / future direction | `ROADMAP.md` |
| Project folder save/load/zip | `axibridge/project_io.py` |
| HTTP API | `axibridge/api.py` |
| Menu bar — ONE definition: the macOS menu is parsed out of `#menubar`'s markup | `axibridge/menu_spec.py`, `static/js/menu.js`, `launch/axibridge_app.py` |
| Canvas editor / tabs | `axibridge/static/js/canvas.js`, `compose.js`, `plot.js`, … |
| Bottom timeline bar (scrub, frame snap, checkpoint jumps) — owns the master-`t` scrub; it must never PATCH the project | `axibridge/static/js/timeline.js` |
| MCP server for agents (live/sandbox targets, see/compose/tune/diagnose; motion tools always prompted) + live sync (`edit_rev`, `project` SSE event) | `axibridge_mcp/`, `docs/MCP.md` |

## Conventions & invariants (break these and the tool lies)

- **Single resolve path**: preview, estimates, and plotting all flow through
  `session.resolved*()` → `compose.resolve_project()`. Never add a second
  geometry path to the plotter.
- **▶ Plot plots what the canvas shows** (2026-08-11, a deliberate semantic
  change): routing reads the same state the view label prints — live frame,
  live sheet, or selected tray sheet — and multi-pen sheets run as a guided
  pass queue. Don't add a second route to `/api/plot/start` that assumes the
  live project; the label is the contract.
- Resolve order is `occlusion(regions(effects(transform(source))))` —
  effects run in paper space (mm params stay mm at any layer scale); region
  layers then clip+effect everything below them, post-effect/pre-occlusion,
  bottom→top. Don't reorder. See ARCHITECTURE.md "Resolve order" for why.
- Coordinates: millimetres, machine frame (x right, y down), origin at
  carriage home, on the PROJECT's bed (`Project.bed`, default 300 × 218;
  `compose.project_bed`, Rust `State::bed`). Never read `BED_WIDTH`/`BED_HEIGHT`
  for "this drawing's bed": they are the default. Hand-drawn sources get the
  bed at generate time (`registry.with_bed`), never in stored params. View
  rotation is display-only (`canvas.js`).
- Effects/transforms must be pure (never mutate input paths) and preserve
  `Path.filled` + closure (first==last) — occlusion masks depend on both.
- New module kinds register via decorator + drop-in file; params are Pydantic
  models whose JSON Schema auto-renders UI controls (`static/js/forms.js`).
  Bound every numeric field — unbounded values reach an open-loop machine.
- Backend `deactivate()` MUST release the serial port / kill subprocesses;
  `MachineManager.select_backend` is the only switching point.
- **pyaxidraw options are ints.** `NativeAxidrawBackend._apply` casts every
  numeric option with `int(round())` — a float reaches EBB command strings
  verbatim (`SP,1,253.0,1`), firmware rejects it, and the stray reply
  desynchronises plotink's serial bookkeeping ("USB lost" on a healthy
  link). Never remove the cast or set `ad.options.*` anywhere else.
- **Undo discipline**: every `Session` method that mutates the project MUST
  call `self._checkpoint()` once, under `self._lock`, before mutating —
  and rely on module purity (geometry lists are shared by reference, never
  mutated in place; they are only ever replaced wholesale). The one sanctioned
  exception is `coalesce`: pass a stable key (e.g. `("regen", layer_id)`) to
  `_checkpoint()` and consecutive checkpoints with the same key fold into one
  undo entry — this is how a latched live-edit run (drag a slider, drag a pen
  anchor) becomes a single ⌘Z instead of one per intermediate value. Never
  coalesce across different layers/fields under one key.
- Image assets live in the `assets.asset_store` singleton (name → bytes,
  cached grayscale/alpha); they travel in the project folder's `assets/`.
  Effects/generators reference them by name via a string param with
  `json_schema_extra={"format": "asset"}` (renders as dropdown + upload).
- **The frontend has a build (Vite + TypeScript, 2026-08-07)** — Ian's call;
  the zero-build invariant is retired and the reasoning is in ROADMAP.md
  "UI revamp — RESOLVED". Two things did NOT change and are still load-bearing:
  the **source stays plain ES modules in `axibridge/static/`** (nothing was
  renamed, nothing moved), and the server still runs from that source on a
  machine with no npm. TypeScript is loose and per-file (`allowJs`,
  `checkJs: false`, `noEmit`) — tighten a file when you're already touching
  it, don't open an annotation project. npm is now available, which unblocks
  the deferred ⌘K launcher and a real component tier; that does not make
  reaching for a dependency free.
- `estimate.py` is an estimator, never a motion planner.
- In the svgelements-based reader, mm conversion uses svgelements' own
  constant (`_SE_PX_PER_MM` ≠ 96/25.4) — required for exact save/load
  reproducibility. vpype conversions keep 96/25.4.
- **The MCP follows the API, in the same change** (`axibridge_mcp/`,
  `docs/MCP.md`). Renaming or removing an endpoint the MCP calls fails
  `tests/test_mcp_freshness.py` with the tool file named: fix the tool in the
  same commit. A new non-GET endpoint whose path smells like motion
  (`machine`, `plot`, `jog`, `home`, `calibration`, …) fails the same file until
  it is blocked in `tools_api._MOTION` or listed as reviewed. New generators
  and effects need no MCP change, since tools read modules and schemas live. Add a
  dedicated tool only when `call_api` use of an endpoint becomes routine,
  and name it in `docs/MCP.md` (a test checks the roster). After editing
  `axibridge_mcp/`, reconnect with `/mcp`; tools warn until you do.

## Hardware notes

- Real AxiDraw on `/dev/cu.usbmodem*` (macOS), firmware 2.7.0. Keep the test
  suite hardware-free; hardware checks are run manually (connect, firmware
  string, pen cycle, a small jog over the API). Raw EBB commands bypass soft
  limits and desync dead reckoning by design.
- **Deployment: the Mac runs AxiBridge; the Pi receives plot jobs only.**
  Composition, resolving, the UI and MCP run on the Mac. Feature changes require
  no app deployment or repository sync on the Pi. A historical development clone
  there is outside the active workflow. Change the Pi runtime only for an
  explicitly requested execution/backend task.
- **Mac → Pi workflow**: the AxiDraw can hang off a Raspberry Pi (`ssh idkpi`
  over Tailscale; EBB on `/dev/ttyACM0`; AxiDraw API venv at
  `~/axibridge/.venv`, NOT a full axibridge install — its old systemd unit is
  stopped/disabled on purpose). Use the **"AxiDraw via Pi (ssh)"** backend
  (`backends/pi_ssh.py`): plot = resolved SVG → scp → `axicli`; pen and jog
  are short `axicli -m manual` calls. Jog has no UI as of 2026-08-08 — the
  endpoint stays because it is the only thing that writes pi_ssh's position.
  Carriage must start at the home corner.
  Motors need the barrel-jack PSU; without it axicli "plots" silently with
  nothing moving — useful for dry runs, confusing if unexpected.

## Matter (visual research, since 2026-12-22)

- `tools/matter/` is its own research line and later its own bench; it is not
  part of Gesture Studies. Read `tools/matter/PROCESS.md` before working on it.
- **Document every round** (Ian's standing rule): how it was run and what was
  learned in `PROCESS.md`, and what his notes say about his eye in
  `VECTORS.md`, contradictions included. `VECTORS.md` describes his taste; it is
  never a target, a score or a checklist for making images.

## Current handoff (August 2026)

- Read `STATUS.md` (state) and `HANDOFF.md` (mid-flight work) first — the
  wrapup skill keeps them current; this section only holds durable
  operating notes.
- The repo lives on GitHub (`github.com/ianduclos/idk.axibridge`, **public** since 5 August 2026: no personal data, hosts or paths in new files);
  `main` is the shared trunk. For explicitly requested Pi execution work,
  consult `.claude/skills/pi`; deployment roles are defined in Hardware notes.
- The generator/effect direction (uncanny, Cohen, Oehlen regime collision)
  is documented in `docs/IDEAS-generators.md` + `docs/IDEAS-oehlen-pass.md`
  with shipped/pending ledgers; the ROADMAP's "Oehlen pass" section is the
  build order. Region layers changed the resolve order — see
  ARCHITECTURE.md "Resolve order" before touching compose.py.
- `launch/AxiBridge.app` is the normal user restart path. Do not spin up
  random long-lived servers unless a test explicitly needs a temporary port.
  The app bundle should use `Contents/Resources/AxiBridge.icns`, generated
  from `axibridge/static/favicon.png`.
- **Open architecture questions are deliberately left open** — Ian wants
  breadth of future options kept, not decisions forced early; well-mapped,
  modular code is meant to carry that weight instead. The live ones (the IPR
  carrying no explicit hole *field* — occlusion and hatch_fill both already
  reassemble nesting-derived holes correctly as of 2026-07-10, that part is
  settled, only a first-class representation is open; the node-editor
  question; the unsaved-work autosave guard; the frontend build-tooling
  question — zero-build vs. a vendored-ESM middle ground vs. a real
  bundler/compiler, opened 2026-07-25) are tracked in ROADMAP.md's "Far /
  undecided" and "Documentation / robustness debts" sections, each with the
  criterion for when to revisit. Don't resolve one implicitly as a side
  effect of an unrelated change — if a task forces the issue, stop and flag
  it rather than picking a side.
