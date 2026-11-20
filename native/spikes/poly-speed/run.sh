#!/bin/sh
# poly-speed: capture the real polygon workloads (once), build, measure, render.
#   native/spikes/poly-speed/run.sh [SCRATCH_DIR] [filter]
# SCRATCH_DIR defaults to $TMPDIR/poly-speed. Real projects are only ever read
# through scratch COPIES (py/common.py); nothing is written to the repo.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
SC="${1:-${TMPDIR:-/tmp}/poly-speed}"
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
mkdir -p "$SC"
if [ ! -f "$SC/work/python.json" ]; then
  (cd "$REPO" && POLY_SCRATCH="$SC" .venv/bin/python "$HERE/py/workloads.py")
fi
(cd "$HERE" && cargo build --release)
uptime
"$HERE/target/release/poly-speed" "$SC/work" "$SC/out" "$2" | tee "$SC/run.log"
uptime
"$REPO/.venv/bin/python" "$HERE/py/render.py" "$SC/out"
"$REPO/.venv/bin/python" "$HERE/py/summarize.py" "$SC/out"
