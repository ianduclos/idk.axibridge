"""Build the round's review page: every image, the lead's picks and a notes box on each.
    python tools/matter/review.py tools/matter/results/round1.json .local/matter/review-r1
"""
import base64
import io
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / ".local/matter/out"


def small(f):
    im = Image.open(f).convert("RGB")
    im.thumbnail((1000, 1000), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=78, method=4)
    return im.width, im.height, "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def main(src, dst):
    data, dst = json.loads(Path(src).read_text()), Path(dst)
    for t in data["threads"]:
        d, items, pack = OUT / t["id"], [], {}
        order = [(f"final/{Path(p['f']).name}" if p.get("final") else f"all/{p['f']}", p) for p in t["picks"]]
        (dst / "top").mkdir(parents=True, exist_ok=True)
        t["top"] = []
        for rel, p in order + [(f"final/{t['id']}-run", {"f": f"{t['id']}-run", "run": 1, "say": t.get("run", "")})]:
            im = Image.open(d / f"{rel}.jpg").convert("RGB")
            im.thumbnail((1800, 1800), Image.LANCZOS)
            n = Path(p["f"]).name
            im.save(dst / "top" / f"{t['id']}__{n}.webp", quality=86, method=5)
            t["top"].append({**p, "f": n, "w": im.width, "h": im.height})
        fs = sorted((d / "all").glob("*.jpg"), key=os.path.getmtime)
        with ThreadPoolExecutor(6) as ex:
            for f, (w, h, uri) in zip(fs, ex.map(small, fs)):
                items.append([f.stem, w, h])
                pack[f.stem] = uri
        t["all"] = items
        (dst / f"all-{t['id']}.json").write_text(json.dumps(pack))
        del t["picks"]
    html = (HERE / "review.html").read_text().replace("/*DATA*/null", json.dumps(data).replace("<", "\\u003c")).replace("%TITLE%", data["title"])
    (dst / "index.html").write_text(html)


main(*sys.argv[1:])
