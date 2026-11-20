"""Image-foundation parity: the Rust image layer vs PIL / axibridge directly.

    .venv/bin/python native/engine/parity/parity.py --image [-v]
    .venv/bin/python native/engine/parity/image.py [-v]

Checked before any image module, on arrays (never through a module):

  decode    every distinct real asset in ~/AxidrawProjects (a few frames of each
            sequence) and synthetic PNG/JPEG files of every mode, bit depth,
            interlacing, subsampling, restart interval and EXIF orientation:
            `exif_transpose(Image.open(..))` then `convert("L")`, `convert("RGB")`
            and the alpha band, byte for byte. Formats the port refuses
            ( JPEG, 16-bit grey PNG) must fail in Rust, and are listed.
  ops       random L / RGB / RGBA / LA images, odd sizes down to 1 px:
            transpose (all 7), resize LANCZOS (up, down, extreme downscale, a
            >100:1 tall image), GaussianBlur (radii 0.01..60, radius larger
            than the image), BoxBlur (1..3 passes), convert L / RGB, band split.
  sampler   `round(x, 2)` (the blur cache key), and `asset_store.grayscale /
            alpha / channel / resolve_frame` vs the Rust store on real and
            synthetic assets: every channel, black generation 0 / 0.5 / 1,
            blur, rotation, resize. Planes compared as raw f64 bits.

A case passes only when every byte (or f64 bit pattern) is identical.
"""
from __future__ import annotations

import common  # noqa: F401  (isolates config first)

import io
import json
import os
import random
import subprocess
import sys

import numpy as np

SCR = common.SCRATCH / "image"
SCR.mkdir(parents=True, exist_ok=True)


def rust(spec: dict, tag: str = "x"):
    sp, out = SCR / f"spec-{tag}-{os.getpid()}.json", SCR / f"out-{tag}-{os.getpid()}.bin"
    sp.write_text(json.dumps(spec))
    r = subprocess.run([str(common.BIN), "image", str(sp), str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        return None, r.stderr.strip()
    meta = json.loads(r.stdout)
    data = out.read_bytes() if ("w" in meta and not meta.get("none")) else b""
    return meta, data


class Tally:
    def __init__(self, name, verbose):
        self.name, self.verbose = name, verbose
        self.n = self.ok = 0
        self.fails: list[str] = []
        self.refused: list[str] = []
        self.max_diff = 0

    def check(self, label, ok, why="", diff=0):
        self.n += 1
        self.ok += bool(ok)
        if not ok:
            self.fails.append(f"{label}: {why}")
            self.max_diff = max(self.max_diff, diff)
        if self.verbose:
            print(f"    {label:60s} {'ok' if ok else 'FAIL ' + why}", flush=True)

    def row(self):
        res = "identical" if not self.fails else f"FAIL (max diff {self.max_diff})"
        print(f"{self.name:10s} {self.n:5d} cases {self.ok:5d} identical   {res}"
              + (f"   refused as not ported: {len(self.refused)}" if self.refused else ""), flush=True)
        for f in self.fails[:10]:
            print(f"      {f}")
        for f in self.refused[:12]:
            print(f"      refused: {f}")
        return not self.fails


def cmp_bytes(a: bytes, b: bytes):
    if len(a) != len(b):
        return False, f"size {len(a)} vs {len(b)}", 255
    if a == b:
        return True, "", 0
    x = np.frombuffer(a, np.uint8).astype(int)
    y = np.frombuffer(b, np.uint8).astype(int)
    d = np.abs(x - y)
    return False, f"{int((d > 0).sum())} bytes differ, max {int(d.max())}", int(d.max())


# --- decode ---------------------------------------------------------------------

def raw_png(a: np.ndarray, color_type: int, depth: int, interlace: int) -> bytes:
    """A PNG written by hand (PIL cannot write 16-bit colour or Adam7)."""
    import struct
    import zlib
    h, w = a.shape[:2]
    a = a.astype(">u2") if depth == 16 else a.astype(np.uint8)

    def rows(sub):
        return b"".join(b"\x00" + sub[y].tobytes() for y in range(sub.shape[0]))

    if interlace:
        passes = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
        raw = b"".join(rows(a[y0::dy, x0::dx]) for x0, y0, dx, dy in passes if a[y0::dy, x0::dx].size)
    else:
        raw = rows(a)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, depth, color_type, 0, 0, interlace)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def synthetic_files() -> list[tuple[str, bytes, bool]]:
    """(label, bytes, expect_refused)"""
    from PIL import Image
    rng = np.random.default_rng(7)
    out = []

    def img(mode, w, h):
        if mode in ("L", "P"):
            a = rng.integers(0, 256, (h, w), dtype=np.uint8)
        else:
            a = rng.integers(0, 256, (h, w, len(mode)), dtype=np.uint8)
        # smooth half + noise half, so JPEG blocks see both
        yy, xx = np.mgrid[0:h, 0:w]
        g = ((xx * 255 // max(w - 1, 1) + yy * 97) % 256).astype(np.uint8)
        if a.ndim == 3:
            a[: h // 2] = g[: h // 2, :, None]
        else:
            a[: h // 2] = g[: h // 2]
        return Image.fromarray(a, mode if mode != "P" else "L")

    def save(im, fmt, **kw):
        b = io.BytesIO()
        im.save(b, fmt, **kw)
        return b.getvalue()

    for (w, h) in [(1, 1), (7, 5), (64, 48), (123, 77)]:
        for mode in ("L", "LA", "RGB", "RGBA"):
            out.append((f"png {mode} {w}x{h}", save(img(mode, w, h), "PNG"), False))
        for ct, n in ((0, 1), (2, 3), (4, 2), (6, 4)):
            for depth in (8, 16):
                for il in (0, 1):
                    if ct == 0 and depth == 16:
                        continue  # I;16, refused below
                    a = rng.integers(0, 2 ** depth, (h, w, n), dtype=np.uint16 if depth == 16 else np.uint8)
                    out.append((f"png raw ct{ct} {depth}-bit interlace{il} {w}x{h}", raw_png(a, ct, depth, il),
                                False))
        pal = img("RGB", w, h).quantize(37)
        out.append((f"png P {w}x{h}", save(pal, "PNG"), False))
        out.append((f"png P+tRNS {w}x{h}", save(pal, "PNG", transparency=3), False))
        out.append((f"png RGB+tRNS {w}x{h}", save(img("RGB", w, h), "PNG", transparency=(1, 2, 3)), False))
        out.append((f"png 1-bit {w}x{h}", save(img("L", w, h).convert("1"), "PNG"), False))
        for bits in (2, 4):  # PIL writes these from P images with few colours
            q = img("L", w, h).quantize(2 ** bits)
            out.append((f"png P {bits}-bit {w}x{h}", save(q, "PNG", bits=bits), False))
        for q, sub in ((95, 0), (75, 1), (75, 2), (30, 2), (90, 2)):
            out.append((f"jpeg q{q} sub{sub} {w}x{h}", save(img("RGB", w, h), "JPEG", quality=q, subsampling=sub),
                        False))
        out.append((f"jpeg L {w}x{h}", save(img("L", w, h), "JPEG", quality=80), False))
        out.append((f"jpeg restart {w}x{h}", save(img("RGB", w, h), "JPEG", quality=85, restart_marker_blocks=1),
                    False))
        for sub in (0, 1, 2):
            out.append((f"jpeg progressive sub{sub} {w}x{h}",
                        save(img("RGB", w, h), "JPEG", progressive=True, quality=80, subsampling=sub), False))
        out.append((f"jpeg progressive L {w}x{h}", save(img("L", w, h), "JPEG", progressive=True, quality=60), False))
        out.append((f"jpeg progressive restart {w}x{h}", save(img("RGB", w, h), "JPEG", progressive=True,
                                                               quality=90, restart_marker_blocks=2), False))
    # a real photo re-encoded progressive (successive-approximation scans on real content)
    reals = sorted(common.PROJECTS_SRC.glob("*/assets/*.jp*g"))
    if reals:
        ph = Image.open(reals[0]).convert("RGB")
        for q in (92, 70):
            out.append((f"jpeg progressive re-encode q{q} {reals[0].name}", save(ph, "JPEG", progressive=True,
                                                                               quality=q), False))
    # 16-bit PNGs, written raw with the png encoder of PIL ("I;16" grey only)
    out.append(("png I;16", save(Image.fromarray(rng.integers(0, 65535, (9, 11), dtype=np.uint16)), "PNG"), True))
    # EXIF orientations on JPEG and PNG
    base = img("RGB", 13, 7)
    for o in range(0, 10):
        ex = Image.Exif()
        if o:
            ex[0x0112] = o
        out.append((f"jpeg exif orientation {o}", save(base, "JPEG", quality=90, exif=ex.tobytes()), False))
        out.append((f"png exif orientation {o}", save(base, "PNG", exif=ex.tobytes()), False))
    # big-endian EXIF
    ex = Image.Exif()
    ex[0x0112] = 6
    raw = ex.tobytes()
    out.append(("jpeg xmp orientation 6", save(base, "JPEG", quality=90,
                                               xmp=b'<x:xmpmeta><rdf:Description tiff:Orientation="6"/></x:xmpmeta>'),
                False))
    return out


def real_files(per_sequence=3) -> list[tuple[str, bytes, bool]]:
    from axibridge.assets import SEQUENCE_FRAME_RE
    seen, seqs, out = set(), {}, []
    for f in sorted(common.PROJECTS_SRC.glob("*/assets/*")):
        if not f.is_file():
            continue
        m = SEQUENCE_FRAME_RE.match(f.name)
        if m:
            seqs.setdefault((f.parent.parent.name, m.group(1)), []).append(f)
            continue
        key = (f.name, f.stat().st_size)
        if key not in seen:
            seen.add(key)
            out.append((f"real {f.parent.parent.name}/{f.name}", f.read_bytes(), None))
    for (proj, pre), frames in sorted(seqs.items()):
        frames.sort()
        idx = sorted({0, len(frames) // 2, len(frames) - 1})[:per_sequence]
        for i in idx:
            out.append((f"real {proj}/{frames[i].name}", frames[i].read_bytes(), None))
    return out


def check_decode(t: Tally, files):
    from PIL import Image, ImageOps
    for label, data, expect_refused in files:
        try:
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
            im.load()
        except Exception as e:  # noqa: BLE001 — not an image: both must fail
            p = SCR / "f.bin"
            p.write_bytes(data)
            meta, _ = rust({"input": {"file": str(p)}, "ops": []})
            t.check(label, meta is None, f"python raised {type(e).__name__}, rust decoded")
            continue
        p = SCR / "f.bin"
        p.write_bytes(data)
        variants = [("L", im.convert("L").tobytes(), [["convert", "L"]]),
                    ("RGB", im.convert("RGB").tobytes(), [["convert", "RGB"]])]
        if "A" in im.getbands():
            variants.append(("A", im.getchannel("A").tobytes(), "alpha"))
        for vname, want, ops in variants:
            if ops == "alpha":
                meta, _ = rust({"input": {"file": str(p)}, "ops": []})
                if meta is None:
                    got = None
                else:
                    n = {"L": 1, "LA": 2, "RGB": 3, "RGBA": 4}[meta["mode"]]
                    meta, got = rust({"input": {"file": str(p)}, "ops": [["band", n - 1]]})
            else:
                meta, got = rust({"input": {"file": str(p)}, "ops": ops})
            if meta is None:
                if expect_refused or (expect_refused is None and _refusable(im)):
                    t.refused.append(f"{label} ({got})")
                    break
                t.check(f"{label} [{vname}]", False, f"rust failed: {got}")
                continue
            if expect_refused:
                t.check(f"{label} [{vname}]", False, "expected a refusal, rust decoded")
                continue
            if (meta["w"], meta["h"]) != im.size:
                t.check(f"{label} [{vname}]", False, f"size {im.size} vs {(meta['w'], meta['h'])}", 255)
                continue
            ok, why, d = cmp_bytes(want, got)
            t.check(f"{label} [{vname}]", ok, why, d)


def _refusable(im) -> bool:
    return im.mode == "I;16" or im.format not in ("PNG", "JPEG", "MPO")


# --- ops on arrays ----------------------------------------------------------------

def check_ops(t: Tally):
    from PIL import Image, ImageFilter
    rng = np.random.default_rng(11)
    sizes = [(1, 1), (1, 9), (9, 1), (2, 3), (17, 13), (64, 64), (101, 57), (640, 427)]
    T = Image.Transpose

    def rand_img(mode, w, h, smooth):
        n = {"L": 1, "LA": 2, "RGB": 3, "RGBA": 4}[mode]
        a = rng.integers(0, 256, (h, w, n), dtype=np.uint8)
        if smooth:
            yy, xx = np.mgrid[0:h, 0:w]
            a[..., 0] = ((np.sin(xx / 5.0) + np.cos(yy / 7.0)) * 60 + 128).astype(np.uint8)
        a = a[..., 0] if n == 1 else a
        return Image.fromarray(a, mode)

    def run(label, im, ops, want_im):
        p = SCR / "raw.bin"
        p.write_bytes(im.tobytes())
        meta, got = rust({"input": {"raw": str(p), "mode": im.mode, "w": im.size[0], "h": im.size[1]}, "ops": ops})
        if meta is None:
            t.check(label, False, f"rust failed: {got}")
            return
        if (meta["w"], meta["h"]) != want_im.size or meta["mode"] != want_im.mode:
            t.check(label, False, f"{want_im.mode} {want_im.size} vs {meta}", 255)
            return
        ok, why, d = cmp_bytes(want_im.tobytes(), got)
        t.check(label, ok, why, d)

    for (w, h) in sizes:
        for mode in ("L", "RGB", "RGBA", "LA"):
            im = rand_img(mode, w, h, smooth=(w * h) % 2 == 0)
            for conv in ("L", "RGB"):
                run(f"convert {mode}->{conv} {w}x{h}", im, [["convert", conv]], im.convert(conv))
            if mode in ("RGBA", "LA"):
                run(f"band A {mode} {w}x{h}", im, [["band", len(mode) - 1]], im.getchannel("A"))
        for mode in ("L", "RGB"):
            im = rand_img(mode, w, h, smooth=True)
            for k in range(7):
                run(f"transpose {k} {mode} {w}x{h}", im, [["transpose", k]], im.transpose(T(k)))
            targets = {(max(1, w // 2), max(1, h // 2)), (w * 2 + 1, h * 3), (3, 2), (1, 1), (w + 1, h),
                       (max(1, w // 7), max(1, h // 13)), (800, max(2, round(800 * h / w)))}
            for (tw, th) in sorted(targets):
                if tw * th > 2_000_000:
                    continue
                run(f"resize {mode} {w}x{h}->{tw}x{th}", im, [["resize", tw, th]],
                    im.resize((tw, th), Image.LANCZOS))
            for r in (0.01, 0.3, 0.5, 1.0, 1.37, 2.0, 3.33, 7.5, 12.25, 60.0):
                run(f"gaussian {r} {mode} {w}x{h}", im, [["gaussian_blur", r]],
                    im.filter(ImageFilter.GaussianBlur(r)))
            for r, n in ((0.5, 1), (1.0, 1), (2.7, 2), (5.0, 3), (40.0, 1)):
                run(f"boxblur {r}x{n} {mode} {w}x{h}", im, [["box_blur", r, n]],
                    Image.Image()._new(im.im.box_blur((r, r), n)))
    # an extreme downscale of a large image, and a > 100:1 tall image (two-step path)
    big = rand_img("L", 3024, 2000, smooth=True)
    for tw, th in ((800, 529), (37, 11), (3, 3)):
        run(f"resize L 3024x2000->{tw}x{th}", big, [["resize", tw, th]], big.resize((tw, th), Image.LANCZOS))
    tall = rand_img("L", 3, 400, smooth=True)
    run("resize tall L 3x400->2x50", tall, [["resize", 2, 50]], tall.resize((2, 50), Image.LANCZOS))
    # blur radius sweep: every 2-decimal radius up to 30 on a 1-row impulse
    # image catches any (radius, ww, fw) the float maths could get wrong
    imp = np.zeros((1, 241), np.uint8)
    imp[0, 120] = 255
    imp_im = Image.fromarray(imp, "L")
    want, ops = [], []
    radii = [k / 100 for k in range(1, 3001)]
    for r in radii:
        want.append(imp_im.filter(ImageFilter.GaussianBlur(r)).tobytes())
    p = SCR / "raw.bin"
    p.write_bytes(imp_im.tobytes())
    bad = 0
    for r, wnt in zip(radii, want):
        meta, got = rust({"input": {"raw": str(p), "mode": "L", "w": 241, "h": 1}, "ops": [["gaussian_blur", r]]},
                         tag="imp")
        if got != wnt:
            bad += 1
            t.fails.append(f"gaussian radius sweep r={r}")
    t.n += len(radii)
    t.ok += len(radii) - bad
    # blur contraction: a compiler may fuse `l * (l + 1) - 3 * sigma2` in
    # _gaussian_blur_radius; for these one-pass radii the fused form gives a
    # box weight one off, and these windows (inner sum, edge sum) round
    # differently under the two. Pillow's output decides which one it built.
    for r, acc, e in ((3.81, 3304, 284), (4.1, 3314, 26), (10.04, 8397, 315), (23.53, 20632, 115),
                      (52.31, 46117, 2), (163.67, 144075, 223)):
        n = 2 * int(_gauss_r1(r)) + 1
        win = [max(0, min(255, acc - 255 * i)) for i in range(n)]
        row = bytes([0] * 10 + [min(255, e)] + win + [e - min(255, e)] + [0] * 10)
        im = Image.frombytes("L", (len(row), 1), row)
        run(f"blur contraction r={r} (1 pass)", im, [["gaussian_blur_xy", r, 0.0, 1]],
            im._new(im.im.gaussian_blur((r, 0.0), 1)))


def _gauss_r1(r: float) -> float:
    """_gaussian_blur_radius(r, passes=1), only for its integer part."""
    import math
    s2 = r * r
    l = math.floor((math.sqrt(12 * s2 + 1) - 1) / 2)
    return l + (2 * l + 1) * (l * (l + 1) - 3 * s2) / (6 * (s2 - (l + 1) ** 2))


# --- sampler ----------------------------------------------------------------------

def check_sampler(t: Tally, verbose=False):
    from axibridge.assets import asset_store
    # round(x, 2): ties and near-ties
    rng = random.Random(5)
    xs = [k / 8 for k in range(0, 400)] + [k / 1000 for k in range(0, 3000)] + \
         [rng.uniform(0, 300) for _ in range(3000)] + [2.675, 1.005, 0.125, 0.375, 1e-9, 123.455]
    sp = SCR / "spec-round.json"
    sp.write_text(json.dumps({"round": xs, "ndigits": 2}))
    got = json.loads(subprocess.run([str(common.BIN), "image", str(sp), str(SCR / "o")], capture_output=True,
                                    text=True, check=True).stdout)
    want = [int(np.float64(round(x, 2)).view(np.uint64)) for x in xs]
    nbad = sum(a != b for a, b in zip(got, want))
    t.check(f"round(x, 2) on {len(xs)} values", nbad == 0, f"{nbad} differ")

    # the store on a synthetic folder (+ a real one when present)
    from PIL import Image
    d = SCR / "assets-syn"
    d.mkdir(exist_ok=True)
    nr = np.random.default_rng(3)
    a = nr.integers(0, 256, (37, 53, 4), dtype=np.uint8)
    a[..., 3] = np.where(nr.random((37, 53)) < 0.3, 0, 255)
    Image.fromarray(a, "RGBA").save(d / "rgba.png")
    Image.fromarray(a[..., :3], "RGB").save(d / "photo.jpg", quality=85)
    Image.fromarray(a[..., 0], "L").save(d / "grey.png")
    for i in range(5):
        Image.fromarray(np.roll(a[..., :3], i * 3, axis=1), "RGB").save(d / f"clip#{i:04d}.jpg", quality=80)
    (d / "font.ttf").write_bytes(b"\x00\x01\x00\x00not an image")
    dirs = [d]
    for proj in ("flat", "teste"):
        if (common.PROJECTS_SRC / proj / "assets").is_dir():
            dirs.append(common.copy_project(common.PROJECTS_SRC / proj) / "assets")

    calls = []
    for dd in dirs:
        names = sorted(f.name for f in dd.iterdir() if f.is_file())
        if dd != d:
            names = [n for n in names if n.endswith((".png", ".jpg", ".jpeg"))][:2]
        for n in names + ["clip#", "missing.png"]:
            for rot in (0, 90, 270):
                calls.append((dd, ["grayscale", n, 0.0, rot, None]))
            calls.append((dd, ["grayscale", n, 2.345, 180, None]))
            calls.append((dd, ["grayscale", n, 0.004, 0, [40, 29]]))
            calls.append((dd, ["grayscale", n, 1.5, 90, [800, 557]]))
            calls.append((dd, ["alpha", n, 0, None]))
            calls.append((dd, ["alpha", n, 270, [31, 17]]))
            for ch in ("c", "m", "y", "k", "r", "g", "b", "h", "s", "l"):
                for bg in ((0.0, 0.5, 1.0) if ch in "cmyk" else (1.0,)):
                    calls.append((dd, ["channel", n, ch, bg, 0.0, 0, None]))
            calls.append((dd, ["channel", n, "s", 1.0, 3.21, 90, [64, 40]]))
            calls.append((dd, ["channel", n, "k", 0.37, 0.8, 0, None]))
        for fr in (0.0, 0.1, 0.125, 0.5, 0.625, 1.0, 1.7, -2):
            calls.append((dd, ["resolve_frame", "clip#", fr]))
    current = None
    for dd, call in calls:
        if current != dd:
            asset_store.replace_all({f.name: f.read_bytes() for f in sorted(dd.iterdir()) if f.is_file()})
            current = dd
        label = f"{dd.name}/{call}"
        kind, name = call[0], call[1]
        try:
            if kind == "grayscale":
                r = asset_store.grayscale(name, call[2], call[3], tuple(call[4]) if call[4] else None)
            elif kind == "alpha":
                r = asset_store.alpha(name, call[2], tuple(call[3]) if call[3] else None)
                r = (r, len(r[0]), len(r)) if r is not None else None
            elif kind == "channel":
                r = asset_store.channel(name, call[2], black_generation=call[3], blur_px=call[4], rotate=call[5],
                                        size=tuple(call[6]) if call[6] else None)
            else:
                r = asset_store.resolve_frame(name, call[2])
            py_err = None
        except Exception as e:  # noqa: BLE001
            py_err, r = f"{type(e).__name__}", None
        meta, got = rust({"assets_dir": str(dd), "call": call}, tag="s")
        if py_err or meta is None:
            t.check(label, bool(py_err) and meta is None, f"python {py_err} | rust {got if meta is None else 'ok'}")
            continue
        if kind == "resolve_frame":
            t.check(label, meta["name"] == r, f"{r} vs {meta['name']}")
            continue
        if r is None or meta.get("none"):
            t.check(label, r is None and bool(meta.get("none")), f"python {r is None} rust {meta}")
            continue
        rows, w, h = r
        want = np.asarray(rows, dtype="<f8").reshape(-1).view(np.uint64)
        gotv = np.frombuffer(got, dtype="<f8").view(np.uint64)
        ok = (w, h) == (meta["w"], meta["h"]) and want.shape == gotv.shape and bool((want == gotv).all())
        diff = 0
        if not ok and want.shape == gotv.shape:
            diff = float(np.abs(want.view("<f8") - gotv.view("<f8")).max())
        t.check(label, ok, f"{(w, h)} vs {(meta['w'], meta['h'])}, max {diff:.3g}", diff)


def main(argv) -> int:
    verbose = "-v" in argv
    if "--no-build" not in argv:
        import parity
        parity.build()
    ok = True
    t = Tally("decode", verbose)
    check_decode(t, synthetic_files())
    check_decode(t, real_files())
    ok &= t.row()
    t = Tally("ops", verbose)
    check_ops(t)
    ok &= t.row()
    t = Tally("sampler", verbose)
    check_sampler(t, verbose)
    ok &= t.row()
    print("IMAGE FOUNDATION IDENTICAL" if ok else "IMAGE FOUNDATION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
