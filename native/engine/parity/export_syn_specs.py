"""Export the Synthesis kit's relation specs and its own modules' specs for `src/gesture/synth.rs`.

    .venv/bin/python native/engine/parity/export_syn_specs.py          # write data/syn_specs.json
    .venv/bin/python native/engine/parity/export_syn_specs.py --check  # only compare with the committed file

The Synthesis bench plays its score on its own frozen copy of the gesture kit
(`axibridge/sources/_synthesis/kit/`). 53 of its files are identical to the Gesture Studies kit's, so
the engine's `data/kit_specs.json` serves the modules they share; this file adds what only the
Synthesis kit registers (the `place` modulator, the river voices, ...) and every relation
(`_relations.relation_list()`, params in declaration order), minus the docs, so the engine validates
a score exactly as `_synth.validate` does. `parity/rssyn.py` runs `--check` first.

Layout: {"relations": [{"id", "phase", "params": [...]}], "modules": {"voice": [{"id", "params"}], ...},
"devices": [{"id", "family", "place", "side"?, "size"?, "set"?, "params"}] (the bench's catalogue, in its
order, over the frozen device registry), "device_inks": [...], "shared_differs": [...]} where `shared_differs` lists modules both kits register whose params differ
(must stay empty: the engine reads those from kit_specs.json).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path as P

import common  # noqa: F401  (AXIBRIDGE_CONFIG_DIR, sys.path; before any axibridge import)

OUT = P(__file__).resolve().parents[1] / "data" / "syn_specs.json"
KIT = P(__file__).resolve().parents[1] / "data" / "kit_specs.json"


def _params(ps) -> list:
    return [{k: v for k, v in p.items() if k not in ("doc", "when")} for p in ps]


def specs() -> str:
    from axibridge.sources._synthesis import engine  # noqa: F401  (loads the kit with the app's hooks)
    from axibridge.sources._synthesis.kit import _relations, core
    gs = json.loads(KIT.read_text())
    d = core.describe()
    mods, differs = {}, []
    for kind, ms in d.items():
        have = {m["id"]: m for m in gs.get(kind, [])}
        for m in ms:
            mine = {"id": m["id"], "params": _params(m["params"])}
            if m["id"] in have:
                if have[m["id"]] != mine:
                    differs.append(f"{kind}:{m['id']}")
                continue
            mods.setdefault(kind, []).append(mine)
    rels = [{"id": r["id"], "phase": r["phase"], "params": _params(r["params"])} for r in _relations.relation_list()]
    from axibridge.sources._synthesis import devices as DV
    reg = DV._gs._registry()
    devs = [{"id": did, "family": reg[did].family, "place": c["place"],
             **({"side": c["side"]} if "side" in c else {}), **({"size": c["size"]} if "size" in c else {}),
             **({"set": c["params"]} if "params" in c else {}),
             "params": _params([p.to_json() for p in reg[did].params])}
            for did, c in DV._gs.CATALOGUE.items()]
    flex = sorted(DV._gs._flexoki())
    return json.dumps({"relations": rels, "modules": mods, "devices": devs, "device_inks": flex,
                       "shared_differs": differs}, indent=1) + "\n"


def main(argv) -> int:
    text = specs()
    if json.loads(text)["shared_differs"]:
        print("syn specs: shared modules differ between the kits:", json.loads(text)["shared_differs"])
        return 1
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"syn specs: {OUT} differs from the frozen Synthesis kit; re-run export_syn_specs.py and commit it")
            return 1
        print("syn specs: data/syn_specs.json matches the frozen Synthesis kit")
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
