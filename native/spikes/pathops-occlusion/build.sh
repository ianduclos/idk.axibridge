#!/bin/sh
# Build the spike's PyO3 extension and drop it next to the scripts as
# occlspike.so (never installed into .venv). Run from anywhere.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"     # rustup proxies -> 1.100
export PYO3_PYTHON="$REPO/.venv/bin/python"
cd "$HERE"
cargo build --release
cp target/release/libocclspike.dylib occlspike.so
echo "built $HERE/occlspike.so"
