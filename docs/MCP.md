# axibridge MCP server

An MCP server (`axibridge_mcp/`, stdio) that lets an agent work with
axibridge: see the canvas and the UI, compose layers, tune generators and
effects with contact sheets, read logs, diagnose stale servers, and — with
Ian's approval on every call — move the plotter. Design:
`docs/superpowers/specs/2026-10-12-mcp-server-design.md`.

## Setup (Mac bench)

    .venv/bin/python -m pip install -e '.[mcp]'
    .venv/bin/python -m playwright install chromium   # only for see_ui

`.mcp.json` registers it as `axibridge`; restart Claude Code (or `/mcp`) to
load it. The Pi never installs the extra; the MCP tests skip there.

## Targets

Every tool takes `target`:

- `live` (default) — Ian's running app on `127.0.0.1:2942` (override with
  `AXIBRIDGE_MCP_LIVE_URL`). Attach-only: the MCP never starts or kills it.
  Edits appear in Ian's window (live sync) and his ⌘Z undoes them.
- `sandbox` — a private server the MCP spawns on a free port with temp
  config and a temp projects folder, started on first use and killed when
  the MCP exits. `sandbox(action="start", seed_project=...)` opens a COPY of
  a saved project; the seed name must be a plain folder name (no `/`, no
  `..`). Use it for dev checks, experiments and `see_ui` clicking.
- `native` — the open document of Ian's native app in document mode
  (`native/DOCUMENT.md`, decision D11), through the app's control channel:
  loopback plus a token, port `AXIBRIDGE_MCP_NATIVE_PORT` (default 2943),
  token file `AXIBRIDGE_MCP_NATIVE_TOKEN_FILE` (default
  `~/.axibridge/native-control-token`); the app listens only when started with
  `--control-port N --control-token-file F`. Attach-only, like `live`: edits
  show in his window at once (status `synced`) and his ⌘Z undoes them (one
  history). The same tools and vocabulary: `state`, `see`, `modules`,
  `module_schema`, `add_layer`, `edit_layer`, `delete_layers`,
  `reorder_layers`, `undo`, `redo`, and `call_api` for the other edit
  endpoints (groups, selection transform/reparent/duplicate/delete); each
  becomes the same document operation the window uses
  (`native/document/src/http.rs`). `see_ui` returns the native window itself.
  Projects work on `native` too (stage 2): `save_project` saves the document's
  package (with `name`, as `<projects folder>/<name>.axibridge`, replacing a
  document of that name as the engine replaces a folder), and `project` lists
  the projects folder's documents and old project folders, opens one (an old
  folder opens as a new untitled document, never written), starts a new
  document, and reports the recovery offer. Opening or starting over unsaved
  work needs `recovery_action`, as on the engine: `save` (a document with no
  file yet must be saved under a name first), `recover` (a recovery point,
  offered when it opens again) or `discard`. They map onto the control
  channel's `doc.save`, `doc.save_as`, `doc.open`, `doc.new` and `doc.file`.
  The Fill tool and versions (branch native/tools) go through `call_api` on
  `native` too: `POST /api/layers/fill` (the engine's body: `point`, `gap_mm`,
  `detail`, `fill_effect`, `outline`, optional `revision`; the document finds
  the face in its exact drawing), and the document's own version routes, which
  the engine does not have: `POST /api/versions {name}` keeps this version,
  `POST /api/versions/list` lists named and dated versions, `POST
  /api/versions/{id}/restore` restores one (one undo step), `DELETE
  /api/versions/{id}` deletes a named one. The control channel names them
  `doc.versions`, `doc.keep_version`, `doc.restore_version`, `doc.delete_version`.
  The module library and the gallery (branch native/toolsmore) answer the
  engine's own routes on `native` through `call_api`: `GET /api/module-library`,
  `POST /api/module-library/presets`, `GET|PATCH|DELETE
  /api/module-library/presets/{id}`, `POST /api/module-library/resolve`, `PUT
  /api/module-library/preferences/{kind}/{module}` (only the fields given, as
  the engine), `GET /api/gallery` (`q`, `tag`, `generator`, `geometry_type`),
  `POST /api/gallery/prepare` then `POST /api/gallery {capture_id, name, tags,
  note}` (layers only, `master_t` for an animation frame; a generator's drawing
  is saved from its bench), `GET|PATCH|DELETE /api/gallery/{id}` and `POST
  /api/gallery/{id}/insert` (one undo step). They map onto the control
  channel's `library.list`, `library.change`, `library.resolve`,
  `gallery.list`, `gallery.save` (also `group_id`: a kept group as one asset),
  `gallery.update`, `gallery.delete` and `gallery.insert`, which read and write
  the web app's own files. Thumbnails and previews are not drawn on `native`.
  Animation and output on `native` (branch native/motion): `see` and
  `GET /api/compose/resolved?t=` draw the master timeline at `t` (the window's
  timeline goes there for the read and back); `GET /api/timeline` reads it
  (position, the drawing's position, keyframe positions) and `PUT /api/timeline
  {t}` moves it (`null` for rest), never an edit; `GET
  /api/animation/sheet_info` answers in the engine's shape. The document's own
  methods, through `call_api` POSTs: `/api/native/sheet {spec, page}` (a grid
  sheet page's passes, or a tray sheet's with `group_id`),
  `/api/native/sheet_request` (its plot handover body; nothing moves),
  `/api/native/export {kind, path, …}` (`drawing_svg`, `drawing_png`,
  `sheet_svg`, `sheets_zip`, `contact_png`, `tray_svg`, `tray_zip`,
  `web_folder`; `wait: false` runs it off the window's thread) and
  `/api/native/animation {action}` (the Animation dialog: `grid` with
  `frames`, `t_from`, `t_to`, `fps`, `palindrome`; `export` with `kind` gif,
  mp4 or frames and `path`, answered at once, progress and outcome in its
  `exporting` and `last_export`; `cancel`; `open`, `close`). Manual tweens go
  through the engine's own routes: `POST /api/layers/tween {a, b}`, `POST
  /api/layers/{id}/explode`. The control channel names them `doc.timeline`,
  `doc.sheet`, `doc.sheet_request`, `doc.export`, `doc.animation`.
  Not on `native`: `try_generator` / `try_effects` (they need the engine's
  preview endpoints), and everything that moves the machine
  (refused, and there is no route to one: the native document has no
  machine).

## Safety

- `plot`, `pen`, `jog`, `go_home` move the machine. They refuse the sandbox,
  and they must never be added to an allow-list: Claude Code asks Ian every
  time. `plot` needs the `revision` from `estimate` and refuses if the
  project changed since — show Ian `see` + `estimate` first.
- `plot`: `estimate` reads the revision before and after timing and refuses
  if it moved during the estimate. Its suggested call names `plot_target`.
- Ian's local allow-list (2026-10-13, gitignored `.claude/settings.local.json`)
  lets the look, module, dev, `estimate`/`stop`/`pause`, layer-editing
  (`add_layer`, `edit_layer`, `delete_layers`, `reorder_layers`, `undo`,
  `redo`) and `sandbox` tools run unprompted, since ⌘Z covers the edits.
  `project`, `save_project` and `call_api` stay prompted: ⌘Z can't undo them.
- `jog` is a pen-up move. Its schema allows ±1200 mm (the largest bed); at
  call time it refuses a move larger than the active machine's bed
  (`state` machine.bed: 300 × 218 on the AxiDraw, up to the A0 UUNA TEK).
  The app's soft limits still check the target.
- `go_home` goes to the design origin (0, 0): the physical home corner only
  when there is no custom origin. On `pi_ssh` it runs axicli `walk_home`
  (EBB step counters, so it is right even after a killed job).
- `stop` and `pause` are always safe.
- `call_api` refuses machine motion (including the UUNA TEK's
  `/api/machine/mechanical_home`), calibration (including the pen-height
  ladder `/api/calibration/zladder`), non-GET `/api/limits` on
  live ("changes the machine's soft limits") and (on live) server restart,
  after normalising the path (percent-encoding, dot segments, slashes).
  Machine motion includes `POST /api/plot/document` (the native app's
  plotting handoff, `native/DOCUMENT.md` section G), refused on every target
  and with no dedicated tool; its read-only twin `POST /api/plan/document`
  stays reachable.
  Paths are percent-decoded before sending, so endpoints that need encoded
  characters are not reachable through `call_api`. On every target it also
  refuses a non-GET `/api/settings` whose body sets `projects_root`: on the
  sandbox that would aim a later save at Ian's real project folders.
- The HTTP client refuses any path containing `..`, `?`, `#`, `\`, `%` or
  whitespace. Ids are never trusted.
- `project(new|open)` on a dirty project fails with "unsaved work" unless
  given `recovery_action`; on live prefer "recover", never "discard" unless
  Ian said so.

### Known residuals

1. A millisecond window between `plot`'s revision check and
   `/api/plot/start`. Closing it needs a server-side expected revision.
2. `edit_rev` doesn't cover pen-library, calibration or backend-param
   changes.
3. `/api/connect` and `/api/backend/select` stay reachable via `call_api`.
   They only raise the pen.
4. `stop`/`pause` on the sandbox start it needlessly.
5. (Resolved 2026-11-01: `pi_ssh` stop/go_home now walk home via axicli
   `walk_home`; not yet verified on hardware.)
6. Saving under the same name doesn't bump `edit_rev`, so another open
   window may keep showing a stale "unsaved" marker until its next refetch.
7. An MCP edit that lands mid-way through one of Ian's slider drags breaks
   the coalesced undo run, so that drag takes two ⌘Z steps to undo.
8. SIGKILL of the MCP process (no SIGTERM, no stdin close) orphans the
   sandbox server and its temp dir.

## Tools

| Family | Tools |
|---|---|
| Look | `state`, `see`, `see_ui` |
| Modules & tuning | `modules`, `module_schema`, `try_generator`, `try_effects` |
| Compose | `add_layer`, `edit_layer`, `delete_layers`, `reorder_layers`, `undo`, `redo`, `project`, `save_project` |
| Synthesis | `synthesis` (scores: catalogue, start, compose, recompose, lock, unlock, validate, keep; default target sandbox; docs/SYNTHESIS.md) |
| Machine | `estimate`, `plot`*, `pen`*, `jog`*, `go_home`*, `stop`, `pause` |
| Dev | `logs`, `diagnose`, `sandbox` |
| Escape hatch | `call_api` |

\* moves the machine; always prompted.

## Keeping it fresh

The app is still moving, so drift is caught by tests, not by memory:

- `tests/test_mcp_freshness.py` (normal suite, no server) fails when a tool
  calls an endpoint the app no longer has, when a new motion-shaped endpoint
  is reachable through `call_api`, when a tool is missing from this page, or
  when a tool has no description.
- Modules, params and schemas are read live, so new generators and effects
  work through `modules` / `try_generator` / `add_layer` with no MCP change.
  Gesture Studies is one such generator: `add_layer` with
  `{"study": <a study from GET /api/gesture-studies>, "values": {...}}`; the
  layer pins the frozen library on creation. Its store routes
  (`/api/gesture-studies`, `/validate`, `/{id}`) are plain `call_api` use —
  recipe data, never the machine (reviewed in the freshness test).
- Every tool warns once when the MCP process is older than its own source
  (reconnect with `/mcp`), and the first live call warns when port 2942 is
  serving older code than the working tree.
- Tool behaviour against a real server is covered by the `tests/test_mcp_*`
  modules, so a request/response shape change fails there.

## Found faces through `call_api`

These geometry-only routes are available through `call_api`; no dedicated
MCP tool is needed:

- `POST /api/geometry/face`: `{point: [x,y], gap_mm: 0, detail: 1,
  master_t: null}` returns `{revision, rings, subpaths}`. It reads the normal
  resolved canvas, including groups, effects, visibility, occlusion and the
  supplied ephemeral timeline time. Preview makes no project edit.
- `POST /api/layers/fill`: the same request plus the preview's `revision`
  recomputes the face and returns one ordinary `pen` layer in paper space.
  Preserve the exact point, Gap, Detail and `master_t` from preview. The layer
  is a frozen snapshot, with closed filled subpaths for exterior and holes.
  Optional `fill_effect` (`hatch_fill`, `offset_fill`, `offset_fill_v2`,
  `eigen_fill`; default null = outline only) and `outline` (default true) add
  that effect with its defaults; both off is a 422. Creation is one undo step
  and emits the normal project event. A stale revision returns 409 without
  editing.
- `POST /api/geometry/face/fit`: `{rings, detail: 1}` returns `{subpaths}`
  from the original closed exterior ring followed by its hole rings. This
  pure refit does not read page geometry or mutate the project; keep these
  transient rings only while editing the latest found face.

Gap is 0–5 mm; Detail and optional `master_t` are 0–1. Coordinates must be
finite and within ±10,000 mm. Closed input rings, combined vertices and output
anchors are workload bounded by `fill_geometry` limits. Missing/unbounded
faces, boundary clicks, invalid topology, unsafe curve fits and pen coordinate
clamping return a clear 422 without an undo entry. Increase Detail when a
fit changes topology or excludes the click. These endpoints never move the
machine.

## Live sync (app side)

`Session.edit_rev` counts project changes for the process lifetime. After any
mutating request that moved it, the server emits
`{"type": "project", "rev", "origin"}` on `/api/events`; `origin` is the
request's `X-Axb-Client` header (each browser tab sends its own id; the MCP
sends `mcp`). Tabs refetch on changes they didn't make, deferred while a
pointer is held, while a text field has focus with an uncommitted edit, or
while their own mutation is in flight. A context menu, window blur or a
buttonless pointer move also ends a held pointer (a native menu can swallow
`pointerup`). A handler that raises after its checkpoint still announces.

## Stale-server warning

The first live call of an MCP session runs `diagnose`; if port 2942 is
serving code older than the working tree, from another checkout, or with a
frontend build older than its source, or by two or more processes at once
(a stale `127.0.0.1` listener silently shadows a fresh `0.0.0.0` one), that
call's result starts with a WARNING line.

Ordinary `POST /api/layers/{id}/regenerate` accepts an optional strict nonnegative `expected_revision`; a stale revision returns 409 before generation or mutation. Omitting it preserves the usual unconditional behavior.
