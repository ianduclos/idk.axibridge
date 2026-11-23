"""Gesture Studies parity: the Rust port (`src/gesture/`) against the Python source it ports.

    .venv/bin/python native/engine/parity/gesture.py            # every case
    .venv/bin/python native/engine/parity/gesture.py --quick    # a few cases
    .venv/bin/python native/engine/parity/gesture.py --rng      # numpy's random streams only
    .venv/bin/python native/engine/parity/gesture.py -v         # one line per case
    .venv/bin/python native/engine/parity/gesture.py --only TEXT # the cases whose label contains TEXT
    .venv/bin/python native/engine/parity/gesture.py --sampler   # kit/sampler.sample's recipes, before drawing
    .venv/bin/python native/engine/parity/gesture.py --kit       # the kit studies only (slice 3 on)
    .venv/bin/python native/engine/parity/gesture.py --nib       # the nib / regime studies only (slice 4)
    .venv/bin/python native/engine/parity/gesture.py --pros      # the prosody family and voices (slice 4c)
    .venv/bin/python native/engine/parity/gesture.py --measure   # the measure family (slice 5)
    .venv/bin/python native/engine/parity/gesture.py --pildraw   # Pillow's ImageDraw vs pildraw.rs, pixels

The Python side is exactly what the bench and a kept layer run:
`GestureStudiesSource().generate(GestureStudiesParams(**params))`. The Rust side is
`gesture::generate` through `target/release/gesture-run`, with coordinates crossing as raw
little-endian f64. A case passes when the layers (ids, names, colours), width, height, the
`source` string, the path count, every path's `filled` flag and point count are equal and
every coordinate is equal as raw IEEE-754 bits. A case where Python raises must fail in Rust
too. A case Rust answers "not ported" is counted and not compared (that is the fall-back to the
door); a case Rust reports as not ported where slice 1 covers it is a failure.

`--rng` checks `src/gesture/nprandom.rs` against numpy itself: the PCG64 state after seeding
(ints, big ints, lists of ints as `default_rng([seed, i, 1])` and the CRC-32 tags use them),
then long mixed streams of `random`, `uniform`, `integers` (ranges from 1 to 2^40), `normal`
(scale 0 included, enough draws to reach the ziggurat's tail and wedges), `choice(p=...)`,
`permutation`, raw 64-bit draws, compared value by value.
"""
from __future__ import annotations

import json
import math
import random
import struct
import subprocess
import sys
import time

import common  # noqa: F401  (AXIBRIDGE_CONFIG_DIR, sys.path; before any axibridge import)

import numpy as np

BIN = common.ENGINE / "target" / "release" / "gesture-run"

#: Cases whose drawing parts from Python's for a recorded reason (Ian's rule, GESTURE-PORT.md):
#: reported as KNOWN, not as FAIL; their evidence is in parity/gesture-sheets/. A case not listed
#: here that differs is a FAIL, and a listed case that becomes identical is reported as such.
KNOWN_DIVERGENT = {
    "timing mass_width 30.0": "cKDTree tie in penrender.chain: the pen end is exactly equidistant from two "
                              "vertices of a ring; scipy's tree order picks one, the port the lower index "
                              "(GESTURE-PORT.md, slice 2; sheet timing-mass30)",
}


def build() -> None:
    subprocess.run(["cargo", "build", "--release", "--bin", "gesture-run"], cwd=common.ENGINE, check=True,
                   env={**__import__("os").environ, "PATH": "/opt/homebrew/opt/rustup/bin:" + __import__("os").environ["PATH"]})


# ---------------------------------------------------------------------------
# numpy random streams
# ---------------------------------------------------------------------------

def _words(seed) -> list[int]:
    if isinstance(seed, int):
        if seed == 0:
            return [0]
        out = []
        while seed > 0:
            out.append(seed & 0xFFFFFFFF)
            seed >>= 32
        return out
    return [w for s in seed for w in _words(s)]


def rng_specs() -> list[dict]:
    r = random.Random(20261122)
    seeds = [0, 1, 7000, 7001, 2**31 - 1, 2**32, 2**32 + 5, 2**40 + 3, 2**64 - 1, 123456789012345678901234567890,
             [7000, 1, 1], [0], [1, 2, 3, 4, 5, 6], [2**32 + 1, 7], [3887542910, 1234, 99, 2**31]]
    seeds += [r.randrange(2**31) for _ in range(20)] + [[r.randrange(2**32) for _ in range(r.randint(1, 9))] for _ in range(15)]
    specs = []
    for i, s in enumerate(seeds):
        ops = []
        n = 4000 if i < 6 else 400
        for _ in range(n):
            c = r.random()
            if c < 0.2:
                ops.append(["random"])
            elif c < 0.3:
                ops.append(["uniform", r.choice([0.3, 0.0, -5.5]), r.choice([0.7, 2 * np.pi, 11.25])])
            elif c < 0.5:
                ops.append(["integers", r.choice([1, 2, 3, 12, 1308, 2**30, 2**32 - 1, 2**32, 2**33 + 7, 2**40])])
            elif c < 0.8:
                ops.append(["normal", r.choice([0.0, 0.0, 2.5, -0.7]), r.choice([0.0, 0.05, 0.08, 1.0, 1.3])])
            elif c < 0.9:
                k = r.randint(1, 5)
                w = [r.random() for _ in range(k)]
                if r.random() < 0.3:
                    w[r.randrange(k)] = 0.0
                tot = sum(w) or 1.0
                ops.append(["choice", [x / tot for x in w] if sum(w) else [1.0 / k] * k])
            elif c < 0.93:
                ops.append(["permutation", r.randint(1, 9)])
            elif c < 0.94:
                pop = r.choice([1, 2, 5, 9, 26, 80, 300, 12000])
                ops.append(["choice_nr", pop, r.randint(1, min(pop, 9))])
            elif c < 0.95:
                ops.append(["shuffle", r.randint(1, 30)])
            else:
                ops.append(["raw"])
        specs.append({"seed": s, "words": _words(s), "ops": ops})
    # a long normal-only stream reaches the ziggurat's rare branches (wedges, the idx-0 tail)
    specs.append({"seed": 5, "words": _words(5), "ops": [["normal", 0.0, 1.0]] * 300_000})
    return specs


def python_stream(spec) -> tuple[tuple[int, int], list[float]]:
    g = np.random.default_rng(spec["seed"])
    st = g.bit_generator.state["state"]
    out = []
    for op in spec["ops"]:
        k = op[0]
        if k == "random":
            v = g.random()
        elif k == "uniform":
            v = g.uniform(op[1], op[2])
        elif k == "integers":
            v = float(g.integers(op[1]))
        elif k == "normal":
            v = g.normal(op[1], op[2])
        elif k == "choice":
            v = float(g.choice(len(op[1]), p=op[1]))
        elif k == "permutation":
            v = 0.0
            for x in g.permutation(op[1]):
                v = v * 31.0 + float(x)
        elif k == "choice_nr":
            v = 0.0
            for x in g.choice(op[1], op[2], replace=False):
                v = v * 31.0 + float(x)
        elif k == "shuffle":
            lst = list(range(op[1]))
            g.shuffle(lst)
            v = 0.0
            for x in lst:
                v = v * 31.0 + float(x)
        else:
            v = float(g.bit_generator.random_raw())
        out.append(float(v))
    return (st["state"], st["inc"]), out


def check_rng(verbose: bool) -> bool:
    specs = rng_specs()
    path_in = common.SCRATCH / "gesture-rng.json"
    path_out = common.SCRATCH / "gesture-rng.bin"
    path_in.write_text(json.dumps(specs))
    t = time.perf_counter()
    subprocess.run([str(BIN), "--rng", str(path_in), str(path_out)], check=True)
    rust_s = time.perf_counter() - t
    buf = path_out.read_bytes()
    pos = 0
    bad = 0
    draws = 0
    for s in specs:
        (st, inc), vals = python_stream(s)
        rst = int.from_bytes(buf[pos:pos + 16], "little")
        rinc = int.from_bytes(buf[pos + 16:pos + 32], "little")
        pos += 32
        rv = struct.unpack_from(f"<{len(vals)}d", buf, pos)
        pos += 8 * len(vals)
        draws += len(vals)
        if (rst, rinc) != (st, inc):
            bad += 1
            print(f"  RNG state differs for seed {s['seed']}")
            continue
        for i, (a, b) in enumerate(zip(vals, rv)):
            if struct.pack("<d", a) != struct.pack("<d", b):
                bad += 1
                print(f"  RNG seed {s['seed']}: op {i} {s['ops'][i]} numpy {a!r} rust {b!r}")
                break
        else:
            if verbose:
                print(f"  ok seed {s['seed']} ({len(vals)} draws)")
    print(f"rng: {len(specs) - bad}/{len(specs)} streams identical ({draws} values; Rust {rust_s:.2f} s)")
    return bad == 0


# ---------------------------------------------------------------------------
# studies
# ---------------------------------------------------------------------------

def hand_drift_study() -> dict:
    from axibridge.sources._gesture_studies import studies as ST
    return ST.builtin("hand_drift").model_dump()


def library_hands() -> list[str]:
    from axibridge.sources._gesture_studies import frozen_library as FL
    from axibridge.sources._gesture_studies import studies as ST
    return sorted(ST.library_ids(FL.FrozenLibrary(), "hand"))


ENGINE_HANDS = ["matisse", "hokusai", "ingres", "shikasta", "nastaliq", "marden", "lichtenberg", "bubble"]


def builtin_study(sid: str) -> dict:
    from axibridge.sources._gesture_studies import studies as ST
    return ST.builtin(sid).model_dump()


def kit_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice 3: the kit core and its simple studies (morphing_belt, leaf_miner, brood_gallery), each
    with a grid over its controls, forks that reach every branch of the ported modules, raising
    cases, and kit studies a later slice ports (Rust must answer not ported)."""
    lib = library_hands()
    out: list[tuple[str, dict]] = []
    studies = {sid: builtin_study(sid) for sid in ("morphing_belt", "leaf_miner", "brood_gallery")}

    def add(label, sid_or_study, values=None, **extra):
        st = studies[sid_or_study] if isinstance(sid_or_study, str) else sid_or_study
        p = {"study": st, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    def fork(sid, edit, controls=None):
        st = json.loads(json.dumps(studies[sid]))
        st.update({"id": f"my_{sid}", "label": f"My {sid}", "version": 2, "parent": {"id": sid, "version": 1}})
        edit(st["recipe"])
        if controls is not None:
            st["controls"] = controls(st["controls"])
        return st

    for sid in studies:
        add(f"{sid} defaults", sid)
    if quick:
        add("leaf_miner frass wander", "leaf_miner", {"renderer.frass": "wander"})
        add("brood_gallery count 5", "brood_gallery", {"parts.0.voice.count": 5, "seed": 3})
        add("morphing_belt morph", "morphing_belt", {"parts.0.voice.gain_end": 2.6})
        return out
    for sid in studies:
        for seed in (0, 1, 7, 12345, 2_147_483_647):
            add(f"{sid} seed {seed}", sid, {"seed": seed})
        for c in studies[sid]["controls"]:
            k = c.get("key") or c["path"]
            if c["type"] in ("int", "float") and k != "seed":
                lo, hi = c["min"], c["max"]
                mid = (lo + hi) / 2 if c["type"] == "float" else int((lo + hi) // 2)
                for v in (lo, hi, mid):
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 41})
            elif c["type"] == "choice":
                from axibridge.sources._gesture_studies import studies as ST, frozen_library as FL
                ch = ST.check_study(ST.Study(**studies[sid]), FL.FrozenLibrary()).controls
                for v in next(x for x in ch if x.key == k).choices:
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 42})
    for h in lib:
        add(f"leaf_miner hand {h}", "leaf_miner", {"parts.0.voice.hand": h, "seed": 43})
    rnd = random.Random(3)
    for h in rnd.sample(lib, 12):
        add(f"morphing_belt hand {h}", "morphing_belt", {"parts.0.voice.hand": h, "seed": 44})
    for i in range(10):
        add(f"brood_gallery hands {i}", "brood_gallery",
            {"parts.0.voice.mother": rnd.choice(lib), "parts.0.voice.larvae": rnd.choice(lib), "seed": rnd.randrange(2**31)})
    for sid, st in studies.items():
        for i in range(10):
            v = {}
            for c in st["controls"]:
                k = c.get("key") or c["path"]
                if c["type"] == "float":
                    v[k] = rnd.uniform(c["min"], c["max"])
                elif c["type"] == "int":
                    v[k] = rnd.randint(int(c["min"]), int(min(c["max"], 2**31 - 1)))
                elif c["type"] == "hand":
                    v[k] = rnd.choice(lib)
                elif c["type"] == "choice":
                    v[k] = rnd.choice(["line", "wander", "none"])
            add(f"{sid} random {i}", sid, v)
    # ints for floats, a float for an int
    add("leaf_miner ints for floats", "leaf_miner", {"renderer.w1": 3, "renderer.chamber": 2, "parts.0.voice.length": 2})
    add("brood_gallery float for an int", "brood_gallery", {"parts.0.voice.count": 9.0})
    # forks reaching every branch of the ported modules
    add("fork: trail_gallery fill late", fork("leaf_miner", lambda r: r["renderer"].update(fill="late", solid_from=0.6)))
    add("fork: trail_gallery fill late, solid_from 1", fork("leaf_miner", lambda r: r["renderer"].update(fill="late", solid_from=1.0)))
    add("fork: trail_gallery fill none, chamber 0", fork("leaf_miner", lambda r: r["renderer"].update(fill="none", chamber=0.0)),
        {"renderer.chamber": 0.0})
    for g in (2.0, 0.5, 1.0, 3.3):
        add(f"fork: trail_gallery grow {g}", fork("leaf_miner", lambda r, g=g: r["renderer"].update(grow=g)), {"seed": 45})
    add("fork: trail_gallery w0 0, wide pen", fork("leaf_miner", lambda r: r["renderer"].update(w0=0.0, pen=2.5)))
    add("fork: trail_gallery fine pitch", fork("brood_gallery", lambda r: r["renderer"].update(pitch=0.4, pen=0.1)))
    add("fork: brood frass wander", fork("brood_gallery", lambda r: r["renderer"].update(frass="wander")))
    add("fork: brood straighten 0, fan 85", fork("brood_gallery", lambda r: r["parts"][0]["voice"].update(straighten=0.0, fan=85.0)))
    add("fork: brood 60 larvae, long", fork("brood_gallery", lambda r: r["parts"][0]["voice"].update(count=60, larva_length=2.5)))
    add("fork: brood count 1", fork("brood_gallery", lambda r: r["parts"][0]["voice"].update(count=1)),
        {"parts.0.voice.count": 4})
    add("fork: brood long mother", fork("brood_gallery", lambda r: r["parts"][0]["voice"].update(mother_length=6.0)))
    add("fork: belt gain_end null", fork("morphing_belt", lambda r: r["parts"][0]["voice"].update(gain_end=None),
                                        lambda cs: [c for c in cs if c["path"] != "parts.0.voice.gain_end"]))
    add("fork: belt step, drift, read_box", fork("morphing_belt", lambda r: r["parts"][0]["voice"].update(
        step=0.1, drift_mm=5.0, read_box=[0.0, 0.0, 60.0, 200.0], joins="chain")))
    add("fork: belt pull 0 gain 0", fork("morphing_belt", lambda r: r["parts"][0]["voice"].update(pull=0.0, gain=0.0)),
        {"parts.0.voice.gain": 0.5})
    add("fork: hand joins chain", fork("leaf_miner", lambda r: r["parts"][0]["voice"].update(joins="chain")))
    add("fork: hand voice with wire", fork("leaf_miner", lambda r: r.update(renderer={"id": "wire", "pen": 0.5}),
                                          lambda cs: [c for c in cs if not c["path"].startswith("renderer.")]))

    def drift_voice(r, blend="mixture"):
        r["parts"][0]["voice"] = {"id": "drift", "hands": [lib[0], lib[5], lib[9]], "blend": blend, "plateau": 0.2,
                                  "length": 5.0, "joins": "smooth"}
    drift_controls = lambda cs: [c for c in cs if c["path"] == "seed"] + [  # noqa: E731
        {"path": "parts.0.voice.hands", "label": "Route", "type": "hands", "min_len": 1, "max_len": 6},
        {"path": "parts.0.voice.blend", "label": "Blend", "type": "choice"},
        {"path": "parts.0.voice.plateau", "label": "Plateau", "type": "float", "min": 0.0, "max": 0.6}]
    dst = fork("morphing_belt", drift_voice, drift_controls)
    add("fork: drift voice mixture", dst)
    add("fork: drift voice interp", dst, {"parts.0.voice.blend": "interp", "seed": 46})
    add("fork: drift voice one hand", dst, {"parts.0.voice.hands": [lib[2]], "parts.0.voice.plateau": 0.0})
    dj = json.loads(json.dumps(dst))
    dj["controls"][1]["join"] = " "
    dj["recipe"]["parts"][0]["voice"]["hands"] = [lib[0], lib[1]]
    add("raises: joined hands control on a list param", dj)

    def two_parts(r):
        r["parts"].append({"voice": {"id": "hand", "hand": lib[7], "length": 2.0}, "renderer": {"id": "wire", "pen": 1.0},
                           "label": "second"})
    add("fork: two parts, own renderer", fork("leaf_miner", two_parts))
    add("fork: margin 12", fork("morphing_belt", lambda r: r.update(margin=12)))
    add("fork: margin 0", fork("leaf_miner", lambda r: r.update(margin=0.0)))
    add("fork: frame 20 x 400", fork("morphing_belt", lambda r: r.update(frame=[20, 400])))

    def shorthand(r):
        v = r.pop("parts")[0]["voice"]
        r.pop("arranger")
        r["voice"] = v
    add("fork: top-level voice shorthand", fork("morphing_belt", shorthand,
                                               lambda cs: [c for c in cs if c["path"] == "seed"]))
    add("fork: module given as a bare id", fork("leaf_miner", lambda r: r.update(arranger="single")))
    # library state, roles, ignored fields
    from axibridge.sources._gesture_studies import frozen_library as FL
    flib = FL.FrozenLibrary()
    add("leaf_miner pinned hand", "leaf_miner", {"parts.0.voice.hand": lib[4]}, pins=[flib.pin("hand", lib[4])])
    add("leaf_miner snapshot given", "leaf_miner", {}, library=FL.current_snapshot())
    add("brood measure_role drawing", "brood_gallery", {}, measure_role="drawing")
    add("brood measure_role chart (empty)", "brood_gallery", {}, measure_role="chart")
    # raising
    for label, sid, v in [("count 31", "brood_gallery", {"parts.0.voice.count": 31}),
                          ("count 4.5", "brood_gallery", {"parts.0.voice.count": 4.5}),
                          ("w1 9", "leaf_miner", {"renderer.w1": 9.0}), ("frass bad", "leaf_miner", {"renderer.frass": "x"}),
                          ("hand unknown", "leaf_miner", {"parts.0.voice.hand": "nope"}),
                          ("engine hand not in the library", "leaf_miner", {"parts.0.voice.hand": "staccato"}),
                          ("gain text", "morphing_belt", {"parts.0.voice.gain": "2"}),
                          ("unknown key", "morphing_belt", {"nope": 1})]:
        add(f"raises: {label}", sid, v)
    add("raises: voice on a kit layer study", "leaf_miner", {}, voice=0)
    add("raises: recipe param out of range", fork("leaf_miner", lambda r: r["renderer"].update(pitch=9.0)))
    add("raises: unknown recipe param", fork("leaf_miner", lambda r: r["renderer"].update(nope=1)))
    add("raises: frame too small for the app", fork("leaf_miner", lambda r: r.update(frame=[15.0, 100.0])))
    add("raises: margin too big", fork("leaf_miner", lambda r: r.update(margin=40.0)))
    add("raises: seed a float", fork("leaf_miner", lambda r: r.update(seed=5.0)))
    add("raises: unknown recipe key", fork("leaf_miner", lambda r: r.update(colour=1)))
    add("raises: control wider than the param", fork("leaf_miner", lambda r: None,
                                                     lambda cs: [dict(c, max=40.0) if c["path"] == "renderer.w1" else c for c in cs]))
    add("raises: control on no param", fork("leaf_miner", lambda r: None,
                                            lambda cs: cs + [{"path": "renderer.nope", "label": "x", "type": "float", "min": 0, "max": 1}]))
    add("raises: control on a voice id", fork("leaf_miner", lambda r: None,
                                              lambda cs: cs + [{"path": "parts.0.voice.id", "label": "x", "type": "choice", "choices": ["hand"]}]))
    add("raises: belt read_box degenerate", fork("morphing_belt", lambda r: r["parts"][0]["voice"].update(read_box=[0, 0, 0, 10])))
    # not ported here: later slices; Rust must say so and never draw
    add("not ported: leaf_miner with a device", "leaf_miner", {}, devices=[{"id": "scale_ruler", "place": "margin"}])
    return out + nib_cases(quick) + measure_cases(quick) + machine_cases(quick) + slice6_cases(quick)


def library_ids(kind: str) -> list[str]:
    from axibridge.sources._gesture_studies import frozen_library as FL
    from axibridge.sources._gesture_studies import studies as ST
    return sorted(ST.library_ids(FL.FrozenLibrary(), kind))


#: slice 4: the nib / regime studies and what each grid adds
NIB_STUDIES = ("danced_chain", "two_voices", "conversation", "annotated_page", "three_voices")


def control_value(c: dict, rnd: random.Random, choices: list | None = None):
    """A random value for a study control (library ids for hand / hands / tempo / trail)."""
    t = c["type"]
    if t == "float":
        return rnd.uniform(c["min"], c["max"])
    if t == "int":
        return rnd.randint(int(c["min"]), int(min(c["max"], 2**31 - 1)))
    if t == "hand":
        return rnd.choice(library_hands())
    if t == "hands":
        return rnd.sample(library_hands(), rnd.randint(c.get("min_len", 1), min(c.get("max_len", 4), len(library_hands()))))
    if t == "tempo":
        return rnd.choice(library_ids("tempo"))
    if t == "trail":
        return rnd.choice(library_ids("dance_trail"))
    if t in ("choice", "toggles"):
        return rnd.choice(choices)
    if t == "bool":
        return rnd.random() < 0.5
    raise ValueError(t)


def nib_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice 4: each nib / regime study's defaults, seeds, every numeric control at its bounds
    and middle, every library choice a control offers (sampled), random settings, and forks that
    reach every nib style and every modulator branch."""
    from axibridge.sources._gesture_studies import studies as ST, frozen_library as FL
    out: list[tuple[str, dict]] = []
    studies = {sid: builtin_study(sid) for sid in NIB_STUDIES}

    def add(label, st, values=None, **extra):
        st = studies[st] if isinstance(st, str) else st
        p = {"study": st, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    def fork(sid, edit, controls=None):
        st = json.loads(json.dumps(studies[sid]))
        st.update({"id": f"my_{sid}", "label": f"My {sid}", "version": 2, "parent": {"id": sid, "version": 1}})
        edit(st["recipe"])
        if controls is not None:
            st["controls"] = controls(st["controls"])
        return st

    for sid in studies:
        add(f"{sid} defaults", sid)
    if quick:
        return out
    rnd = random.Random(4)
    for sid, st in studies.items():
        ctrls = ST.check_study(ST.Study(**st), FL.FrozenLibrary()).controls
        for seed in (0, 1, 12345, 2_147_483_647):
            add(f"{sid} seed {seed}", sid, {"seed": seed})
        for c in st["controls"]:
            k = c.get("key") or c["path"]
            if c["type"] in ("int", "float") and k != "seed":
                lo, hi = c["min"], c["max"]
                mid = (lo + hi) / 2 if c["type"] == "float" else int((lo + hi) // 2)
                for v in (lo, hi, mid):
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 41})
            elif c["type"] in ("choice",):
                for v in next(x for x in ctrls if x.key == k).choices:
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 42})
            elif c["type"] in ("hand", "tempo", "trail", "hands"):
                for i in range(6 if c["type"] != "tempo" else 12):
                    v = control_value(c, rnd)
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 43 + i})
        for i in range(8):
            v = {}
            for c in st["controls"]:
                k = c.get("key") or c["path"]
                ch = next(x for x in ctrls if x.key == k).choices if c["type"] in ("choice", "toggles") else None
                v[k] = control_value(c, rnd, ch)
            add(f"{sid} random {i}", sid, v)
    # every nib style on the danced chain and on the field voice
    for style in ("a", "b", "b+", "c", "e", "c+e", "b++c+e"):
        add(f"fork: danced_chain nib {style}", fork("danced_chain", lambda r, s=style: r["renderer"].update(style=s)))
        add(f"fork: two_voices nib {style}", fork("two_voices", lambda r, s=style: r["parts"][0]["renderer"].update(style=s)),
            {"seed": 77})
    for pen in (0.05, 0.2, 0.55, 1.2):                   # Pillow widths 1, 4, 11, 24 px: every joint branch
        add(f"fork: danced_chain nib pen {pen}", fork("danced_chain", lambda r, p=pen: r["renderer"].update(pen=p)))
    # timing modulator branches
    add("fork: timing wrist_nib off", fork("danced_chain", lambda r: r["parts"][0]["modulators"][0].update(wrist_nib=False)))
    add("fork: timing amount 0", fork("danced_chain", lambda r: r["parts"][0]["modulators"][0].update(amount=0.0)),
        {"parts.0.modulators.0.amount": 0.0})
    add("fork: timing jitter 0, q_mass 1.5, pen 2", fork("danced_chain", lambda r: r["parts"][0]["modulators"][0].update(
        jitter_gain=0.0, q_mass=1.5, pen=2.0)))
    add("fork: timing jitter 4, q_mass 30", fork("danced_chain", lambda r: r["parts"][0]["modulators"][0].update(
        jitter_gain=4.0, q_mass=30.0)))
    add("fork: timing after constant W 1", fork("danced_chain", lambda r: r["parts"][0]["modulators"].insert(
        0, {"id": "constant", "r": None, "phi": 20.0, "W": 1.0, "M": None}),
        lambda cs: [dict(c, path=c["path"].replace("modulators.0", "modulators.1")) for c in cs]))
    add("fork: timing on a hand voice, smooth joins", fork("danced_chain", lambda r: r["parts"][0].update(
        voice={"id": "hand", "hand": "bubble", "length": 3.0, "joins": "smooth"}),
        lambda cs: [c for c in cs if not c["path"].startswith("parts.0.voice")]))
    # field / constant / wire branches
    add("fork: field smooth 0", fork("two_voices", lambda r: r["parts"][0]["modulators"][1].update(smooth=0.0)))
    add("fork: field smooth 12, seed_offset 9", fork("two_voices", lambda r: r["parts"][0]["modulators"][1].update(
        smooth=12.0, seed_offset=9)))
    add("fork: field amount 0", fork("two_voices", lambda r: r["parts"][0]["modulators"][1].update(amount=0.0)),
        {"parts.0.modulators.1.amount": 0.0})
    add("fork: constant r 2 phi -60 W 6 M 20", fork("two_voices", lambda r: r["parts"][0]["modulators"].__setitem__(
        0, {"id": "constant", "r": 2.0, "phi": -60.0, "W": 6.0, "M": 20.0})))
    add("fork: constant only (no field)", fork("two_voices", lambda r: r["parts"][0]["modulators"].pop(1),
                                               lambda cs: [c for c in cs if "modulators.1" not in c["path"]]))
    add("fork: wire modulator then nib", fork("two_voices", lambda r: r["parts"][0]["modulators"].append({"id": "wire"})))
    add("fork: field on a tall frame", fork("two_voices", lambda r: r.update(frame=[120.0, 300.0])))
    add("fork: margin 5 with nib", fork("danced_chain", lambda r: r.update(margin=5.0)))
    # slice 4b: poly_converse / poly_page branches
    arr = lambda sid, **kw: fork(sid, lambda r: r["arranger"].update(**kw))
    for mode in ("underline", "bracket", "encircle", "tether", "point", "echo", "mixed"):
        add(f"fork: conversation annotate {mode}", arr("conversation", annotate=mode, n_annot=6))
    add("fork: conversation annotator 0, 3 parts", fork("conversation", lambda r: (r["parts"].append(
        {"voice": {"id": "hand", "hand": "ingres", "length": 1.0, "joins": "smooth"}, "modulators": []}),
        r["arranger"].update(annotate="mixed", annotator=0, n_annot=9))))
    add("fork: conversation empty pool", arr("conversation", pool=""))
    add("fork: conversation memory 0, weight keep", arr("conversation", memory=0, weight="keep"))
    add("fork: conversation length_follow 0, gap 0", arr("conversation", length_follow=0.0, gap=0.0))
    add("fork: conversation 40 turns, big units", fork("conversation", lambda r: r["arranger"].update(turns=40, size=0.6),
                                                       lambda cs: [c for c in cs if c["path"] not in ("arranger.turns", "arranger.size")]))
    add("fork: conversation drift voices (routes)", fork("conversation", lambda r: r["parts"].__setitem__(
        1, {"voice": {"id": "drift", "hands": ["bubble", "hokusai"], "blend": "mixture", "plateau": 0.12,
                      "length": 1.4, "joins": "chain"}, "modulators": []})))
    add("fork: conversation two-hand pool", arr("conversation", pool="matisse marden"))
    for mode in ("underline", "bracket", "encircle", "tether", "point", "echo"):
        add(f"fork: annotated_page n_annot 12 {mode}", arr("annotated_page", annotate=mode, n_annot=12))
    add("fork: annotated_page not interlinear, ragged, right margin", arr(
        "annotated_page", interlinear=False, justify=False, margin="right", direction="ltr"))
    add("fork: annotated_page outer margin rtl, bleed 1", arr("annotated_page", margin="outer", bleed=1.0))
    add("fork: annotated_page no gloss", arr("annotated_page", roles="body body"))
    add("fork: annotated_page default roles, 4 columns", fork("annotated_page", lambda r: r["arranger"].update(
        roles="", columns=4, rows=40, words=120), lambda cs: [c for c in cs if c["path"] != "arranger.columns"]))
    add("fork: annotated_page two body voices", fork("annotated_page", lambda r: (r["parts"].insert(1, {
        "voice": {"id": "hand", "hand": "bubble", "length": 2.0, "joins": "smooth"}, "modulators": []}),
        r["arranger"].update(roles="body body gloss")),
        lambda cs: [dict(c, path=c["path"].replace("parts.2", "parts.3").replace("parts.1", "parts.2")) for c in cs]))
    add("fork: annotated_page gloss share 1, size 1.5, x_height 2", arr(
        "annotated_page", gloss_share=1.0, gloss_size=1.5, x_height=2.0, word_gap=0.0))
    add("fork: annotated_page words 2, rows 1", arr("annotated_page", words=2, rows=1))
    # the dance voice and own_tempo
    ot = lambda **kw: fork("three_voices", lambda r: r["parts"][0]["modulators"][0].update(**kw))
    dv = lambda **kw: fork("three_voices", lambda r: r["parts"][0]["voice"].update(**kw))
    add("fork: own_tempo beads dwell", ot(beads="dwell"))
    add("fork: own_tempo norm absolute", ot(norm="absolute", v_ref=0.8, a_ref=3.0))
    add("fork: own_tempo bead_mm 0, nib 1, amount 2", ot(bead_mm=0.0, nib=1.0, amount=2.0))
    add("fork: own_tempo amount 0", ot(amount=0.0))
    add("fork: own_tempo min_pause 0, merge 0, still 0.6", ot(min_pause_s=0.0, merge_s=0.0, still=0.6))
    add("fork: own_tempo min_pause 5, merge 5, still 0.01", ot(min_pause_s=5.0, merge_s=5.0, still=0.01))
    add("fork: dance cut none", dv(cut="none"))
    add("fork: dance t0 59 (clamped to the window end)", dv(t0=59.0, seconds=1.0))
    add("fork: dance t0 20, 60 s", dv(t0=20.0, seconds=60.0))
    for tr in library_ids("dance_trail"):
        add(f"fork: dance trail {tr} hands+head", dv(trail=tr, effectors="hands+head"))
    add("fork: own_tempo on a hand voice (passes unchanged)", fork("three_voices", lambda r: r["parts"][1]["modulators"].append(
        {"id": "own_tempo"})))
    add("fork: dance voice under timing, wire renderer", fork("three_voices", lambda r: r["parts"][0].update(
        modulators=[{"id": "timing", "tempo": "staccato"}], renderer={"id": "wire", "pen": 0.3}),
        lambda cs: [c for c in cs if "modulators" not in c["path"]]))
    add("raises: conversation pool unknown hand", arr("conversation", pool="nope"))
    add("raises: annotated_page roles bad", arr("annotated_page", roles="body poem"))
    add("raises: annotated_page no body", arr("annotated_page", roles="gloss gloss"))
    add("raises: annotator out of range", arr("conversation", annotate="echo", annotator=5))
    for preset in ("radial", "bands"):
        add(f"fork: field preset {preset}", fork("two_voices", lambda r: r["parts"][0]["modulators"][1].update(preset=preset)))
        add(f"fork: field preset {preset} seed_offset 7 smooth 0", fork("two_voices", lambda r: r["parts"][0]["modulators"][1].update(
            preset=preset, seed_offset=7, smooth=0.0)))
    add("not ported: field preset axis", fork("two_voices", lambda r: r["parts"][0]["modulators"][1].update(preset="axis")))
    # raising
    add("raises: tempo unknown", "danced_chain", {"parts.0.modulators.0.tempo": "nope"})
    add("raises: amount 3", "danced_chain", {"parts.0.modulators.0.amount": 3.0})
    add("raises: nib style bad", fork("danced_chain", lambda r: r["renderer"].update(style="z")))
    add("raises: constant W 0", fork("two_voices", lambda r: r["parts"][0]["modulators"][0].update(W=0.0)))
    return out + pros_cases(quick)


#: slice 4c: the prosody family and the voices studies
PROS_STUDIES = ("bold_swell", "swell_sentence", "swell_answer", "chorus")


def pros_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice 4c: the `prosody` modulator (every rhythm, unit and event kind, checked first through the
    ported `nib` renderer), the `swell` / `swell_dots` / `restate` / `dev_beads` renderers, the
    `dev_chorus` arranger and the voices glue (a layer per voice, or one voice)."""
    out: list[tuple[str, dict]] = []
    studies = {sid: builtin_study(sid) for sid in PROS_STUDIES + ("danced_chain",)}

    def add(label, st, values=None, **extra):
        st = studies[st] if isinstance(st, str) else st
        p = {"study": st, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    def fork(sid, edit, controls=None):
        st = json.loads(json.dumps(studies[sid]))
        st.update({"id": f"my_{sid}", "label": f"My {sid}", "version": 2, "parent": {"id": sid, "version": 1}})
        edit(st["recipe"])
        if controls is not None:
            st["controls"] = controls(st["controls"])
        return st

    no_dots = lambda cs: [c for c in cs if not c["path"].startswith("renderer")]
    nib = lambda **kw: fork("bold_swell", lambda r: (r.update(renderer={"id": "nib", "style": "e", "pen": 0.4}),
                                                     r["parts"][0]["modulators"][0].update(**kw)), no_dots)
    add("pros: bold_swell prosody through nib", nib())
    for sid in PROS_STUDIES:
        add(f"{sid} defaults", sid)
    add("chorus voice 2", "chorus", voice=2)
    add("swell_answer voice 1", "swell_answer", voice=1)
    if quick:
        return out
    from axibridge.sources._gesture_studies import studies as ST, frozen_library as FL
    rnd = random.Random(44)
    for sid in PROS_STUDIES:
        st = studies[sid]
        ctrls = ST.check_study(ST.Study(**st), FL.FrozenLibrary()).controls
        for seed in (0, 1, 12345, 2_147_483_647):
            add(f"{sid} seed {seed}", sid, {"seed": seed})
        for c in st["controls"]:
            k = c.get("key") or c["path"]
            if c["type"] in ("int", "float") and k != "seed":
                lo, hi = c["min"], c["max"]
                mid = (lo + hi) / 2 if c["type"] == "float" else int((lo + hi) // 2)
                for v in (lo, hi, mid):
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 41})
            elif c["type"] == "choice":
                for v in next(x for x in ctrls if x.key == k).choices:
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 42})
            elif c["type"] in ("hand", "hands"):
                for i in range(6):
                    v = control_value(c, rnd)
                    add(f"{sid} {k} {v}", sid, {k: v, "seed": 43 + i})
        for i in range(8):
            v = {}
            for c in st["controls"]:
                k = c.get("key") or c["path"]
                ch = next(x for x in ctrls if x.key == k).choices if c["type"] in ("choice", "toggles") else None
                v[k] = control_value(c, rnd, ch)
            add(f"{sid} random {i}", sid, v)
    # the dots on a swell: every rule and shape, against the swell's mass
    for dots in ("count", "turns"):
        for shape in ("disc", "ring", "comma", "wound"):
            add(f"bold_swell dots {dots} {shape}", "bold_swell", {"renderer.dots": dots, "renderer.dot_shape": shape, "seed": 5})
    add("swell_answer dots turns", "swell_answer", {"parts.1.renderer.dots": "turns"})
    # swell forks: every profile, head placement and line mode
    sw = lambda **kw: fork("bold_swell", lambda r: r["renderer"].update(**kw), no_dots)
    for prof in ("bell", "lens", "drop", "press", "turn", "momentum", "sag", "necklace"):
        add(f"fork: swell profile {prof}", sw(profile=prof))
    for at in ("event", "end", "centre"):
        add(f"fork: swell at {at}", sw(at=at, profile="lens"))
    for line in ("wire", "none"):
        add(f"fork: swell line {line}", sw(line=line))
    add("fork: swell necklace lobes 6, tail 0", sw(profile="necklace", lobes=6, tail=0.0))
    add("fork: swell bell length 4, k_head 0.98", sw(profile="bell", length=4.0, k_head=0.98))
    add("fork: swell sag 1.5, pitch 3", sw(profile="sag", sag=1.5, pitch=3.0))
    add("fork: swell momentum carry 1.5, pen 1.5", sw(profile="momentum", carry=1.5, pen=1.5))
    add("fork: swell thr 0.9, size 40", sw(thr=0.9, size=40.0))
    add("fork: swell size 1, length_gain 0", sw(size=1.0, length_gain=0.0))
    add("fork: swell after timing (no emphasis: r - 1)", fork("bold_swell", lambda r: r["parts"][0].update(
        modulators=[{"id": "timing", "tempo": "staccato"}]), lambda cs: [c for c in cs if "modulators" not in c["path"]]))
    # swell_dots forks: every rule, shape and line mode
    sd = lambda **kw: fork("swell_sentence", lambda r: r["renderer"].update(**kw),
                           lambda cs: [c for c in cs if not c["path"].startswith("renderer")])
    for rule in ("inflection", "turns", "beat", "count", "decel", "fullstop", "pauses"):
        add(f"fork: swell_dots rule {rule}", sd(rule=rule, line="wire"))
    for shape in ("disc", "ring", "split", "comma", "wound"):
        add(f"fork: swell_dots shapes {shape}", sd(rule="beat", shape_L=shape, shape_s=shape, period=30.0))
    for line in ("wire", "none"):
        add(f"fork: swell_dots line {line}", sd(line=line))
    add("fork: swell_dots swell through", sd(swell_line="through"))
    add("fork: swell_dots sizes 'L.ms', rule turns", sd(rule="turns", sizes="L.ms", scale=12.0))
    add("fork: swell_dots sizes 'smL', rule count", sd(rule="count", sizes="smL"))
    add("fork: swell_dots decel 14, q 0.2", sd(rule="decel", decel_n=14, decel_q=0.2))
    add("fork: swell_dots pauses thr 0.5, gap 5", sd(rule="pauses", thr=0.5, gap=5.0))
    add("fork: swell_dots wobble 0.4, hole 0.85, wound none", sd(rule="beat", shape_L="wound", line="none", wobble=0.4, hole=0.85))
    add("fork: swell_dots fullstop on a hand (phrases from events)", fork("swell_sentence", lambda r: r["parts"][0].update(
        voice={"id": "hand", "hand": "shikasta", "length": 2.0, "joins": "smooth"}),
        lambda cs: [c for c in cs if not c["path"].startswith("parts.0.voice")]))
    # chorus forks: dev_chorus modes, restate bounds, bead shapes and lines
    ch = lambda **kw: fork("chorus", lambda r: r["arranger"].update(**kw), lambda cs: [c for c in cs if not c["path"].startswith("arranger")])
    for a in ("previous", "all", "leader", "none"):
        for by in ("space", "time"):
            add(f"fork: chorus answer_to {a} listen_by {by}", ch(answer_to=a, listen_by=by))
    add("fork: chorus rows layout", ch(layout="rows"))
    add("fork: chorus time, delay 0.3, window 0.1, answer 5", ch(listen_by="time", delay=0.3, window=0.1, answer=5.0))
    add("fork: chorus voices null", ch(voices=None))
    add("fork: chorus voices 1", ch(voices=1))
    add("fork: chorus inks cycled", ch(inks="green,purple"))
    part = lambda i, **kw: fork("chorus", lambda r: r["parts"][i]["renderer"].update(**kw))
    for b in ("none", "hull"):
        add(f"fork: chorus restate bound {b}", part(1, bound=b))
    add("fork: chorus restate copies 1", part(1, copies=1))
    add("fork: chorus restate copies 20, gamma 3, trim 0", part(1, copies=20, gamma=3.0, trim=0.0))
    for shape in ("string", "gather", "pool", "cluster", "knot"):
        for at in ("event", "peak", "end", "low"):
            add(f"fork: chorus beads {shape} at {at}", part(2, shape=shape, at=at))
    for line in ("wire", "nib", "none"):
        add(f"fork: chorus beads line {line}", part(2, line=line))
    add("fork: chorus beads nib c, cap 1", part(2, line="nib", nib_style="c", nib_cap=1.0))
    add("fork: chorus beads knot line none", part(2, shape="knot", line="none"))
    add("fork: chorus beads string spacing 0.6, loops 12", part(2, shape="string", spacing=0.6, loops=12))
    add("fork: chorus a part without prosody (heard as r / 2)", fork("chorus", lambda r: r["parts"][1].update(
        modulators=[{"id": "timing", "tempo": "staccato"}])))
    add("fork: swell_answer previous, time", fork("swell_answer", lambda r: r["arranger"].update(answer_to="previous", listen_by="time")))
    for v in range(4):
        add(f"chorus voice {v}", "chorus", voice=v)
    add("swell_answer voice 0", "swell_answer", voice=0)
    add("chorus voice 1 of 2", "chorus", {"arranger.voices": 2}, voice=1)
    add("chorus measure_role drawing", "chorus", measure_role="drawing")
    add("chorus measure_role chart", "chorus", measure_role="chart")
    add("raises: chorus voice 3 of 3", "chorus", {"arranger.voices": 3}, voice=3)
    add("raises: chorus voice with a measurement role", "chorus", voice=1, measure_role="chart")
    add("raises: voice on a non-voices study", "bold_swell", voice=0)
    add("raises: chorus inks bad", ch(inks="black,teal"))
    add("raises: swell profile bad", sw(profile="blob"))
    for rh in ("event", "regular", "syncopated", "phrase"):
        for unit in ("pulse", "segment"):
            add(f"pros: nib rhythm {rh} unit {unit}", nib(rhythm=rh, unit=unit, density=2.0, gap=10.0))
    add("pros: nib contrast 0, lead -6", nib(contrast=0.0, lead=-6.0))
    add("pros: nib contrast 2, lead 9, span 20", nib(contrast=2.0, lead=9.0, span=20.0))
    add("pros: nib metre 3 syncopated", nib(rhythm="syncopated", metre=3, density=1.5))
    add("pros: nib phrase_min 20, phrase", nib(rhythm="phrase", phrase_min=20.0, gap=5.0))
    add("pros: nib r_max 1, W 1, M 3", nib(r_max=1.0, W=1.0, M=3.0))
    for kinds in ("corner", "kappa", "inflection", "switch", "token", "corner,kappa", ""):
        add(f"pros: nib listen {kinds or 'none'}", nib(listen=kinds))
    add("pros: drift_tokens prosody nib (switch, token)", fork("swell_sentence", lambda r: r.update(
        renderer={"id": "nib", "style": "e", "pen": 0.4}), lambda cs: [c for c in cs if not c["path"].startswith("renderer")]))
    add("pros: prosody after timing (tempo events)", fork("danced_chain", lambda r: r["parts"][0]["modulators"].append(
        {"id": "prosody", "rhythm": "event", "density": 2.0})))
    add("raises: prosody listen bad", nib(listen="corner,nope"))
    return out


#: slice 5: the measure family
MEASURE_STUDIES = ("numbered_atlas", "margin_chart", "dance_atlas", "merged_shadow", "specimen_plate", "river_taxonomy",
                   "dance_triptych", "rechain")


def study_grid(sid: str, st: dict, add, rnd: random.Random, n_random: int = 8, seeds=(0, 1, 12345, 2_147_483_647)) -> None:
    """A study's defaults-derived grid: seeds, every numeric control at its bounds and middle, every
    choice, 6 sampled library values per library control, n_random random settings."""
    from axibridge.sources._gesture_studies import studies as ST, frozen_library as FL
    ctrls = ST.check_study(ST.Study(**st), FL.FrozenLibrary()).controls
    keys = {c.get("key") or c["path"] for c in st["controls"]}
    for seed in seeds:
        if "seed" in keys:
            add(f"{sid} seed {seed}", sid, {"seed": seed})
    for c in st["controls"]:
        k = c.get("key") or c["path"]
        if c["type"] in ("int", "float") and k != "seed":
            lo, hi = c["min"], c["max"]
            mid = (lo + hi) / 2 if c["type"] == "float" else int((lo + hi) // 2)
            for v in (lo, hi, mid):
                add(f"{sid} {k} {v}", sid, {k: v})
        elif c["type"] in ("choice", "toggles", "bool"):
            chs = next(x for x in ctrls if x.key == k).choices if c["type"] != "bool" else [False, True]
            for v in chs:
                add(f"{sid} {k} {v}", sid, {k: v})
        elif c["type"] in ("hand", "hands", "trail", "tempo"):
            for i in range(6):
                v = control_value(c, rnd)
                add(f"{sid} {k} {v}", sid, {k: v, **({"seed": 43 + i} if "seed" in keys else {})})
    for i in range(n_random):
        v = {}
        for c in st["controls"]:
            k = c.get("key") or c["path"]
            ch = next(x for x in ctrls if x.key == k).choices if c["type"] in ("choice", "toggles") else None
            v[k] = control_value(c, rnd, ch)
        add(f"{sid} random {i}", sid, v)


def measure_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice 5: `measure_pair` (every chart and layout it runs, the index modes), `measure_wire`, the
    measurement roles as layers."""
    out: list[tuple[str, dict]] = []
    studies = {sid: builtin_study(sid) for sid in MEASURE_STUDIES}

    def add(label, st, values=None, **extra):
        st = studies[st] if isinstance(st, str) else st
        p = {"study": st, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    def fork(sid, edit, controls=None):
        st = json.loads(json.dumps(studies[sid]))
        st.update({"id": f"my_{sid}", "label": f"My {sid}", "version": 2, "parent": {"id": sid, "version": 1}})
        edit(st["recipe"])
        if controls is not None:
            st["controls"] = controls(st["controls"])
        return st

    for sid in MEASURE_STUDIES:
        add(f"{sid} defaults", sid)
    if quick:
        return out
    rnd = random.Random(55)
    for sid in MEASURE_STUDIES:
        study_grid(sid, studies[sid], add, rnd)
    for sid in MEASURE_STUDIES[:3]:
        for role in ("drawing", "chart", "index"):
            add(f"{sid} measure_role {role}", sid, measure_role=role)
    mp = lambda sid, **kw: fork(sid, lambda r: r["parts"][0]["modulators"][0].update(**kw),
                                lambda cs: [c for c in cs if "modulators" not in c["path"]])
    for chart in ("kappa", "route", "atlas", "ledger"):
        for layout in ("margin", "diptych", "under"):
            add(f"fork: measure_pair {chart} {layout}", mp("margin_chart", chart=chart, layout=layout))
    for by in ("even", "seams", "peaks"):
        for n in (0, 1, 3, 40):
            add(f"fork: measure_pair index {n} by {by}", mp("margin_chart", index=n, index_by=by))
    for order in ("turning", "time", "hand", "length", "sign"):
        add(f"fork: measure_pair atlas order {order}", mp("numbered_atlas", order=order))
    add("fork: measure_pair atlas cells 4", mp("numbered_atlas", cells=4))
    add("fork: measure_pair atlas cells 80", mp("numbered_atlas", cells=80))
    add("fork: measure_pair kappa rows 12, label 8, index_h 6", mp("margin_chart", rows=12, label_h=8.0, index_h=6.0))
    add("fork: measure_pair split 0.1", mp("margin_chart", split=0.1))
    add("fork: measure_pair split 0.8 diptych", mp("margin_chart", split=0.8, layout="diptych"))
    add("fork: measure_pair route on a dance", mp("dance_atlas", chart="route", index_by="seams"))
    add("fork: measure_pair ledger on a dance", mp("dance_atlas", chart="ledger"))
    add("fork: measure_pair kappa on a hand", fork("margin_chart", lambda r: r["parts"][0].update(
        voice={"id": "hand", "hand": "shikasta", "length": 4.0, "joins": "smooth"}),
        lambda cs: [c for c in cs if not c["path"].startswith("parts.0.voice")]))
    add("fork: measure_wire pens 0.05 / 3", fork("margin_chart", lambda r: r["renderer"].update(pen=0.05, chart_pen=3.0)))
    add("fork: measure_pair margin null (reach)", fork("margin_chart", lambda r: r.update(margin=None)))
    add("fork: measure_pair then wire renderer", fork("margin_chart", lambda r: r.update(renderer={"id": "wire", "pen": 0.3})))
    add("fork: measure_pair drawing role on wire", fork("margin_chart", lambda r: r.update(renderer={"id": "wire", "pen": 0.3})),
        measure_role="chart")
    add("fork: measure_pair phase diptych", mp("margin_chart", chart="phase", layout="diptych"))
    add("fork: measure_pair phase under, peaks", mp("margin_chart", chart="phase", layout="under", index_by="peaks"))
    ms = lambda **kw: mp("merged_shadow", **kw)
    for law in ("kappa", "speed", "regime", "voice", "time"):
        for side in ("left", "right", "turns", "outer"):
            add(f"fork: measure_shadow {law} {side}", ms(law=law, side=side))
    for shape in ("beads", "strip"):
        for close in (0.0, 1.0, 4.0):
            add(f"fork: measure_shadow {shape} close {close}", ms(shape=shape, close=close))
    add("fork: measure_shadow merge none", ms(merge="none"))
    add("fork: measure_shadow keep_drawing", ms(keep_drawing=True))
    add("fork: measure_shadow gap 0 gain 0", ms(gap=0.0, gain=0.0))
    add("fork: measure_shadow gap 30 gain 60", ms(gap=30.0, gain=60.0))
    add("fork: measure_shadow margin null (reach)", fork("merged_shadow", lambda r: r.update(margin=None)))
    dance = {"id": "dance", "trail": "mantis", "effectors": "all", "t0": 0.0, "seconds": 12.0, "cut": "phrase"}
    for law in ("speed", "time"):
        add(f"fork: measure_shadow {law} on a dance", fork("merged_shadow", lambda r, law=law: (
            r["parts"][0].update(voice=dance), r["parts"][0]["modulators"][0].update(law=law)),
            lambda cs: [c for c in cs if not c["path"].startswith("parts.0")]))
    add("fork: measure_shadow after timing (regime)", fork("merged_shadow", lambda r: r["parts"][0]["modulators"].insert(
        0, {"id": "timing", "tempo": "staccato"})))
    add("merged_shadow measure_role shadow", "merged_shadow", measure_role="shadow")
    add("merged_shadow measure_role drawing", "merged_shadow", measure_role="drawing")
    mn = lambda sid, **kw: mp(sid, **kw)
    for cut in ("turning", "inflection", "pause", "hand", "crossing", "loops", "approach"):
        add(f"fork: measure_next cut {cut}", mn("specimen_plate", cut=cut))
        add(f"fork: measure_next dance cut {cut}", mn("dance_triptych", cut=cut))
    for plate in ("grid", "frieze", "exploded", "taxonomy"):
        for tr in (False, True):
            add(f"fork: measure_next plate {plate} trace {tr}", mn("specimen_plate", plate=plate, trace=tr))
    for norm in ("chord", "axis", "size", "axis+size"):
        add(f"fork: measure_next grid norm {norm}", mn("specimen_plate", plate="grid", norm=norm))
    for hist in ("none", "length", "turning", "strip"):
        for style in ("steps", "tally"):
            add(f"fork: measure_next hist {hist} {style}", mn("specimen_plate", hist=hist, hist_style=style))
    add("fork: measure_next tally on few specimens", mn("specimen_plate", hist="length", hist_style="tally", cells=8))
    for page in ("diptych", "margin", "triptych"):
        add(f"fork: measure_next page {page}", mn("specimen_plate", page=page))
    for order in ("time", "turning", "length", "sign", "match", "reverse", "family", "shuffle"):
        add(f"fork: measure_next triptych rechain {order}", mn("dance_triptych", rechain=order))
        add(f"fork: measure_next_rechain order {order}", mn("rechain", order=order))
    add("fork: measure_next triptych mirror, blend 4", mn("dance_triptych", mirror=True, blend=4.0))
    add("fork: measure_next_rechain no rotate, mirror, blend 6", mn("rechain", rotate=False, mirror=True, blend=6.0))
    for numbers in ("all", "drawing", "rechain", "none"):
        add(f"fork: measure_next numbers {numbers}", mn("dance_triptych", numbers=numbers))
    for sh in ("turns", "left"):
        add(f"fork: measure_next shadow {sh}", mn("specimen_plate", shadow=sh, shadow_gain=8.0))
    add("fork: measure_next avoid off", mn("specimen_plate", avoid=False))
    add("fork: measure_next group hand", mn("specimen_plate", group="hand"))
    add("fork: measure_next families 2 / 10", mn("specimen_plate", families=2))
    add("fork: measure_next families 10, cells 120", mn("specimen_plate", families=10, cells=120))
    add("fork: measure_next cells 2", mn("specimen_plate", cells=2))
    add("fork: measure_next grain 0.002 / 0.08", mn("specimen_plate", grain=0.002))
    add("fork: measure_next grain 0.08", mn("specimen_plate", grain=0.08))
    add("fork: measure_next exploded cap 0, explode 3", mn("specimen_plate", plate="exploded", cap=0.0, explode=3.0))
    add("fork: measure_next frieze degrees off, label 6", mn("specimen_plate", plate="frieze", degrees=False, label_h=6.0))
    add("fork: measure_next_rechain on a dance", fork("rechain", lambda r: r["parts"][0].update(
        voice={"id": "dance", "trail": "mantis", "effectors": "all", "t0": 0.0, "seconds": 12.0, "cut": "phrase"}),
        lambda cs: [c for c in cs if not c["path"].startswith("parts.0.voice")]))
    for sid in ("specimen_plate", "dance_triptych"):
        for role in ("drawing", "chart", "index", "rechain"):
            add(f"{sid} measure_role {role}", sid, measure_role=role)
    add("raises: measure_pair chart bad", mp("margin_chart", chart="nope"))
    add("raises: measure_pair cells 3", mp("numbered_atlas", cells=3))
    return out


#: slice 5, part 3: the machine grammars and annotate
MACHINE_STUDIES = ("drawing_and_measure",)


def machine_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice 5, part 3: `handover` (every grammar, every `at`, the options at their bounds) and `annotate` (every
    chart x every layout), on drawing_and_measure's recipe."""
    out: list[tuple[str, dict]] = []
    studies = {sid: builtin_study(sid) for sid in MACHINE_STUDIES}

    def add(label, st, values=None, **extra):
        st = studies[st] if isinstance(st, str) else st
        p = {"study": st, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    def fork(edit, voice=None):
        st = json.loads(json.dumps(studies["drawing_and_measure"]))
        st.update({"id": "my_dm", "label": "My dm", "version": 2, "parent": {"id": "drawing_and_measure", "version": 1}})
        if voice is not None:
            st["recipe"]["parts"][0]["voice"] = voice
        edit(st["recipe"])
        st["controls"] = [c for c in st["controls"] if c["path"] == "seed"]
        return st

    def ho(voice=None, **kw):
        return fork(lambda r: r["parts"][0]["modulators"][0].update(**kw), voice)

    def an(voice=None, **kw):
        return fork(lambda r: r["parts"][0]["modulators"][1].update(**kw), voice)

    for sid in MACHINE_STUDIES:
        add(f"{sid} defaults", sid)
    if quick:
        return out
    rnd = random.Random(56)
    for sid in MACHINE_STUDIES:
        study_grid(sid, studies[sid], add, rnd, n_random=12)
    for role in ("drawing", "chart"):
        add(f"drawing_and_measure measure_role {role}", "drawing_and_measure", measure_role=role)
    G = ("compass", "ruler", "stair", "koch", "lsys", "codebook")
    for g in G:
        for seed in (0, 5, 77):
            add(f"fork: handover {g} alone seed {seed}", ho(a=g, b="none", share=0.6), {"seed": seed})
        for at in ("even", "random", "straight"):
            add(f"fork: handover {g} at {at}", ho(a=g, b="none", at=at, share=0.5))
        add(f"fork: handover {g} unit 0.3", ho(a=g, b="none", unit=0.3, share=0.4))
        add(f"fork: handover {g} unit 40", ho(a=g, b="none", unit=40.0, share=0.9, stretch=400.0))
        add(f"fork: handover {g} stretch 2", ho(a=g, b="none", stretch=2.0, share=0.95))
    for i, (a, b) in enumerate([(a, b) for a in G for b in G if a != b]):
        if i % 3 == 0:
            add(f"fork: handover {a} + {b}", ho(a=a, b=b, share=0.7))
    for k in (2, 3, 16):
        add(f"fork: handover compass k {k}", ho(a="compass", b="codebook", k=k, share=0.6))
    for ang in (5.0, 90.0, 175.0):
        add(f"fork: handover lsys angle {ang}", ho(a="lsys", b="none", angle=ang, share=0.6))
    for rules in ("", "L=,R=RRS", "S=LLLLLLLLL,L=SRS", "nonsense", "L=LSR ,  R = RRS,S=SL,X=L,S=Q"):
        for depth in (0, 2, 4):
            add(f"fork: handover lsys rules {rules!r} depth {depth}", ho(a="lsys", b="koch", rules=rules, depth=depth, share=0.6))
    for ov in (0.0, 1.5):
        add(f"fork: handover ruler overshoot {ov}", ho(a="ruler", b="none", overshoot=ov, share=0.8))
    for share in (0.0, 0.05, 0.95):
        add(f"fork: handover share {share}", ho(share=share))
    add("fork: handover on a hand (no seams)", ho(voice={"id": "hand", "hand": "matisse", "length": 4.0}, share=0.5))
    add("fork: handover on a dance", ho(voice={"id": "dance", "trail": "mantis", "effectors": "all", "t0": 0.0, "seconds": 20.0, "cut": "phrase"}, share=0.5, a="codebook"))
    add("fork: handover codebook long line", ho(voice={"id": "drift", "hands": ["matisse", "lichtenberg"], "length": 12.0},
                                                 a="codebook", b="koch", share=0.8, unit=1.0))
    for chart in ("kappa", "route", "tempo", "phase", "atlas", "ledger"):
        for layout in ("below", "right", "shadow"):
            add(f"fork: annotate {chart} {layout}", an(chart=chart, layout=layout))
    for rows in (1, 12):
        add(f"fork: annotate rows {rows}", an(rows=rows))
    for split in (0.1, 0.8):
        add(f"fork: annotate split {split}", an(split=split, layout="below"))
    add("fork: annotate shadow gap 0 gain 60", an(layout="shadow", gap=0.0, gain=60.0, chart="route"))
    add("fork: annotate shadow gap 30 gain 0", an(layout="shadow", gap=30.0, gain=0.0))
    add("fork: annotate label_h 8", an(label_h=8.0, chart="route"))
    add("fork: annotate tempo after timing", fork(lambda r: r["parts"][0]["modulators"].insert(
        0, {"id": "timing", "tempo": library_ids("tempo")[0]}) or r["parts"][0]["modulators"][2].update(chart="tempo")))
    add("fork: annotate without handover", fork(lambda r: r["parts"][0]["modulators"].pop(0)))
    add("fork: annotate twice", fork(lambda r: r["parts"][0]["modulators"].append(
        {"id": "annotate", "chart": "route", "layout": "below"})))
    add("fork: annotate wire pen 2", fork(lambda r: r["renderer"].update(pen=2.0)))
    for hand, amount, keep in (("matisse", 1.5, 0.006), ("shikasta", 0.0, 0.2), ("lichtenberg", 3.0, 0.01)):
        add(f"fork: annotate drawn_by {hand} amount {amount} keep {keep}", an(drawn_by=hand, amount=amount, keep=keep))
    add("fork: annotate shadow drawn_by", an(drawn_by="matisse", layout="shadow"))
    # ledger_straight: measure_pair drawn_by (grammar.restyle + the clothoid fit)
    st = builtin_study("ledger_straight")
    studies["ledger_straight"] = st
    add("ledger_straight defaults", "ledger_straight")
    study_grid("ledger_straight", st, add, rnd, n_random=6, seeds=(0, 12345))
    mp = lambda **kw: dict(json.loads(json.dumps(st)), id="my_ls", label="My ls", version=2,
                           parent={"id": "ledger_straight", "version": 1},
                           recipe=dict(json.loads(json.dumps(st["recipe"])), parts=[dict(st["recipe"]["parts"][0], modulators=[
                               dict(st["recipe"]["parts"][0]["modulators"][0], **kw)])]),
                           controls=[c for c in st["controls"] if c["path"] == "seed"])
    for chart in ("kappa", "route", "phase", "atlas"):
        add(f"fork: ledger_straight chart {chart} drawn", mp(chart=chart))
    for ks in ("rules", "rules+text", "frame"):
        add(f"fork: ledger_straight straight {ks} share 0.3", mp(straight=ks, straight_share=0.3))
    add("fork: ledger_straight keep 0.04", mp(keep=0.04))
    add("fork: ledger_straight layout margin", mp(layout="margin"))
    sp_st = builtin_study("specimen_plate")
    for ks in ("rules+labels", "labels", "rules+labels+specimens", "none"):
        st2 = json.loads(json.dumps(sp_st))
        st2.update({"id": "my_sp", "label": "My sp", "version": 2, "parent": {"id": "specimen_plate", "version": 1}})
        st2["recipe"]["parts"][0]["modulators"][0].update(drawn_by="shikasta", straight=ks)
        st2["controls"] = [c for c in st2["controls"] if c["path"] == "seed"]
        add(f"fork: specimen_plate drawn_by shikasta straight {ks}", st2)
    # shape_atlas: the grid arranger, the diagram voice
    sa = builtin_study("shape_atlas")
    studies["shape_atlas"] = sa
    add("shape_atlas defaults", "shape_atlas")
    add("shape_atlas drawn by the machine", "shape_atlas", {"drawn_by": None})
    study_grid("shape_atlas", sa, add, rnd, n_random=3, seeds=(1,))

    def sa_fork(edit):
        st2 = json.loads(json.dumps(sa))
        st2.update({"id": "my_sa", "label": "My sa", "version": 2, "parent": {"id": "shape_atlas", "version": 1}})
        edit(st2["recipe"])
        st2["controls"] = [c for c in st2["controls"] if c["path"] == "seed"]
        return st2
    for cols, scale, gap in ((0, "common", 0.0), (1, "common", 10.0), (3, "cell", 0.0), (0, "cell", 40.0)):
        add(f"fork: shape_atlas grid cols {cols} {scale} gap {gap}", sa_fork(lambda r: r["arranger"].update(cols=cols, scale=scale, gap=gap)))
    for chart in ("kappa", "route", "tempo", "phase", "ledger"):
        add(f"fork: shape_atlas diagram {chart} (machine)", sa_fork(lambda r: [p["voice"].update(chart=chart, drawn_by=None) for p in r["parts"]]))
    add("fork: shape_atlas diagram with machines", sa_fork(lambda r: [p["voice"].update(machine_a="ruler", machine_b="koch", drawn_by=None, of_part=None) for p in r["parts"]]))
    add("fork: shape_atlas aspect none", sa_fork(lambda r: [p["voice"].update(aspect=None, drawn_by=None) for p in r["parts"]]))
    add("fork: shape_atlas grid of drift voices", sa_fork(lambda r: r.update(parts=[{"voice": {"id": "drift", "hands": ["matisse", "shikasta"]}}] * 3)))
    return out


#: slice 6: the remaining arrangers and voices
SLICE6_STUDIES = ("river_zoom", "limb_signs", "limb_signs_levitation", "found_ground", "listen", "arch")


def slice6_cases(quick: bool) -> list[tuple[str, dict]]:
    """Slice 6: river_zoom (every schedule, both courses, both headings, the window mode)."""
    out: list[tuple[str, dict]] = []
    studies = {sid: builtin_study(sid) for sid in SLICE6_STUDIES}

    def add(label, st, values=None, **extra):
        st = studies[st] if isinstance(st, str) else st
        p = {"study": st, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    def fork(sid, edit):
        st = json.loads(json.dumps(studies[sid]))
        st.update({"id": f"my_{sid}", "label": f"My {sid}", "version": 2, "parent": {"id": sid, "version": 1}})
        edit(st["recipe"])
        st["controls"] = [c for c in st["controls"] if c["path"] == "seed"] or st["controls"]
        return st

    for sid in SLICE6_STUDIES:
        add(f"{sid} defaults", sid)
    if quick:
        return out
    rnd = random.Random(66)
    for sid in SLICE6_STUDIES:
        study_grid(sid, studies[sid], add, rnd)
    rz = lambda **kw: fork("river_zoom", lambda r: r["parts"][0]["voice"].update(**kw))
    for sch in ("push", "pulses", "drift", "dive", "steps", "ramp_in", "ramp_out", "swell", "breath"):
        for course in ("free", "steer"):
            add(f"fork: river_zoom {sch} {course}", rz(schedule=sch, course=course, recur=4, max_mm=3000.0))
    for kw in ({"heading": "step"}, {"smooth_w": 4.0}, {"smooth_w": 12.0, "zoom": 80.0}, {"angle": 75.0, "course": "steer"},
               {"turn_mm": 10.0, "course": "steer", "valley_w": 20.0}, {"valley_w": 400.0, "course": "steer"},
               {"far_mm_per_km": 3.0, "max_mm": 100.0}, {"zoom": 1.0}, {"start": 0.95, "river": 0.02}, {"pace": 1.0},
               {"recur": 1, "schedule": "steps"}, {"recur": 8, "schedule": "pulses"}):
        add(f"fork: river_zoom {kw}", rz(**kw))
    for kw in ({}, {"frames": 2}, {"frames": 12, "zoom": 64.0}, {"pan": 1.0}, {"pan": -1.0, "angle": -120.0}, {"span_w": 100.0},
               {"span_w": 8000.0, "start": 0.5}):
        add(f"fork: river_zoom window {kw}", rz(mode="window", **kw))
    add("fork: river_zoom in a grid", fork("river_zoom", lambda r: r.update(arranger={"id": "grid", "cols": 0}, parts=r["parts"] * 2)))
    ls = lambda sid="limb_signs", **kw: fork(sid, lambda r: r["parts"][0]["voice"].update(**kw))
    for kw in ({"with_": "others"}, {"with_": "none"}, {"layout": "rows", "with_": "others"}, {"layout": "rows", "row_gap": 2.0},
               {"draw": "stops"}, {"close": "carry"}, {"size": "true", "scale": 2.0}, {"limbs": "all"}, {"ramp": 0.0},
               {"max_glyphs": 12, "still": 0.8}, {"spread": 0.0}, {"t0": 30.0, "seconds": 5.0}, {"merge_s": 0.0, "min_hold_s": 0.05},
               {"pad_s": 0.0, "max_fig_s": 0.2}, {"slow_mass": 0.0, "r_glyph": 2.0}, {"nib_deg": -60.0, "nib_mm": 3.0}):
        add(f"fork: limb_signs {kw}", ls(**kw))
    for style in ("a", "b", "c", "e", "b++c+e"):
        add(f"fork: limb_signs nib {style}", fork("limb_signs", lambda r: r["renderer"].update(style=style)))
    add("fork: limb_signs inks red,black", fork("limb_signs", lambda r: r["renderer"].update(inks="red, black")))
    add("limb_signs voice 1", "limb_signs", voice=1)
    add("raises: limb_signs a pen the study lacks", fork("limb_signs", lambda r: r["renderer"].update(inks="black,blue")))
    add("not ported: limb_signs pick turning", ls(pick="turning"))
    fg = lambda **kw: fork("found_ground", lambda r: r["arranger"].update(**kw))
    for kw in ({"roles": "found,found,made"}, {"roles": "found,found,made", "grow_flip": False},
               {"roles": "found,found,made", "grow_reach": 1.0}, {"roles": "found,found,made", "grow_reach": 300.0, "ride_gap": 0.0},
               {"roles": "found,made,late"}, {"roles": "made,found,late", "cover_cuts": "made"}, {"roles": "found,made,made"},
               {"found": 0}, {"found": 0, "late": 0}, {"late": 0}, {"found": 3, "late": 0},
               {"cover_boxes": []}, {"cover_boxes": [], "cover_shape": "sheet", "cover_mode": "tint"},
               {"cover_boxes": [], "cover_shape": "cut", "covers": 3, "cover_w": [0.2], "cover_aspect": []},
               {"cover_boxes": [], "covers": 1, "roles": "found,found,made", "cover_tilt": 40.0},
               {"ride_gap": 0.0}, {"cover_edge": "drawn"}, {"late_borrow": "none"}, {"late_borrow": "edges"},
               {"cover_cuts": "found"}, {"cover_cuts": "made"}, {"late_grow": True}, {"late_grow": True, "grow_flip": False},
               {"max_rides": 0}, {"max_rides": 60, "capture": 30.0, "align": 0.0, "late_capture": 30.0},
               {"crop": 0.6}, {"crop": 2.5}, {"step": 1.0}, {"step": 0.2}, {"min_stub": 0.0}, {"min_stub": 50.0},
               {"found_boxes": []}, {"found_boxes": [0.5, 0.5, 0.9, 0.9, 30.0]}, {"made_box": [0.5, 0.5, 0.5, 0.5], "roles": "found,found,made"},
               {"late_box": []}, {"ramp": 0.0}, {"ramp": 20.0}, {"return_mm": 1.0}, {"ride_sd": 0.0}, {"ride_sd": 1.5},
               {"max_offset": 1.0}, {"min_ride": 0.5}, {"min_ride": 100.0},
               {"cover_boxes": [0.5, 0.5, 0.3, 0.3, 0.0, 0.0, 0.0, 0.5, 0.3, 0.2, 0.2, 45.0, 1.0, 1.0, 0.4, 0.7, 0.3, 0.2, -20.0, 2.0, 0.0,
                                0.6, 0.8, 0.2, 0.1, 5.0, 3.0, 1.0]},
               {"cover_use": "all-tint", "cover_cuts": "all"}):
        add(f"fork: found_ground {kw}", fg(**kw))
    for kw in ({"tint_ink": "red-400", "made_ink": "blue-400", "roles": "found,found,made"},
               {"found_ink": "purple-400", "cover_boxes": [0.5, 0.5, 0.8, 0.8, 3.0, 5.0, 1.0]}):
        st = fg(**kw)
        st["inks"] = st["inks"] + ["red-400", "blue-400", "purple-400"]
        add(f"fork: found_ground {kw} (inks added)", st)
    add("raises: found_ground a pen the study lacks", fg(found_ink="purple-400"))
    add("fork: found_ground plate triptych", fork("found_ground", lambda r: r["parts"][0]["modulators"][0].update(page="triptych")))
    add("fork: found_ground river angle 60 start 0.5", fork("found_ground", lambda r: r["parts"][1]["voice"].update(angle=60.0, start=0.5, span_w=1000)))
    add("raises: found_ground roles found,late", fg(roles="found,late"))
    add("raises: found_ground an unknown ink", fg(late_ink="teal"))
    li = lambda **kw: fork("listen", lambda r: r["arranger"].update(**kw))
    for rel in ("imitate,exaggerate,translate,refuse", "echo,calm,nest,bind", "imitate,translate,echo", "exaggerate,refuse,bind",
                "imitate", "exaggerate", "translate", "refuse", "echo", "calm", "nest", "bind", "refuse,nest", "calm,echo", ""):
        for seed in (15102, 7, 2024):
            add(f"fork: listen relations {rel or 'none'} seed {seed}", fork("listen", lambda r: (r["arranger"].update(relations=rel), r.update(seed=seed))))
    for kw in ({"mask_p": 1.0, "river_p": 1.0}, {"mask_p": 1.0, "river_p": 0.0, "pens": 2}, {"mask_p": 1.0, "pens": 1},
               {"density": 0.2}, {"density": 0.8}, {"density": 0.8, "mask_p": 1.0}, {"pens": 3, "river_p": 1.0}, {"pens": 4},
               {"relations": " imitate , refuse ,nope"}):
        for seed in (15102, 3, 99, 123456):
            add(f"fork: listen {kw} seed {seed}", fork("listen", lambda r: (r["arranger"].update(**kw), r.update(seed=seed))))
    for frame in ((300.0, 218.0), (120.0, 300.0), (300.0, 80.0), (60.0, 60.0)):
        for seed in (15102, 5):
            add(f"fork: listen frame {frame} seed {seed}", fork("listen", lambda r: r.update(frame=list(frame), seed=seed)))
    add("fork: listen three hands", fork("listen", lambda r: r.update(parts=r["parts"][:3])))
    add("fork: listen no hands given (the pool)", fork("listen", lambda r: r.update(parts=[{"voice": {"id": "drift", "hands": ["matisse", "shikasta"]}}])))
    add("listen voice 2", "listen", voice=2)
    def single(voice, renderer=None):
        return fork("listen", lambda r: r.update(arranger={"id": "single"}, parts=[{"voice": voice}],
                                                 renderer=renderer or {"id": "wire", "pen": 0.3}))
    for g in ("compass", "ruler", "stair", "koch", "lsys", "codebook"):
        for hand, seed in (("matisse", 1), ("hokusai", 7), ("river_bend", 15002)):
            st = single({"id": "machine", "grammar": g, "hand": hand, "length": 3.0})
            st["recipe"]["seed"] = seed
            add(f"fork: machine voice {g} {hand} seed {seed}", st)
    for kw in ({}, {"hand": "meander69", "length": 5.0}, {"habit": "leaky", "route": "centre"}, {"K": 3, "recall": 0.0},
               {"exhaust": 1, "press_hold": 5.0, "press_on": 0.1}, {"c_rate": 0.0, "keep": 0.5}, {"route": "centre", "pull": 0.0}):
        for seed in (3966, 11):
            st = single({"id": "accrue_walk", "hand": "river_belt", **kw})
            st["recipe"]["seed"] = seed
            add(f"fork: accrue_walk {kw} seed {seed}", st)
    river = {"id": "oehlen_found_river", "tile": "SB19", "rank": 0, "start": 0.3, "span_w": 1300, "angle": 0.0, "stems": "grwl_far_sb19"}
    hands = ["dance_thrusting", "river_bend", "hokusai", "mime_mantis", "fly_fru", "trail_miner"]
    def fp(found_parts, n_hands, seed, **arr):
        parts = [{"voice": v} for v in found_parts] + [{"voice": {"id": "hand", "hand": hands[k % 6], "length": 2.5, "joins": "smooth"}}
                                                       for k in range(n_hands)]
        a = {"id": "found_play", "found": len(found_parts), "lines": n_hands, **arr}
        return fork("found_ground", lambda r: r.update(arranger=a, parts=parts, seed=seed))
    machine = {"id": "machine", "grammar": "stair", "hand": "matisse", "length": 3.0}
    for seed in (1, 7, 15002, 99):
        add(f"fork: found_play river + 3 hands seed {seed}", fp([river], 3, seed))
        add(f"fork: found_play river + machine + 5 hands seed {seed}", fp([river, machine], 5, seed, found_boxes=[0.45, 0.5, 0.8, 0.3, 4.0, 0.5, 0.6, 0.5, 0.3, -10.0],
                                                                            made_boxes=[0.5, 0.5, 0.4, 0.4, 0.3, 0.4, 0.3, 0.3], cover_after=2, answers=3))
    for kw in ({"rules": "R1,R2,R3"}, {"rules": "R4,R5", "cover_after": 0}, {"breaks": False}, {"catches": 0}, {"answers": 0},
               {"answer_p": 1.0, "call_reach": 300.0}, {"answer_p": 0.0}, {"cover_after": -1}, {"cover_after": 5, "made_share": 0.0},
               {"cover_edge": "none", "cover_after": 1}, {"ride": 60.0, "catches": 12, "immune_mm": 0.0}, {"capture": 20.0, "align": 0.2},
               {"motif_len": 150.0, "lead": 0.0}, {"sigma": 0.0, "motif_scale": 4.0}, {"hand_amp": 30.0, "hand_scale": 1.5, "full_hand": 200.0},
               {"step": 0.6}, {"listen_k": 2.0, "straight_k": 1.0}):
        add(f"fork: found_play {kw}", fp([river], 4, 15002, **kw))
    add("fork: found_play hands only", fp([], 4, 3))
    add("fork: found_play machine only", fp([machine], 3, 3))
    add("fork: machine voice source_part 3", single({"id": "machine", "grammar": "stair", "hand": "meander69", "source_part": 3, "unit": 0.08}))
    ar = lambda seed=None, frame=None, **kw: fork("arch", lambda r: (r["arranger"].update(**kw), seed is not None and r.update(seed=seed),
                                                                   frame is not None and r.update(frame=list(frame))))
    for fams in ("danced", "swell", "flicker", "passer", "danced,swell", "flicker,passer", "danced,passer", "swell,flicker", ""):
        for seed in (15002, 21):
            add(f"fork: arch families {fams or 'none'} seed {seed}", ar(seed, families=fams))
    for kw in ({"acts": ""}, {"acts": "container"}, {"acts": "counter"}, {"duet": 1.0}, {"duet": 1.0, "pens": 1}, {"density": 0.0},
               {"density": 1.0}, {"pens": 5, "mode": "pair"}, {"pens": 2, "mode": "lines"}, {"pens": 4, "mode": "registers"}):
        for seed in (15002, 15010, 7):
            add(f"fork: arch {kw} seed {seed}", ar(seed, **kw))
    for frame in ((300.0, 125.0), (205.0, 205.0), (160.0, 215.0), (250.0, 175.0)):
        for seed in (15002, 3):
            add(f"fork: arch frame {frame} seed {seed}", ar(seed, frame))
    for seed in range(100, 124):
        add(f"fork: arch seed {seed}", ar(seed))
    add("raises: arch unknown family", ar(families="danced,nope"))
    # river_zoom's second mode (line_source: relay): the hdist_zoom voice and the lcorp_ink renderer
    R = {"line_source": "relay"}
    relay = next(m for m in studies["river_zoom"]["modes"]["choices"] if m["id"] == "relay")
    add("river_zoom relay defaults", "river_zoom", dict(R))
    for seed in (0, 1, 12345, 2_147_483_647):
        add(f"river_zoom relay seed {seed}", "river_zoom", {**R, "seed": seed})
    for c in relay["controls"]:
        k = c["path"]
        if c["type"] in ("int", "float") and k != "seed":
            lo, hi = c["min"], c["max"]
            for v in (lo, hi, (lo + hi) / 2):
                add(f"river_zoom relay {k} {v}", "river_zoom", {**R, k: v})
        elif c["type"] == "hands":
            for i in range(6):
                v = control_value(c, rnd)
                add(f"river_zoom relay {k} {v}", "river_zoom", {**R, k: v, "seed": 43 + i})
    for i in range(8):
        add(f"river_zoom relay random {i}", "river_zoom", {**R, **{c["path"]: control_value(c, rnd) for c in relay["controls"]}})

    def rl(voice=None, renderer=None):
        st = json.loads(json.dumps(studies["river_zoom"]))
        st.update({"id": "my_river_zoom", "label": "My river_zoom", "version": 2, "parent": {"id": "river_zoom", "version": 1}})
        r = next(m for m in st["modes"]["choices"] if m["id"] == "relay")["recipe"]
        r["parts"][0]["voice"].update(voice or {})
        r["renderer"].update(renderer or {})
        return st
    for kw in ({"calib": "ladder"}, {"calib": "ladder", "valley": 0.0}, {"calib": "ladder", "valley": 40.0, "fine_mm": 3.0, "top_mm": 120.0},
               {"calib": "ladder", "far_min_mm": 5.0, "far_max_mm": 4.0}, {"zoom": 8.0}, {"far_turn_mm": 6.0}, {"reveal": 0.4},
               {"reveal": 0.0, "res_mm": 2.0}, {"pace": 0.0}, {"pace": 1.0}, {"angle": 45.0}, {"drawn_mm": 600.0}, {"drawn_mm": 6000.0},
               {"valley_R": 0.0}, {"valley_R": 8.0}, {"hands": ["matisse"]}, {"hands": ["hokusai", "matisse", "shikasta", "river_bend", "fly_fru", "trail_borer"]},
               {"zoom_max": 64.0, "peak_fine_mm": 40.0}, {"res_mm": 0.1}):
        add(f"fork: river_zoom relay {kw}", rl(kw), R)
    for kw in ({"source": "hand"}, {"source": "hand", "hand": "matisse", "schedule": "pulses", "recur": 4}, {"source": "hand", "schedule": "breath"},
               {"source": "hand", "span": 0.0}, {"source": "hand", "fill": 0.0}, {"source": "hand", "valley_R": 0.0}, {"source": "hand", "span": 1.0},
               {"source": "hand", "calib": "ladder"}, {"source": "hand", "calib": "ladder", "span": 1.0, "fill": 0.5}, {"source": "hand", "drawn_mm": 300.0}):
        add(f"fork: river_zoom relay {kw}", rl(kw), R)
    for kw in ({"by": "none"}, {"by": "part"}, {"min_run": 0.0}, {"min_run": 50.0}, {"inks": "red"}, {"inks": " , "}, {"pen": 1.5}):
        add(f"fork: river_zoom relay ink {kw}", rl(renderer=kw), R)
    add("raises: river_zoom relay an unknown hand", "river_zoom", {**R, "parts.0.voice.hands": ["nope"]})
    add("raises: river_zoom an unknown line source", "river_zoom", {"line_source": "lake"})
    add("raises: river_zoom rank 3 (not frozen)", rz(rank=3))
    add("raises: river_zoom tile SB18 (not frozen)", rz(tile="SB18"))
    return out + sampler_cases()


# seeds whose combination reaches each module the sampler adds (poly_scatter, coil, field bands /
# radial, restate, a handover, a machine wire, an annotation with and without drawn_by)
SAMPLER_SEEDS = sorted(set(range(24)) | {28, 40, 46, 47, 55, 69, 75, 111, 126, 135, 140, 146, 167})


def sampler_cases() -> list[tuple[str, dict]]:
    """The Sampler study: seeds as drawn and clean, its grid, frames, kept layers (`sampled`)."""
    out: list[tuple[str, dict]] = []
    st = builtin_study("sampler")

    def add(label, study, values=None, **extra):
        p = {"study": study, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    def fork(edit):
        s = json.loads(json.dumps(st))
        s.update({"id": "my_sampler", "label": "My sampler", "version": 3, "parent": {"id": "sampler", "version": 2}})
        edit(s["recipe"])
        return s
    add("sampler defaults", st)
    for seed in SAMPLER_SEEDS:
        add(f"sampler seed {seed}", st, {"seed": seed})
    for seed in SAMPLER_SEEDS[::2]:
        add(f"sampler seed {seed} clean", st, {"seed": seed, "clean": True})
    for seed in (2_147_483_647, 1 << 30, 99_999):
        add(f"sampler seed {seed}", st, {"seed": seed})
    for fr in ([100.0, 300.0], [400.0, 218.0], [60.0, 60.0]):
        add(f"sampler frame {fr}", fork(lambda r: r.update(frame=fr)), {"seed": 30})
    add("raises: sampler a recipe without clean (the clean control finds no path)", fork(lambda r: r.pop("clean")), {"seed": 19})
    from axibridge.sources._gesture_studies import frozen_library as FL, studies as ST
    from axibridge.sources._gesture_studies.kit import sampler
    lib = FL.FrozenLibrary()
    kept = sampler.sample(7, library=lib)
    key = ST.sample_key({"frame": [267.0, 180.0], "seed": 12, "clean": False})
    add("sampler kept layer (seed 12 keeps seed 7's combination)", st, {"seed": 12}, sampled={"of": key, "recipe": kept})
    add("sampler kept layer, another seed (sampled afresh)", st, {"seed": 13}, sampled={"of": key, "recipe": kept})
    add("sampler kept layer, clean asked (sampled afresh)", st, {"seed": 12, "clean": True}, sampled={"of": key, "recipe": kept})
    add("raises: sampler kept recipe out of range", st, {"seed": 12},
        sampled={"of": key, "recipe": {**kept, "frame": [500.0, 100.0]}})
    add("raises: sampler recipe extra key", fork(lambda r: r.update(margin=3.0)))
    add("raises: sampler clean not a bool", fork(lambda r: r.update(clean=1)))
    add("raises: sampler frame out of range", fork(lambda r: r.update(frame=[10.0, 100.0])))
    add("raises: sampler seed a float", fork(lambda r: r.update(seed=3.0)))
    add("raises: sampler seed out of range", st, {"seed": -1})

    # the modules the sampler brought in, on other studies' recipes
    def kfork(sid, edit):
        s = json.loads(json.dumps(builtin_study(sid)))
        s.update({"id": f"my_{sid}", "label": f"My {sid}", "version": 2, "parent": {"id": sid, "version": 1}})
        edit(s["recipe"])
        s["controls"] = [c for c in s["controls"] if c["path"] == "seed"] or s["controls"]
        return s
    coil = {"id": "coil", "pen": 0.4, "thr": 0.15, "rings": 5, "gamma": 1.0, "spacing": 0.6, "jitter": 0.25, "shape": "spiral"}
    for kw in ({}, {"shape": "rings"}, {"jitter": 0.0}, {"rings": 1}, {"rings": 14, "gamma": 2.5, "spacing": 1.5}, {"thr": 0.6},
               {"thr": 0.0, "shape": "rings", "jitter": 2.0}, {"spacing": 0.1, "pen": 0.1}):
        for seed in (7601, 3):
            add(f"fork: coil {kw} seed {seed}", kfork("bold_swell", lambda r: r.update(renderer={**coil, **kw}, seed=seed)))
    add("fork: coil on a nib study (r / 2)", kfork("two_voices", lambda r: r["parts"][0].update(renderer=coil)))
    sc = {"id": "poly_scatter", "counts": [1, 5, 12], "sizes": [0.8, 0.3, 0.13], "mode": "cut", "bleed": 0.2, "pull": "free", "gap": 3.0,
          "overlap": 0.15, "rotate": "none", "annotate": "none", "annotator": -1, "n_annot": 4, "annot_amp": 2.2}
    for kw in ({}, {"mode": "restate"}, {"pull": "edges"}, {"rotate": "quarter"}, {"rotate": "voice"}, {"bleed": 1.0}, {"bleed": 0.0, "gap": 0.0},
               {"counts": [2, 3]}, {"counts": [1], "sizes": [0.5]}, {"counts": [3, 7, 20], "sizes": [0.4, 0.2, 0.06], "overlap": 0.0},
               {"annotate": "underline", "annotator": 2}, {"annotate": "mixed", "n_annot": 9}, {"annotate": "echo", "annotator": 0},
               {"counts": [1, 2, 3], "sizes": [1.2, 1.2, 1.2]}):
        for seed in (7300, 11):
            add(f"fork: poly_scatter {kw} seed {seed}", kfork("three_voices", lambda r: r.update(arranger={**sc, **kw}, seed=seed)))
    add("raises: poly_scatter annotator 5 of 3", kfork("three_voices", lambda r: r.update(arranger={**sc, "annotate": "point", "annotator": 5})))
    return out


def cases(quick: bool) -> list[tuple[str, dict]]:
    st = hand_drift_study()
    lib = library_hands()
    out: list[tuple[str, dict]] = []

    def add(label, values=None, **extra):
        p = {"study": st, "values": values or {}}
        p.update(extra)
        out.append((label, p))

    add("defaults")
    out.append(("no study given (the default study)", {}))
    if quick:
        add("lines 3 rotate", {"lines": 3, "route_per_line": "rotate"})
        add("library hand", {"hand_1": lib[0], "seed": 11})
        add("interp chain", {"blend": "interp", "joins": "chain", "seed": 5})
        add("raises: length out of range", {"length": 0.5})
        add("regimes timing ink e", {"regimes": "timing"})
        add("regimes field ink c+e", {"regimes": "field", "ink": "c+e"})
        add("not ported: devices", {}, devices=[{"id": "scale_ruler", "place": "margin"}])
        return out + kit_cases(quick)
    for seed in (0, 1, 2, 3, 41, 7001, 99999, 2_147_483_647):
        add(f"seed {seed}", {"seed": seed})
    for k, vs in {"plateau": (0.0, 0.6, 0.3), "length": (1.0, 12.0, 2.5), "pen": (0.1, 2.0), "width": (40.0, 300.0),
                  "height": (40.0, 218.0)}.items():
        for v in vs:
            add(f"{k} {v}", {k: v})
    for v in ("mixture", "interp"):
        for j in ("smooth", "chain"):
            add(f"blend {v} joins {j}", {"blend": v, "joins": j, "seed": 77})
    for n in range(1, 9):
        add(f"lines {n}", {"lines": n})
    for r in ("same", "rotate", "shuffle", "each"):
        for n in (1, 3, 5):
            add(f"route {r} lines {n}", {"route_per_line": r, "lines": n, "seed": 3})
    for h in ENGINE_HANDS:
        add(f"hand_1 {h}", {"hand_1": h, "seed": 12})
    for h in lib:
        add(f"library hand {h}", {"hand_1": h, "hand_2": h, "hand_3": "none", "seed": 13})
    add("hand_3 none", {"hand_3": "none"})
    add("four hands", {"hand_4": "bubble", "length": 9.0})
    add("one hand route (each, 1 line)", {"route_per_line": "each"})
    add("ints for floats", {"length": 7, "plateau": 0, "pen": 1, "width": 200, "height": 150})
    add("float for an int", {"lines": 2.0, "seed": 9.0})
    rnd = random.Random(7)
    pool = ENGINE_HANDS + lib
    for i in range(30):
        v = {"hand_1": rnd.choice(pool), "hand_2": rnd.choice(pool),
             "hand_3": rnd.choice(pool + ["none"]), "hand_4": rnd.choice(pool + ["none"] * 4),
             "plateau": rnd.uniform(0, 0.6), "blend": rnd.choice(["mixture", "interp"]),
             "joins": rnd.choice(["smooth", "chain"]), "length": rnd.uniform(1, 12), "lines": rnd.randint(1, 8),
             "route_per_line": rnd.choice(["same", "rotate", "shuffle", "each"]), "pen": rnd.uniform(0.1, 2.0),
             "width": rnd.uniform(40, 300), "height": rnd.uniform(40, 218), "seed": rnd.randrange(2**31)}
        add(f"random {i}", v)
    # pinned library: the current snapshot by id, an older snapshot, a pin to a hand's hash
    from axibridge.sources._gesture_studies import frozen_library as FL
    cur = FL.current_snapshot()
    add("library snapshot given", {"hand_1": lib[0]}, library=cur)
    for sid in ("8493a58d7af7", "d45bd0c9e632", "e49dc43ce974"):
        hs = sorted(FL.snapshot(sid)["hand"])
        h = next((x for x in hs if x not in ENGINE_HANDS), hs[0])
        add(f"older snapshot {sid}", {"hand_1": h, "seed": 21}, library=sid)
    flib = FL.FrozenLibrary()
    add("pinned hand", {"hand_1": lib[1]}, pins=[flib.pin("hand", lib[1])])
    add("measure_role drawing", {}, measure_role="drawing")
    add("measure_role chart (empty)", {}, measure_role="chart")
    add("sampled ignored", {}, sampled={"of": "x", "recipe": {}})
    # a fork of the study: another recipe and fewer controls
    fork = json.loads(json.dumps(st))
    fork.update({"id": "my_drift", "label": "My drift", "version": 3, "parent": {"id": "hand_drift", "version": 1}})
    fork["recipe"].update({"hand_1": "bubble", "hand_2": lib[2], "length": 4.0, "seed": 123})
    fork["controls"] = [c for c in fork["controls"] if c.get("path") in ("seed", "length", "hand_1", "plateau")]
    out.append(("fork", {"study": fork, "values": {"seed": 5}}))
    fork2 = json.loads(json.dumps(fork))
    fork2["controls"] = [dict(c, path=None, paths=["hand_1", "hand_2"], key="both") if c.get("path") == "hand_1" else c
                         for c in fork2["controls"]]
    fork2["recipe"]["hand_2"] = "bubble"
    out.append(("fork with a two-path control", {"study": fork2, "values": {"both": "matisse"}}))
    # raising cases
    for label, v in [("length below", {"length": 0.5}), ("length above", {"length": 12.5}), ("length as text", {"length": "6"}),
                     ("seed fraction", {"seed": 1.5}), ("seed bool", {"seed": True}), ("unknown key", {"nope": 1}),
                     ("unknown hand", {"hand_1": "nope"}), ("hand_1 none", {"hand_1": "none"}), ("bad blend", {"blend": "x"}),
                     ("lines 9", {"lines": 9}), ("lines 0", {"lines": 0}), ("plateau negative", {"plateau": -0.1}),
                     ("wrist_nib not a bool", {"wrist_nib": 1}), ("timing not a tempo", {"timing": "nope"}),
                     ("pen as null", {"pen": None})]:
        add(f"raises: {label}", v)
    add("raises: voice", {}, voice=0)
    add("raises: show drawing", {}, show="drawing")
    add("raises: measure_device", {}, measure_device="meas_air")
    add("raises: bad snapshot id", {}, library="zzz")
    add("raises: missing snapshot", {}, library="000000000000")
    add("raises: pin to a missing hash", {}, pins=[{"kind": "hand", "id": "aaron", "version": 1, "hash": "000000000000"}])
    add("raises: bad measure_role", {}, measure_role="nope")
    add("raises: too many values", {f"k{i}": 1 for i in range(33)})
    out.append(("raises: extra param", {"study": st, "values": {}, "colour": "red"}))
    bad = json.loads(json.dumps(st))
    for c in bad["controls"]:
        if c.get("path") == "length":
            c["max"] = 20.0
    out.append(("raises: a control wider than its param", {"study": bad, "values": {}}))
    bad2 = json.loads(json.dumps(st))
    bad2["controls"].append(dict(bad2["controls"][0]))
    out.append(("raises: duplicate control keys", {"study": bad2, "values": {}}))
    bad3 = json.loads(json.dumps(st))
    bad3["recipe"]["lines"] = 20
    out.append(("raises: recipe out of range", {"study": bad3, "values": {}}))
    bad4 = json.loads(json.dumps(st))
    bad4["controls"].append({"path": "nowhere", "label": "x", "type": "float", "min": 0, "max": 1})
    out.append(("raises: a control on no param", {"study": bad4, "values": {}}))
    # slice 2: the regimes (timing, field) in every ink style
    for kind in ("timing", "field"):
        for ink in ("a", "b+", "c", "e", "c+e"):
            add(f"regimes {kind} ink {ink}", {"regimes": kind, "ink": ink, "seed": 7100})
    add("timing, wrist nib off", {"regimes": "timing", "wrist_nib": False, "nib_angle": -40.0})
    for t in ("levitation", "fluidity", "particles", "cmu_49_10", "cmu_55_mantis"):
        add(f"timing tempo {t}", {"regimes": "timing", "timing": t, "seed": 31})
    for k, vs in {"amount": (0.0, 2.0, 0.4), "nib_width": (0.5, 12.0), "mass_width": (1.0, 30.0),
                  "nib_angle": (-90.0, 90.0)}.items():
        for v in vs:
            add(f"timing {k} {v}", {"regimes": "timing", k: v, "seed": 5})
            if k != "mass_width":
                add(f"field {k} {v}", {"regimes": "field", k: v, "seed": 6})
    add("timing pen 1.6", {"regimes": "timing", "pen": 1.6})
    add("field pen 0.1 tall frame", {"regimes": "field", "pen": 0.1, "width": 60.0, "height": 200.0})
    add("timing 3 lines rotate", {"regimes": "timing", "lines": 3, "route_per_line": "rotate"})
    add("field 4 lines each", {"regimes": "field", "lines": 4, "route_per_line": "each", "ink": "b+"})
    add("timing library hand", {"regimes": "timing", "hand_1": lib[3], "ink": "c"})
    rnd2 = random.Random(11)
    for i in range(12):
        v = {"regimes": rnd2.choice(["timing", "field"]), "ink": rnd2.choice(["a", "b+", "c", "e", "c+e"]),
             "timing": rnd2.choice(["staccato", "levitation", "fluidity", "particles", "cmu_49_10", "cmu_55_mantis"]),
             "wrist_nib": rnd2.random() < 0.5, "amount": rnd2.uniform(0, 2), "nib_width": rnd2.uniform(0.5, 12),
             "mass_width": rnd2.uniform(1, 30), "nib_angle": rnd2.uniform(-90, 90), "pen": rnd2.uniform(0.1, 2.0),
             "length": rnd2.uniform(1, 8), "lines": rnd2.randint(1, 3), "seed": rnd2.randrange(2**31),
             "hand_1": rnd2.choice(pool), "blend": rnd2.choice(["mixture", "interp"])}
        add(f"random regimes {i}", v)
    # not ported here (devices): Rust must say so, never draw
    add("not ported: devices", {}, devices=[{"id": "scale_ruler", "place": "margin"}])
    return out + kit_cases(quick)


def python_run(params: dict):
    from axibridge.sources.gesture_studies import GestureStudiesParams, GestureStudiesSource
    t = time.perf_counter()
    try:
        doc = GestureStudiesSource().generate(GestureStudiesParams(**params))
    except Exception as e:  # noqa: BLE001 — Python raising is a case result
        return None, f"{type(e).__name__}: {str(e)[:200]}", time.perf_counter() - t
    return doc, None, time.perf_counter() - t


def compare(doc, rust) -> str | None:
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
            return f"paths {len(L.paths)} vs {len(paths)}"
        for i, (p, (arr, filled)) in enumerate(zip(L.paths, paths)):
            if p.filled != filled or len(p.points) != len(arr):
                return f"path {i}: filled/points {p.filled}/{len(p.points)} vs {filled}/{len(arr)}"
            a = np.asarray(p.points, dtype="<f8")
            if a.tobytes() != np.ascontiguousarray(arr).tobytes():
                d = float(np.max(np.abs(a - arr)))
                return f"path {i}: coordinates differ (max {d:.3g} mm)"
    return None


def run_cases(quick: bool, verbose: bool, only: str | None = None, kit_only: bool = False) -> bool:
    cs = (pros_cases(quick) if kit_only == "pros" else measure_cases(quick) if kit_only == "measure"
          else machine_cases(quick) if kit_only == "machine" else slice6_cases(quick) if kit_only == "slice6"
          else kit_cases(quick) if kit_only else nib_cases(quick) if kit_only is None else cases(quick))
    if only:
        cs = [c for c in cs if only in c[0]]
    path_in = common.SCRATCH / "gesture-cases.json"
    path_out = common.SCRATCH / "gesture-out.bin"
    path_in.write_text(json.dumps([p for _, p in cs]))
    proc = subprocess.run([str(BIN), str(path_in), str(path_out)], check=True, capture_output=True, text=True)
    lines = [json.loads(x) for x in proc.stdout.splitlines()]
    buf = path_out.read_bytes()
    pos = 0
    n_ok = n_raise = n_np = 0
    fails = []
    known = []
    py_total = rs_total = 0.0
    timing = []
    for (label, params), info in zip(cs, lines):
        status = buf[pos]
        pos += 1
        rust = None
        if status == 0:
            (n,) = struct.unpack_from("<Q", buf, pos)
            pos += 8
            rust = common.decode_doc(buf[pos:pos + n])
            pos += n
        doc, err, py_s = python_run(params)
        expect_np = label.startswith("not ported")
        if status == 1:
            if expect_np:
                n_np += 1
                if verbose:
                    print(f"  not ported (expected) {label}: {info.get('why')}")
            else:
                fails.append((label, f"Rust says not ported ({info.get('why')}), Python {'raises' if err else 'draws'}"))
            continue
        if expect_np:
            fails.append((label, "Rust drew or raised where it should say not ported"))
            continue
        if err is not None:
            if status == 2:
                n_raise += 1
                if verbose:
                    print(f"  raises in both  {label}: py {err[:90]} | rs {info.get('error', '')[:90]}")
            else:
                fails.append((label, f"Python raises ({err}), Rust draws"))
            continue
        if status == 2:
            fails.append((label, f"Rust raises ({info.get('error')}), Python draws"))
            continue
        why = compare(doc, rust)
        if why and label in KNOWN_DIVERGENT:
            known.append((label, why))
            continue
        if why:
            fails.append((label, why))
            continue
        if label in KNOWN_DIVERGENT:
            print(f"  note: {label} is listed as divergent but is now identical")
        n_ok += 1
        pts = sum(len(p.points) for L in doc.layers for p in L.paths)
        py_total += py_s
        rs_total += info["ms"] / 1000
        timing.append((label, py_s * 1000, info["ms"], pts))
        if verbose:
            print(f"  identical  {label:44s} {pts:6d} pts  python {py_s * 1000:8.1f} ms  rust {info['ms']:7.2f} ms")
    total = len(cs)
    print(f"studies: {n_ok} identical, {n_raise} raise in both, {n_np} not ported (expected), "
          f"{len(known)} known divergent, {len(fails)} FAIL, of {total} cases")
    for label, why in known:
        print(f"  KNOWN {label}: {why} -- {KNOWN_DIVERGENT[label]}")
    for label, why in fails:
        print(f"  FAIL {label}: {why}")
    if timing:
        sp = sorted(p / r for _, p, r, _ in timing if r > 0)
        print(f"time over the identical cases: Python {py_total:.2f} s, Rust {rs_total:.3f} s "
              f"(per case speedup median {sp[len(sp) // 2]:.0f}x, min {sp[0]:.0f}x, max {sp[-1]:.0f}x)")
        for label, p, r, pts in sorted(timing, key=lambda t: -t[1])[:3]:
            print(f"  slowest in Python: {label}: {p:.0f} ms vs {r:.2f} ms ({pts} points)")
    return not fails, len(known)


# ---------------------------------------------------------------------------
# Pillow's ImageDraw (src/gesture/pildraw.rs), pixel for pixel
# ---------------------------------------------------------------------------

def pildraw_specs(fused: bool = True) -> list[dict]:
    """Random canvases of Pillow draw ops, shaped like the coverage mask's: dense pen paths
    (2 to 6 px steps, curvy, some with sharp turns and repeats), straight runs, every width a pen
    from 0.05 to 3 mm reaches at 20 px/mm (1 to 60), plus the end-cap ellipses."""
    rnd = random.Random(20261122)
    specs = []
    for c in range(400):                       # long oblique wide lines: the edge x in float
        w, h = rnd.randint(200, 900), rnd.randint(200, 900)
        ops = []
        for _ in range(rnd.randint(4, 12)):
            xy = [(rnd.uniform(-20, w + 20), rnd.uniform(-20, h + 20)) for _ in range(rnd.randint(2, 4))]
            ops.append({"op": "line", "xy": xy, "width": rnd.randint(2, 61), "curve": rnd.random() < 0.7})
        specs.append({"w": w, "h": h, "ops": ops, "fused": fused})
    for c in range(160):
        w, h = rnd.randint(40, 420), rnd.randint(40, 300)
        ops = []
        for _ in range(rnd.randint(1, 6)):
            width = rnd.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 20, 31, 40, 60])
            n = rnd.randint(2, 60)
            x, y = rnd.uniform(-10, w + 10), rnd.uniform(-10, h + 10)
            a = rnd.uniform(0, 6.3)
            step = rnd.choice([0.3, 1.0, 2.0, 4.0, 6.0, 25.0])
            xy = [(x, y)]
            for _ in range(n - 1):
                a += rnd.gauss(0, 0.4) if rnd.random() < 0.9 else rnd.uniform(-3, 3)
                if rnd.random() < 0.05:
                    xy.append(xy[-1])
                    continue
                if rnd.random() < 0.1:                 # axis-aligned and integer points
                    x, y = float(round(x + step)), float(round(y))
                else:
                    x, y = x + step * math.cos(a), y + step * math.sin(a)
                xy.append((x, y))
            ops.append({"op": "line", "xy": xy, "width": width, "curve": rnd.random() < 0.9})
            r = 0.5 * width + rnd.choice([0.0, 0.25, -0.3])
            for v in (xy[0], xy[-1]):
                if r > 0 and v[0] - r >= 0 and v[1] - r >= 0:
                    ops.append({"op": "ellipse", "xy": [(v[0] - r, v[1] - r), (v[0] + r, v[1] + r)]})
        specs.append({"w": w, "h": h, "ops": ops, "fused": fused})
    return specs


def pil_canvas(spec) -> np.ndarray:
    from PIL import Image, ImageDraw
    img = Image.new("L", (spec["w"], spec["h"]), 0)
    dr = ImageDraw.Draw(img)
    for op in spec["ops"]:
        if op["op"] == "line":
            dr.line([tuple(v) for v in op["xy"]], fill=255, width=op["width"], joint="curve" if op["curve"] else None)
        else:
            dr.ellipse([op["xy"][0][0], op["xy"][0][1], op["xy"][1][0], op["xy"][1][1]], fill=255)
    return np.asarray(img)


def check_pildraw(verbose: bool, fused: bool = True) -> bool:
    specs = pildraw_specs(fused)
    path_in = common.SCRATCH / "gesture-pildraw.json"
    path_out = common.SCRATCH / "gesture-pildraw.bin"
    path_in.write_text(json.dumps(specs))
    subprocess.run([str(BIN), "--pildraw", str(path_in), str(path_out)], check=True)
    buf = path_out.read_bytes()
    pos, bad, px = 0, 0, 0
    for i, s in enumerate(specs):
        n = s["w"] * s["h"]
        rust = np.frombuffer(buf[pos:pos + n], np.uint8).reshape(s["h"], s["w"])
        pos += n
        py = pil_canvas(s)
        px += n
        if not np.array_equal(py, rust):
            bad += 1
            if verbose or bad <= 5:
                d = np.argwhere(py != rust)
                print(f"  pildraw canvas {i}: {len(d)} pixels differ, first {d[:3].tolist()}")
    print(f"pildraw (fused edge x = {fused}): {len(specs) - bad}/{len(specs)} canvases identical ({px} pixels)")
    return bad == 0


# ---------------------------------------------------------------------------
# numpy's BLAS / LAPACK (src/gesture/accel.rs calls Accelerate as numpy does)
# ---------------------------------------------------------------------------

def check_linalg(verbose: bool) -> bool:
    """`np.linalg.svd(a, full_matrices=False)`, `a @ x` and `x.dot(x)` against accel.rs, bit for bit,
    on (m, n) matrices shaped like the kit's (point clouds, centred, n = 2 and 3)."""
    rnd = np.random.default_rng(7)
    specs, want = [], []
    for i in range(600):
        n = 2 if i % 4 else 3
        m = int(rnd.integers(1, 2500)) if i % 3 else int(rnd.integers(1, 12))
        a = rnd.normal(size=(m, n)) * rnd.uniform(0.01, 300.0, size=n) + rnd.uniform(-200, 200, size=n)
        if i % 2:
            a = a - a.mean(axis=0)
        x = rnd.normal(size=n)
        u, s, vt = np.linalg.svd(a, full_matrices=False)
        av = (a @ x) if m > 1 else np.array([a[0] @ x])
        specs.append({"m": m, "n": n, "a": a.ravel().tolist(), "x": x.tolist()})
        want.append(np.concatenate([u.ravel(), s, vt.ravel(), av, [x.dot(x)]]))
    path_in = common.SCRATCH / "gesture-linalg.json"
    path_out = common.SCRATCH / "gesture-linalg.bin"
    path_in.write_text(json.dumps(specs))
    subprocess.run([str(BIN), "--linalg", str(path_in), str(path_out)], check=True)
    got = np.frombuffer(path_out.read_bytes(), dtype="<f8")
    pos = bad = 0
    for sp, w in zip(specs, want):
        g = got[pos:pos + len(w)]
        pos += len(w)
        if g.tobytes() != w.tobytes():
            bad += 1
            if verbose:
                print(f"  linalg miss m={sp['m']} n={sp['n']}: max {float(np.max(np.abs(g - w))):.3g}")
    print(f"linalg: {len(specs) - bad} of {len(specs)} identical (svd u/s/vt, matvec, dot)")
    return bad == 0


def check_eigh(verbose: bool) -> bool:
    """`np.cov(q.T)` and `np.linalg.eigh(np.cov(q.T) + 1e-12 * np.eye(2))` against accel.rs (dsyrk, dsyevd), bit
    for bit, on point clouds shaped like specimens (4 to 3000 points, elongated, rotated, offset, near-degenerate)."""
    rnd = np.random.default_rng(11)
    buf, want = bytearray(), []
    for i in range(1500):
        n = int(rnd.integers(4, 60 if i % 2 else 3000))
        q = rnd.normal(size=(n, 2)) * rnd.uniform(1e-3, 50, size=2)
        if i % 5 == 0:
            q[:, 1] = q[:, 0] * rnd.uniform(-3, 3) + rnd.normal(size=n) * 1e-9
        a = rnd.uniform(0, 6.3)
        q = q @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]) + rnd.uniform(-200, 200, size=2)
        q = q - q.mean(axis=0) if i % 3 else q
        c = np.cov(q.T)
        w, V = np.linalg.eigh(c + 1e-12 * np.eye(2))
        buf += struct.pack("<Q", n) + np.ascontiguousarray(q, dtype="<f8").tobytes()
        want.append(np.concatenate([c.ravel(), w, V.ravel(), np.linalg.eigvalsh(c)]))
    path_in = common.SCRATCH / "gesture-eigh.in"
    path_out = common.SCRATCH / "gesture-eigh.out"
    path_in.write_bytes(bytes(buf))
    subprocess.run([str(BIN), "--eigh", str(path_in), str(path_out)], check=True)
    got = np.frombuffer(path_out.read_bytes(), dtype="<f8").reshape(-1, 12)
    bad = sum(1 for g, w_ in zip(got, want) if g.tobytes() != w_.tobytes())
    print(f"eigh: {len(want) - bad} of {len(want)} identical (np.cov via dsyrk, eigh via dsyevd, eigvalsh via dsyevd('N'))")
    return bad == 0


def check_det(verbose: bool) -> bool:
    """`np.linalg.det` and `np.linalg.solve` of 2 x 2s (g_ruler's corner intersections: `np.column_stack([d1,
    -d2])` of unit directions, plus random and near-singular matrices) against accel.rs (dgetrf, dgesv)."""
    rnd = np.random.default_rng(12)
    rows, want = [], []
    for i in range(30000):
        if i % 3 == 0:
            a1, a2 = rnd.uniform(0, 6.3, 2)
            if i % 9 == 0:
                a2 = a1 + rnd.normal() * 1e-7
            M = np.column_stack([[math.cos(a1), math.sin(a1)], [-math.cos(a2), -math.sin(a2)]])
        else:
            M = rnd.normal(size=(2, 2)) * rnd.uniform(1e-4, 100)
            if i % 7 == 0:
                M[1] = M[0] * rnd.uniform(-2, 2)
        b = rnd.normal(size=2) * rnd.uniform(0.01, 300)
        d = np.linalg.det(M)
        try:
            x = np.linalg.solve(M, b)
        except np.linalg.LinAlgError:
            x = np.array([math.nan, math.nan])
        rows.append(np.concatenate([M.ravel(), b]))
        want.append(np.concatenate([[d], x]))
    path_in = common.SCRATCH / "gesture-det.in"
    path_out = common.SCRATCH / "gesture-det.out"
    path_in.write_bytes(np.ascontiguousarray(rows, dtype="<f8").tobytes())
    subprocess.run([str(BIN), "--det", str(path_in), str(path_out)], check=True)
    got = np.frombuffer(path_out.read_bytes(), dtype="<f8").reshape(-1, 3)
    bad = sum(1 for g, w_ in zip(got, want) if g.tobytes() != np.asarray(w_, "<f8").tobytes())
    print(f"det: {len(want) - bad} of {len(want)} identical (det via dgetrf + slogdet, solve via dgesv)")
    return bad == 0


def fit_lines(n_cases: int = 6) -> list[dict]:
    """The polylines `grammar.restyle` fits when ledger_straight's chart is hand-drawn (captured from real
    runs at a few seeds and hands), plus random wobbly strokes."""
    from axibridge.sources._gesture_studies.kit._research import grammar as gm
    from axibridge.sources.gesture_studies import GestureStudiesSource, GestureStudiesParams
    got = []
    orig = gm.restyle

    def spy(points, g, rng, **kw):
        got.append({"points": np.asarray(points, float).tolist(), "coarse": kw.get("coarse_frac", 0.04),
                    "step": kw.get("step", 0.5)})
        return orig(points, g, rng, **kw)
    gm.restyle = spy
    try:
        st = builtin_study("ledger_straight")
        for i in range(n_cases):
            vals = {"seed": 100 + i, "parts.0.modulators.0.drawn_by": ["matisse", "shikasta", "lichtenberg"][i % 3]}
            GestureStudiesSource().generate(GestureStudiesParams(study=st, values=vals))
    finally:
        gm.restyle = orig
    rnd = np.random.default_rng(13)
    for i in range(60):
        n = int(rnd.integers(20, 800))
        th = np.cumsum(rnd.normal(size=n) * rnd.uniform(0.0, 0.3)) + np.where(rnd.random(n) < 0.01, rnd.normal(size=n) * 2, 0)
        p = np.cumsum(np.column_stack([np.cos(th), np.sin(th)]), axis=0) * rnd.uniform(0.5, 3)
        got.append({"points": p.tolist(), "coarse": float(rnd.choice([0.006, 0.02, 0.04, 0.2])), "step": 1.0})
    return got


def python_fit(c: dict) -> list[np.ndarray]:
    from axibridge.sources._gesture_studies.kit._research import clothoid as cl, curvature as cv, grammar as gm
    pts = np.asarray(c["points"], float)
    L = float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
    sc = max(c["coarse"] * L, 1e-6)
    f = cl.fit_stroke(pts, sigma=sc)
    kinds = {"line": 0.0, "arc": 1.0, "clothoid": 2.0}
    v = [f.rms_position_error, f.length, f.step, *f.corners, *f.corner_angles]
    for g in f.segments:
        v += [kinds[g.kind], g.s0, g.s1, g.k0, g.k1]
    rec = cl.reconstruct(f, step=c["step"])
    step = c["step"]
    rin = cv.resample(pts, step)
    ok = (all(abs(a) <= np.pi for a in f.corner_angles) and np.isfinite(f.rms_position_error) and f.rms_position_error <= sc)
    if ok:
        base = cl.reconstruct(f, step=step)
        n = min(len(base), len(rin))
        u_b = np.linspace(0, len(base) - 1, n).astype(int)
        u_i = np.linspace(0, len(rin) - 1, n).astype(int)
        base = gm._kabsch(base[u_b], rin[u_i])(base)
    else:
        base = cv.smooth(rin, sc, step)
    base = cv.resample(base, step)
    return [np.asarray(v, float), np.asarray(rec, float).ravel(), np.asarray(base, float).ravel()]


def check_fit(verbose: bool) -> bool:
    """`clothoid.fit_stroke` (open strokes, default thresholds), `reconstruct` and restyle's base path against
    clothoid.rs, bit for bit, on the lines ledger_straight's hands redraw and random strokes."""
    cs = fit_lines()
    path_in = common.SCRATCH / "gesture-fit.json"
    path_out = common.SCRATCH / "gesture-fit.bin"
    path_in.write_text(json.dumps(cs))
    t = time.perf_counter()
    want = [python_fit(c) for c in cs]
    t_py = time.perf_counter() - t
    t = time.perf_counter()
    subprocess.run([str(BIN), "--fit", str(path_in), str(path_out)], check=True)
    t_rs = time.perf_counter() - t
    buf = path_out.read_bytes()
    pos, bad = 0, 0
    for i, w in enumerate(want):
        def take():
            nonlocal pos
            (n,) = struct.unpack_from("<Q", buf, pos)
            pos += 8
            v = np.frombuffer(buf[pos:pos + 8 * n], dtype="<f8")
            pos += 8 * n
            return v
        got = [take()]
        got.append(np.array([]) if len(got[0]) == 1 and math.isnan(got[0][0]) else take())
        got.append(take())
        miss = [k for k, (g, x) in enumerate(zip(got, w)) if g.tobytes() != x.tobytes()]
        if miss:
            bad += 1
            if verbose or bad <= 5:
                names = ["fit", "reconstruct", "base"]
                k = miss[0]
                g, x = got[k], w[k]
                why = f"len {len(g)} vs {len(x)}" if len(g) != len(x) else f"max {float(np.max(np.abs(g - x))):.3g}"
                print(f"  fit miss #{i} ({len(cs[i]['points'])} pts): {names[k]} {why}")
    print(f"fit: {len(want) - bad} of {len(want)} identical (fit_stroke, reconstruct, restyle base); "
          f"Python {t_py:.1f} s, Rust {t_rs:.1f} s")
    return bad == 0


def check_listen_facilities(verbose: bool) -> bool:
    """listen's new numpy / scipy pieces against the wheels: the default `np.argsort` (introsort) on
    tie-heavy score grids the size of `empty_spot`'s, `distance_transform_edt` and `binary_dilation(iterations=2)`
    on ink rasters."""
    from scipy.ndimage import binary_dilation, distance_transform_edt
    rnd = np.random.default_rng(15)
    buf_a, want_a, buf_e, want_e = bytearray(), [], bytearray(), []
    for i in range(120):
        ny, nx = int(rnd.integers(20, 120)), int(rnd.integers(20, 160))
        occ = np.zeros((ny, nx), bool)
        for _ in range(int(rnd.integers(1, 6))):
            t = np.linspace(0, 1, 400)
            x = (rnd.uniform(0, nx) + np.cumsum(rnd.normal(0, 1.5, 400))).astype(int).clip(0, nx - 1)
            y = (rnd.uniform(0, ny) + np.cumsum(rnd.normal(0, 1.5, 400))).astype(int).clip(0, ny - 1)
            occ[y, x] = True
        if i % 7 == 0:
            occ[:] = False
            occ[int(rnd.integers(ny)), int(rnd.integers(nx))] = True
        d = distance_transform_edt(~occ) * 2.0
        buf_e += struct.pack("<QQ", ny, nx) + (~occ).astype(np.uint8).tobytes()
        want_e.append((distance_transform_edt(~occ), binary_dilation(~occ, iterations=2)))
        yy, xx = np.mgrid[0:ny, 0:nx]
        cx, cy = (xx + 0.5) * 2.0, (yy + 0.5) * 2.0
        edge = np.minimum.reduce([cx, cy, nx * 2.0 - cx, ny * 2.0 - cy])
        sc = np.minimum(d, edge - 6.0)
        if i % 3 == 0:
            sc = np.where(np.hypot(cx - nx, cy - ny) < 30.0, -1.0, sc)
        for v in (sc.ravel(), np.round(rnd.normal(size=int(rnd.integers(2, 3000))), 1)):
            buf_a += struct.pack("<Q", len(v)) + v.astype("<f8").tobytes()
            want_a.append(np.argsort(v))
    ok = True
    for flag, buf in (("--argsort", buf_a), ("--edt", buf_e)):
        path_in, path_out = common.SCRATCH / f"gesture{flag[1:]}.in", common.SCRATCH / f"gesture{flag[1:]}.out"
        path_in.write_bytes(bytes(buf))
        subprocess.run([str(BIN), flag, str(path_in), str(path_out)], check=True)
        got = path_out.read_bytes()
        bad, pos = 0, 0
        if flag == "--argsort":
            for w_ in want_a:
                g = np.frombuffer(got[pos:pos + 8 * len(w_)], dtype="<u8")
                pos += 8 * len(w_)
                bad += int(not np.array_equal(g, w_))
            print(f"argsort: {len(want_a) - bad} of {len(want_a)} identical (np.argsort, introsort on tie-heavy grids)")
        else:
            for dw, mw in want_e:
                n = dw.size
                g = np.frombuffer(got[pos:pos + 8 * n], dtype="<f8").reshape(dw.shape)
                pos += 8 * n
                m = np.frombuffer(got[pos:pos + n], dtype=np.uint8).reshape(dw.shape).astype(bool)
                pos += n
                bad += int(g.tobytes() != dw.tobytes() or not np.array_equal(m, mw))
            print(f"edt: {len(want_e) - bad} of {len(want_e)} identical (distance_transform_edt, binary_dilation iterations 2)")
        ok = ok and bad == 0
    return ok


def check_kdtree(verbose: bool) -> bool:
    """scipy's cKDTree build permutation (`tree.indices`) and single-point `query_ball_point` order against
    kdtree.rs, on clouds with ties, duplicates, constant columns and line-like samples."""
    from scipy.spatial import cKDTree
    rnd = np.random.default_rng(16)
    buf, want = bytearray(), []
    for t in range(600):
        n = int(rnd.integers(1, 3000))
        x = rnd.normal(size=(n, 2)) * 30
        kind = t % 6
        if kind == 1: x = np.round(x * 2) / 2
        if kind == 2: x = np.vstack([x, x[: n // 3]])
        if kind == 3: x = np.round(x / 10)
        if kind == 4: x = np.round(x / 40) * (rnd.random(size=x.shape) < 0.3)
        if kind == 5: x = np.cumsum(rnd.normal(size=(n, 2)) * 0.4, axis=0)
        if t % 4 == 1: x[:, 1] = 0.0
        if t % 7 == 2: x = x[:, ::-1].copy()
        tr = cKDTree(x)
        qs = np.c_[x[rnd.integers(len(x), size=20)] + rnd.normal(size=(20, 2)), rnd.uniform(0.5, 30, 20)]
        hits = [tr.query_ball_point(q[:2], q[2]) for q in qs]
        buf += struct.pack("<Q", len(x)) + np.ascontiguousarray(x, "<f8").tobytes() + struct.pack("<Q", len(qs)) + qs.astype("<f8").tobytes()
        want.append((tr.indices.copy(), hits))
    path_in, path_out = common.SCRATCH / "gesture-kdtree.in", common.SCRATCH / "gesture-kdtree.out"
    path_in.write_bytes(bytes(buf))
    subprocess.run([str(BIN), "--kdtree", str(path_in), str(path_out)], check=True)
    got = path_out.read_bytes()
    pos, bad_i, bad_q, nq = 0, 0, 0, 0
    for idx, hits in want:
        g = np.frombuffer(got[pos:pos + 8 * len(idx)], dtype="<u8"); pos += 8 * len(idx)
        bad_i += int(not np.array_equal(g, idx))
        for h in hits:
            k = struct.unpack("<Q", got[pos:pos + 8])[0]; pos += 8
            g = np.frombuffer(got[pos:pos + 8 * k], dtype="<u8").tolist(); pos += 8 * k
            nq += 1
            bad_q += int(g != list(h))
    print(f"kdtree: {len(want) - bad_i} of {len(want)} build permutations identical; {nq - bad_q} of {nq} "
          "query_ball_point results in the same order")
    return bad_i == 0 and bad_q == 0


def sampler_specs() -> list[dict]:
    """Seeds for `--sampler`: 0..199 as drawn and clean, big seeds, other frames."""
    out = [{"seed": s, "frame": [267.0, 180.0], "clean": c} for s in range(200) for c in (False, True)]
    out += [{"seed": s, "frame": [267.0, 180.0], "clean": c} for s in (2_147_483_647, 1 << 30, 99_999, 12_345_678) for c in (False, True)]
    out += [{"seed": s, "frame": fr, "clean": False} for s in (3, 19, 30) for fr in ([100.0, 300.0], [20.0, 20.0], [400.0, 218.0])]
    return out


def check_sampler(verbose: bool) -> bool:
    """`kit/sampler.sample` against `kitsampler::sample`, recipe for recipe (before anything is drawn)."""
    from axibridge.sources._gesture_studies import frozen_library as FL
    from axibridge.sources._gesture_studies.kit import sampler
    specs = sampler_specs()
    path_in, path_out = common.SCRATCH / "sampler-specs.json", common.SCRATCH / "sampler-out.jsonl"
    path_in.write_text(json.dumps(specs))
    subprocess.run([str(BIN), "--sample", str(path_in), str(path_out)], check=True)
    rs = [json.loads(x) for x in path_out.read_text().splitlines()]
    lib = FL.FrozenLibrary()
    bad = 0
    for sp, r in zip(specs, rs):
        try:
            py = sampler.sample(sp["seed"], library=lib, frame=tuple(sp["frame"]), clean=sp["clean"])
        except Exception as e:  # noqa: BLE001
            py = {"error": f"{type(e).__name__}: {e}"}
        a, b = json.dumps(py, sort_keys=True), json.dumps(r, sort_keys=True)
        if ("error" in py) != ("error" in r) or ("error" not in py and a != b):
            bad += 1
            if bad <= 5:
                print(f"  sampler {sp}:\n    py {a[:600]}\n    rs {b[:600]}")
    print(f"sampler: {len(specs) - bad} of {len(specs)} recipes identical")
    return bad == 0


def check_tanh(verbose: bool) -> bool:
    """numpy's own SIMD `np.tanh` against `npmath::np_tanh`, bit for bit (normal draws at several
    scales, uniforms to +-30, zeros, the 2^511 edge, infinities, NaN)."""
    rnd = np.random.default_rng(1)
    xs = np.concatenate([rnd.normal(size=100000) * s for s in (0.05, 0.5, 2, 8)]
                        + [rnd.uniform(-30, 30, 50000),
                           [0.0, -0.0, 1e-300, 20.0, 19.06, -19.06, 700.0, 2.0**511, -(2.0**511), 2.0**510, np.inf, -np.inf, np.nan]])
    path_in = common.SCRATCH / "gesture-tanh.in"
    path_out = common.SCRATCH / "gesture-tanh.out"
    path_in.write_bytes(xs.astype("<f8").tobytes())
    subprocess.run([str(BIN), "--tanh", str(path_in), str(path_out)], check=True)
    got = np.frombuffer(path_out.read_bytes(), dtype="<f8")
    want = np.tanh(xs)
    bad = int(np.sum(got.view("<u8") != want.view("<u8")))
    print(f"tanh: {len(xs) - bad} of {len(xs)} identical (np.tanh, numpy's own SIMD loop)")
    return bad == 0


def main(argv) -> int:
    import export_kit_specs
    if export_kit_specs.main(["--check"]):
        return 1
    build()
    verbose = "-v" in argv
    if "--pildraw" in argv:
        ok = check_pildraw(verbose, True)
        if "--both" in argv:
            check_pildraw(verbose, False)
        return 0 if ok else 1
    if "--linalg" in argv:
        return 0 if check_linalg(verbose) else 1
    if "--tanh" in argv:
        return 0 if check_tanh(verbose) else 1
    if "--eigh" in argv:
        return 0 if check_eigh(verbose) else 1
    if "--det" in argv:
        return 0 if check_det(verbose) else 1
    if "--fit" in argv:
        return 0 if check_fit(verbose) else 1
    if "--kdtree" in argv:
        return 0 if check_kdtree(verbose) else 1
    if "--sampler" in argv:
        return 0 if check_sampler(verbose) else 1
    if "--listenf" in argv:
        return 0 if check_listen_facilities(verbose) else 1
    ok = check_rng(verbose) and check_linalg(verbose) and check_tanh(verbose) and check_eigh(verbose) and check_det(verbose)
    n_known = 0
    if "--rng" not in argv:
        only = argv[argv.index("--only") + 1] if "--only" in argv else None
        which = ("pros" if "--pros" in argv else "measure" if "--measure" in argv else "machine" if "--machine" in argv else "slice6" if "--slice6" in argv
                 else None if "--nib" in argv
                 else "--kit" in argv)
        ok_cases, n_known = run_cases("--quick" in argv, verbose, only, which)
        ok = ok_cases and ok
    if not ok:
        print("FAILURES")
    elif n_known:
        print(f"NO FAILURES ({n_known} known divergent, listed above)")
    else:
        print("ALL IDENTICAL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
