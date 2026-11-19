# native/ — the Rust frontend

A native window for AxiBridge, developed beside the web app, not in place of it. The web app is
the checkpoint (tag `web-v0.2.0`); the Python engine stays the single resolve path and this code
only draws and edits through its HTTP API. Why, and what was measured first:
`docs/research/native-frontend-survey-2026-11-19.md`.

- `app/` is the app. `spikes/` holds the two throwaway experiments that came before it; the UI
  spike there builds against a checkout that no longer exists and is kept as a record only.

## Build and run

Needs Rust 1.95 or newer. Homebrew's `rustc` is older; the keg-only `rustup` has a current one:

```bash
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
native/app/bundle.sh          # builds native/app/dist/AxiBridge Native.app
open "native/app/dist/AxiBridge Native.app"
```

The first build fetches and compiles the Craft libraries (several minutes).

## How it finds the engine

The same contract as `launch/axibridge_app.py`: if a server is already listening on port 2942 the
window attaches to it and leaves it running on close; otherwise it starts
`.venv/bin/python -m axibridge` from this checkout, bound to 127.0.0.1, and stops it on close. It
will not stop an engine it started while a plot is running. Both apps can be open on the same
engine; neither follows the other's edits live yet (File › Reload Project reads them).

For development, never test against port 2942:

```bash
AXIBRIDGE_CONFIG_DIR=$(mktemp -d) native/app/target/release/axibridge-native --port 29873
```

`--url` attaches to a given server without ever starting one. `--screenshot FILE` and
`--close-after N` let a script check the window without a person at the screen.

## Dependencies

The UI is storytold's Craft libraries (`craft-libs`, branch `next`, MIT/Apache), pinned by commit
in `app/Cargo.toml`. Canvas, layers panel and shell exist only on that unreleased branch. The
`[patch.crates-io]` block repeats the framework's own patches (its egui and winit forks and a few
vendored crates), because Cargo applies patches only from the top-level manifest; when the pin
moves, copy that block again from the framework's root `Cargo.toml`.
