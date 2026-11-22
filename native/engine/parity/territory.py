"""Territory parity: the Rust port (`src/territory/`) against the JavaScript engine it ports
(`axibridge/static/js/territory/engine.js`, run by node exactly as the bench's worker runs it).

    .venv/bin/python native/engine/parity/territory.py            # every case
    .venv/bin/python native/engine/parity/territory.py --quick    # a few cases
    .venv/bin/python native/engine/parity/territory.py --math     # jsmath vs V8 on 400,000 inputs per function

A case passes when the two drawings have the same strokes (count, and point count per stroke) and
every point lies within 0.05 mm of its twin (Ian's limit). The report says how many cases are
bit-identical, the largest deviation, and for a failing case where the drawings part.

The JS side is the bench's worker call: `randomSheet(seed)`, then
`runTerritory(sh.cores, {...BASE, ...dials, camps: max(2, sh.camps)}, seed, 'reversed')`, strokes
with two points or more. The Version 8 fill sends the dials without `planes` and `mutate`.
"""
from __future__ import annotations

import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path as P

HERE = P(__file__).resolve().parent
ENGINE = HERE.parent
REPO = ENGINE.parents[1]
BIN = ENGINE / "target" / "release" / "territory-run"
JS_ENGINE = REPO / "axibridge" / "static" / "js" / "territory" / "engine.js"
TOL = 0.05

DEF = {"complexity": 0.5, "drift": 0.6, "band": 1, "chaos": 0.5, "accents": 0.5, "bridges": 0.5, "history": 0.6,
       "density": 0, "continue": 0.5, "cover": 0.45, "planes": 0.15, "mutate": 1, "slash": 0.5, "surprise": 0.5, "ink": 40}
DIALS = {"complexity": (0, 1), "drift": (0.2, 1), "band": (0.5, 2), "chaos": (0, 1), "accents": (0, 1), "bridges": (0, 1),
         "history": (0, 1), "density": (0, 1.5), "continue": (0, 2), "cover": (0, 1), "planes": (0, 1), "mutate": (0, 1.5),
         "slash": (0, 2), "surprise": (0, 2), "ink": (5, 100)}
DENSE = {"density": 1.0, "continue": 1.0, "slash": 1.0, "surprise": 1.0, "ink": 60}

NODE_RUNNER = r"""
import fs from 'node:fs';
const { runTerritory, randomSheet } = await import(process.argv[2]);
const BASE = { loose: 0.5, yieldP: 0.5, wander: 1, reach: 15, spread: 0.7, eps: 0.03, borders: true, outer: true,
  voids: true, interior: false, disregard: 0.15, hyst: 25, render: 'meander' };
const recipes = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const parts = [];
for (const r of recipes) {
  const { seed, fill, ...dials } = r;
  if (fill === 'v8') { delete dials.planes; delete dials.mutate; }
  const sh = randomSheet(seed), t = performance.now();
  const res = runTerritory(sh.cores, { ...BASE, ...dials, camps: Math.max(2, sh.camps) }, seed, 'reversed');
  const strokes = res.lines.flatMap(l => l.strokes).filter(s => s.length > 1);
  const ms = performance.now() - t;
  let n = 8; for (const s of strokes) n += 8 + 16 * s.length;
  const b = Buffer.alloc(n); let o = 0;
  b.writeBigUInt64LE(BigInt(strokes.length), o); o += 8;
  for (const s of strokes) { b.writeBigUInt64LE(BigInt(s.length), o); o += 8; for (const p of s) { b.writeDoubleLE(p[0], o); b.writeDoubleLE(p[1], o + 8); o += 16; } }
  parts.push(b);
  console.log(JSON.stringify({ strokes: strokes.length, ms }));
}
fs.writeFileSync(process.argv[4], Buffer.concat(parts));
"""


def cases(quick: bool) -> list[dict]:
    out = []
    seeds = [1, 2, 3, 22] if quick else [1, 2, 3, 5, 7, 9, 11, 22, 41, 404, 4242, 99999]
    for s in seeds:
        out.append({"seed": s, **DEF, "fill": "grown"})
    for s in ([5, 22] if quick else [5, 9, 22, 77]):
        out.append({"seed": s, **DEF, **DENSE, "fill": "grown"})
        out.append({"seed": s, **DEF, **DENSE, "fill": "v8"})
    if not quick:
        # every dial alone at its low and high bound, on a calm and a dense sheet
        for k, (lo, hi) in DIALS.items():
            for v in (lo, hi):
                out.append({"seed": 13, **DEF, k: v, "fill": "grown"})
                out.append({"seed": 31, **DEF, **DENSE, k: v, "fill": "grown"})
        # the bench's Surprise ranges, a few draws from a fixed seed
        import random
        rnd = random.Random(2026)
        rng_ranges = {"complexity": (0.2, 0.9), "drift": (0.35, 0.9), "band": (0.7, 1.5), "chaos": (0.2, 0.8), "accents": (0.2, 0.9),
                      "bridges": (0.2, 0.9), "history": (0.3, 0.9), "density": (0.3, 1.2), "continue": (0.2, 1.6), "cover": (0.3, 0.55),
                      "planes": (0, 0.6), "mutate": (0.3, 1.3), "slash": (0, 1.6), "surprise": (0, 1.6), "ink": (20, 80)}
        for _ in range(8):
            d = {k: round(rnd.uniform(*r), 2) for k, r in rng_ranges.items()}
            d["ink"] = round(d["ink"])
            out.append({"seed": rnd.randint(1, 9999), **d, "fill": "v8" if rnd.random() < 0.3 else "grown"})
    return out


def read_strokes(buf: bytes, count: int) -> list[list[list[tuple[float, float]]]]:
    pos, out = 0, []
    for _ in range(count):
        (n,) = struct.unpack_from("<Q", buf, pos)
        pos += 8
        sheet = []
        for _ in range(n):
            (m,) = struct.unpack_from("<Q", buf, pos)
            pos += 8
            pts = struct.unpack_from(f"<{2 * m}d", buf, pos)
            pos += 16 * m
            sheet.append(list(zip(pts[0::2], pts[1::2])))
        out.append(sheet)
    return out


def compare(js: list, rs: list) -> dict:
    """Same structure and every point within TOL; else where they part."""
    ident = len(js) == len(rs) and all(len(a) == len(b) for a, b in zip(js, rs))
    if len(js) != len(rs) or any(len(a) != len(b) for a, b in zip(js, rs)):
        first = next((i for i, (a, b) in enumerate(zip(js, rs)) if len(a) != len(b) or max(math.hypot(p[0] - q[0], p[1] - q[1]) for p, q in zip(a, b)) > TOL), min(len(js), len(rs)))
        return {"ok": False, "why": f"strokes {len(js)} JS vs {len(rs)} Rust; first differing stroke {first}", "max": None, "bits": False}
    mx, bits = 0.0, True
    for a, b in zip(js, rs):
        for p, q in zip(a, b):
            if p != q:
                bits = False
                d = math.hypot(p[0] - q[0], p[1] - q[1])
                mx = max(mx, d)
    return {"ok": ident and mx <= TOL, "why": "" if mx <= TOL else f"max deviation {mx:.3g} mm", "max": mx, "bits": bits}


def math_check() -> int:
    """jsmath against V8: 400,000 inputs per function (wide ranges)."""
    work = P(tempfile.mkdtemp(prefix="axb-jsmath-"))
    gen = r"""
import fs from 'node:fs';
const N = 400000, a = new Float64Array(N), b = new Float64Array(N);
let s = 12345; const r = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; };
for (let i = 0; i < N; i++) { const k = i % 4;
  a[i] = k === 0 ? (r() - 0.5) * 20 : k === 1 ? (r() - 0.5) * 2000 : k === 2 ? (r() - 0.5) * 1e-3 : (r() - 0.5) * 1e6;
  b[i] = k === 3 ? (r() - 0.5) * 7 : (r() - 0.5) * 300; }
const f = { sin: x => Math.sin(x), cos: x => Math.cos(x), exp: x => Math.exp(x / 20), log: x => Math.log(Math.abs(x) + 1e-12),
  tanh: x => Math.tanh(x / 5), atan2: (x, y) => Math.atan2(x, y), hypot: (x, y) => Math.hypot(x, y), pow: (x, y) => Math.pow(Math.abs(x), y / 100) };
const out = [Buffer.from(a.buffer), Buffer.from(b.buffer)];
for (const k of Object.keys(f)) { const o = new Float64Array(N); for (let i = 0; i < N; i++) o[i] = f[k](a[i], b[i]); out.push(Buffer.from(o.buffer)); }
fs.writeFileSync(process.argv[2], Buffer.concat(out));
"""
    (work / "gen.mjs").write_text(gen)
    subprocess.run(["node", str(work / "gen.mjs"), str(work / "v8.bin")], check=True)
    env = dict(os.environ, PATH="/opt/homebrew/opt/rustup/bin:" + os.environ.get("PATH", ""))
    r = subprocess.run(["cargo", "test", "--release", "--lib", "v8_compare", "--", "--nocapture", "--ignored"],
                       cwd=ENGINE, env={**env, "JSMATH_V8": str(work / "v8.bin")}, capture_output=True, text=True)
    print("\n".join(l for l in r.stdout.splitlines() if "mismatch" in l or "test result" in l))
    return r.returncode


def main(argv: list[str]) -> int:
    if "--math" in argv:
        return math_check()
    env = dict(os.environ, PATH="/opt/homebrew/opt/rustup/bin:" + os.environ.get("PATH", ""))
    subprocess.run(["cargo", "build", "--release", "-q", "--bin", "territory-run"], cwd=ENGINE, env=env, check=True)
    cs = cases("--quick" in argv)
    work = P(tempfile.mkdtemp(prefix="axb-territory-parity-"))
    (work / "recipes.json").write_text(json.dumps(cs))
    (work / "run.mjs").write_text(NODE_RUNNER)
    t = time.time()
    js_out = subprocess.run(["node", str(work / "run.mjs"), JS_ENGINE.as_uri(), str(work / "recipes.json"), str(work / "js.bin")],
                            check=True, capture_output=True, text=True).stdout.splitlines()
    t_js = time.time() - t
    t = time.time()
    rs_out = subprocess.run([str(BIN), str(work / "recipes.json"), str(work / "rs.bin")], check=True, capture_output=True, text=True).stdout.splitlines()
    t_rs = time.time() - t
    js = read_strokes((work / "js.bin").read_bytes(), len(cs))
    rs = read_strokes((work / "rs.bin").read_bytes(), len(cs))
    n_ok = n_bits = 0
    worst = 0.0
    for c, a, b, jl, rl in zip(cs, js, rs, js_out, rs_out):
        r = compare(a, b)
        jm, rm = json.loads(jl)["ms"], json.loads(rl)["ms"]
        n_ok += r["ok"]
        n_bits += r["bits"]
        if r["max"] is not None:
            worst = max(worst, r["max"])
        label = " ".join(f"{k}={v}" for k, v in c.items() if k == "seed" or k == "fill" or v != DEF.get(k))
        status = "BITS" if r["bits"] else ("PASS" if r["ok"] else "FAIL")
        print(f"{status} {label:70s} {len(a):5d} strokes  JS {jm:6.0f} ms  Rust {rm:6.0f} ms  {r['why']}", flush=True)
    print(f"{n_ok}/{len(cs)} within {TOL} mm with the same strokes ({n_bits} bit-identical); largest deviation {worst:.3g} mm; "
          f"JS {t_js:.1f} s, Rust {t_rs:.1f} s in all")
    return 0 if n_ok == len(cs) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
