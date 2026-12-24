"""Finishes against Python: `grown()` of tools/matter/r22_cover_1.py beside the Rust engine's `finish::grown`.
Not bit-identical and not meant to be (docs/design/2026-12-23-finishes-bench.md): the drawings must look the same.

    PY=$MAIN/.local/gesture/.venv/bin/python          MAIN is the main checkout (the only one with .local/)
    $PY native/engine/parity/finishes.py ref          Python's strokes of every case -> OUT/ref/*.npz (about 5 min, once)
    $PY native/engine/parity/finishes.py compare      Rust's strokes, the table, the pictures -> OUT/*.jpg, OUT/compare.json
    $PY native/engine/parity/finishes.py fields       the skin's fields inside the shapes, over seeds
    $PY native/engine/parity/finishes.py prove        bare share and coverage per ink over seeds -> OUT/seeds.json
    ... [--only TEXT] [--main DIR]

Cases: the outlines of r22_lead_own.py and of e11, e12, e13, each in all three presets, as Python drew them (A2, cut 10 mm
from the edge). Both sides are drawn by the same renderer (tools/matter/real_pen.py). Coverage is the share of the shapes'
own area an ink covers; lengths are of whole marks.
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve(); REPO = HERE.parents[3]
import numpy as np
from PIL import Image, ImageDraw


def main_checkout():
    out = subprocess.run(["git", "-C", str(REPO), "worktree", "list", "--porcelain"], capture_output=True, text=True).stdout
    return Path(out.splitlines()[0].split(" ", 1)[1])


# tools/matter reads pictures of its own from .local/ (relative paths too) when it is imported: run it in the main checkout.
os.chdir(main_checkout()); sys.path.insert(0, "tools/matter")


def cases():
    import r22_cover_1 as R, r22_lead_own as O
    shapes = {"own": ((594, 420), [O.blob, O.spike, O.hook]), "e11": R.SH["a1"], "e12": R.SH["b1"], "e13": R.SH["c1"]}
    return R, {f"{s}-{p}": (size, P, O.SET[p]) for s, (size, P) in shapes.items() for p in ("e11", "e12", "e13")}


def outline(P):
    import shapely
    from shapely.ops import unary_union
    g = unary_union(P)
    return g, [shapely.get_coordinates(r).round(4).tolist() for q in shapely.get_parts(g) for r in (q.exterior, *q.interiors)]


def ref(a):
    R, C = cases()
    for name, (size, P, (ink, kw)) in C.items():
        f = a.out / "ref" / f"{name}.npz"
        if (a.only and a.only not in name) or f.exists():
            continue
        t = time.time(); S, z = R.grown(size, P, ink, **kw); f.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(f, p=np.vstack([s["p"] for s in S]), n=[len(s["p"]) for s in S], ink=[ink.index(s["c"]) for s in S], w=[s["w"] for s in S], seconds=time.time() - t)
        print(name, len(S), "strokes", round(time.time() - t, 1), "s", flush=True)


def load(f, ink):
    # Unpack once: `d["p"]` inside the loop unpacks the whole drawing per stroke and keeps every copy (5 to 42 GB a case;
    # four of these at once froze the Mac twice, 23 and 24 December 2026).
    d = dict(np.load(f)); at = np.r_[0, np.cumsum(d["n"])]
    return [dict(p=d["p"][i:j], w=float(w), c=ink[k]) for i, j, k, w in zip(at[:-1], at[1:], d["ink"], d["w"])], float(d["seconds"])


def rust(a, name, size, P, ink, kw, extra=None):
    """One case through `finish-run`, with Python's numbers as they are (`raw`)."""
    g, rings = outline(P)
    W = (1.5, 1., 1., .7)
    req = dict(outlines=rings, bed=[*size], margin=10, params=dict(preset=name.split("-")[1], inks=[dict(color=c, width=w) for c, w in zip(ink, W)], **(extra or {})))
    out = subprocess.run([RUN, "--times", "3"], input=json.dumps(req), capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(out.stderr)
    d = json.loads(out.stdout)
    return [dict(p=np.array(p), w=W[i], c=ink[i]) for i, l in enumerate(d["inks"]) for p in l["strokes"]], d["ms"], g


def stats(S, ink, g, size, k=6):
    """Per ink: share of the shapes covered by its ink, metres, marks, and the mark lengths at 10, 50, 90 %."""
    import shapely
    y, x = np.mgrid[0:size[1] * k, 0:size[0] * k]; m = shapely.contains_xy(shapely.intersection(g, shapely.box(10, 10, size[0] - 10, size[1] - 10)), (x + .5) / k, (y + .5) / k); out = []; allm = np.zeros(m.shape, bool)
    for c in ink:
        q = [s for s in S if s["c"] == c]; im = Image.new("1", (size[0] * k, size[1] * k)); d = ImageDraw.Draw(im)
        for s in q:
            d.line([tuple(p) for p in s["p"] * k], fill=1, width=max(1, round(s["w"] * k)))
        a = np.asarray(im) & m; allm |= a; L = np.array([np.hypot(*np.diff(s["p"], axis=0).T).sum() for s in q]) if q else np.zeros(1)
        out.append(dict(cover=round(100 * a.sum() / m.sum(), 1), metres=round(L.sum() / 1000, 2), marks=len(q), length=[round(v, 1) for v in np.percentile(L, (10, 50, 90)).tolist()]))
    return out, round(100 * allm.sum() / m.sum(), 1)


def compare(a):
    import r14_lib as L14, shapely
    _, C = cases(); table = {}
    for name, (size, P, (ink, kw)) in C.items():
        if a.only and a.only not in name:
            continue
        A, sec = load(a.out / "ref" / f"{name}.npz", ink); B, ms, g = rust(a, name, size, P, ink, kw)
        sa, ca = stats(A, ink, g, size); sb, cb = stats(B, ink, g, size)
        worst = 0.
        for s in B:
            d = shapely.distance(shapely.points(s["p"]), g); worst = max(worst, float(d.max()))
        table[name] = dict(python=sa, rust=sb, all=(ca, cb), python_s=round(sec, 1), rust_ms=ms, outside_mm=round(worst, 3))
        print(f"\n{name}: Python {sec:.1f} s, Rust {ms['total']:.0f} ms; covered {ca} % / {cb} %; farthest outside {worst:.3f} mm")
        for i, (p, r) in enumerate(zip(sa, sb)):
            print(f"  ink {i + 1}  cover {p['cover']:5} {r['cover']:5} %   metres {p['metres']:6} {r['metres']:6}   marks {p['marks']:6} {r['marks']:6}   length {p['length']} {r['length']}")
        if not a.quiet:
            b = shapely.intersection(g, shapely.box(10, 10, size[0] - 10, size[1] - 10)).bounds
            box = {"own": (60, 60, 150, 110), "e11": (60, 200, 120, 88), "e12": (245, 170, 120, 88), "e13": (170, 230, 120, 88)}[name.split("-")[0]]
            ims = [[L14.paint(S, size, 4 if q is None else 12, q) for S in (A, B)] for q in (None, box)]
            w = 900; rows = [[i.resize((w, round(i.height * w / i.width)), Image.LANCZOS) for i in r] for r in ims]
            sheet = Image.new("RGB", (2 * w + 20, sum(r[0].height for r in rows) + 60), "#888580"); d = ImageDraw.Draw(sheet); y = 40
            d.text((10, 12), f"{name}: Python (left), Rust (right)", fill="white")
            for r in rows:
                sheet.paste(r[0], (0, y)); sheet.paste(r[1], (w + 20, y)); y += r[0].height + 20
            f = a.out / f"compare-{name}.jpg"; sheet.save(f, quality=90)
    (a.out / f"compare{'-' + a.only.strip('-') if a.only else ''}.json").write_text(json.dumps(table, indent=1))


def bare(S, g, size, k=3, mm=1.5):
    """Share of the shapes left open: places no ink comes within 1.5 mm of, grown back by as much (the gaps between
    marks do not count)."""
    import shapely
    from scipy.ndimage import distance_transform_edt as E
    y, x = np.mgrid[0:size[1] * k, 0:size[0] * k]; m = shapely.contains_xy(shapely.intersection(g, shapely.box(10, 10, size[0] - 10, size[1] - 10)), (x + .5) / k, (y + .5) / k)
    im = Image.new("1", (size[0] * k, size[1] * k)); d = ImageDraw.Draw(im)
    for s in S:
        d.line([tuple(p) for p in s["p"] * k], fill=1, width=max(1, round(s["w"] * k)))
    far = E(~np.asarray(im)) > mm * k; return 100 * float(((E(~far) <= mm * k) & m).sum() / m.sum()) if far.any() else 0.


def prove(a):
    """Strokes over several seeds: the share left bare and the coverage per ink, Python against Rust."""
    R, C = cases(); table = {}; f = a.out / "seeds.json"
    if f.exists():
        table = json.loads(f.read_text())
    for name, (size, P, (ink, kw)) in C.items():
        if a.only and a.only not in name:
            continue
        o = offsets(R, size, P, kw); Lv = level(R, size, kw); own = R.Mat; T = {"python": [], "rust": [], "rust preset": []}
        for i in range(a.seeds):
            sd = kw["sd"] if i == 0 else 100 * i + kw["sd"]      # the first is the sheet's own seed, Python untouched
            q = offsets(R, size, P, {**kw, "sd": sd}, own if i == 0 else Lv)      # Rust gets the depth Python had with this seed
            R.Mat = own if i == 0 else Lv
            try:
                A, z = R.grown(size, P, ink, **{**kw, "sd": sd})
            finally:
                R.Mat = own
            B, _, g = rust(a, name, size, P, ink, kw, dict(seed=sd, depth=q["depth"], open=q["open"])); D, _, _ = rust(a, name, size, P, ink, kw, dict(seed=sd))
            for k, S in zip(T, (A, B, D)):
                T[k].append([bare(S, g, size)] + [q["cover"] for q in stats(S, ink, g, size, 4)[0]])
        table[name] = dict(offsets=o, **{k: np.round(v, 1).tolist() for k, v in T.items()})
        print(f"\n{name}, {a.seeds} seeds, mean +- between seeds    bare %      ink 1 (inner)      ink 2         ink 3        ink 4 (edge)")
        for k, v in T.items():
            print(f"  {k:12}" + "".join(f"   {m:6.1f} +-{s:4.1f}" for m, s in zip(np.mean(v, 0), np.std(v, 0))), flush=True)
    f.write_text(json.dumps(table, indent=1))


NAMES = ("arrive", "half", "full", "f", "big", "mid", "fine")
INK_DEFAULTS = dict(deep=34., uneven=.35, calm=1., lean=.45, fast=0., at=(.5, .36, .16))


def python_fields(R, size, P, kw, Mat=None):
    """grown()'s own fields: its source, cut right after f."""
    import inspect
    src = inspect.getsource(R.grown); head, _ = src.split("; b = lambda c, w", 1); space = dict(vars(R)); space.update(Mat=Mat or R.Mat)
    exec(head + "\n    return on, dict(arrive=arr, half=half, full=full, f=f, big=big, mid=mid, fine=fine)\n", space)
    on, F = space["grown"](size, P, ("#000000",) * 4, **kw)
    return on[2::4, 2::4], {k: v[2::4, 2::4] for k, v in F.items()}


def rust_fields(size, P, preset, seed, extra):
    g, rings = outline(P)
    req = dict(outlines=rings, bed=[*size], params=dict(preset=preset, seed=seed, **extra))
    out = subprocess.run([RUN, "--fields"], input=json.dumps(req), capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(out.stderr)
    d = np.array(json.loads(out.stdout), float); return dict(zip(NAMES, np.moveaxis(d, -1, 0)))


def offsets(R, size, P, kw, Mat=None):
    """What the constants inside Python's two widest noises did for this drawing, as our numbers: where the colour ends
    (mm), `open`, and whether the speed sat on its lower limit (then the faster side did nothing)."""
    import shapely
    M = (Mat or R.Mat)(size, 10.); g, _ = outline(P); on = shapely.contains_xy(g, M.x, M.y) & (M.on > 0)
    q = shapely.get_coordinates(shapely.segmentize(g.boundary, 2.)); q = q[((q > 1) & (q < np.array(size) - 1)).all(1)]
    v = M.fract(150, kw["sd"] + 40, 2)[(q[:, 1] * 2).astype(int), (q[:, 0] * 2).astype(int)]; big = M.fract(120, kw["sd"], 2)[on].mean()
    speed = np.clip(kw["uneven"] * v.mean(), -1.2, 1.2); held = float((kw["uneven"] * v + kw["lean"] * .5 < -1.2).mean()); c = np.exp(-kw.get("calm", 1.) * .1 * big)
    return dict(depth=float(kw["deep"] * np.exp(speed) * (1 + .16 * big) / c), open=float(c), held=held)


def level(R, size, preset_kw):
    """Mat whose two widest noises have, for every seed, the constant they have for the preset's own seed: other seeds of
    the SAME drawing. (Untouched, a seed changes Python's depth by a factor of 2 to 3 either way.)"""
    sd = preset_kw["sd"]; Mat = R.Mat; M = Mat(size, 10.); want = {150: M.fract(150, sd + 40, 2).mean(), 120: M.fract(120, sd, 2).mean()}

    class Level(Mat):
        def fract(s, mm, seed, n=4, fall=.6):
            g = Mat.fract(s, mm, seed, n, fall); return g - g.mean() + want[mm] if mm in want else g
    return Level


def fields(a):
    """The skin's fields inside the shapes, over several seeds: mean and spread, and the share left bare (f > 1.04)."""
    R, C = cases()
    for name, (size, P, (ink, kw)) in C.items():
        if a.only and a.only not in name:
            continue
        A, B = [], []; kw = {**kw, **json.loads(a.kw)}; o = offsets(R, size, P, kw); Lv = None if a.raw else level(R, size, kw)
        print(f"\n{name}: Python's constants amount to depth {o['depth']:.1f} mm, open {o['open']:.2f}, speed on its limit along {100 * o['held']:.0f} % of the edge")
        for sd in [100 * i + kw["sd"] for i in range(a.seeds)]:      # the seeds of `prove`
            on, F = python_fields(R, size, P, {**kw, "sd": sd}, Lv); q = offsets(R, size, P, {**kw, "sd": sd}, Lv) if a.match else {}
            G = rust_fields(size, P, name.split("-")[1], sd, {**{k: v for k, v in q.items() if k != "held"}, **json.loads(a.extra)}); y, x = on.shape
            yy, xx = np.mgrid[0:y, 0:x] * 2 + 1; on = on & (xx > 10) & (yy > 10) & (xx < size[0] - 10) & (yy < size[1] - 10)
            for T, V in ((A, F), (B, G)):
                T.append([(V[k][:y, :x][on].mean(), V[k][:y, :x][on].std()) for k in NAMES] + [(100 * (V["f"][:y, :x][on] > 1.04).mean(), 0)])
        A, B = np.array(A), np.array(B)
        print(f"{name}, {a.seeds} seeds       Python: mean (spread inside)   +- between seeds      Rust")
        for i, k in enumerate(NAMES + ("bare %",)):
            print(f"  {k:7}" + "".join(f"   {T[:, i, 0].mean():8.3f} ({T[:, i, 1].mean():6.3f}) +-{T[:, i, 0].std():6.3f}" for T in (A, B)))


RUN = os.environ.get("FINISH_RUN", str(REPO / "native/engine/target/release/finish-run"))
if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("what", choices=("ref", "compare", "fields", "prove")); p.add_argument("--only"); p.add_argument("--main", type=Path); p.add_argument("--seeds", type=int, default=6); p.add_argument("--extra", default="{}", help="Rust params over the preset, JSON"); p.add_argument("--kw", default="{}", help="grown() arguments over the preset, JSON"); p.add_argument("--raw", action="store_true", help="Python with its per-seed constants untouched"); p.add_argument("--match", action="store_true", help="Rust at this drawing's own depth and open, not the preset's"); p.add_argument("--quiet", action="store_true"); a = p.parse_args()
    a.out = (a.main or main_checkout()) / ".local/matter/out/finishes"
    dict(ref=ref, compare=compare, fields=fields, prove=prove)[a.what](a)
