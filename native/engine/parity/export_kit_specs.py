"""Export the frozen gesture kit's module parameter specs for `src/gesture/kit.rs`.

    .venv/bin/python native/engine/parity/export_kit_specs.py          # write data/kit_specs.json
    .venv/bin/python native/engine/parity/export_kit_specs.py --check  # only compare with the committed file

The kit declares each module's params in Python code (`P("pen", "float", 0.4, min=..., max=...)`),
so they cannot be read as data at run time. `kit.validate` fills defaults from them and checks
every value, and `studies.kit_spec` bounds the controls by them. This writes `kit.describe()`
(every registered voice, modulator, renderer and arranger, in registry order) minus the docs, so
the engine validates a recipe exactly as the kit does. `parity/gesture.py` runs `--check` first:
a refreeze that changes a param fails the parity run until this is re-run and committed.

Layout: {"voice": [{"id", "params": [{"name", "type", "default", "min"?, "max"?, "choices"?,
"kind"?, "min_len"?, "max_len"?, "optional"?}]}], "modulator": [...], ...}.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path as P

import common  # noqa: F401  (AXIBRIDGE_CONFIG_DIR, sys.path; before any axibridge import)

OUT = P(__file__).resolve().parents[1] / "data" / "kit_specs.json"


def specs() -> str:
    from axibridge.sources._gesture_studies import kit
    from axibridge.sources._gesture_studies import engine  # noqa: F401  (registers through the app's hooks)
    d = kit.describe()
    out = {}
    for kind, mods in d.items():
        out[kind] = [{"id": m["id"], "params": [{k: v for k, v in p.items() if k != "doc"} for p in m["params"]]}
                     for m in mods]
    return json.dumps(out, indent=1, sort_keys=False) + "\n"


def main(argv) -> int:
    text = specs()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"kit specs: {OUT} differs from the frozen kit; re-run export_kit_specs.py and commit it")
            return 1
        print("kit specs: data/kit_specs.json matches the frozen kit")
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
