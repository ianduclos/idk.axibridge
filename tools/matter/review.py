"""Build a round's review page: every image, unpicked seeds from each generator, the lead's comments, reactions and notes.
    python tools/matter/review.py tools/matter/results/round2.json .local/matter/review-r2
Round JSON: {title, total, read, unpicked: folder made by unpicked.py, threads: [{id, title, lead, gens: [{mod, name, what}],
picks: [{f, say, pick?, own?}]}], pairs: [{a, b, say}], hero: "thread/name"}. Optional: again: ["thread/name"], maps: [[name, caption]], skip: names to leave out of "everything".
"deep": true also writes every image at full size to full/ (WebP), loaded only when Ian zooms in; use a smaller "side" with it.
"open": "heading" shows the read and the captions at once, for a page that reports instead of asking for a blind look ("sub" is its first line).
With "cards": true every image is a pick, shown large under its question (pick field q, on the first image of a group); no gens, unpicked or grids needed. A thread may name the folder its images are in with "dir", so one folder can fill several sections.
A name may end in * when the file name is long. (Round 1's page came from the version of this file at 778b9d7.)
"""
import base64
import io
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / ".local/matter/out"


def small(f):
    """At most about 90 KB each: a dense fill would otherwise weigh five times a line drawing."""
    full = Image.open(f).convert("RGB")
    for side, q in ((1000, 72), (1000, 45), (900, 25), (760, 20)):
        im = full.copy()
        im.thumbnail((side, side), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=q, method=4)
        if buf.tell() < 90_000:
            break
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def key(thread, stem):
    return thread + "__" + re.sub(r"[^\w.-]", "_", stem)


def find(name, folder="all"):
    t, f = name.split("/")
    hits = [p for p in (OUT / t / folder).glob("*.jpg") if p.stem == f or (f.endswith("*") and p.stem.startswith(f[:-1]))]
    if len(hits) != 1:
        raise SystemExit(f"{name}: {len(hits)} files")
    return t, hits[0]


def main(src, dst):
    data, dst = json.loads(Path(src).read_text()), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    jobs = {}

    def large(name, folder="all"):
        t, f = find(name, folder)
        k = key(t, f.stem)
        jobs[k] = f
        return {"k": k, "f": f.stem}

    for t in data["threads"]:
        t["top"] = [{**p, **large(f"{t.get('dir', t['id'])}/{p['f']}")} for p in t.pop("picks")]
    data.setdefault("pairs", [])
    for p in data["pairs"]:
        p["a"], p["b"] = large(p["a"]), large(p["b"])
    data["again"] = [large(n) for n in data.get("again", [])]
    data["maps"] = [{**large(f"vectors/{n}", "final"), "say": s} for n, s in data.get("maps", [])]
    cards, side = data.get("cards"), data.get("side", 2600) if data.get("cards") else 1800
    un = ROOT / data.pop("unpicked", "none")
    knobs = {} if cards else json.loads((un / "knobs.json").read_text())

    if data.get("deep"):
        (dst / "full").mkdir(exist_ok=True)
        data["deep"] = {k: i for i, k in enumerate(jobs, 1)}

    def shrink(kv):
        im = Image.open(kv[1]).convert("RGB")
        if data.get("deep"):
            im.save(dst / "full" / f"{data['deep'][kv[0]]}.webp", "WEBP", quality=62, method=4)
        im.thumbnail((side, side), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=84, method=5)
        return kv[0], (im.size, "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode())

    with ThreadPoolExecutor(8) as ex:
        size = dict(ex.map(shrink, jobs.items()))
        for t in data["threads"]:
            fs, had = [], {jobs[p["k"]].read_bytes(): jobs[p["k"]] for p in t["top"]}
            for f in sorted((OUT / t.get("dir", t["id"]) / "all").glob("*.jpg"), key=os.path.getmtime):
                if had.setdefault(f.read_bytes(), f) == f and f.stem not in data.get("skip", []):
                    fs.append(f)  # the same picture saved twice is shown once
            if cards:
                left = {f.stem for f in fs} - {x["f"] for u in data["threads"] if u.get("dir", u["id"]) == t.get("dir", t["id"]) for x in u["top"]}
                if left:
                    raise SystemExit(f"{t['id']}: not on the page: {sorted(left)}")
                t["all"], t["gens"] = [], []
                continue
            t["all"] = [[key(t["id"], f.stem), f.stem] for f in fs]
            for g in t["gens"]:
                gs = sorted(un.glob(f"{g['mod']}-[0-9]*.jpg"))
                g["runs"] = [[key(t["id"], "un-" + f.stem), "seed " + f.stem.rsplit("-", 1)[1]] for f in gs]
                g["knobs"] = knobs[g["mod"]]
                fs += gs
            ks = [x[0] for x in t["all"]] + [x[0] for g in t["gens"] for x in g["runs"]]
            if len(set(ks)) != len(ks):
                raise SystemExit(f"{t['id']}: two images share a note id")
            (dst / f"all-{t['id']}.json").write_text(json.dumps(dict(zip(ks, ex.map(small, fs)))))
    big = {t["id"]: t["top"] for t in data["threads"]}
    big |= {"pairs": [p[s] for p in data["pairs"] for s in "ab"], "again": data["again"], "maps": data["maps"]}
    for sec, xs in big.items():
        for x in xs:
            x["w"], x["h"] = size[x["k"]][0]
        (dst / f"top-{sec}.json").write_text(json.dumps({x["k"]: size[x["k"]][1] for x in xs}))
    if data["total"] != sum(len(t["top"] if cards else t["all"]) for t in data["threads"]):
        raise SystemExit("total does not match the images on disk")
    html = (HERE / "review.html").read_text().replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")).replace("%TITLE%", data["title"]).replace("%HERO%", size[key(*data["hero"].split("/"))][1])
    (dst / "index.html").write_text(html)


main(*sys.argv[1:])
