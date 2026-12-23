"""Synthesis: how far does each loved or kept sheet move if ink spreads more than real_pen assumes?
Two spreads: the default (0.06 mm + 4 %) and a soft felt tip on soft paper (0.20 mm + 10 %). For each sheet at A2:
tone = mean darkness of the drawing area; shut = share of 2 mm cells in which less than a tenth of the paper is left.
Writes .local/matter/out/synthesis/spread.json."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; R = HERE.parents[1]; OUT = R / ".local/matter/out/synthesis"
sys.path.insert(0, str(HERE)); import real_pen as rp
def one(row):
    try:
        d = json.loads((R / row["image"]).with_suffix(".json").read_text()); S, sz, info = rp.to_a2([s for s in d["strokes"] if isinstance(s, dict) and len(s["p"]) > 1], d["size"]); k = info["scale"]
        x0, y0 = (sz[0] - d["size"][0] * k) / 2, (sz[1] - d["size"][1] * k) / 2; o = {}
        for name, sp in (("tight", rp.SPREAD), ("soft", (.20, .10))):
            n = rp.passes(S, sz, 8., box=(x0, y0, d["size"][0] * k, d["size"][1] * k), spread=sp, blot=0.); im = np.asarray(rp.picture(S, sz, ppmm=4, ss=2, counts=n).convert("L"), float) / 255
            ink = sum(n.values()) > 0; H, W = ink.shape[0] // 16 * 16, ink.shape[1] // 16 * 16; c = ink[:H, :W].reshape(H // 16, 16, W // 16, 16).mean((1, 3))
            o[name] = dict(tone=round(float(1 - im.mean()), 3), inked=round(float(ink.mean()), 3), shut=round(float((c > .9).mean()), 3))
        return row["key"], o
    except Exception as e: return row["key"], dict(error=repr(e))
if __name__ == "__main__":
    rows = [r for r in json.loads((HERE / "results/all-notes.json").read_text()) if r["mark"] in ("love", "keep") and r.get("image") and (R / r["image"]).with_suffix(".json").exists()]
    from multiprocessing import get_context
    with get_context("spawn").Pool(4) as p: out = dict(p.imap_unordered(one, rows))
    (OUT / "spread.json").write_text(json.dumps(out, indent=0)); print(len(out))
