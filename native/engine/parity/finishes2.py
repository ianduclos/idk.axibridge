"""Mould and Worn surface against Python: `damp`, `drop`, `scraped`, `pelt` of tools/matter/r23_lead_fills.py beside the
Rust engine's `finish::mould` and `finish::worn` (docs/design/2026-12-24-finishes-mould-worn.md).

    PY=$MAIN/.local/gesture/.venv/bin/python          MAIN is the main checkout (the only one with .local/)
    $PY native/engine/parity/finishes2.py ref [--only TEXT]        Python's strokes and its noise -> OUT/ref/*.npz
    $PY native/engine/parity/finishes2.py compare [--only TEXT]    the table, the pictures -> OUT/compare-*.jpg, OUT/compare.json
    $PY native/engine/parity/finishes2.py seeds [--only TEXT]      Rust alone: coverage per ink over seeds -> OUT/seeds.json

Two questions, so two Rust drawings per case. `same`: Rust with Python's own noise fields handed to it, which proves the
port (every difference left is the port's). `own`: the preset with Rust's own noise, which is what the bench draws: other
patches in other places, so its coverage agrees only as well as one seed agrees with another.

One process per case, one at a time: Python needs up to 3 GB. Every npz is unpacked once, outside loops (see `load` in
finishes.py for what happened otherwise).
"""
import argparse, json, os, resource, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve(); sys.path.insert(0, str(HERE.parent))
import finishes as F1      # moves to the main checkout, where .local/ is

SIZE = (594, 420); FILLS = ("damp", "drop", "scraped", "pelt"); SETS = ("own", "thin")
OUT = F1.main_checkout() / ".local/matter/out/finishes2"
RUN = os.environ.get("FINISH_RUN", str(F1.REPO / "native/engine/target/release/finish-run"))
BOX = dict(own=(60, 60, 150, 110), thin=(300, 90, 150, 110))
# Python's (kind, size, seed) -> the name Rust asks for.
NAMES = dict(
    damp={"f150-23": "wet", "f17-26": "lobes", "f40-32": "drying", "f7-31": "fine", "f26-33": "mid", "f90-35": "big", "f34-51": "patchy", "f120-8": "base", "f22-41": "twist"},
    drop={"f60-3": "front", "n2.2-5": "ripple", "f120-8": "base", "f70-17": "side", "f24-37": "cloud", "f60-27": "paper"},
    scraped={"f120-7": "low", "f26-17": "mid", "f170-67": "wide", "f9-75": "rub", "s95": "streak", "n120-99": "flow"},
    pelt={"f150-1": "low", "f36-11": "mid", "f5-21": "fine", "n70-31": "lane", "f120-3": "border", "n24-7": "way1", "n30-8": "way2", "n18-9": "way3", "n95-77": "nap",
          "s71": "a:g", "s78": "a:g2", "s80": "a:g3", "f5-131": "a:rag", "s40": "b:g", "s47": "b:g2", "s49": "b:g3", "f5-100": "b:rag"})


# One of damp's four places on the thin set was 8 mm outside its blade, where Python's mould crawls in late; the bench
# never starts outside a shape. Python's sheet is drawn again from a place inside.
THIN = [(420, 150, 0), (165, 120, 14), (262, 330, 34), (560, 250, 44)]


def record(fill, key):
    """One fill drawn by Python as it is, with every noise field it asked for kept (float32)."""
    import r23_lead_fills as R, r17_cover_paint as P, r17_cover_t3 as T3, r17_cover_t6 as T6, r21_cover_3 as D
    kept, deep, Mat = {}, [0], P.Mat
    def wrap(kind, own):
        def f(s, mm, seed, *a, **k):
            deep[0] += 1
            try: g = own(s, mm, seed, *a, **k)
            finally: deep[0] -= 1
            name = NAMES[fill].get(f"{kind}{mm:g}-{seed}")
            if name and not deep[0]: kept[name] = g.astype(np.float32)
            return g
        return f
    curl = Mat.curl
    Mat.fract, Mat.noise = wrap("f", Mat.fract), wrap("n", Mat.noise)
    st = P.streaks
    def streaks(u, v, seed, *a, **k):
        g = st(u, v, seed, *a, **k); name = NAMES[fill].get(f"s{seed}")
        if name: kept[name] = g.astype(np.float32)
        return g
    for m in (P, T3, T6): m.streaks = streaks
    firsts = []; grow = D.grow
    def grown(M, s, v, *a, **k): firsts.extend([float(x) for x in q] for q in s); return grow(M, s, v, *a, **k)
    D.grow = grown
    if fill == "damp": R.SEEDS = {**R.SEEDS, "thin": THIN}
    t = time.time(); S = getattr(R, fill)(R.SETS[key], key); dt = time.time() - t
    return S, kept, firsts, dt


def ref(a):
    for n in names(a):
        f = OUT / "ref" / f"{n}.npz"
        if f.exists(): continue
        if not a.one:      # a process of its own per case, so that its memory is given back
            subprocess.run([sys.executable, str(HERE), "ref", "--only", n, "--one"], check=True, cwd=F1.REPO); continue
        fill, key = n.split("-"); S, kept, firsts, dt = record(fill, key); inks = list(dict.fromkeys(s["c"] for s in S))
        lost = set(NAMES[fill].values()) - set(kept)
        if lost: raise SystemExit(f"{n}: Python never asked for {lost}")
        f.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(f, p=np.vstack([s["p"] for s in S]), n=[len(s["p"]) for s in S], ink=[inks.index(s["c"]) for s in S], w=[s["w"] for s in S], colors=inks, seconds=dt, spots=np.array(firsts, float).reshape(-1, 3), **{"noise:" + k: v for k, v in kept.items()})
        print(n, len(S), "strokes", round(dt, 1), "s, peak", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2), "GB; noise mean, spread:", {k: (round(float(v.mean()), 2), round(float(v.std()), 2)) for k, v in kept.items()}, flush=True)


def names(a): return [f"{f}-{k}" for f in FILLS for k in SETS if not a.only or a.only in f"{f}-{k}"]


def load(n):
    with np.load(OUT / "ref" / f"{n}.npz") as z: d = {k: z[k] for k in z.files}
    at = np.r_[0, np.cumsum(d["n"])]; p = d["p"]; ink = [str(c) for c in d["colors"]]
    S = [dict(p=p[i:j], w=float(w), c=ink[k]) for i, j, k, w in zip(at[:-1], at[1:], d["ink"], d["w"])]
    return S, ink, d["spots"], {k[6:]: v for k, v in d.items() if k.startswith("noise:")}, float(d["seconds"])


def shapes(key):
    # The thin set goes on past the sheet: Python cut it 5 mm outside, but knew the sheet's edge is no edge of a shape.
    import r23_lead_fills as R, shapely
    return F1.outline(R.SETS[key] if key == "own" else [g.intersection(shapely.box(-60, -60, 654, 480)) for g in R.SH["c3"][1]])


def spots(fill, key, taken):
    """Python's starting places as the recipe has them: x, y, its lag as a share of the spread, its turn (radians)."""
    if fill == "damp":
        s = taken.tolist(); return [[x, y, t / 96, 0.] for x, y, t in s[:4]], s[4:]
    at = {"own": [(200, 215, 0., 104), (452, 118, .9, 62), (300, 262, -.6, 80)], "thin": [(196, 150, .8, 80), (430, 160, 0., 112)]}[key]
    return ([[x, y, 1 - r / 112, t] for x, y, t, r in at], []) if fill == "drop" else ([], [])


def rust(n, rings, ink, params, noise=None, firsts=None, times=3):
    fill = n.split("-")[0]; case = dict(outlines=rings, bed=[*SIZE], margin=10, params=dict(preset=fill, finish="mould" if fill in ("damp", "drop") else "worn", **params)); f = OUT / f"noise-{n}.f32"
    if noise:
        with open(f, "wb") as o:
            for v in noise.values(): o.write(v.tobytes())
        case["noise"] = dict(file=str(f), names=list(noise), w=1188, n=840, h=.5, firsts=firsts or [])
    try: out = subprocess.run([RUN, "--times", str(times)], input=json.dumps(case), capture_output=True, text=True)
    finally: f.unlink(missing_ok=True)
    if out.returncode: raise SystemExit(out.stderr)
    d = json.loads(out.stdout)
    return [dict(p=np.array(p), w=l["width"], c=ink[i]) for i, l in enumerate(d["inks"]) for p in l["strokes"]], d["ms"]["total"]


def base(fill, key, taken):
    s, firsts = spots(fill, key, taken)
    return (dict(spots=s, **(dict(spread=112) if fill == "drop" else {}), crossing=0) if s else dict(at=[297, 210], patches=1, turn=0)), firsts


def mask(g, k=4):
    """Which pixels (k to a millimetre) are in the shapes, 10 mm off the sheet's edge: made once a case, row by row."""
    import shapely
    q = shapely.intersection(g, shapely.box(10, 10, SIZE[0] - 10, SIZE[1] - 10)); shapely.prepare(q); x = (np.arange(SIZE[0] * k) + .5) / k
    return np.stack([shapely.contains_xy(q, x, np.full(len(x), (j + .5) / k)) for j in range(SIZE[1] * k)])


def stats(S, ink, m, k=4):
    """As finishes.py's: per ink its share of the shapes, metres, marks and lengths; and what all of them cover."""
    out = []; allm = np.zeros(m.shape, bool)
    for c in ink:
        q = [s for s in S if s["c"] == c]; im = Image.new("1", (SIZE[0] * k, SIZE[1] * k)); d = ImageDraw.Draw(im)
        for s in q: d.line([tuple(p) for p in s["p"] * k], fill=1, width=max(1, round(s["w"] * k)))
        hit = np.asarray(im) & m; allm |= hit; L = np.array([np.hypot(*np.diff(s["p"], axis=0).T).sum() for s in q]) if q else np.zeros(1)
        out.append(dict(cover=round(float(100 * hit.sum() / m.sum()), 1), metres=round(L.sum() / 1000, 2), marks=len(q), length=[round(float(v), 1) for v in np.percentile(L, (10, 50, 90))]))
    return out, round(float(100 * allm.sum() / m.sum()), 1)


def compare(a):
    import r14_lib as L14, shapely
    f = OUT / "compare.json"; table = json.loads(f.read_text()) if f.exists() else {}
    for n in names(a):
        fill, key = n.split("-"); A, ink, taken, noise, sec = load(n); g, rings = shapes(key); par, firsts = base(fill, key, taken); par.update(json.loads(a.extra))
        B, ms = rust(n, rings, ink, par, noise, firsts); del noise; C, ms = rust(n, rings, ink, par)
        m = mask(g); st = [stats(S, ink, m) for S in (A, B, C)]; del m
        edge = max(float(shapely.distance(shapely.points(s["p"]), g).max()) for S in (B, C) for s in S)
        table[n] = dict(python=st[0], same=st[1], own=st[2], python_s=round(sec, 1), rust_ms=round(ms), outside_mm=round(edge, 3))
        print(f"\n{n}: Python {sec:.1f} s, Rust {ms:.0f} ms; covered {st[0][1]} / {st[1][1]} / {st[2][1]} % (Python / same noise / own noise); farthest outside {edge:.3f} mm")
        for i, q in enumerate(zip(*[s[0] for s in st])):
            print(f"  ink {i + 1}  cover {' / '.join(str(r['cover']) for r in q):20} metres {' / '.join(str(r['metres']) for r in q):24} marks {' / '.join(str(r['marks']) for r in q):22} length {' '.join(str(r['length']) for r in q)}")
        if a.quiet: continue
        w = 760; rows = [[L14.paint(S, SIZE, 4 if q is None else 12, q) for S in (A, B, C)] for q in (None, BOX[key])]
        rows = [[i.resize((w, round(i.height * w / i.width)), Image.LANCZOS) for i in r] for r in rows]
        sheet = Image.new("RGB", (3 * w + 40, sum(r[0].height for r in rows) + 60), "#888580"); d = ImageDraw.Draw(sheet); y = 40
        d.text((10, 12), f"{n}: Python; Rust with Python's noise; Rust as the bench draws it", fill="white")
        for r in rows:
            for i, im in enumerate(r): sheet.paste(im, (i * (w + 20), y))
            y += r[0].height + 20
        sheet.save(OUT / f"compare-{n}.jpg", quality=88)
    f.write_text(json.dumps(table, indent=1))


def seeds(a):
    import r14_lib as L14
    f = OUT / "seeds.json"; table = json.loads(f.read_text()) if f.exists() else {}
    for n in names(a):
        fill, key = n.split("-"); A, ink, taken, noise, _ = load(n); del noise; g, rings = shapes(key); par, _ = base(fill, key, taken); par.update(json.loads(a.extra)); m = mask(g); own = stats(A, ink, m)[0]; T = []
        w = 460; pics = [L14.paint(A, SIZE, 2)]
        for i in range(a.first, a.first + a.seeds):
            B = rust(n, rings, ink, {**par, "seed": i}, times=1)[0]; T.append([q["cover"] for q in stats(B, ink, m)[0]]); pics.append(L14.paint(B, SIZE, 2)); print("  seed", i, T[-1], flush=True)
        sheet = Image.new("RGB", (4 * w, ((len(pics) + 3) // 4) * 345), "#888580"); d = ImageDraw.Draw(sheet)
        for i, im in enumerate(pics): sheet.paste(im.resize((w - 6, 320), Image.LANCZOS), (i % 4 * w, i // 4 * 345 + 20)); d.text((i % 4 * w + 6, i // 4 * 345 + 5), "Python" if not i else f"seed {a.first + i - 1}  {T[i - 1]}", fill="white")
        sheet.save(OUT / f"seeds-{n}.jpg", quality=88)
        table[n] = dict(python=[q["cover"] for q in own], rust=T); print(f"{n}: Python {[q['cover'] for q in own]}, Rust over {a.seeds} seeds {np.mean(T, 0).round(1).tolist()} +- {np.std(T, 0).round(1).tolist()}", flush=True)
    f.write_text(json.dumps(table, indent=1))


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("what", choices=("ref", "compare", "seeds")); p.add_argument("--only"); p.add_argument("--one", action="store_true"); p.add_argument("--seeds", type=int, default=11); p.add_argument("--first", type=int, default=1); p.add_argument("--extra", default="{}", help="Rust params over the preset, JSON"); p.add_argument("--quiet", action="store_true"); a = p.parse_args()
    dict(ref=ref, compare=compare, seeds=seeds)[a.what](a)
