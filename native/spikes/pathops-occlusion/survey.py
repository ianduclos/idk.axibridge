"""Survey saved projects (read-only): layers, occluders, receivers, points."""
import os, sys, tempfile, json
os.environ["AXIBRIDGE_CONFIG_DIR"] = tempfile.mkdtemp(prefix="axb-spike-cfg-")
from pathlib import Path as P
root = P.home() / "AxidrawProjects"
for d in sorted(root.iterdir()):
    pj = d / "project.json"
    if not pj.exists():
        continue
    try:
        data = json.loads(pj.read_text())
    except Exception as e:
        print(d.name, "ERR", e); continue
    layers = data.get("layers", [])
    vis = [l for l in layers if l.get("visible", True)]
    occ = sum(1 for l in vis if l.get("occluder"))
    reg = sum(1 for l in vis if l.get("region"))
    tw = sum(1 for l in layers if (l.get("source") or {}).get("type") == "tween")
    print(f"{d.name:55s} layers={len(layers):3d} vis={len(vis):3d} occluders={occ:2d} regions={reg} tweens={tw}")
