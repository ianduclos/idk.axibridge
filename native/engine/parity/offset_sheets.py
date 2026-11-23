"""rsoff contact sheets: the offset fills, reference route beside anchored.

    .venv/bin/python native/engine/parity/offset_sheets.py [--module offset_fill|offset_fill_v2]

Writes native/engine/parity/sheets-rsoff/<module>-<setting>.png: the eight
realistic shapes (offset_inputs + the stored stone call), each as three cells:
the reference route (`AXENGINE_OFFSET=geos`, bit-identical to Python), the
anchored route (the default), and both overlaid (reference red under
anchored blue: where only red shows, the anchored ring moved). Spacings
2 mm (the default), 1 mm and 0.4 mm (a pen width, up to 200 rings), plus
round joins and round_center for the settings whose numbers moved most.
"""
from __future__ import annotations

import common  # noqa: F401

import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402

import bench_offset  # noqa: E402
import offset_check  # noqa: E402

OUT = common.ENGINE / "parity" / "sheets-rsoff"
# Flexoki (kepano/flexoki, flexoki.css): paper, black, red-600, blue-600
PAPER, INK, RED, BLUE = "#FFFCF0", "#100F0F", "#AF3029", "#205EA6"

SHAPES = ["blob 100mm", "star 7pt", "blob with 3 holes", "8 separate shapes", "text outlines",
          "bed blob", "freehand > blob 100mm", "stone"]
SHEETS = {
    "offset_fill": [("spacing-2", {}), ("spacing-1", {"spacing": 1.0, "max_rings": 100}),
                    ("spacing-0.4", {"spacing": 0.4, "max_rings": 200}),
                    ("round-joins-1", {"join_style": "round", "spacing": 1.0, "max_rings": 100}),
                    ("round-center-0.5", {"round_center": 0.5})],
    "offset_fill_v2": [("spacing-2", {}), ("spacing-1", {"spacing": 1.0, "max_rings": 100}),
                       ("spacing-0.4", {"spacing": 0.4, "max_rings": 200}),
                       ("rings-round-1", {"spiral": False, "join_style": "round", "spacing": 1.0,
                                          "max_rings": 100})],
}


def draw(ax, layers, title):
    ax.set_facecolor(PAPER)
    for paths, color, lw in layers:
        segs = [p for p in paths if len(p) >= 2]
        ax.add_collection(LineCollection(segs, colors=color, linewidths=lw))
    ax.set_title(title, fontsize=7, color=INK)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#CECDC3")


def main(argv):
    mods = [argv[argv.index("--module") + 1]] if "--module" in argv else list(SHEETS)
    common.load_modules()
    ins = {lab: (p, c) for lab, p, c in bench_offset.all_inputs()}
    pick = []
    for key in SHAPES:
        lab = next(l for l in ins if l.startswith(key))
        pick.append((lab, *ins[lab]))
    OUT.mkdir(parents=True, exist_ok=True)
    for mid in mods:
        for sname, params in SHEETS[mid]:
            fig, axes = plt.subplots(4, 6, figsize=(18, 12.5), dpi=130)
            fig.patch.set_facecolor(PAPER)
            for i, (lab, paths, ctx) in enumerate(pick):
                old, t_old = offset_check.run(mid, params, paths, ctx, "geos")
                new, t_new = offset_check.run(mid, params, paths, ctx, "anchored")
                r, c = divmod(i, 2)
                a0, a1, a2 = axes[r][c * 3], axes[r][c * 3 + 1], axes[r][c * 3 + 2]
                po = [p for p, _ in old]
                pn = [p for p, _ in new]
                lw = 0.25 if params.get("spacing", 2.0) < 1 else 0.4
                draw(a0, [(po, INK, lw)], f"{lab[:26]}\nreference {t_old * 1e3:.0f} ms")
                draw(a1, [(pn, INK, lw)], f"anchored {t_new * 1e3:.0f} ms")
                draw(a2, [(po, RED, lw * 2.2), (pn, BLUE, lw)], "overlay: red ref, blue new")
                for a in (a0, a1, a2):
                    a.autoscale_view()
                    a.invert_yaxis() if not a.yaxis_inverted() else None
            fig.suptitle(f"{mid}  {sname}  {params or 'defaults'}  (left: reference route = Python; "
                         f"middle: anchored; right: overlay)", fontsize=10, color=INK)
            fig.tight_layout(rect=(0, 0, 1, 0.97))
            f = OUT / f"{mid}-{sname}.png"
            fig.savefig(f, facecolor=PAPER)
            plt.close(fig)
            print(f, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
