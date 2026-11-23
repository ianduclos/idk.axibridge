"""Export the Hershey fonts `glyphgram` and `text` read from vpype's pickles into the
engine's embedded format (native/engine/data/hershey/<name>.bin), and the CamBam stick
fonts `text` reads, as fontTools records them (native/engine/data/stick/<id>.bin).

    .venv/bin/python native/engine/parity/export_fonts.py

Format, little endian: u16 glyph count; per glyph i16 lt, i16 rt, u16 line
count; per line u16 point count then i16 x, i16 y per point. Every value in
the pickles is a small int (checked here), so the export is lossless; parity
on `glyphgram` then checks the embedded data end to end against vpype.

Stick format, little endian: u16 unitsPerEm; u16 cmap entry count, per entry u32 code
point and u16 glyph index (`getBestCmap()`, in its order); u16 glyph count, per glyph u16
advance (`hmtx[name][0]`), u16 op count, per op u8 code (0 moveTo, 1 lineTo, 2 curveTo,
3 qCurveTo, 4 closePath, 5 endPath), u16 point count, i16 x, i16 y per point: the
`DecomposingRecordingPen` value of `glyph.draw`, which `_fontglyph._pen_contours` replays.
Every coordinate is a small int and no arg is None (checked here), so the export is
lossless; parity on `text` checks it end to end against fontTools.
"""
from __future__ import annotations

import pickle
import struct
from pathlib import Path

import vpype

FONTS = sorted(vpype.FONT_NAMES)  # text's Literal (glyphgram's ten are among them)
SRC = Path(vpype.__file__).parent / "fonts"
DST = Path(__file__).resolve().parents[1] / "data" / "hershey"


OPS = {"moveTo": 0, "lineTo": 1, "curveTo": 2, "qCurveTo": 3, "closePath": 4, "endPath": 5}
STICK_DST = Path(__file__).resolve().parents[1] / "data" / "stick"


def export_stick() -> None:
    import common  # noqa: F401  (isolates the config dir and puts the repo on sys.path first)
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from axibridge.sources import text
    STICK_DST.mkdir(parents=True, exist_ok=True)
    for fid in text._STICK_FILES:
        font = text._stick_font(fid)
        cmap = font.getBestCmap()
        gs = font.getGlyphSet()
        names = sorted(set(cmap.values()))
        index = {n: i for i, n in enumerate(names)}
        out = [struct.pack("<H", font["head"].unitsPerEm), struct.pack("<H", len(cmap))]
        for cp, name in cmap.items():
            out.append(struct.pack("<IH", cp, index[name]))
        out.append(struct.pack("<H", len(names)))
        for name in names:
            pen = DecomposingRecordingPen(gs)
            gs[name].draw(pen)
            out.append(struct.pack("<HH", font["hmtx"][name][0], len(pen.value)))
            for op, args in pen.value:
                out.append(struct.pack("<BH", OPS[op], len(args)))
                for a in args:
                    assert a is not None and all(float(v).is_integer() and -32768 <= v < 32768 for v in a)
                    out.append(struct.pack("<hh", int(a[0]), int(a[1])))
        (STICK_DST / f"{fid}.bin").write_bytes(b"".join(out))
        print(fid, sum(len(b) for b in out), "bytes")


def main() -> None:
    export_stick()
    DST.mkdir(parents=True, exist_ok=True)
    for name in FONTS:
        data = pickle.loads((SRC / f"{name}.pickle").read_bytes())
        out = [struct.pack("<H", len(data))]
        for lt, rt, lines in data:
            assert isinstance(lt, int) and isinstance(rt, int)
            out.append(struct.pack("<hhH", lt, rt, len(lines)))
            for line in lines:
                out.append(struct.pack("<H", len(line)))
                for i, j in line:
                    assert isinstance(i, int) and isinstance(j, int) and -32768 <= i < 32768 and -32768 <= j < 32768
                    out.append(struct.pack("<hh", i, j))
        (DST / f"{name}.bin").write_bytes(b"".join(out))
        print(name, sum(len(b) for b in out), "bytes")


if __name__ == "__main__":
    main()
