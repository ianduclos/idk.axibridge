#!/usr/bin/env python3
"""Frame times of the native canvas on large drawings.

    python3 native/app/tools/bench.py [--sizes 100k,500k,1M,2M,5M] [--lines gpu|shapes|both]
                                      [--real NAME ...] [--frames 240] [--vsync] [--shots DIR]

Runs the release binary the way check.py does (free ports, an isolated config and projects
folder, never port 2942 or ~/AxidrawProjects), once per line renderer: `gpu` (the paint
callback in lines.rs) and `shapes` (the egui shapes it replaced, AXIBRIDGE_LINES=shapes). For
each size it builds a synthetic project through the engine's API (lissajous layers of up to
240k vertices each, several pens), has the window read it, then asks the window to pan in a
circle and to zoom in and out by itself (`app.bench`) and reports the frame times:

- `dt`: between frames, presenting without waiting for the display (AXIBRIDGE_NO_VSYNC=1,
  unless --vsync), so it is what a frame costs, CPU and GPU;
- `cpu`: eframe's CPU time of a frame (passes, tessellation, rendering calls);
- the app's resident memory once the drawing is shown.

`--compare DIR` instead takes pictures of a 100k drawing with each renderer at the same three
views (fit, 4x and 16x on a point of the drawing) into DIR, as `<renderer>-<view>.png`, and,
where Pillow is importable, prints the share of pixels that differ and writes `diff-<view>.png`.

`--real NAME` copies a project from the projects folder the user's engine uses
(~/AxidrawProjects, read only) into the isolated one and measures it too. `--shots DIR` saves a
picture of the window per size and renderer.

The window comes to the front for the measurement (a covered window is not presented at the
display's pace). Prints one line per measurement; exits 1 if a run failed.
"""

import argparse
import json
import os
import shutil
import signal
import statistics
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import Failed, Run, wait  # noqa: E402

REAL_ROOT = os.path.expanduser("~/AxidrawProjects")
PER_LAYER = 240_000
PENS = ["#26241f", "#205ea6", "#af3029", "#66800b", "#5e409d", "#ad8301"]


def parse_size(text):
    text = text.strip().lower()
    scale = 1
    if text.endswith("k"):
        scale, text = 1_000, text[:-1]
    elif text.endswith("m"):
        scale, text = 1_000_000, text[:-1]
    return int(float(text) * scale)


def build(run, vertices):
    """A new project of lissajous layers adding up to about `vertices` points."""
    engine = run.engine
    engine.request("POST", "/api/project/new", {"recovery_action": "discard"})
    pens = []
    for at, color in enumerate(PENS):
        pen = engine.request("POST", "/api/pens", {"name": f"Bench {at}", "color": color})
        pens.append(pen["id"])
    left = vertices
    at = 0
    while left > 0:
        count = min(left, PER_LAYER)
        per_turn = 4000
        turns = max(0.1, count / per_turn)
        params = {"freq_x": 3 + at % 7, "freq_y": 4 + (at * 3) % 11, "phase_deg": (37 * at) % 360, "turns": turns,
                  "points_per_turn": per_turn, "size": 120 + (at * 17) % 80, "margin": 10, "damping": 0}
        layer = engine.request("POST", "/api/layers/generate", {"module": "lissajous", "params": params})
        engine.request("PATCH", f"/api/layers/{layer['id']}", {"name": f"Bench {at}", "pen_id": pens[at % len(pens)]})
        left -= count
        at += 1


def shown(run, vertices, timeout=300):
    """Has the window read the engine's project again; returns its inspect once the drawing is in (live sync may
    have read it first)."""
    reconnect(run)
    run.call("app.command", {"id": "axibridge.reload"})
    return run.settled(lambda s: (s["canvas"].get("lines") or {}).get("vertices", 0) >= vertices, f"a drawing of {vertices} vertices", timeout)


def reconnect(run):
    """A fresh control connection: the app closes one that was idle for 30 s (a long engine request)."""
    try:
        run.connection.socket.close()
    except OSError:
        pass
    run.connect()


def opened(run, name, timeout=900):
    """Opens the copy `name` through the engine (the bench's unsaved synthetic project is discarded) and has the
    window read it."""
    run.engine.request("POST", "/api/project/load", {"name": name, "recovery_action": "discard"}, timeout=timeout)
    reconnect(run)
    run.call("app.command", {"id": "axibridge.reload"})
    return run.settled(lambda s: s["project"] == name and (s["canvas"].get("lines") or {}).get("vertices", 0) > 0, f"project {name}", timeout)


def bench(run, motion, frames):
    run.call("app.bench", {"motion": motion, "frames": frames})
    state = wait(f"{motion} benchmark", lambda: (lambda b: b if b and b["motion"] == motion and b["done"] else None)(run.inspect().get("bench")),
                 timeout=max(60, frames * 2), every=0.25)
    # The first frames still carry the wait before the run.
    samples = state["samples"][3:]
    return summary([s[0] for s in samples]), summary([s[1] for s in samples])


def summary(values):
    values = sorted(values)
    if not values:
        return {"median": 0, "p95": 0, "max": 0}
    return {"median": statistics.median(values), "p95": values[min(len(values) - 1, int(len(values) * 0.95))], "max": values[-1]}


def rss_mb(pid):
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return int(out) / 1024 if out else 0


def footprint_mb(pid):
    """The process's physical footprint (counts GPU buffers on unified memory), from footprint(1) when present."""
    try:
        out = subprocess.run(["footprint", "-p", str(pid)], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if "phys_footprint:" in line or line.strip().startswith("Footprint:"):
            words = line.replace(":", " ").split()
            for i, word in enumerate(words):
                if word in ("MB", "GB", "KB") and i > 0:
                    value = float(words[i - 1])
                    return value * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[word]
    return None


def measure(run, label, renderer, frames, shots, results):
    state = run.inspect()
    lines = state["canvas"]["lines"]
    if shots:
        run.call("ui.screenshot", {"path": os.path.join(shots, f"bench-{renderer}-{label}.png"), "focus": True})
    pan_dt, pan_cpu = bench(run, "pan", frames)
    zoom_dt, zoom_cpu = bench(run, "zoom", frames)
    row = {"renderer": renderer, "drawing": label, "vertices": lines["vertices"], "gpu": lines["gpu"],
           "pan_dt": pan_dt, "pan_cpu": pan_cpu, "zoom_dt": zoom_dt, "zoom_cpu": zoom_cpu,
           "rss_mb": rss_mb(run.app.pid), "footprint_mb": footprint_mb(run.app.pid), "gpu_mb": lines["gpu_bytes"] / 2**20 if lines["gpu"] else 0}
    results.append(row)
    print(f"{renderer:6} {label:>10} {lines['vertices']:>9} vertices  pan dt {pan_dt['median']:6.1f} ms (p95 {pan_dt['p95']:6.1f}) cpu {pan_cpu['median']:6.1f}  "
          f"zoom dt {zoom_dt['median']:6.1f} ms (p95 {zoom_dt['p95']:6.1f}) cpu {zoom_cpu['median']:6.1f}  rss {row['rss_mb']:.0f} MB"
          f"{footprint(row['footprint_mb'])}  gpu buffers {row['gpu_mb']:.0f} MB", flush=True)


def footprint(mb):
    return "" if mb is None else f"  footprint {mb:.0f} MB"


def set_env(renderer, vsync):
    os.environ["AXIBRIDGE_LINES"] = "shapes" if renderer == "shapes" else "gpu"
    if vsync:
        os.environ.pop("AXIBRIDGE_NO_VSYNC", None)
    else:
        os.environ["AXIBRIDGE_NO_VSYNC"] = "1"


def pictures(renderer, folder, vertices=100_000):
    """The same drawing at the same three views with `renderer`; returns the views' names."""
    set_env(renderer, vsync=True)
    run = Run(folder, keep=False, front=True)
    names = []
    try:
        run.start()
        run.call("app.window", {"state": "front"})
        build(run, vertices)
        state = shown(run, vertices)
        fit = state["canvas"]["view"]["zoom"]
        # A point on the drawing: the first layer's first vertex is on the curve; the views centre near it.
        layer = run.engine.get("/api/compose/resolved?stats=false")["layers"][0]
        x, y = layer["paths"][0]["points"][len(layer["paths"][0]["points"]) // 7]
        for name, zoom, center in (("fit", fit, None), ("4x", fit * 4, [x, y]), ("16x", fit * 16, [x + 0.3, y + 0.2])):
            params = {"motion": "still", "frames": 3, "zoom": zoom}
            if center:
                params["center"] = center
            run.call("app.bench", params)
            wait("the view", lambda: (lambda b: b and b["done"] and b["motion"] == "still")(run.inspect().get("bench")), timeout=30)
            time.sleep(0.3)
            run.call("ui.screenshot", {"path": os.path.join(folder, f"{renderer}-{name}.png"), "focus": True})
            names.append(name)
    finally:
        run.stop()
    return names


def compare(folder):
    os.makedirs(folder, exist_ok=True)
    names = pictures("shapes", folder)
    pictures("gpu", folder)
    try:
        from PIL import Image, ImageChops
    except ImportError:
        print("compare: Pillow is not importable here; pictures are in", folder)
        return
    for name in names:
        a = Image.open(os.path.join(folder, f"shapes-{name}.png")).convert("RGB")
        b = Image.open(os.path.join(folder, f"gpu-{name}.png")).convert("RGB")
        diff = ImageChops.difference(a, b)
        # The canvas only: the panels and the status bar differ in their texts (frame times, status).
        width, height = diff.size
        canvas = diff.crop((0, int(height * 0.04), int(width * 0.78), int(height * 0.97)))
        values = list(canvas.getdata())
        changed = sum(1 for v in values if max(v) > 8)
        strong = sum(1 for v in values if max(v) > 64)
        print(f"compare {name:>4}: {100 * changed / len(values):.3f} % of canvas pixels differ by more than 8/255, "
              f"{100 * strong / len(values):.3f} % by more than 64/255", flush=True)
        # Amplified, so a difference of one step shows.
        canvas.point(lambda v: min(255, v * 8)).save(os.path.join(folder, f"diff-{name}.png"))


def one_renderer(renderer, args, results):
    set_env(renderer, args.vsync)
    run = Run(args.shots or "/dev/null", keep=args.keep, front=True)
    ok = True
    try:
        run.start()
        run.call("app.window", {"state": "front"})
        for name in args.real:
            source = os.path.join(REAL_ROOT, name)
            if not os.path.isdir(source):
                print(f"{renderer:6} {name:>10} not found in {REAL_ROOT}", flush=True)
                continue
            # A copy in the isolated projects folder; the original is only read.
            shutil.copytree(source, os.path.join(run.projects, name))
        for size in args.sizes:
            if renderer == "shapes" and size > args.shapes_max:
                print(f"{renderer:6} {size:>10} skipped (over --shapes-max; egui's buffers overflow near 2.5M)", flush=True)
                continue
            try:
                build(run, size)
                shown(run, size)
                measure(run, f"{size // 1000}k", renderer, args.frames, args.shots, results)
            except (Failed, OSError) as error:
                ok = False
                print(f"{renderer:6} {size:>10} FAILED: {error}", flush=True)
                if run.app.poll() is not None:
                    print(f"{renderer:6} the app exited ({run.app.returncode})", flush=True)
                    return False
        for name in args.real:
            if not os.path.isdir(os.path.join(run.projects, name)):
                continue
            try:
                opened(run, name)
                measure(run, name, renderer, args.frames, args.shots, results)
            except (Failed, OSError) as error:
                ok = False
                print(f"{renderer:6} {name:>10} FAILED: {error}", flush=True)
                if run.app.poll() is not None:
                    print(f"{renderer:6} the app exited ({run.app.returncode})", flush=True)
                    return False
    finally:
        run.stop()
        if args.keep:
            print(f"{renderer:6} kept {run.home}", flush=True)
    return ok


def main():
    # A TERM stops the app and the engine as Ctrl-C does.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", default="100k,500k,1M,2M,5M")
    parser.add_argument("--lines", choices=["gpu", "shapes", "both"], default="both")
    parser.add_argument("--real", action="append", default=[])
    parser.add_argument("--frames", type=int, default=240)
    parser.add_argument("--vsync", action="store_true", help="present at the display's pace (frame times then floor at its interval)")
    parser.add_argument("--shapes-max", type=parse_size, default=2_000_000, help="largest size tried with the egui shapes")
    parser.add_argument("--shots")
    parser.add_argument("--keep", action="store_true", help="keep each run's folder (its app.log) and say where")
    parser.add_argument("--json", help="also write the results here")
    parser.add_argument("--compare", metavar="DIR", help="pictures of both renderers at three views, and their differences")
    args = parser.parse_args()
    if args.compare:
        compare(args.compare)
        return
    args.sizes = [parse_size(size) for size in args.sizes.split(",") if size]
    if args.shots:
        os.makedirs(args.shots, exist_ok=True)
    results = []
    ok = True
    for renderer in (["shapes", "gpu"] if args.lines == "both" else [args.lines]):
        ok = one_renderer(renderer, args, results) and ok
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
