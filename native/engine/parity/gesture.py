"""Gesture Studies parity: the Rust port (`src/gesture/`) against the Python source it ports.

    .venv/bin/python native/engine/parity/gesture.py            # every case
    .venv/bin/python native/engine/parity/gesture.py --quick    # a few cases
    .venv/bin/python native/engine/parity/gesture.py --rng      # numpy's random streams only
    .venv/bin/python native/engine/parity/gesture.py -v         # one line per case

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
            elif c < 0.95:
                ops.append(["permutation", r.randint(1, 9)])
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
        return out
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
    return out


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


def run_cases(quick: bool, verbose: bool) -> bool:
    cs = cases(quick)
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


def main(argv) -> int:
    build()
    verbose = "-v" in argv
    ok = check_rng(verbose)
    n_known = 0
    if "--rng" not in argv:
        ok_cases, n_known = run_cases("--quick" in argv, verbose)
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
