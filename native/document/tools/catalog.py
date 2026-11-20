"""Write native/document/data/modules.json: every registered module as the inspector needs it,
generated from the Python registry so the native app renders module forms without Python
(native/DOCUMENT.md J step 5, risk H3).

    .venv/bin/python native/document/tools/catalog.py           # regenerate
    .venv/bin/python native/document/tools/catalog.py --check   # exit 1 when the file is stale

Each entry is the module's `/api/state` description (`registry.describe_modules`: schema,
defaults, label, description, available, listed, library categories, time axis, ...) plus what
the document's own operations read from the Python class:

* `orientation`: the source's portrait handling ("none" | "param" | "geometry" | null);
* `placement_frame`: true when the source overrides `placement_frame` (its new layers are
  fitted to a declared frame; the document then leaves adding such a layer to engine mode);
* `completes`: true when the module overrides `complete_params` (stored params pinned by
  the module; the document refuses to complete them without Python);
* `seed_top`: the `le` bound of an integer `seed` field (99999 without one), null when the
  source has no integer `seed` (`Session._rolled_seed`);
* `fields`: the params' field names (`"image" in Params.model_fields` and the like).

Machine-dependent state is pinned: a fresh, empty AXIBRIDGE_CONFIG_DIR, no autoconnect.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = HERE.parent / "data" / "modules.json"

os.environ["AXIBRIDGE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="axdoc-catalog-cfg-")
os.environ["AXIBRIDGE_NO_AUTOCONNECT"] = "1"
sys.path.insert(0, str(REPO))


def build() -> dict:
    from axibridge import registry
    from axibridge.registry import EffectModule, SourceModule, describe_modules

    registry.load_builtin_modules() if hasattr(registry, "load_builtin_modules") else None
    described = describe_modules()

    def extra(kind: str, mid: str) -> dict:
        inst = registry.get_source(mid) if kind == "source" else registry.get_effect(mid)
        cls = type(inst)
        base = SourceModule if kind == "source" else EffectModule
        fields = list(inst.Params.model_fields)
        out = {
            "fields": fields,
            "completes": getattr(cls, "complete_params", None) is not getattr(base, "complete_params", None),
        }
        if kind == "source":
            seed = inst.Params.model_fields.get("seed")
            top = None
            if seed is not None and seed.annotation is int:
                top = 99999
                for meta in seed.metadata:
                    top = getattr(meta, "le", None) or top
            out.update({
                "orientation": getattr(inst, "orientation", None),
                "placement_frame": getattr(cls, "placement_frame", None) is not getattr(base, "placement_frame", None),
                "seed_top": top,
            })
        return out

    sources = [{**d, **extra("source", d["id"])} for d in described["sources"]]
    effects = [{**d, **extra("effect", d["id"])} for d in described["effects"]]
    return {
        "generated_by": "native/document/tools/catalog.py (do not edit; regenerate)",
        "sources": sources,
        "effects": effects,
    }


def text() -> str:
    return json.dumps(build(), indent=1, sort_keys=False, ensure_ascii=False) + "\n"


def main() -> int:
    new = text()
    if "--check" in sys.argv:
        old = OUT.read_text() if OUT.exists() else ""
        if old != new:
            print(f"STALE: {OUT.relative_to(REPO)} differs from the Python registry; "
                  f"run .venv/bin/python native/document/tools/catalog.py")
            return 1
        print(f"catalog fresh: {OUT.relative_to(REPO)}")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(new)
    data = json.loads(new)
    print(f"wrote {OUT.relative_to(REPO)}: {len(data['sources'])} sources, {len(data['effects'])} effects, "
          f"{len(new) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
