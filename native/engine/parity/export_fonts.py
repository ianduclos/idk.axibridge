"""Export the Hershey fonts `glyphgram` reads from vpype's pickles into the
engine's embedded format (native/engine/data/hershey/<name>.bin).

    .venv/bin/python native/engine/parity/export_fonts.py

Format, little endian: u16 glyph count; per glyph i16 lt, i16 rt, u16 line
count; per line u16 point count then i16 x, i16 y per point. Every value in
the pickles is a small int (checked here), so the export is lossless; parity
on `glyphgram` then checks the embedded data end to end against vpype.
"""
from __future__ import annotations

import pickle
import struct
from pathlib import Path

import vpype

FONTS = ["futural", "rowmant", "scriptc", "gothiceng", "greek",
         "japanese", "symbolic", "astrology", "music", "mathupp"]  # glyphgram's Literal
SRC = Path(vpype.__file__).parent / "fonts"
DST = Path(__file__).resolve().parents[1] / "data" / "hershey"


def main() -> None:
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
