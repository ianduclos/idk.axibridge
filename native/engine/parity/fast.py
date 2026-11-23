"""Fast-mode parity: Exactness::Fast against Python, within tolerance.

    .venv/bin/python native/engine/parity/parity.py --fast [-v] [NAME ...]

The owner's ruling: on the polygon side Fast output may differ from Python's
by less than 0.05 mm, measured as the two-sided Hausdorff distance between
the DRAWN LINEWORK (dense sampling, every 0.01 mm), not vertex by vertex. A
structural difference (a piece with no counterpart within 0.05 mm, or a
filled region gained or lost) fails, whatever the distance.

Cases (Python is the reference every time):
  * modules with a Fast route (FAST_MODULES): every parity case (grid, edge set,
    captured real inputs) with the context's exactness = "fast";
  * the 40 synthetic compositor projects of `--compose` (`compose fast`);
  * every real project that resolves from its folder (`resolve --fast`).

Per case: max distance, drawn-length difference, unmatched pieces (both
sides), filled-area difference (even-odd xor). Fails a case over 0.05 mm or
with a structural difference; writes an overlay picture (Python wide blue,
Fast thin red, unmatched pieces highlighted, worst point crossed) of every
failing or borderline (over 0.01 mm) case to SCRATCH/fast-pictures/.
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import json
import shutil
import struct
import subprocess
import sys

TOL = 0.05
#: modules with a Fast route of their own (rsperf added hatch_fill, offset_fill)
FAST_MODULES = ("invert", "hatch_fill", "offset_fill")
BORDER = 0.01
SCR = common.SCRATCH / "fast"
PICS = common.SCRATCH / "fast-pictures"


def _str(s: str) -> bytes:
    b = s.encode()
    return struct.pack("<I", len(b)) + b


def encode_layers(layers: dict) -> bytes:
    """{layer id: [model Path | (points, filled)]} -> the `resolve --out` encoding"""
    out = [struct.pack("<I", len(layers))]
    for lid, paths in layers.items():
        out.append(_str(str(lid)) + common.encode_paths(paths))
    return b"".join(out)


def tolcmp(ref: bytes, got_file, label: str) -> dict:
    """-> {worst, len_a, len_b, unmatched, xor, area_lost, pictures, verdict, rows}"""
    SCR.mkdir(parents=True, exist_ok=True)
    rf, rep = SCR / "ref.bin", SCR / "report.json"
    rf.write_bytes(ref)
    tmp_pics = SCR / "pics"
    if tmp_pics.exists():
        shutil.rmtree(tmp_pics)
    subprocess.run([str(common.BIN), "tolcmp", str(rf), str(got_file), str(rep), str(tmp_pics)], check=True)
    r = json.loads(rep.read_text())
    rows = r["layers"]
    s = {"worst": max((x["max_d_mm"] for x in rows), default=0.0),
         "len_a": sum(x["len_a_mm"] for x in rows), "len_b": sum(x["len_b_mm"] for x in rows),
         "unmatched": sum(x["unmatched_a"] + x["unmatched_b"] for x in rows),
         "xor": sum((x["area"] or {}).get("xor_mm2", 0.0) for x in rows),
         "area_lost": [x["layer"] for x in rows if x["area_lost"]],
         "missing": [x["layer"] for x in rows if not x["present"]] + r["extra_layers"],
         "identical": all(x["identical"] for x in rows), "rows": rows, "pictures": []}
    bad = s["worst"] > TOL or s["unmatched"] or s["area_lost"] or s["missing"]
    s["verdict"] = "identical" if s["identical"] and not s["missing"] else ("FAIL" if bad else "within")
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in label)
    for x in rows:
        if "picture" in x:
            PICS.mkdir(parents=True, exist_ok=True)
            dst = PICS / f"{safe}--{x['layer']}.png"
            render(json.loads(open(x["picture"]).read()), dst)
            s["pictures"].append(str(dst))
    return s


def render(d: dict, dst) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cx, cy = d["center"]
    r = d["radius"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.5))
    for ax, zoom in zip(axes, (r * 4, r)):
        for side, col, lw, lab in (("a", "#4385BE", 3.0, "Python (Exact)"), ("b", "#D14D41", 1.0, "Rust Fast")):
            first = True
            for p in d[side]:
                ax.plot([q[0] for q in p], [q[1] for q in p], color=col, lw=lw, alpha=0.8,
                        label=lab if first else None, marker="." if len(p) < 3 else None)
                first = False
        for side, col, lab in (("ua", "#24837B", "Python piece with no Fast counterpart"),
                               ("ub", "#DA702C", "Fast piece with no Python counterpart")):
            first = True
            for p in d.get(side, []):
                ax.plot([q[0] for q in p], [q[1] for q in p], color=col, lw=4, alpha=0.6,
                        label=lab if first else None, marker="o" if len(p) < 3 else None)
                first = False
        ax.plot([cx], [cy], "kx", ms=12, mew=2)
        ax.set_xlim(cx - zoom, cx + zoom)
        ax.set_ylim(cy + zoom, cy - zoom)  # machine frame: y down
        ax.set_aspect("equal")
        ax.set_title(f"window +-{zoom:.2f} mm around ({cx:.2f}, {cy:.2f})", fontsize=9)
        ax.legend(loc="upper right", fontsize=8)
    fig.suptitle(d["title"], fontsize=10)
    fig.tight_layout()
    fig.savefig(dst, dpi=110)
    plt.close(fig)


def line(label, s) -> str:
    dl = (s["len_b"] - s["len_a"]) / s["len_a"] * 100 if s["len_a"] else 0.0
    extra = f" area-lost {s['area_lost']}" if s["area_lost"] else ""
    extra += f" missing {s['missing']}" if s["missing"] else ""
    return (f"  {s['verdict']:9s} {label:44s} max {s['worst']:.2e} mm  length {dl:+.4f}%  "
            f"unmatched {s['unmatched']}  xor {s['xor']:.3g} mm2{extra}")


# --- cases -------------------------------------------------------------------------

def module_cases(verbose):
    import cases
    import parity
    from axibridge.registry import get_effect
    out = []
    for mid in FAST_MODULES:
        inst = get_effect(mid)
        grid = cases.params_grid(inst.Params, mid)
        for inp in cases.effect_inputs(mid, real=True):
            settings = [("stored", inp["stored"])] if "stored" in inp else grid
            for sname, params in settings:
                label = f"{mid} {inp['label']} / {sname}"
                st_py, py = parity.run_python("effect", inst, params, inp["paths"], inp["ctx"])
                ctx = dict(inp["ctx"] or {}, exactness="fast")
                st_rs, rs, _ = parity.run_rust("effect", mid, params, inp["paths"], ctx, tag="fast")
                if st_py == "raise" or st_rs == "raise":
                    out.append((label, {"verdict": "raise-both" if st_py == st_rs else "FAIL", "worst": 0.0}))
                    if st_py != st_rs:
                        print(f"  FAIL {label}: python {st_py}, rust {st_rs}")
                    continue
                ref = encode_layers({"0": list(py[0][0][3])})
                got = SCR / "got.bin"
                SCR.mkdir(parents=True, exist_ok=True)
                got.write_bytes(encode_layers({"0": list(rs[0][0][3])}))
                s = tolcmp(ref, got, label)
                out.append((label, s))
                if verbose or s["verdict"] != "identical":
                    print(line(label, s), flush=True)
    return out


def synthetic_cases(verbose):
    import random
    import compose as cmp_h
    from axibridge import compose
    from axibridge.stores import Pen
    rng = random.Random(4242)
    pens = {"fine": Pen(id="fine", name="fine", line_diameter_mm=0.1),
            "fat": Pen(id="fat", name="fat", line_diameter_mm=0.8)}
    out = []
    for pj, geo in cmp_h.synthetic_projects(rng):
        project = compose.Project(**pj)
        label = f"synthetic {pj['name']}"
        try:
            res = compose.resolve_project(project, geo, pens)
        except Exception:  # noqa: BLE001
            continue
        req, got = SCR / "req-syn.bin", SCR / "got-syn.bin"
        SCR.mkdir(parents=True, exist_ok=True)
        req.write_bytes(cmp_h.request({"project": project, "geo": geo, "pens": pens}, ""))
        r = subprocess.run([str(common.BIN), "compose", str(req), str(got), "1", "fast"], capture_output=True,
                           text=True)
        if r.returncode:
            out.append((label, {"verdict": "FAIL", "worst": float("nan")}))
            print(f"  FAIL {label}: {r.stderr.strip()[:200]}")
            continue
        s = tolcmp(encode_layers(res), got, label)
        out.append((label, s))
        if verbose or s["verdict"] not in ("identical", "within") or s["worst"] > BORDER:
            print(line(label, s), flush=True)
    return out


def project_cases(only, verbose):
    import project as proj_h
    out = []
    for f in common.project_files():
        src_dir = f.parent
        name = str(src_dir.relative_to(common.PROJECTS_SRC))
        if only and not any(o in name for o in only):
            continue
        copy = common.copy_project(src_dir)
        try:
            _loaded, res, _dt = proj_h.py_load_resolve(copy)
        except Exception as e:  # noqa: BLE001
            print(f"  skip {name}: python raised {type(e).__name__}")
            continue
        got = SCR / "got-proj.bin"
        SCR.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([str(common.BIN), "resolve", str(copy), "--out", str(got), "--fast"],
                           capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        if r.returncode == 3:
            if verbose:
                print(f"  blocked {name}: {last}")
            continue
        if r.returncode:
            out.append((name, {"verdict": "FAIL", "worst": float("nan")}))
            print(f"  FAIL {name}: {r.stderr.strip()[:200]}")
            continue
        s = tolcmp(encode_layers(res), got, name)
        out.append((name, s))
        print(line(name, s), flush=True)
    return out


def main(argv) -> int:
    verbose = "-v" in argv
    only = [a for a in argv if not a.startswith("-")]
    common.load_modules()
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=common.ENGINE, check=True)
    if PICS.exists():
        shutil.rmtree(PICS)
    groups = []
    if not only:
        print("modules with a Fast route:")
        groups.append(("modules", module_cases(verbose)))
        print("synthetic compositor projects:")
        groups.append(("synthetic", synthetic_cases(verbose)))
    print("real projects:")
    groups.append(("projects", project_cases(only, verbose)))
    bad = 0
    for g, rows in groups:
        n = len(rows)
        fails = [r for r in rows if r[1]["verdict"] == "FAIL"]
        ident = sum(1 for r in rows if r[1]["verdict"] in ("identical", "raise-both"))
        worst = max((r for r in rows if r[1]["worst"] == r[1]["worst"]), key=lambda r: r[1]["worst"],
                    default=(None, {"worst": 0.0}))
        print(f"{g}: {n} cases, {ident} identical, {n - ident - len(fails)} within {TOL} mm, {len(fails)} FAIL; "
              f"worst {worst[1]['worst']:.2e} mm ({worst[0]})")
        bad += len(fails)
    pics = sorted(PICS.glob("*.png")) if PICS.exists() else []
    print(f"pictures: {len(pics)} in {PICS}")
    print("FAST WITHIN TOLERANCE" if not bad else f"{bad} case(s) FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
