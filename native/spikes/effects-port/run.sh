#!/bin/sh
# Rebuild the port and rerun the whole experiment (capture -> bench -> extras).
# Results land in $EFFECTS_PORT_SCRATCH (default: see common.py).
set -e
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
(cd "$here" && cargo build --release -q && cargo build --release -q --features libm_hypot --target-dir target/libm)
uptime
cd "$repo"
.venv/bin/python "$here/capture.py" angels anand
.venv/bin/python "$here/bench.py"
.venv/bin/python "$here/extras.py"
uptime
