"""Survey every registered module: id, kind, file, lines, imports, usage, class.

    .venv/bin/python native/engine/parity/survey.py [--md]

Imports are followed transitively through axibridge's own helper modules
(everything except the shared infrastructure listed in INFRA), so a generator
that calls a private ``_helper.py`` which imports shapely is classed shapely.
Usage counts layers in ~/AxidrawProjects/*/project.json (read-only; folders
with a date suffix are recovery snapshots and are skipped).

Classes, worst dependency wins (image > external > shapely > numpy > pure-loop):
  image     decodes or samples raster assets (PIL, asset_store, image_processing)
  external  needs a library with no faithful Rust equivalent here
            (scikit-fmm, scipy, vpype, fonts/Hershey data, networkx, ...)
  shapely   GEOS geometry (buffer, union, clip)
  numpy     vectorised numpy maths (portable only with numpy's exact op order)
  pure-loop plain Python scalar loops (+ math/random): the cheap ports
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import ast
import inspect
import json
import sys
from collections import Counter
from pathlib import Path as P

REPO = common.REPO
PKG = REPO / "axibridge"

#: shared infrastructure: following these would pull the whole app into every module
INFRA = {
    "axibridge.model", "axibridge.registry", "axibridge.render_work", "axibridge.gencache",
    "axibridge.stores", "axibridge.session", "axibridge.compose", "axibridge.api",
}
IMAGE_MODS = {"PIL", "axibridge.assets", "axibridge.image_processing", "axibridge.channels",
              "cv2", "imageio"}
EXTERNAL_MODS = {"skfmm", "scipy", "vpype", "vpype_cli", "networkx", "svgelements",
                 "fontTools", "sklearn", "numba", "torch", "matplotlib", "pathops", "contourpy",
                 "skimage", "experiments"}
SHAPELY_MODS = {"shapely"}
NUMPY_MODS = {"numpy"}
RANK = ["pure-loop", "numpy", "shapely", "external", "image"]


def mod_file(name: str) -> P | None:
    rel = name.split(".")[1:]
    if not rel:
        return None
    f = PKG.joinpath(*rel).with_suffix(".py")
    if f.is_file():
        return f
    f = PKG.joinpath(*rel) / "__init__.py"
    return f if f.is_file() else None


def file_module(f: P) -> str:
    rel = f.relative_to(REPO).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def imports_of(f: P) -> set[str]:
    tree = ast.parse(f.read_text())
    me = file_module(f)
    pkg = me.split(".")
    if f.name != "__init__.py":
        pkg = pkg[:-1]
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg[: len(pkg) - (node.level - 1)]
                mod = ".".join(base + ([node.module] if node.module else []))
            else:
                mod = node.module or ""
            out.add(mod)
            for a in node.names:      # `from . import _helper`
                cand = f"{mod}.{a.name}"
                if mod.startswith("axibridge") and mod_file(cand):
                    out.add(cand)
    return out


def closure(f: P):
    """-> (third-party top-level names, local helper files, total lines)"""
    seen: set[P] = set()
    third: set[str] = set()
    local_hits: set[str] = set()
    stack = [f]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for m in imports_of(cur):
            if m.startswith("axibridge"):
                for probe in IMAGE_MODS:
                    if m == probe or m.startswith(probe + "."):
                        local_hits.add(probe)
                if m in INFRA or any(m.startswith(i + ".") for i in INFRA):
                    continue
                mf = mod_file(m)
                if mf and mf not in seen:
                    stack.append(mf)
            else:
                third.add(m.split(".")[0])
    lines = sum(len(s.read_text().splitlines()) for s in seen)
    return third | local_hits, sorted(seen), lines


def classify(deps: set[str]) -> str:
    cls = "pure-loop"
    for name, group in (("numpy", NUMPY_MODS), ("shapely", SHAPELY_MODS),
                        ("external", EXTERNAL_MODS), ("image", IMAGE_MODS)):
        if deps & group:
            cls = name
    return cls


def usage() -> Counter:
    c: Counter = Counter()
    for f in common.project_files():
        d = json.loads(f.read_text())
        for layer in d.get("layers", []):
            src = layer.get("source") or {}
            if src.get("type") == "generator" and src.get("generator"):
                c[("source", src["generator"])] += 1
            for st in layer.get("effects") or []:
                c[("effect", st.get("effect"))] += 1
            reg = layer.get("region") or {}
            for st in (reg.get("effects") or []) if isinstance(reg, dict) else []:
                c[("effect", st.get("effect"))] += 1
    return c


def main() -> list[dict]:
    common.load_modules()
    from axibridge import registry
    use = usage()
    rows = []
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    for kind, table in (("source", registry.sources()), ("effect", registry.effects()),
                        ("transform", registry.transforms())):
        for mid, inst in table.items():
            f = P(inspect.getfile(type(inst)))
            deps, files, total = closure(f)
            third = sorted(d for d in deps if d not in stdlib and d not in ("pydantic", "pydantic_core", "typing_extensions"))
            rows.append({
                "id": mid, "kind": kind, "file": str(f.relative_to(REPO)),
                "lines": len(f.read_text().splitlines()), "closure_lines": total,
                "helpers": [str(s.relative_to(REPO)) for s in files if s != f],
                "deps": third, "random": "random" in deps,
                "class": classify(set(deps)), "uses": use.get((kind, mid), 0),
            })
    return rows


def markdown(rows) -> str:
    """The PORTING.md table: ported status from the engine CLI, parity and
    speed from the last parity.py / bench.py runs (SCRATCH/*.json)."""
    import subprocess
    ported = set()
    if common.BIN.exists():
        out = subprocess.run([str(common.BIN), "list"], capture_output=True, text=True).stdout
        ported = {tuple(line.split()) for line in out.splitlines() if line.strip()}
    par = {}
    pf = common.SCRATCH / "parity.json"
    if pf.exists():
        par = {(r["kind"], r["id"]): r for r in json.loads(pf.read_text())}
    speed: dict = {}
    bf = common.SCRATCH / "bench.json"
    if bf.exists():
        for r in json.loads(bf.read_text()):
            if not r["case"].endswith("(cold)"):  # warm rows, as every other module's
                speed.setdefault((r["kind"], r["id"]), []).append(r)
    lines = ["| # | id | kind | class | uses | lines (own/closure) | third-party deps | status |",
             "|---|---|---|---|---|---|---|---|"]
    order = sorted(rows, key=lambda r: (RANK.index(r["class"]), r["kind"], -r["uses"], r["id"]))
    for i, r in enumerate(order, 1):
        key = (r["kind"], r["id"])
        status = ""
        if key in ported:
            p = par.get(key)
            ok = p and not p["fails"] and not p["schema"] and p["pass"] == p["cases"]
            status = "ported, " + ("bit-identical" if ok else "PARITY FAILS" if p else "parity not run")
            if key in speed:
                best = max(speed[key], key=lambda b: b["python_s"])
                status += f", {best['speedup']:.0f}x"
        deps = ", ".join(d for d in r["deps"] if not d.startswith("axibridge")) or "-"
        lines.append(f"| {i} | `{r['id']}` | {r['kind']} | {r['class']} | {r['uses']} | "
                     f"{r['lines']}/{r['closure_lines']} | {deps}{' +random' if r['random'] else ''} | {status} |")
    return "\n".join(lines)


if __name__ == "__main__":
    rows = main()
    if "--md" in sys.argv:
        print(markdown(rows))
        print()
        print(dict(Counter(r["class"] for r in rows)))
    elif "--json" in sys.argv:
        print(json.dumps(rows, indent=1))
    else:
        for r in sorted(rows, key=lambda r: (r["kind"], RANK.index(r["class"]), -r["uses"])):
            print(f"{r['kind']:9s} {r['id']:24s} {r['class']:9s} uses {r['uses']:3d} "
                  f"lines {r['lines']:5d}/{r['closure_lines']:6d}  {','.join(r['deps'])}"
                  f"{'  +random' if r['random'] else ''}  {r['file']}")
        print(Counter(r["class"] for r in rows))
