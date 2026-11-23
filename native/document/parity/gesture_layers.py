"""Gesture Studies and Hand Drift layers drawn by the Rust engine equal the same layers kept by a Python `Session`.

The document draws a `gesture_studies` or `hand_drift` layer in Rust whenever the engine's port answers `Drawn`
(`native/document/src/gesture_route.rs`), and goes to the Python door otherwise. These scripts use only studies the
Rust engine draws, and run the Rust side with the door turned off (`AXIBRIDGE_NO_DOOR=1`), so a step that fell back to
Python would be refused there and fail the comparison: every layer compared here was drawn, completed (the library
pinned) and placed in Rust. The comparison is `docops.py`'s: the project JSON with its types, every layer's source
geometry as raw bits, the resolved drawing, undo and redo, refusals, revisions.

    .venv/bin/python native/document/parity/gesture_layers.py            # every script
    .venv/bin/python native/document/parity/gesture_layers.py NAME ...   # some scripts

Then the same scripts once more with the door on, plus a study Rust does not draw (Shape atlas) between them: the
decision is per request, and the mixed document still equals Python's.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path as P

HERE = P(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import docops  # noqa: E402  (imports common first: isolated config dir)
from docops import common  # noqa: E402


def study(sid: str) -> dict:
    from axibridge.sources._gesture_studies import studies as ST
    s = next(x for x in ST.builtin_studies() if x.id == sid)
    return s.model_dump(mode="json")


def scripts() -> dict[str, tuple[str, list]]:
    hd = study("hand_drift")
    danced = study("danced_chain")
    conv = study("conversation")
    chorus = study("chorus")
    swell = study("swell_sentence")
    leaf = study("leaf_miner")
    belt = study("morphing_belt")
    three = study("three_voices")
    fork = {**hd, "id": "hand_drift_fork", "label": "Hand Drift, forked", "version": 2,
            "recipe": {**hd["recipe"], "lines": 3, "route_per_line": "rotate"}}
    return {
        # The studies slices 1 to 4 port: added (the library pinned by complete_params, placed by the frame),
        # regenerated with new values (a coalesced run is one undo step), undone, regenerated as stored.
        "gesture-rust-studies": ("family", [
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": hd, "values": {"seed": 11, "regimes": "timing"}}},
            {"op": "regenerate", "id": "@-1", "params": {"study": hd, "values": {"seed": 12, "plateau": 0.3, "hand_1": "hokusai"}}},
            {"op": "regenerate", "id": "@-1", "params": {"study": hd, "values": {"seed": 13}}, "coalesce": True},
            {"op": "regenerate", "id": "@-1", "params": {"study": hd, "values": {"seed": 14}}, "coalesce": True},
            {"op": "undo"},
            {"op": "redo"},
            {"op": "regenerate", "id": "@-1", "params": None},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": danced, "values": {"seed": 5}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": conv, "values": {}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": swell, "values": {}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": leaf, "values": {}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": belt, "values": {}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": three, "values": {}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": fork, "values": {"seed": 3}}},
            {"op": "patch_layer", "id": "@-1", "patch": {"effects": [{"effect": "coherent_jitter", "params": {}}]}},
            {"op": "undo"}, {"op": "undo"},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": hd, "values": {"plateau": 9}}},  # refused
        ]),
        # A voices study kept as one layer (every voice; the bench keeps it as a group through the door), and one
        # voice of it, as a kept voice layer is regenerated.
        "gesture-rust-voices": ("family", [
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": chorus, "values": {}}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": chorus, "values": {}, "voice": 1}},
            {"op": "regenerate", "id": "@-1", "params": {"study": chorus, "values": {"seed": 77}, "voice": 2}},
            {"op": "undo"},
        ]),
        # The standalone Hand Drift generator: the seed rolled by the document, drawn by the study engine.
        "gesture-rust-hand-drift": ("family", [
            {"op": "add_generator_layer", "module": "hand_drift", "params": {}},
            {"op": "add_generator_layer", "module": "hand_drift", "params": {"lines": 3, "route_per_line": "shuffle", "seed": 41}},
            {"op": "regenerate", "id": "@-1", "params": {"lines": 2, "regimes": "field", "ink": "c", "seed": 41, "width": 120, "height": 90}},
            {"op": "undo"},
            {"op": "add_generator_layer", "module": "hand_drift", "params": {"regimes": "timing", "timing": "fluidity", "seed": 8}},
            {"op": "add_generator_layer", "module": "hand_drift", "params": {"lines": 99}},  # refused
        ]),
        # Portrait: the frame fitted onto the turned bed.
        "gesture-rust-portrait": ("family", [
            {"op": "update_project", "patch": {"view": "portrait"}},
            {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": hd, "values": {"seed": 3}}},
            {"op": "add_generator_layer", "module": "hand_drift", "params": {"seed": 9, "width": 200}},
            {"op": "update_project", "patch": {"view": "landscape"}},
        ]),
    }


def mixed() -> tuple[str, list]:
    """Rust and the door in one document, decided per request."""
    hd = study("hand_drift")
    shape = study("shape_atlas")
    return ("family", [
        {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": hd, "values": {"seed": 2}}},
        {"op": "add_generator_layer", "module": "gesture_studies", "params": {"study": shape, "values": {"seed": 4}}},
        {"op": "regenerate", "id": "@-1", "params": {"study": hd, "values": {"seed": 5}}},  # the Shape atlas layer becomes Hand Drift, in Rust
        {"op": "regenerate", "id": "@-2", "params": {"study": shape, "values": {"seed": 6}}},  # the Hand Drift layer becomes Shape atlas, in Python
        {"op": "undo"}, {"op": "undo"},
    ])


def main(argv: list[str]) -> int:
    docops.build_axdoc()
    common.load_modules()
    docops.SCR.mkdir(parents=True, exist_ok=True)
    table = scripts()
    names = [a for a in argv if a in table] or list(table)
    os.environ["AXIBRIDGE_NO_DOOR"] = "1"          # read by axdoc's door client only; Python's Session ignores it
    ok = all([docops.run_one(n, *table[n]) for n in names])
    del os.environ["AXIBRIDGE_NO_DOOR"]
    if not [a for a in argv if a in table]:
        ok = docops.run_one("gesture-mixed", *mixed()) and ok
    print("gesture layers drawn in Rust identical to Python's" if ok else "DIFFERENCES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
