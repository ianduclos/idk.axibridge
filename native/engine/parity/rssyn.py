"""Synthesis parity: the Rust player (`src/gesture/synth.rs`, `synrel*.rs`) against the Python bench.

    .venv/bin/python native/engine/parity/rssyn.py              # every case
    .venv/bin/python native/engine/parity/rssyn.py --quick      # a few cases
    .venv/bin/python native/engine/parity/rssyn.py -v           # one line per case
    .venv/bin/python native/engine/parity/rssyn.py --only TEXT  # the cases whose label contains TEXT
    .venv/bin/python native/engine/parity/rssyn.py --group NAME # one group: fixtures, sealed, aware, score, pins, raise, listen, ccolour, morph, devices, process, events
    .venv/bin/python native/engine/parity/rssyn.py --gfast      # Gesture Studies' fast mode ON in the engine (the default the app runs)

The Python side is what the bench and a kept layer run: `SynthesisSource().generate(SynthesisParams(**p))`
with its `preview_styles` and `preview_extra`, every cache cleared first (the executor's per-layer cache
changes `cache_hits`, never a line). The Rust side is `synth::generate` through `target/release/synth-run`,
coordinates crossing as raw little-endian f64. A case passes when the document is identical (layers, ids,
names, colours, frame, `source`, paths, `filled`, every coordinate as IEEE-754 bits), the style runs are
equal, the extra is equal less its timing (`seconds`), and the normalised score Rust validated equals
Python's. A case where Python raises must fail in Rust too; a case Rust answers "not ported" is counted
and not compared (the door draws it), unless its label says it must draw.

The harness pins `AXENGINE_GFAST=0` (`common.py`): bit-identity is the exact path's. `--gfast` runs the
engine in the fast mode and reports per case whether it is still identical and, if not, how far it moved.
"""
from __future__ import annotations

import copy
import json
import os
import random
import struct
import subprocess
import sys
import time

import common  # noqa: F401  (AXIBRIDGE_CONFIG_DIR, sys.path; before any axibridge import)

import numpy as np

BIN = common.ENGINE / "target" / "release" / "synth-run"
FIXTURES = common.REPO / "tests" / "fixtures" / "synthesis"
FRAME = [250.0, 175.0]

#: cases whose drawing parts from Python's for a recorded reason: reported KNOWN, not FAIL
KNOWN_DIVERGENT: dict[str, str] = {}


def build() -> None:
    subprocess.run(["cargo", "build", "--release", "--bin", "synth-run"], cwd=common.ENGINE, check=True,
                   env={**os.environ, "PATH": "/opt/homebrew/opt/rustup/bin:" + os.environ["PATH"]})


# ---------------------------------------------------------------------------
# cases
# ---------------------------------------------------------------------------

def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())["score"]


def sealed_score(study_id: str, seed: int | None) -> dict:
    from axibridge.synthesis_api import _sealed_score
    return _sealed_score(study_id, seed)


def hand(h: str, **kw) -> dict:
    return {"voice": {"id": "hand", "hand": h, **kw}}


def lines_layer(lid, lines, **kw) -> dict:
    return {"id": lid, "role": kw.pop("role", "line"), "pen": kw.pop("pen", "black"), "lines": lines, **kw}


def wavy(rnd: random.Random, n=3, frame=FRAME) -> list:
    W, H = frame
    out = []
    for _ in range(n):
        x0, y0 = rnd.uniform(10, W - 10), rnd.uniform(10, H - 10)
        a = rnd.uniform(0, 2 * np.pi)
        pts = []
        L = rnd.uniform(60, 220)
        k = rnd.uniform(0.02, 0.12)
        for i in range(int(L / 1.5)):
            s = i * 1.5
            a2 = a + 0.8 * np.sin(k * s + rnd.random())
            x0 += 1.5 * np.cos(a2)
            y0 += 1.5 * np.sin(a2)
            pts.append([round(min(max(x0, 1), W - 1), 3), round(min(max(y0, 1), H - 1), 3)])
        out.append(pts)
    return out


AWARE = ["crossing", "sympathy", "hesitate", "accompany", "make_room", "cross", "yield"]


def aware_cases(quick: bool) -> list[tuple[str, dict]]:
    out = []
    rnd = random.Random(16)
    hands = ["matisse", "hokusai", "trail_miner", "ingres", "river_bend", "shikasta", "lichtenberg"]
    for i in range(3 if quick else 12):
        h1, h2, h3 = rnd.sample(hands, 3)
        kinds = rnd.sample(AWARE, rnd.randint(1, 4))
        score = {"version": 2, "frame": FRAME, "seed": rnd.randrange(1, 99999), "label": f"aware {i}",
                 "layers": [{"id": "A", "role": "speaker", "pen": rnd.choice(["black", "red", "blue"]), "part": hand(h1)},
                            {"id": "B", "role": "listener", "pen": rnd.choice(["black", "orange", "cyan"]), "part": hand(h2)},
                            lines_layer("C", wavy(rnd, rnd.randint(1, 4)), pen="green"),
                            {"id": "D", "role": "line", "pen": "purple", "part": hand(h3)}],
                 "relations": [{"id": f"R{j}", "kind": k, "src": "*", "dst": "*"} for j, k in enumerate(kinds)]}
        out.append((f"aware random {i} {'+'.join(kinds)}", {"score": score}))
    base = {"version": 2, "frame": FRAME, "seed": 4242, "label": "two lines",
            "layers": [{"id": "A", "role": "speaker", "pen": "black", "part": hand("matisse")},
                       {"id": "B", "role": "listener", "pen": "red", "part": hand("hokusai")}],
            "relations": []}

    def rel(label, kind, params=None, **kw):
        s = copy.deepcopy(base)
        s["relations"] = [{"id": "X", "kind": kind, "src": "A", "dst": "B", **({"params": params} if params else {}), **kw}]
        out.append((label, {"score": s}))

    for k in AWARE:
        rel(f"aware {k} defaults", k)
    for b in ("later", "dst", "src", "shorter"):
        rel(f"sympathy bends {b}", "sympathy", {"bends": b, "gain": 2.0, "reach": 8.0})
    rel("sympathy reach 20 sigma 10", "sympathy", {"reach": 20.0, "sigma": 10.0, "smooth": 3.0})
    rel("crossing all gap_under", "crossing", {"weights": {"gap_under": 1.0}})
    rel("crossing all gap_over", "crossing", {"weights": {"gap_over": 1.0}})
    rel("crossing all stop", "crossing", {"weights": {"stop": 1.0}, "stop_max": 200.0, "min_left": 2.0})
    rel("crossing all sympathy", "crossing", {"weights": {"sympathy": 1.0}, "lean": 4.0, "reach": 10.0})
    rel("crossing streak 0.95 jitter 0.9", "crossing", {"streak": 0.95, "jitter": 0.9})
    rel("crossing pen_from marks", "crossing", {"pen_from": "marks", "w_gap_over": 1.0})
    rel("crossing tangle 0 min_dash 0", "crossing", {"tangle": 0.0, "min_dash": 0.0, "min_piece": 0.2})
    rel("crossing min_sep 10", "crossing", {"min_sep": 10.0})
    rel("crossing budget 3", "crossing", budget=3)
    rel("crossing budget 0", "crossing", budget=0)
    rel("crossing p 0.5", "crossing", p=0.5)
    rel("crossing own seed", "crossing", seed=77)
    rel("yield gap 3 pen 1", "yield", {"gap": 3.0, "pen": 1.0})
    rel("cross min_sep 5", "cross", {"min_sep": 5.0})
    rel("hesitate amp 1.5 wave 0.4", "hesitate", {"amp": 1.5, "wave": 0.4, "reach": 15.0})
    rel("hesitate before 0 after 0", "hesitate", {"before": 0.0, "after": 0.0, "reach": 8.0})
    rel("accompany reach 20 chance 1", "accompany", {"reach": 20.0, "chance": 1.0, "angle": 60.0, "hold": 80.0})
    rel("make_room room 10 strength 1", "make_room", {"room": 10.0, "strength": 1.0, "clear": 0.5})
    rel("make_room join 0", "make_room", {"room": 8.0, "join": 0.0})
    # budget groups, filters, wildcards
    s = copy.deepcopy(base)
    s["layers"].append({"id": "C", "role": "found", "pen": "blue", "part": hand("trail_miner")})
    s["layers"].append({"id": "U", "role": "unseen", "lines": wavy(random.Random(3), 2)})
    s["layers"].append({"id": "E", "role": "made", "pen": "magenta", "part": hand("ingres")})
    s["budget_groups"] = {"g": 4}
    s["relations"] = [{"id": "R0", "kind": "crossing", "src": "*", "dst": "*", "budget_group": "g"},
                      {"id": "R1", "kind": "crossing", "src": "*", "dst": "E", "budget_group": "g", "budget": 2},
                      {"id": "R2", "kind": "sympathy", "src": "*", "dst": "*", "except": ["C"]},
                      {"id": "R3", "kind": "hesitate", "src": "U", "dst": "*", "dst_roles": ["made", "listener"]},
                      {"id": "R4", "kind": "make_room", "src": "*", "dst": "*", "src_not_roles": ["found"]},
                      {"id": "R5", "kind": "accompany", "src": "A", "dst": "*", "p": 0.7}]
    out.append(("score groups filters unseen", {"score": s}))
    for show_layer in ("A", "E"):
        out.append((f"score show layer {show_layer}", {"score": s, "show": "layer", "layer": show_layer}))
    return out


def score_cases(quick: bool) -> list[tuple[str, dict]]:
    out = []
    rnd = random.Random(5)
    s = {"version": 2, "frame": [200.0, 150.0], "seed": 9, "margin": 12.0, "label": "regions",
         "renderer": {"id": "wire", "pen": 0.6},
         "base": {"lines": wavy(rnd, 2, (200.0, 150.0))},
         "layers": [{"id": "A", "role": "speaker", "pen": "black", "region": [10, 10, 90, 60], "part": hand("matisse")},
                    {"id": "B", "role": "listener", "pen": "red", "region": [100, 70, 90, 70], "seed": 1234,
                     "part": {**hand("hokusai"), "renderer": {"id": "wire", "pen": 1.2}}},
                    lines_layer("L", wavy(rnd, 2, (200.0, 150.0)), pen="blue", renderer={"id": "wire", "pen": 0.25})],
         "relations": [{"id": "B1", "kind": "crossing", "src": "base", "dst": "*"},
                       {"id": "B2", "kind": "sympathy", "src": "*", "dst": "L"}]}
    out.append(("score base regions renderers", {"score": s}))
    out.append(("score default (no params)", {}))
    out.append(("score default score", {"score": {"version": 2, "frame": [250.0, 175.0], "seed": 16001, "label": "one line",
                                                    "layers": [{"id": "L0", "role": "speaker", "pen": "black", "label": "matisse speaks",
                                                                "part": {"voice": {"id": "hand", "hand": "matisse"}}}],
                                                    "relations": []}}))
    for sd in ([1, 77, 31337] if quick else [1, 77, 31337, 2**31 - 1, 0]):
        out.append((f"score seed {sd}", {"score": {"version": 2, "seed": sd, "layers": [{"id": "A", "part": hand("ingres")},
                                                                                      {"id": "B", "part": hand("matisse")}],
                                                    "relations": [{"id": "X", "kind": "crossing"}]}}))
    # nib, swell and other kit renderers on a layer
    for r in ({"id": "nib"}, {"id": "nib", "style": "broad"}, {"id": "swell"}, {"id": "restate"}, {"id": "dev_beads"}):
        out.append((f"score renderer {r['id']} {r.get('style', '')}", {"score": {
            "version": 2, "seed": 3, "layers": [{"id": "A", "part": {**hand("matisse"), "renderer": r}},
                                                {"id": "B", "pen": "red", "part": hand("hokusai")}],
            "relations": [{"id": "X", "kind": "crossing", "src": "A", "dst": "B"}]}}))
    # the place modulator (listen writer's speakers)
    for i, pl in enumerate([{"id": "place"}, {"id": "place", "centre": [120, 80], "align": 30, "tilt": 12.5},
                            {"id": "place", "turn_by": "absolute", "align": 90, "box": [20, 20, 120, 100], "margin": 3},
                            {"id": "place", "longest": False, "step": 0.0, "margin": 40},
                            {"id": "place", "step": 2.5, "centre": [10, 10]}]):
        out.append((f"score place {i}", {"score": {
            "version": 2, "seed": 11 + i, "layers": [{"id": "A", "part": {**hand("hokusai"), "modulators": [pl]}},
                                                     {"id": "B", "pen": "blue", "part": {**hand("matisse"), "modulators": [pl]}}],
            "relations": [{"id": "X", "kind": "crossing"}, {"id": "Y", "kind": "sympathy"}]}}))
    return out


def pin_cases(quick: bool) -> list[tuple[str, dict]]:
    """Scores with locked layers, made by Python's own `pin` (the bench's Lock)."""
    from axibridge.sources._synthesis import engine as EN
    from axibridge.sources._synthesis import frozen_library as FL
    lib = FL.FrozenLibrary()
    out = []
    s = {"version": 2, "frame": FRAME, "seed": 515, "label": "pins",
         "layers": [{"id": "A", "role": "speaker", "pen": "black", "part": hand("matisse")},
                    {"id": "B", "role": "listener", "pen": "red", "part": hand("hokusai")},
                    {"id": "C", "role": "line", "pen": "blue", "part": hand("trail_miner")}],
         "relations": [{"id": "X", "kind": "crossing", "src": "*", "dst": "*"},
                       {"id": "Y", "kind": "make_room", "src": "*", "dst": "*"}]}
    for ids in (["A"], ["B"], ["A", "C"]):
        pinned = EN.pin(s, ids, lib=lib)
        out.append((f"pins {'+'.join(ids)}", {"score": pinned}))
        ed = copy.deepcopy(pinned)
        ed["seed"] = 516
        out.append((f"pins {'+'.join(ids)} new seed", {"score": ed}))
    return out


def sealed_cases(quick: bool) -> list[tuple[str, dict]]:
    from axibridge.sources._gesture_studies import studies as ST
    out = []
    slow = {"shape_atlas", "ledger_straight"}
    for s in ST.builtin_studies():
        if s.engine != "kit" or s.id in ("listen", "arch"):
            continue
        if quick and s.id not in ("leaf_miner", "morphing_belt", "bold_swell"):
            continue
        for seed in ([None] if (quick or s.id in slow) else [None, 7]):
            out.append((f"sealed {s.id} seed {seed}", {"score": sealed_score(s.id, seed)}))
    # a sealed layer beside a line, the line crossing it (its marks re-rendered by inner part)
    sc = sealed_score("leaf_miner", None)
    sc["layers"] = [{"id": "A", "role": "line", "pen": "red", "part": hand("matisse")}, *sc["layers"]]
    W, H = sc["frame"]
    sc["layers"][1]["region"] = [0.2 * W, 0.15 * H, 0.6 * W, 0.7 * H]
    sc["margin"] = 5.0
    sc["relations"] = [{"id": "X", "kind": "crossing", "src": "A", "dst": "S", "params": {"weights": {"gap_under": 1.0}}}]
    out.append(("sealed leaf_miner cut by a line", {"score": sc}))
    return out


def fixture_cases(quick: bool) -> list[tuple[str, dict]]:
    out = []
    for f in sorted(FIXTURES.glob("*.json")):
        out.append((f"fixture {f.stem}", {"score": json.loads(f.read_text())["score"]}))
    return out


def raise_cases(quick: bool) -> list[tuple[str, dict]]:
    ok = {"version": 2, "seed": 1, "layers": [{"id": "A", "part": hand("matisse")}, {"id": "B", "part": hand("hokusai")}],
          "relations": [{"id": "X", "kind": "crossing"}]}

    def bad(label, edit, **params):
        s = copy.deepcopy(ok)
        edit(s)
        return (f"raises {label}", {"score": s, **params})

    return [
        bad("unknown top key", lambda s: s.update(colour=1)),
        bad("version 1", lambda s: s.update(version=1)),
        bad("frame 5", lambda s: s.update(frame=[5, 100])),
        bad("frame 700", lambda s: s.update(frame=[700, 100])),
        bad("seed float", lambda s: s.update(seed=1.5)),
        bad("seed negative", lambda s: s.update(seed=-1)),
        bad("margin big", lambda s: s.update(margin=100)),
        bad("no layers", lambda s: s.update(layers=[])),
        bad("duplicate id", lambda s: s["layers"].append({"id": "A", "part": hand("ingres")})),
        bad("id star", lambda s: s["layers"][0].update(id="*")),
        bad("two kinds", lambda s: s["layers"][0].update(lines=[[[0, 0], [1, 1]]])),
        bad("region outside", lambda s: s["layers"][0].update(region=[200, 100, 100, 100])),
        bad("unknown voice", lambda s: s["layers"][0].update(part={"voice": {"id": "nope"}})),
        bad("unknown hand", lambda s: s["layers"][0].update(part=hand("nobody"))),
        bad("unknown relation", lambda s: s["relations"].append({"id": "Y", "kind": "nope"})),
        bad("relation bad param", lambda s: s["relations"].append({"id": "Y", "kind": "crossing", "params": {"zz": 1}})),
        bad("relation param bound", lambda s: s["relations"].append({"id": "Y", "kind": "crossing", "params": {"gap": 99}})),
        bad("relation src missing", lambda s: s["relations"].append({"id": "Y", "kind": "crossing", "src": "Q"})),
        bad("relation p 2", lambda s: s["relations"].append({"id": "Y", "kind": "crossing", "p": 2})),
        bad("relation filter without star", lambda s: s["relations"].append({"id": "Y", "kind": "crossing", "src": "A", "dst": "B",
                                                                               "except": ["A"]})),
        bad("budget group missing", lambda s: s["relations"].append({"id": "Y", "kind": "crossing", "budget_group": "g"})),
        bad("lines short", lambda s: s["layers"].append({"id": "L", "lines": [[[0, 0]]]})),
        bad("layer without geometry", lambda s: s["layers"].append({"id": "E"})),
        bad("show layer missing", lambda s: None, show="layer", layer="Q"),
        bad("show layer without id", lambda s: None, show="layer"),
        bad("layer without show", lambda s: None, layer="A"),
        bad("show measure without devices", lambda s: None, show="measure"),
        bad("pen not flexoki", lambda s: s["layers"][0].update(pen="pink")),
        bad("extra param", lambda s: None, colour="red"),
        bad("too many layers", lambda s: s.update(layers=[{"id": f"L{i}", "part": hand("matisse")} for i in range(25)])),
    ]


def writer_scores(writer: str, seeds, params: dict | None = None) -> list[tuple[str, dict]]:
    """Scores a writer composes (Python: writers stay behind the door), at these seeds."""
    from axibridge.sources._synthesis import engine as EN
    from axibridge.sources._synthesis import frozen_library as FL
    lib = FL.FrozenLibrary()
    out = []
    for sd in seeds:
        try:
            score = EN.compose(writer, lib=lib, frame=FRAME, seed=sd, params=dict(params or {}))
        except Exception as e:  # noqa: BLE001 — a writer that raises is Python's (GESTURE-PORT.md (a))
            print(f"  note: writer {writer} seed {sd} raises in Python: {type(e).__name__}: {str(e)[:80]}")
            continue
        score.setdefault("label", writer)
        extra = "".join(f" {k}={v}" for k, v in (params or {}).items())
        out.append((f"writer {writer} seed {sd}{extra}", {"score": score}))
    return out


def listen_cases(quick: bool) -> list[tuple[str, dict]]:
    out = writer_scores("listen", [1, 2, 3] if quick else [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987, 1597,
                                                           15102, 15105, 15106, 99999])
    # one relation at a time, its params forked, on a speaker + listener score
    base = {"version": 2, "frame": FRAME, "seed": 333, "label": "listen relations",
            "layers": [{"id": "S", "role": "speaker", "pen": "black", "part": {**hand("hokusai", length=4.0),
                                                                                "modulators": [{"id": "place", "centre": [125, 87]}]}},
                       {"id": "T", "role": "speaker", "pen": "blue", "part": hand("matisse", length=3.0)},
                       {"id": "L", "role": "listener", "pen": "red", "part": hand("trail_miner", length=2.0)}],
            "relations": []}
    forks = [("imitate", {}), ("imitate", {"heard": "src"}), ("imitate", {"heard": "orange", "gap_mm": [8.0, 12.0]}),
             ("imitate", {"box": [20, 20, 200, 130], "margin": 2.0, "flow_deg": 90.0}),
             ("exaggerate", {}), ("exaggerate", {"gain": [3.0, 5.0], "scale": [1.0, 1.1], "heard": "src"}),
             ("translate", {}), ("translate", {"style": "ruled"}), ("translate", {"style": "meander"}),
             ("translate", {"style": "hand", "heard": "green"}), ("refuse", {}), ("refuse", {"halo": [8.0, 12.0], "heard": "src"}),
             ("refuse", {"box": [30, 30, 150, 100], "margin": 0.0, "heard": "magenta"})]
    for kind, params in (forks[:4] if quick else forks):
        s = copy.deepcopy(base)
        s["relations"] = [{"id": "R", "kind": kind, "src": "S", "dst": "L", "params": params},
                          {"id": "X", "kind": "crossing", "src": "*", "dst": "*"}]
        out.append((f"listen {kind} {json.dumps(params, sort_keys=True)}", {"score": s}))
    later = [("echo", {}), ("echo", {"len_mm": [10.0, 30.0], "dist_mm": [10.0, 200.0], "margin": 0.0}),
             ("calm", {}), ("calm", {"gain": [0.0, 0.05], "len_mm": [60.0, 150.0]}),
             ("nest", {}), ("nest", {"crook_mm": [3.0, 40.0], "len_mm": [10.0, 30.0]}),
             ("bind", {}), ("bind", {"second": "src", "dist_mm": [2.0, 400.0]}), ("bind", {"second": "red", "dist_mm": [2.0, 600.0]})]
    for kind, params in (later[:3] if quick else later):
        s = copy.deepcopy(base)
        s["layers"].append({"id": "E", "role": kind, "pen": "purple"})
        src = ["S", "T"] if kind == "bind" else "S"
        s["relations"] = [{"id": "R", "kind": kind, "src": src, "dst": "E", "params": params},
                          {"id": "X", "kind": "crossing", "src": "*", "dst": "*"}]
        out.append((f"listen {kind} {json.dumps(params, sort_keys=True)}", {"score": s}))
    for flip in ("", "S", "L"):
        s = copy.deepcopy(base)
        s["layers"].insert(2, {"id": "V", "role": "mask", "pen": "black", "lines": [[[100, 50], [160, 60], [150, 120]]]})
        s["relations"] = [{"id": "M", "kind": "mask", "src": "V", "dst": "*", "not_roles": ["mask"],
                           "params": {"polygon": [90, 40, 170, 50, 160, 130, 95, 120], "flip": flip}}]
        out.append((f"listen mask flip {flip!r}", {"score": s}))
    # a listener whose source was cut first (pieces rejoined by mid), and an unplaced one
    s = copy.deepcopy(base)
    s["relations"] = [{"id": "X", "kind": "crossing", "src": "S", "dst": "T", "params": {"weights": {"gap_under": 0.5, "gap_over": 0.5}}},
                      {"id": "R", "kind": "imitate", "src": "T", "dst": "L"}]
    out.append(("listen imitate a cut source", {"score": s}))
    s = copy.deepcopy(base)
    s["relations"] = [{"id": "R", "kind": "imitate", "src": "S", "dst": "L", "params": {"len_mm": [390.0, 400.0]}}]
    out.append(("listen unplaced", {"score": s}))
    return out


def _drop(score: dict, kinds: set) -> dict:
    s = copy.deepcopy(score)
    s["relations"] = [r for r in s["relations"] if r["kind"] not in kinds]
    return s


CC_SEEDS = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987, 1597, 4545, 15045, 99999]


def ccolour_cases(quick: bool) -> list[tuple[str, dict]]:
    """The ccolour and arch writers' scores (slice C), and each relation on its own. A label holding
    "[draw]" must draw in Rust (a "not ported" answer is a FAIL)."""
    seeds = CC_SEEDS[:3] if quick else CC_SEEDS
    out = []
    for w in ("ccolour", "arch"):
        ws = writer_scores(w, seeds)
        out += ws
        # without catch (slice C, part 1): paste, answer, cover, cover_cut, steer, flicker and the pens
        for label, p in ws:
            # (slice C2: ccolour's writer's gmorph, passage and morph_handover voices draw in Rust too)
            tag = " [draw]"
            out.append((f"{label} nocatch{tag}", {"score": _drop(p["score"], {"catch"})}))
    out += [(f"fixture {n}", {"score": fixture(n)}) for n in ("arch-15045", "ccolour-4545")]
    base = {"version": 2, "frame": FRAME, "seed": 4242, "label": "ccolour relations",
            "layers": [{"id": "Fs", "role": "unseen", "pen": "red-400", "region": [20, 30, 200, 110],
                        "part": hand("river_bend", length=5.0)},
                       {"id": "F", "role": "found", "pen": "red-400", "renderer": {"id": "wire", "pen": 0.35}},
                       {"id": "M0", "role": "made", "pen": "blue", "region": [10, 20, 160, 120], "part": hand("trail_miner", length=3.0)},
                       {"id": "M1", "role": "made", "pen": "black", "region": [60, 40, 170, 120], "part": hand("hokusai", length=2.5)}],
            "relations": [{"id": "P", "kind": "paste", "src": "Fs", "dst": "F",
                           "params": {"from_box": [20, 30, 200, 110], "to": [125, 87, 200, 110, 12.0], "kind": "river"}}]}
    forks = [("paste clip", []),
             ("paste whole", [("P", {"mode": "whole", "to": [125, 87, 300, 160, -20.0]})]),
             ("paste keep", [("P", {"mode": "keep"})]),
             ("answer call", [{"id": "A", "kind": "answer", "src": "M0", "dst": "M1"}]),
             ("answer call refuse", [{"id": "A", "kind": "answer", "src": "M0", "dst": "M1", "params": {"answer_p": 0.0}}]),
             ("answer call box", [{"id": "A", "kind": "answer", "src": ["F", "M0"], "dst": "M1",
                                   "params": {"box": [60, 40, 170, 120], "trace_mm": 30.0, "ride_gap": 2.0}}]),
             ("answer carry call", [{"id": "A", "kind": "answer", "src": "M0", "dst": "M1"},
                                    {"id": "C", "kind": "carry", "src": "*", "dst": "*", "params": {"what": "call", "p": 1.0}}]),
             ("touch", [{"id": "T", "kind": "touch", "src": "*", "dst": "*", "params": {"touched": "made", "p": 1.0, "reach": 2.0}}]),
             ("contain", [{"id": "K", "kind": "contain", "src": "F", "dst": "*", "params": {"rect": [120, 90, 60, 50, 10.0], "p": 1.0}}]),
             ("spill", [{"id": "K", "kind": "spill", "src": "F", "dst": "*", "params": {"rect": [120, 90, 60, 50, 10.0], "p": 1.0}}]),
             ]
    for label, edit in (forks[:4] if quick else forks):
        s = copy.deepcopy(base)
        for e in edit:
            if isinstance(e, tuple):
                next(r for r in s["relations"] if r["id"] == e[0])["params"].update(e[1])
            else:
                s["relations"].append(e)
        out.append((f"cc {label} [draw]", {"score": s}))
    # the cover: on the found and made so far, cutting what lies under it
    s = copy.deepcopy(base)
    s["layers"].append({"id": "C", "role": "cover", "pen": "red-400", "renderer": {"id": "wire", "pen": 0.25}})
    s["relations"] += [{"id": "CV", "kind": "cover", "src": "*", "dst": "C", "params": {"made_share": 0.0}},
                       {"id": "CC", "kind": "cover_cut", "src": "*", "dst": "C"}]
    out.append(("cc cover cut made [draw]", {"score": s}))
    s2 = copy.deepcopy(s)
    s2["relations"][-2]["params"] = {"breaks": False, "wh": [40.0, 60.0]}
    out.append(("cc cover cut found [draw]", {"score": s2}))
    # steer: one source; two with a zone and its pen; a tempo
    st = {"version": 2, "frame": FRAME, "seed": 777, "label": "steer",
          "layers": [{"id": "Ts", "role": "unseen", "pen": "red-400", "region": [0, 0, 250, 175],
                      "part": {"voice": {"id": "drift", "hands": ["lichtenberg", "matisse"], "length": 10.0, "joins": "chain"}}},
                     {"id": "Cs", "role": "unseen", "pen": "red-400", "region": [0, 0, 250, 175], "part": hand("meander69", length=9.0)},
                     {"id": "K", "role": "container", "pen": "green", "lines": [[[100, 60], [170, 60], [170, 120], [100, 120], [100, 60]]]},
                     {"id": "T", "role": "traverse", "pen": "blue", "renderer": {"id": "nib", "style": "e", "pen": 0.3}}],
          "relations": []}
    for label, params, src in [("steer", {"a": [12, 110], "b": [238, 100], "via": [95, 112], "zoom": 0.43}, "Ts"),
                               ("steer timing", {"a": [12, 110], "b": [238, 100], "timing": "staccato", "seed": 9}, "Ts"),
                               ("steer zone", {"a": [12, 40], "b": [238, 150], "zone": [135, 90, 70, 60, 0.0], "depth": 0.3}, ["Ts", "Cs", "K"])]:
        s = copy.deepcopy(st)
        s["relations"] = [{"id": "S", "kind": "steer", "src": src, "dst": "T", "params": params}]
        out.append((f"cc {label} [draw]", {"score": s}))
    # flicker: figures from a revisit_glyph host surface on made lines
    s = copy.deepcopy(base)
    s["layers"] += [{"id": "FLs", "role": "unseen", "pen": "black", "region": [0, 0, 175, 175],
                     "part": {"voice": {"id": "revisit_glyph", "trail": "particles", "host": "rfoot"}}},
                    {"id": "FL", "role": "flicker", "pen": "black", "renderer": {"id": "nib", "style": "c+e", "pen": 0.3}}]
    s["relations"].append({"id": "FK", "kind": "flicker", "src": ["FLs", "M0", "M1"], "dst": "FL", "params": {"n": 3}})
    out.append(("cc flicker [draw]", {"score": s}))
    # answer by stress: the chorus
    pros = {"id": "prosody", "rhythm": "phrase"}
    s = {"version": 2, "frame": FRAME, "seed": 31, "label": "chorus",
         "layers": [{"id": "A", "role": "made", "pen": "black", "part": {**hand("shikasta", length=1.5), "modulators": [pros], "renderer": {"id": "swell"}}},
                    {"id": "B", "role": "made", "pen": "red", "part": {**hand("matisse", length=1.5), "modulators": [pros], "renderer": {"id": "swell"}}}],
         "relations": [{"id": "AN", "kind": "answer", "src": "A", "dst": "B", "params": {"by": "stress"}}]}
    out.append(("cc answer stress [draw]", {"score": s}))
    s = copy.deepcopy(s)
    s["relations"][0]["params"] = {"by": "stress", "listen_by": "time"}
    out.append(("cc answer stress time [draw]", {"score": s}))
    return out


def _voice_score(seed: int, voice: dict, region=(10, 10, 230, 150), renderer=None, label="morph") -> dict:
    layer = {"id": "V", "role": "made", "pen": "black", "region": list(region), "part": {"voice": voice}}
    if renderer:
        layer["part"]["renderer"] = renderer
    return {"version": 2, "frame": FRAME, "seed": seed, "label": label, "layers": [layer], "relations": []}


def morph_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice C2: the ccolour writer's voices on their own (gmorph, morph_handover, passage), every dial
    forked. Each must draw in Rust."""
    writer_g = {"sign": [0.0, 0.0, 0.35, -1.0, 0.5, 0.6, 0.8, 1.0, 1.0, -0.5],
                "gain": [0.0, 1.0, 0.4, 2.2, 0.7, 0.8, 1.0, 2.6]}
    gm = [("gmorph default", {}),
          ("gmorph writer", {**writer_g}),
          ("gmorph writer meander69", {**writer_g, "hand": "meander69"}),
          ("gmorph span turn", {"span": [0.0, 0.1, 1.0, 0.9], "turn": [0.0, 0.9, 0.6, 0.2], "length": 6.0}),
          ("gmorph corners sharp", {"corners": [0.0, 0.0, 0.5, 6.0], "sharp": [0.0, 0.0, 1.0, 1.0], "hand": "fly_open"}),
          ("gmorph coil loops", {"sign": [0.0, -1.0], "turn": [0.0, 0.8], "loop_rad": 4.0, "hand": "hokusai"}),
          ("gmorph zigzag corners", {"sign": [0.0, 1.0], "corners": [0.0, 3.0], "hand": "meander69", "knn": 8}),
          ("gmorph pull r", {"pull": [0.0, 0.0, 1.0, 0.6], "r": [0.0, 0.0, 0.5, 2.0, 1.0, 1.0], "hold": 0.1,
                             "focus": 0.05, "scale_mm": 60.0, "step": 0.5}),
          ("gmorph one knot", {"gain": [0.5, 1.8], "span": [0.3, 0.2], "length": 3.0, "hand": "dance_staccato"}),
          ]
    out = []
    for i, (label, kw) in enumerate(gm[:3] if quick else gm):
        out.append((f"{label} [draw]", {"score": _voice_score(100 + i, {"id": "gmorph", **kw})}))
    out.append(("gmorph nib [draw]", {"score": _voice_score(7, {"id": "gmorph", **writer_g}, renderer={"id": "nib"})}))
    ho = [("handover default", {}),
          ("handover writer river_belt", {"hands": ["river_belt", "fly_open"], "rows": 1}),
          ("handover order windows", {"order": "corner,length", "windows": [0.1, 0.4, 0.5, 0.9], "ease": 3.0,
                                      "hands": ["hokusai", "meander69"]}),
          ("handover route rows", {"route": [0.1, 0.1, 0.9, 0.3, 0.2, 0.8, 0.9, 0.9], "ahead": 15.0, "band": 8.0,
                                   "chunk": 4, "K": 6, "pull": 6.0, "clear": 2.0, "step": 0.5}),
          ("handover rows 3", {"rows": 3, "R_mm": 60.0, "run": 8.0, "max_mm": 1500.0}),
          ("handover tokens", {"mode": "tokens", "rows": 2}),
          ("handover average", {"mode": "average", "rows": 2}),
          ]
    for i, (label, kw) in enumerate(ho[:2] if quick else ho):
        out.append((f"{label} [draw]", {"score": _voice_score(200 + i, {"id": "morph_handover", **kw})}))
    pa = [("passage writer", {"opening": "none", "rows": 1, "max_mm": 400.0}),
          ("passage rows 2", {"opening": "none", "max_mm": 900.0}),
          ("passage erratic many", {"opening": "none", "erratic": 0.9, "many": 0.9, "specimen": 0.0, "section_length": 6.0,
                                    "max_mm": 700.0}),
          ("passage specimen split", {"opening": "none", "specimen": 1.0, "many": 0.0, "erratic": 0.1, "asym": 0.0,
                                      "max_mm": 700.0}),
          ("passage malleable", {"opening": "none", "malleable": 1.0, "section_length": 10.0, "max_mm": 700.0}),
          ("passage recall", {"opening": "none", "rows": 4, "recall": 30.0, "recall_gap": 40.0, "aware": 1.0,
                              "band": 6.0, "max_mm": 1500.0}),
          ("passage unaware small K", {"opening": "none", "aware": 0.0, "K": 3, "chunk": 2, "step": 0.6, "max_mm": 600.0}),
          ("passage three hands", {"opening": "none", "hands": ["hokusai", "river_bend", "matisse"], "max_mm": 600.0}),
          ]
    for i, (label, kw) in enumerate(pa[:2] if quick else pa):
        out.append((f"{label} [draw]", {"score": _voice_score(300 + i, {"id": "passage", **kw})}))
    # catch with legend: the ccolour writer's dud colouring (every code in its fixed pen)
    out += [(f"{lb} [draw]", p) for lb, p in writer_scores("ccolour", (1, 2, 5) if quick else (1, 2, 5, 77, 4545),
                                                           {"colouring": "legend"})]
    big = _voice_score(3, {"id": "passage", "max_mm": 500.0}, region=(5, 5, 290, 205))
    big["frame"] = [300.0, 218.0]
    out.append(("passage free opening [draw]", {"score": big}))
    out.append(("passage free opening small box", {"score": _voice_score(4, {"id": "passage", "max_mm": 300.0})}))
    return out


GENERAL_DEVICES = ["scale_ruler", "density_isoline", "heading_rose", "arc_ticks", "survey_marks", "misfit_grid"]


def _with(score: dict, devices: list, label: str | None = None) -> dict:
    out = copy.deepcopy(score)
    out["devices"] = devices
    if label:
        out["label"] = label
    return out


def device_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice D: the general measuring devices (devices_measg1 / measg2) on finished sheets, every
    placement, each param forked, Show: measure, refusals. Each drawn case must draw in Rust."""
    from axibridge.sources._synthesis import devices as DV
    rnd = random.Random(4100)
    lines = {"version": 2, "frame": FRAME, "seed": 4101, "label": "device lines",
             "layers": [lines_layer("A", wavy(rnd, 4)), lines_layer("B", wavy(rnd, 3), pen="blue")], "relations": []}
    bases = [("lines", lines), ("listen-15102", fixture("listen-15102"))]
    if not quick:
        bases += [("arch-15045", fixture("arch-15045")), ("sealed-leaf_miner", fixture("sealed-leaf_miner"))]
        bases += [(lb.replace("writer ", ""), p["score"]) for lb, p in writer_scores("ccolour", (2,))]
    out = []
    for bl, base in bases:
        for did in GENERAL_DEVICES:
            out.append((f"device {did} default on {bl} [draw]", {"score": _with(base, [DV._gs.default_spec(did) if
                                                                                        did != "misfit_grid" else
                                                                                        {"id": did, "place": "under"}])}))
        if bl in ("lines", "listen-15102"):
            out.append((f"device all six on {bl} [draw]", {"score": _with(base, [DV._gs.default_spec(d) for d in GENERAL_DEVICES])}))
    base = lines
    places = [{"place": "over"}, {"place": "under"}, {"place": "margin", "side": "top", "size": 18.0},
              {"place": "margin", "side": "left", "size": 30.0}, {"place": "margin", "side": "right"},
              {"place": "beside", "side": "right", "size": 80.0}, {"place": "beside", "side": "bottom", "size": 45.0}]
    for did in GENERAL_DEVICES:
        for pl in (places[:3] if quick else places):
            tag = "/".join(str(v) for v in pl.values())
            out.append((f"device {did} {tag} [draw]", {"score": _with(base, [{"id": did, **pl}])}))
    forks = [("scale_ruler", {"anchor": "region", "label_h": 3.0, "place": "margin", "side": "bottom", "size": 12.0}),
             ("scale_ruler", {"anchor": "drawing", "place": "margin", "side": "left", "size": 40.0, "pen": 0.3}),
             ("scale_ruler", {"place": "beside", "side": "right", "size": 20.0}),
             ("scale_ruler", {"anchor": "region", "place": "beside", "side": "bottom", "size": 240.0}),
             ("density_isoline", {"cell": 1.0, "sigma": 0.5, "levels": 4, "min_length": 1.0}),
             ("density_isoline", {"cell": 2.0, "sigma": 12.0, "levels": 2, "min_length": 100.0}),
             ("density_isoline", {"sigma": 6.0, "place": "beside", "side": "bottom", "size": 60.0}),
             ("heading_rose", {"bins": 8, "smooth": 4.0}), ("heading_rose", {"bins": 180, "smooth": 0.0}),
             ("heading_rose", {"bins": 61, "smooth": 2.5, "place": "over"}),
             ("arc_ticks", {"which": "all_over", "min_length": 50.0, "every": 5.0, "major_every": 3}),
             ("arc_ticks", {"which": "all_over", "min_length": 0.0, "every": 1.0, "major_every": 1, "tick": 4.0,
                            "offset": 5.0, "label_h": 0.8}),
             ("arc_ticks", {"every": 100.0, "tick": 0.3, "offset": 0.2, "place": "beside", "side": "right", "size": 100.0}),
             ("survey_marks", {"principal_axis": True}),
             ("survey_marks", {"principal_axis": True, "dash": 8.0, "gap": 0.5, "cross": 6.0, "label_h": 4.0}),
             ("survey_marks", {"principal_axis": True, "place": "margin", "side": "bottom", "size": 40.0}),
             ("misfit_grid", {"pitch": 6.0, "blur": 2.0, "strength": -12.0, "clear": 6.0, "min_stub": 0.5}),
             ("misfit_grid", {"pitch": 30.0, "blur": 30.0, "strength": 12.0, "clear": 0.0}),
             ("misfit_grid", {"strength": 0.0, "place": "over"}),
             ("misfit_grid", {"pitch": 20.0, "place": "beside", "side": "bottom", "size": 50.0}),
             ]
    for did, kw in (forks[::4] if quick else forks):
        tag = " ".join(f"{k}={v}" for k, v in kw.items())
        out.append((f"device {did} {tag} [draw]", {"score": _with(base, [{"id": did, **kw}])}))
    two = [{"id": "heading_rose", "place": "beside", "side": "right", "size": 50.0},
           {"id": "scale_ruler", "place": "margin", "side": "bottom"},
           {"id": "density_isoline", "place": "beside", "side": "bottom", "size": 40.0},
           {"id": "arc_ticks", "place": "beside", "side": "right", "size": 70.0}]
    out.append(("device panels grow in turn [draw]", {"score": _with(base, two)}))
    out.append(("device show measure [draw]", {"score": _with(base, two), "show": "measure"}))
    out.append(("device show layer [draw]", {"score": _with(base, two), "show": "layer", "layer": "B"}))
    out.append(("device under only first [draw]", {"score": _with(base, [{"id": "misfit_grid", "place": "under"},
                                                                         {"id": "survey_marks", "place": "under"}])}))
    out.append(("device ruler too long [draw]", {"score": _with(base, [{"id": "scale_ruler", "place": "margin",
                                                                        "side": "left", "size": 10.0}])}))
    out.append(("device show measure without devices", {"score": base, "show": "measure"}))
    bad = [[{"id": "nope"}], [{"id": "heading_rose"}, {"id": "heading_rose"}], [{"id": "heading_rose", "place": "atop"}],
           [{"id": "heading_rose", "place": "beside", "side": "top"}], [{"id": "heading_rose", "place": "margin", "size": 2.0}],
           [{"id": "heading_rose", "bins": 2}], [{"id": "heading_rose", "bins": 8.5}], [{"id": "heading_rose", "colour": 1}],
           [{"id": "survey_marks", "principal_axis": 1}], [{"id": "arc_ticks", "which": "some"}],
           [{"id": "scale_ruler", "pen": "thick"}], [{"id": "scale_ruler"}] * 14, "heading_rose", [{"place": "over"}]]
    for i, d in enumerate(bad[:4] if quick else bad):
        out.append((f"device refused {i}", {"score": _with(base, d)}))
    return out


PROCESS_DEVICES = ["meas_air", "meas_ledger", "meas_arcs", "meas_inventory", "meas_stations", "meas_turning", "meas_roll",
                   "mdoc_staff", "mdoc_unheard", "mdoc_provenance", "mdoc_census", "mdoc_ledger", "mdoc_sympathy"]


def process_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice D2: the process devices (devices_meas_* and devices_mdoc_*) on played sheets: each at the
    bench's default spec on sheets whose logs hold crossings, gaps, sympathy, silence and a river's
    and a dance's clocks; each at every placement; each param forked. Each drawn case must draw in Rust,
    but for mdoc_provenance on a sealed listen / arch layer (Rust keeps no inner score)."""
    from axibridge.sources._synthesis import devices as DV
    rnd = random.Random(4100)
    lines = {"version": 2, "frame": FRAME, "seed": 4101, "label": "device lines",
             "layers": [lines_layer("A", wavy(rnd, 4)), lines_layer("B", wavy(rnd, 3), pen="blue")], "relations": []}
    two = {"version": 2, "frame": FRAME, "seed": 4242, "label": "two lines",
           "layers": [{"id": "A", "role": "speaker", "pen": "black", "part": hand("matisse")},
                      {"id": "B", "role": "listener", "pen": "red", "part": hand("hokusai")}], "relations": []}
    sym = copy.deepcopy(two)
    sym["relations"] = [{"id": "X", "kind": "sympathy", "src": "A", "dst": "B", "params": {"reach": 20.0, "sigma": 10.0, "smooth": 3.0}},
                        {"id": "Y", "kind": "crossing", "src": "A", "dst": "B", "params": {"weights": {"sympathy": 1.0}, "lean": 4.0,
                                                                                         "reach": 10.0}}]
    gaps = copy.deepcopy(two)
    gaps["relations"] = [{"id": "X", "kind": "crossing", "src": "A", "dst": "B", "params": {"weights": {"gap_under": 1.0}}}]
    groups = copy.deepcopy(two)
    groups["label"] = "groups"
    groups["layers"].append({"id": "C", "role": "found", "pen": "blue", "part": hand("trail_miner")})
    groups["layers"].append({"id": "U", "role": "unseen", "lines": wavy(random.Random(3), 2)})
    groups["layers"].append({"id": "E", "role": "made", "pen": "magenta", "part": hand("ingres")})
    groups["layers"].append(lines_layer("F", wavy(random.Random(5), 3), pen="green"))
    groups["budget_groups"] = {"g": 4}
    groups["relations"] = [{"id": "R0", "kind": "crossing", "src": "*", "dst": "*", "budget_group": "g"},
                           {"id": "R1", "kind": "crossing", "src": "*", "dst": "E", "budget_group": "g", "budget": 2},
                           {"id": "R2", "kind": "sympathy", "src": "*", "dst": "*", "except": ["C"]},
                           {"id": "R3", "kind": "hesitate", "src": "U", "dst": "*", "dst_roles": ["made", "listener"]},
                           {"id": "R4", "kind": "make_room", "src": "*", "dst": "*", "src_not_roles": ["found"]},
                           {"id": "R5", "kind": "accompany", "src": "A", "dst": "*", "p": 0.4},
                           {"id": "R6", "kind": "echo", "src": "A", "dst": "F", "p": 0.0}]
    bases = [("lines", lines), ("groups", groups), ("sympathy", sym), ("gaps", gaps), ("listen-15102", fixture("listen-15102"))]
    if not quick:
        bases += [("arch-15045", fixture("arch-15045")), ("sealed-leaf_miner", fixture("sealed-leaf_miner"))]
        bases += [(lb.replace("writer ", ""), p["score"]) for lb, p in writer_scores("ccolour", (2,))]
    out = []
    for bl, base in bases:
        for did in PROCESS_DEVICES:
            out.append((f"process {did} default on {bl} [draw]", {"score": _with(base, [DV._gs.default_spec(did)])}))
    for sid in ("listen", "arch"):
        sc = sealed_score(sid, None)
        for did in PROCESS_DEVICES:
            tag = "" if did == "mdoc_provenance" else " [draw]"
            out.append((f"process {did} on sealed {sid}{tag}", {"score": _with(sc, [DV._gs.default_spec(did)])}))
    places = [{"place": "over"}, {"place": "under"}, {"place": "margin", "side": "top", "size": 18.0},
              {"place": "margin", "side": "left", "size": 30.0}, {"place": "margin", "side": "right"},
              {"place": "beside", "side": "right", "size": 80.0}, {"place": "beside", "side": "bottom", "size": 45.0}]
    for did in PROCESS_DEVICES:
        for pl in (places[:2] + places[5:6] if quick else places):
            tag = "/".join(str(v) for v in pl.values())
            out.append((f"process {did} {tag} on groups [draw]", {"score": _with(groups, [{"id": did, **pl}])}))
    forks = [("meas_air", {"level": "ink", "number_every": 3, "ring": 0.0}), ("meas_air", {"level": "step", "min_gap": 0.0, "place": "over"}),
             ("meas_air", {"level": "ink", "place": "beside", "side": "right", "size": 70.0, "ring": 2.0}),
             ("meas_ledger", {"by": "line", "max_rows": 3, "drawn_by": "", "index": True, "bars": "orange"}),
             ("meas_ledger", {"by": "step", "drawn_by": "hokusai", "straight": "none", "amount": 3.0, "ink": "blue"}),
             ("meas_ledger", {"by": "line", "max_rows": 80, "straight": "rules+text", "index": True, "place": "beside", "side": "bottom",
                              "size": 120.0}),
             ("meas_arcs", {"style": "places", "ink": "source", "ring": 3.0, "hug": 4.0}),
             ("meas_arcs", {"style": "arcs", "kinds": "crossing, sympathy", "crown": 0.3, "place": "beside", "side": "right", "size": 40.0}),
             ("meas_arcs", {"style": "arcs", "ink": "source", "place": "beside", "side": "bottom", "size": 50.0}),
             ("meas_inventory", {"by": "line", "name": "both", "cols": 3, "scale": 0.3, "max_items": 5}),
             ("meas_inventory", {"by": "step", "name": "role", "index": False, "ink": "red", "place": "beside", "side": "bottom", "size": 60.0}),
             ("meas_stations", {"clock": "km", "stations": 300, "label_every": 1, "on_line": False}),
             ("meas_stations", {"clock": "seconds", "stations": 4, "tick": 5.0, "place": "beside", "side": "right", "size": 30.0}),
             ("meas_stations", {"clock": "auto", "ink": "green", "place": "beside", "side": "bottom", "size": 40.0}),
             ("meas_turning", {"x": "share", "name": 0, "smooth": 0.0, "exclude": ""}),
             ("meas_turning", {"min_len": 100.0, "max_lines": 2, "name": 40, "smooth": 20.0, "ink": "purple"}),
             ("meas_roll", {"by": "step", "lanes": "hand", "shape": "whole", "axis": False}),
             ("meas_roll", {"gap": 6.0, "fill": 0.2, "ink": "cyan", "place": "beside", "side": "bottom", "size": 30.0}),
             ("mdoc_staff", {"kinds": False, "label_h": 3.0, "ink": "red"}),
             ("mdoc_unheard", {"tol": 0.02, "ring": 0.0}),
             ("mdoc_unheard", {"tol": 2.0, "ring": 5.0, "ink": "blue"}),
             ("mdoc_provenance", {"mm": False, "label_h": 0.6, "ink": "purple"}),
             ("mdoc_census", {"style": "map", "read": "geometry", "ink": "source", "tally": False}),
             ("mdoc_census", {"style": "table", "read": "log", "cell": 10.0, "max_rows": 1}),
             ("mdoc_census", {"style": "table", "read": "geometry", "cell": 1.5, "place": "beside", "side": "right", "size": 90.0}),
             ("mdoc_census", {"style": "map", "read": "log", "ring": 4.0, "ink": "orange"}),
             ("mdoc_ledger", {"max_rows": 3, "drawn_by": ""}),
             ("mdoc_ledger", {"drawn_by": "hokusai", "straight": "frame", "amount": 3.0, "label_h": 6.0}),
             ("mdoc_sympathy", {"style": "trace", "ghost": True, "gain": 20.0, "hug": 0.3, "ink": "source"}),
             ("mdoc_sympathy", {"style": "specimens", "max_items": 1, "place": "beside", "side": "right", "size": 90.0}),
             ("mdoc_sympathy", {"style": "trace", "ink": "blue", "place": "over"})]
    for did, kw in (forks[::5] if quick else forks):
        tag = " ".join(f"{k}={v}" for k, v in kw.items())
        for bl, base in (("groups", groups), ("sympathy", sym), ("listen-15102", bases[4][1])):
            out.append((f"process {did} {tag} on {bl} [draw]", {"score": _with(base, [{"id": did, **kw}])}))
    allp = [DV._gs.default_spec(d) for d in PROCESS_DEVICES[:7]] + [{"id": "mdoc_census", "place": "over"}]
    out.append(("process meas all over listen-15102 [draw]", {"score": _with(bases[4][1], allp)}))
    out.append(("process show measure [draw]", {"score": _with(groups, [DV._gs.default_spec("mdoc_staff")]), "show": "measure"}))
    return out


def events_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice D2: every played event's `at` and `s` (which the process devices read and the extra never
    shows) drawn on each score of the aware, listen, ccolour and morph groups: mdoc_ledger's WHERE
    dots (every event's at, one row per relation and pair) and meas_arcs' places (each pair's mean at,
    the first event's s)."""
    probe = [{"id": "mdoc_ledger", "max_rows": 80, "drawn_by": "", "place": "beside", "side": "right", "size": 120.0},
             {"id": "meas_arcs", "style": "places", "place": "over"}]
    out = []
    for fn in (aware_cases, listen_cases, ccolour_cases, morph_cases):
        for lb, p in fn(quick):
            if "show" in p or "relations" not in p["score"] or not p["score"]["relations"]:
                continue
            tag = " [draw]" if "[draw]" in lb or fn is not ccolour_cases else ""
            out.append((f"events {lb.replace(' [draw]', '')}{tag}", {"score": _with(p["score"], probe)}))
    return out


GROUPS = {"fixtures": fixture_cases, "aware": aware_cases, "score": score_cases, "pins": pin_cases,
          "sealed": sealed_cases, "raise": raise_cases, "listen": listen_cases, "ccolour": ccolour_cases,
          "morph": morph_cases, "devices": device_cases,
          "process": process_cases, "events": events_cases}


def all_cases(quick: bool, group: str | None) -> list[tuple[str, dict]]:
    out = []
    for name, fn in GROUPS.items():
        if group and name != group:
            continue
        out += fn(quick)
    return out


# ---------------------------------------------------------------------------
# running and comparing
# ---------------------------------------------------------------------------

def python_run(params: dict):
    from axibridge.sources import synthesis as SY
    from axibridge.sources._synthesis import engine as EN
    from axibridge.sources._synthesis import devices as DV
    EN.clear()
    SY.clear_slow_cache()
    DV._gs._MEMO.clear()  # the app's per-device memo outlives EN.clear()
    t = time.perf_counter()
    try:
        p = SY.SynthesisParams(**params)
        src = SY.SynthesisSource()
        doc = src.generate(p)
    except Exception as e:  # noqa: BLE001 — Python raising is a case result
        return None, f"{type(e).__name__}: {str(e)[:200]}", time.perf_counter() - t
    dt = time.perf_counter() - t
    return (doc, src.preview_styles(doc), src.preview_extra(doc), p.score), None, dt


def compare_doc(doc, rust) -> str | None:
    layers, w, h, source = rust
    if (doc.width, doc.height) != (w, h):
        return f"frame {doc.width}x{doc.height} vs {w}x{h}"
    if doc.source != source:
        return f"source {doc.source!r} vs {source!r}"
    if len(doc.layers) != len(layers):
        return f"layers {len(doc.layers)} vs {len(layers)}"
    for L, (lid, name, color, paths) in zip(doc.layers, layers):
        if (L.id, L.name, L.color) != (lid, name, color):
            return f"layer {(L.id, L.name, L.color)} vs {(lid, name, color)}"
        if len(L.paths) != len(paths):
            return f"layer {L.name}: paths {len(L.paths)} vs {len(paths)}"
        for i, (p, (arr, filled)) in enumerate(zip(L.paths, paths)):
            if p.filled != filled or len(p.points) != len(arr):
                return f"layer {L.name} path {i}: filled/points {p.filled}/{len(p.points)} vs {filled}/{len(arr)}"
            a = np.asarray(p.points, dtype="<f8")
            if a.tobytes() != np.ascontiguousarray(arr).tobytes():
                d = float(np.max(np.abs(a - arr)))
                return f"layer {L.name} path {i}: coordinates differ (max {d:.3g} mm)"
    return None


def _strip(extra):
    e = copy.deepcopy(extra)
    e.get("synthesis", {}).pop("seconds", None)
    for notes in (e.get("devices"), e.get("synthesis", {}).get("devices")):
        for n in notes or []:
            n.pop("seconds", None)
    return e


def _jnorm(v):
    return json.loads(json.dumps(v, default=float))


def first_diff(a, b, path="") -> str:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                return f"{path}/{k}: only in {'python' if k in a else 'rust'}"
            d = first_diff(a[k], b[k], f"{path}/{k}")
            if d:
                return d
        return ""
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}: length {len(a)} vs {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return ""
    return "" if a == b else f"{path}: {str(a)[:80]} vs {str(b)[:80]}"


def compare(py, info, rust) -> str | None:
    doc, styles, extra, score = py
    why = compare_doc(doc, rust)
    if why:
        return why
    if _jnorm(styles) != _jnorm(info["styles"]):
        return "styles " + first_diff(_jnorm(styles), _jnorm(info["styles"]))
    if _jnorm(_strip(extra)) != _jnorm(_strip(info["extra"])):
        return "extra " + first_diff(_jnorm(_strip(extra)), _jnorm(_strip(info["extra"])))
    if _jnorm(score) != _jnorm(info["score"]):
        return "score " + first_diff(_jnorm(score), _jnorm(info["score"]))
    return None


def run(cases, verbose: bool, gfast: bool = False) -> bool:
    path_in = common.SCRATCH / "rssyn-cases.json"
    path_out = common.SCRATCH / "rssyn-out.bin"
    path_in.write_text(json.dumps([p for _, p in cases]))
    env = {**os.environ, "AXENGINE_GFAST": "1" if gfast else "0"}
    proc = subprocess.run([str(BIN), str(path_in), str(path_out)], capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        print(proc.stderr[-3000:])
        raise SystemExit(f"synth-run exited {proc.returncode}")
    lines = [json.loads(x) for x in proc.stdout.splitlines()]
    buf = path_out.read_bytes()
    pos = 0
    n_ok = n_raise = n_np = 0
    fails, known, timing = [], [], []
    for (label, params), info in zip(cases, lines):
        status = buf[pos]
        pos += 1
        rust = None
        if status == 0:
            (n,) = struct.unpack_from("<Q", buf, pos)
            pos += 8
            rust = common.decode_doc(buf[pos:pos + n])
            pos += n
        if status == 1:
            if "[draw]" in label:
                fails.append((label, f"must draw, Rust answers not ported: {info.get('why')}"))
                continue
            n_np += 1
            if verbose:
                print(f"  not ported  {label}: {info.get('why')}")
            continue
        py, err, py_s = python_run(params)
        if err is not None:
            if status == 2:
                n_raise += 1
                if verbose:
                    print(f"  raises in both  {label}: py {err[:80]} | rs {info.get('error', '')[:80]}")
            else:
                fails.append((label, f"Python raises ({err}), Rust draws"))
            continue
        if status == 2:
            fails.append((label, f"Rust raises ({info.get('error')}), Python draws"))
            continue
        why = compare(py, info, rust)
        if why and label in KNOWN_DIVERGENT:
            known.append((label, why))
            continue
        if why:
            fails.append((label, why))
            if verbose:
                print(f"  FAIL       {label}: {why}")
            continue
        n_ok += 1
        pts = sum(len(p.points) for L in py[0].layers for p in L.paths)
        timing.append((label, py_s * 1000, info["ms"], pts))
        if verbose:
            print(f"  identical  {label:48s} {pts:6d} pts  python {py_s * 1000:8.1f} ms  rust {info['ms']:8.2f} ms")
    print(f"synthesis: {n_ok} identical, {n_raise} raise in both, {n_np} not ported, {len(known)} known divergent, "
          f"{len(fails)} FAIL, of {len(cases)} cases")
    for label, why in known:
        print(f"  KNOWN {label}: {why} -- {KNOWN_DIVERGENT[label]}")
    for label, why in fails:
        print(f"  FAIL {label}: {why}")
    if timing:
        sp = sorted(p / r for _, p, r, _ in timing if r > 0)
        print(f"time over the identical cases: Python {sum(t[1] for t in timing) / 1000:.2f} s, Rust "
              f"{sum(t[2] for t in timing) / 1000:.3f} s (per case speedup median {sp[len(sp) // 2]:.0f}x, "
              f"min {sp[0]:.1f}x, max {sp[-1]:.0f}x)")
    return not fails


def main(argv) -> int:
    quick = "--quick" in argv
    verbose = "-v" in argv
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    group = argv[argv.index("--group") + 1] if "--group" in argv else None
    rc = subprocess.run([sys.executable, str(common.PARITY / "export_syn_specs.py"), "--check"]).returncode
    if rc:
        return rc
    build()
    cases = all_cases(quick, group)
    if only:
        cases = [c for c in cases if only in c[0]]
    ok = run(cases, verbose, gfast="--gfast" in argv)
    print("NO FAILURES" if ok else "FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
