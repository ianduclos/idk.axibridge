"""Plot-pass ordering: the 2-opt pass and sorting across the layers of one pen."""
from __future__ import annotations

import math
import random

from axibridge import plotting
from axibridge.compose import PlotOptions, Project
from axibridge.model import Layer, Path, PathDocument


def strokes(n: int, seed: int) -> list[Path]:
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        x, y, a = rng.uniform(0, 290), rng.uniform(0, 210), rng.uniform(0, 6.28)
        out.append(Path(points=[(x, y), (x + 5 * math.cos(a), y + 5 * math.sin(a))]))
    return out


def travel(doc: PathDocument) -> float:
    pos, total = (0.0, 0.0), 0.0
    for _, path in doc.iter_paths():
        total += math.dist(pos, path.points[0])
        pos = path.points[-1]
    return total


def project(**opts) -> Project:
    return Project(plot_options=PlotOptions(merge=False, **opts))


def one_layer(n=400) -> PathDocument:
    return PathDocument(layers=[Layer(id=1, paths=strokes(n, 1))], width=300, height=218)


def test_two_opt_is_on_by_default_and_shortens_the_pen_up_route():
    assert PlotOptions().two_opt
    greedy = plotting.optimize(project(two_opt=False), one_layer())
    better = plotting.optimize(project(), one_layer())
    assert travel(better) < travel(greedy) * 0.95
    assert sum(len(l.paths) for l in better.layers) == 400, "nothing lost, nothing added"


def test_two_opt_is_skipped_on_a_very_busy_layer(monkeypatch):
    monkeypatch.setattr(plotting, "TWO_OPT_MAX_PATHS", 100)
    capped = plotting.optimize(project(), one_layer())
    greedy = plotting.optimize(project(two_opt=False), one_layer())
    assert [p.points for _, p in capped.iter_paths()] == [p.points for _, p in greedy.iter_paths()]


def two_layers() -> PathDocument:
    return PathDocument(layers=[Layer(id=1, name="a", paths=strokes(150, 1)),
                                Layer(id=2, name="b", paths=strokes(150, 2))], width=300, height=218)


def test_layers_plot_bottom_to_top_unless_asked_otherwise():
    kept = plotting.optimize(project(), two_layers(), one_pen=True)
    assert [len(l.paths) for l in kept.layers] == [150, 150]
    folded = plotting.optimize(project(sort_across_layers=True), two_layers(), one_pen=True)
    assert [len(l.paths) for l in folded.layers] == [300]
    assert travel(folded) < travel(kept)


def test_layers_of_different_pens_are_never_folded_together():
    mixed = plotting.optimize(project(sort_across_layers=True), two_layers(), one_pen=False)
    assert [len(l.paths) for l in mixed.layers] == [150, 150]
