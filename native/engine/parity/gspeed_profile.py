"""Where Gesture Studies' Rust time goes: macOS `sample` on `gspeed --loop`, one case per study.

    .venv/bin/python native/engine/parity/gspeed_profile.py CASES_JSON OUT_JSON [--secs 8] [--only TEXT] [--fast]

For each study: draw its timed cases in turn under `target/release/gspeed --loop`, attach
`/usr/bin/sample` for `--secs` seconds, parse the call tree, and keep per study
- self samples per leaf symbol, grouped into buckets (`BUCKETS`: GEOS, the k-NN query, malloc,
  ...), idle rayon / pthread waits removed;
- inclusive samples per engine function (a function counted once per stack, outermost).
Exact by default (`common` pins `AXENGINE_GFAST=0`); `--fast` profiles the fast mode.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict

import common

BIN = common.ENGINE / "target" / "release" / "gspeed"
IDLE = ("__psynch_cvwait", "swtch_pri", "__psynch_mutexwait", "wait_until_cold", "__workq_kernreturn",
        "__semwait_signal", "mach_msg2_trap", "__ulock_wait", "_pthread_cond_wait", "sleep_until")
#: (bucket, regex on the symbol), first match wins
BUCKETS = [
    ("k-NN query (regime::Knn)", r"3Knn"),
    ("cKDTree port (kdtree.rs)", r"kdtree"),
    ("GEOS", r"geos::|GEOS"),
    ("malloc / free / memmove", r"malloc|_free|memmove|memset|memcpy|xzm_|realloc|deduplicated_symbol"),
    ("Accelerate (BLAS / LAPACK)", r"libBLAS|libLAPACK|dgesdd|dsyevd|dgemm|ddot|dgesv|dgetrf|vecLib|APL"),
    ("Pillow raster (pildraw)", r"pildraw"),
    ("scipy ports (scipy.rs)", r"7gesture5scipy"),
    ("numpy kernels (npmath)", r"npmath"),
    ("numpy RNG (nprandom)", r"nprandom"),
    ("libm", r"\b(atan2|sin|cos|exp|log|log2|log1p|pow|sqrt|hypot|asinh|tanh)\b|libsystem_m"),
    ("clothoid fit", r"clothoid"),
    ("JSON / serde", r"serde_json|serde"),
    ("sorting", r"sort"),
    ("rayon plumbing", r"rayon"),
]
FAST = "--fast" in sys.argv
ENGINE_FN = re.compile(r"axibridge_engine(\d+\w+)")


def demangle_path(sym: str) -> str:
    """`_RNvMs_NtNtCs..._16axibridge_engine7gesture6regimeNtB4_3Knn5query` -> `gesture::regime::Knn::query`:
    the length-prefixed identifiers after the crate that start with a letter (v0 backrefs and
    closures dropped; good enough to name a function)."""
    m = re.search(r"axibridge_engine(.*)", sym)
    if not m:
        return sym
    rest, out, i = m.group(1), [], 0
    while i < len(rest):
        if rest[i].isdigit() and (i == 0 or not rest[i - 1].isdigit()):
            j = i
            while j < len(rest) and rest[j].isdigit():
                j += 1
            n = int(rest[i:j])
            ident = rest[j:j + n]
            if ident[:1].isalpha() and len(ident) == n and re.fullmatch(r"\w+", ident):
                out.append(ident)
                i = j + n
                continue
            i = j
        else:
            i += 1
    return "::".join(out[:6])


LINE = re.compile(r"^(?P<prefix>[\s+!:|]*)(?P<count>\d+)\s+(?P<sym>.+?)(?:\s+\(in [^)]+\))?(?:\s+\+\s+\d+)?(?:\s+\[[^\]]*\])?\s*$")


def parse(text: str):
    """(inclusive samples per engine function, self samples per symbol) from `sample`'s call tree."""
    tree_part = text.split("Call graph:", 1)[1].split("Total number in stack", 1)[0]
    tree_part = tree_part.split("Binary Images:", 1)[0]
    incl = defaultdict(int)
    selfc = defaultdict(int)
    stack: list[list] = []   # [depth, sym, name, count, children's total]

    def close(node):
        rest = node[3] - node[4]
        if rest > 0:
            selfc[node[1]] += rest

    for raw in tree_part.splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        depth, sym, count = len(m.group("prefix")), m.group("sym").split(" + ")[0].strip(), int(m.group("count"))
        while stack and stack[-1][0] >= depth:
            close(stack.pop())
        if stack:
            stack[-1][4] += count
        name = demangle_path(sym) if "axibridge_engine" in sym else sym
        if "axibridge_engine" in sym and all(n[2] != name for n in stack):
            incl[name] += count
        stack.append([depth, sym, name, count, 0])
    while stack:
        close(stack.pop())
    return incl, selfc


def bucket(sym: str) -> str:
    for name, rx in BUCKETS:
        if re.search(rx, sym):
            return name
    if "axibridge_engine" in sym:
        return "engine: " + demangle_path(sym)
    return "other: " + sym[:60]


def profile(cases_path: str, label: str, secs: float) -> dict:
    study = label.split(" seed")[0]
    env = {**os.environ, "AXENGINE_GFAST": "1" if FAST else "0"}
    proc = subprocess.Popen([str(BIN), "--loop", cases_path, study, str(secs + 4)], stdout=subprocess.PIPE, text=True, env=env)
    time.sleep(1.5)
    out = common.SCRATCH / "gspeed-sample.txt"
    subprocess.run(["/usr/bin/sample", str(proc.pid), str(int(secs)), "-mayDie", "-file", str(out)],
                   check=True, capture_output=True)
    loop = json.loads(proc.communicate()[0].strip().splitlines()[-1])
    incl, selfc = parse(out.read_text())
    active = {s: c for s, c in selfc.items() if not any(i in s for i in IDLE)}
    tot = sum(active.values()) or 1
    buckets = defaultdict(int)
    for s, c in active.items():
        buckets[bucket(s)] += c
    return {"label": label, "ms_per_run": loop["ms"], "runs": loop["runs"], "active_samples": tot,
            "buckets": dict(sorted(((k, v / tot) for k, v in buckets.items()), key=lambda kv: -kv[1])),
            "inclusive": dict(sorted(((k, v / tot) for k, v in incl.items()), key=lambda kv: -kv[1])[:40])}


def main(argv) -> int:
    cases_path, out_path = argv[0], argv[1]
    secs = float(argv[argv.index("--secs") + 1]) if "--secs" in argv else 8.0
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    cs = json.loads(open(cases_path).read())
    firsts, seen = [], set()
    for c in cs:
        if c["study"] not in seen:
            seen.add(c["study"])
            firsts.append(c["label"])
    if only:
        firsts = [f for f in firsts if only in f]
    res = {}
    if os.path.exists(out_path):
        res = json.loads(open(out_path).read())
    for lab in firsts:
        r = profile(cases_path, lab, secs)
        res[lab] = r
        top = ", ".join(f"{k} {100 * v:.0f}%" for k, v in list(r["buckets"].items())[:4])
        print(f"{lab:34s} {r['ms_per_run']:8.1f} ms  {top}", flush=True)
        open(out_path, "w").write(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
