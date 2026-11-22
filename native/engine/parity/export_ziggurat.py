"""Export numpy's ziggurat tables (`ki_double`, `wi_double`, `fi_double`) for `src/gesture/nprandom.rs`.

    .venv/bin/python native/engine/parity/export_ziggurat.py          # write data/ziggurat.bin
    .venv/bin/python native/engine/parity/export_ziggurat.py --check  # only compare with the committed file

`Generator.normal` / `standard_normal` is numpy's 256-region ziggurat; its tables are constants
in numpy's C source (`ziggurat_constants.h`), compiled into `numpy/random/_generator*.so`. They
are read out of THAT binary (the wheel the app runs), not regenerated: PORTING.md "B" says copy,
never recompute. Each table is located by its first value(s) and checked for shape (ki in
[0, 2^52), wi tiny and positive, fi falling from fi[0] = 1), and the Rust port is then checked draw for
draw against numpy itself (`parity/gesture.py --rng`).

Layout of data/ziggurat.bin: 256 little-endian u64 (ki), then 256 f64 (wi), then 256 f64 (fi).
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path as P

import numpy.random

OUT = P(__file__).resolve().parents[1] / "data" / "ziggurat.bin"


def extract() -> bytes:
    so = next(P(os.path.dirname(numpy.random.__file__)).glob("_generator*.so"))
    b = so.read_bytes()
    ki_at = b.find(struct.pack("<QQQ", 0x000EF33D8025EF6A, 0, 0x000C08BE98FBC6A8))
    wi_at = b.find(struct.pack("<d", 8.68362706080130616677e-16))
    fi_at = -1
    k = 0
    while True:
        k = b.find(struct.pack("<d", 1.0), k)
        if k < 0:
            break
        nxt = struct.unpack_from("<d", b, k + 8)[0]
        if abs(nxt - 0.977101701267671596263) < 1e-15:
            fi_at = k
            break
        k += 8
    if min(ki_at, wi_at, fi_at) < 0:
        raise SystemExit(f"ziggurat tables not found in {so} (ki {ki_at}, wi {wi_at}, fi {fi_at})")
    ki = struct.unpack_from("<256Q", b, ki_at)
    wi = struct.unpack_from("<256d", b, wi_at)
    fi = struct.unpack_from("<256d", b, fi_at)
    assert ki[1] == 0 and all(0 < ki[i] < 1 << 52 for i in range(2, 256)), "ki shape"
    assert all(0 < w < 1e-14 for w in wi), "wi shape"
    assert fi[0] == 1.0 and all(fi[i] > fi[i + 1] for i in range(255)), "fi shape"
    return struct.pack("<256Q", *ki) + struct.pack("<256d", *wi) + struct.pack("<256d", *fi)


def main(argv) -> int:
    data = extract()
    if "--check" in argv:
        same = OUT.exists() and OUT.read_bytes() == data
        print("ziggurat.bin", "matches numpy" if same else "DIFFERS from numpy")
        return 0 if same else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(data)
    print(f"wrote {OUT} ({len(data)} bytes) from numpy {numpy.__version__}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
