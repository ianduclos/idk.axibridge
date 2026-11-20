"""Render the worst differences poly-speed found (OUT/pics/*.json -> *.png).

    .venv/bin/python native/spikes/poly-speed/py/render.py OUT_DIR

Each picture: the GEOS baseline (blue, wide) and the alternative (red, thin)
overlaid, zoomed on the point of largest distance (black cross), plus an
overview of the whole neighbourhood.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main(out):
    pics = sorted((Path(out) / "pics").glob("*.json"))
    for f in pics:
        d = json.loads(f.read_text())
        cx, cy = d["center"]
        r = d["radius"]
        fig, axes = plt.subplots(1, 2, figsize=(13, 6.5))
        for ax, zoom in zip(axes, (r * 4, r)):
            for side, col, lw, lab in (("a", "#4385BE", 3.0, "GEOS baseline"), ("b", "#D14D41", 1.0, "alternative")):
                first = True
                for p in d[side]:
                    xs = [q[0] for q in p]
                    ys = [q[1] for q in p]
                    ax.plot(xs, ys, color=col, lw=lw, alpha=0.8, label=lab if first else None,
                            marker="." if len(p) < 3 else None)
                    first = False
            for side, col, lab in (("ua", "#24837B", "baseline piece with no counterpart"),
                                   ("ub", "#DA702C", "alternative piece with no counterpart")):
                first = True
                for p in d.get(side, []):
                    ax.plot([q[0] for q in p], [q[1] for q in p], color=col, lw=4, alpha=0.6,
                            label=lab if first else None, marker="o" if len(p) < 3 else None)
                    first = False
            ax.plot([cx], [cy], "kx", ms=12, mew=2)
            ax.set_xlim(cx - zoom, cx + zoom)
            ax.set_ylim(cy + zoom, cy - zoom)  # machine frame: y down
            ax.set_aspect("equal")
            ax.set_title(f"window +-{zoom:.2f} mm around ({cx:.2f}, {cy:.2f})", fontsize=9)
            ax.legend(loc="upper right", fontsize=8)
        fig.suptitle(d["title"], fontsize=10)
        fig.tight_layout()
        fig.savefig(f.with_suffix(".png"), dpi=110)
        plt.close(fig)
        print(f.with_suffix(".png"))


if __name__ == "__main__":
    main(sys.argv[1])
