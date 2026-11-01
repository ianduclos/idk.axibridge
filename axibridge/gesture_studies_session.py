"""Gesture Studies: keep a voices study (the chorus) as a group of layers.

Ian (2026-10-17, Studies v2): "Keep creates a layer GROUP named after the
study; inside, one layer per voice, each assigned its own pen/colour. Moving
or hiding the group moves all voices; each pen plots as its own pass."

Every member is an ordinary `gesture_studies` layer: the same pinned params
(library snapshot + pins, completed ONCE so every voice resolves the very same
recipe) plus `voice` = which part it draws. Resolve stays the one path: each
layer resolves on its own and keeps only its voice's ink. One undo checkpoint
for the whole keep (groups: docs/LAYER-GROUPS.md).

Pens: each voice ink (a Flexoki 600 accent) goes to a pen of exactly that
colour in the pen library, a different pen per voice; when the library has
none, a pen named after the ink is added to it (so the next chorus reuses it).

Measuring devices: a study kept with devices on is a group too — the drawing's
layer (or one per voice) plus a named layer per nonempty device. Each reading
can be hidden, assigned a pen, deleted or plotted on its own. Every member
carries the same pinned params and full device list (`show` and
`measure_device` select its ink), so they resolve the same sheet and stay in
register. One undo step, like the chorus.

Measurements a study draws itself (2026-11-01; Ian: "for drawing+specimen
plate or the other ones that have measurements like dance+atlas, make
separate layers for the measurements … when using many measurements, make
them separate layers each"): when the sheet holds the drawing and a
measurement, or two kinds of measurement — Specimen plate, Numbered atlas,
Dance atlas, Margin chart, Ledger straight, River taxonomy, Dance triptych,
Drawing and its measure, a Sampler combination with the annotate chart —
Keep makes a group: the drawing (`measure_role: "drawing"`, every unmeasured mark; one
layer per voice for a voices study) plus one "Measure · Chart / Numbers /
Answer / Shadow / Re-chain" layer per kind present (`measure_role: <role>`,
the measurement of every voice, no `voice`). Roles come from the frozen kit's
ink meta (engine.role_of), filtered after the whole sheet is fitted, so the
members' union is exactly the unsplit sheet. A sheet of one kind of ink
(Merged shadow is all shadow, Re-chained is all drawing) keeps as before.
Role layers take pens like device layers (`measure_pen`); with devices on the
role members sit on `show: "drawing"` and the devices keep their own layers,
the stack reading under-devices, drawing, measurements, other devices.
"""
from __future__ import annotations

from typing import Any

from .compose import CanvasLayer, LayerGroup, LayerSource
from .stores import Pen, pen_library

SOURCE = "gesture_studies"


def _hex(c: str) -> str:
    return c.strip().lower()


def measure_pen(color: str, used: set[str]) -> str:
    """A device layer's pen: a library pen of exactly its colour that no
    drawing layer of this keep uses; added when there is none."""
    want = _hex(color)
    pen = next((p for p in sorted(pen_library.all(), key=lambda p: (p.name, p.id))
                if _hex(p.color) == want and p.id not in used), None)
    if pen is None:
        from .sources._gesture_studies.studies import flexoki  # noqa: PLC0415
        name = next((n for n, c in sorted(flexoki().items()) if _hex(c) == want), color)
        taken = any(_hex(p.color) == want for p in pen_library.all())
        pen = pen_library.upsert(Pen(name=f"Flexoki {name}{' (measure)' if taken else ''}", color=color))
    return pen.id


def voice_pens(voices: list[dict]) -> list[str]:
    """One distinct library pen per voice, by exact colour; missing ones are
    created ("Flexoki red", …). Returns pen ids in voice order."""
    used: set[str] = set()
    out = []
    for v in voices:
        want = _hex(v["color"])
        pen = next((p for p in sorted(pen_library.all(), key=lambda p: (p.name, p.id))
                    if _hex(p.color) == want and p.id not in used), None)
        if pen is None:
            pen = pen_library.upsert(Pen(name=f"Flexoki {v['ink']}", color=v["color"]))
        used.add(pen.id)
        out.append(pen.id)
    return out


_SELECTORS = ("voice", "show", "measure_device", "measure_role")


class GestureStudiesSessionMixin:
    def keep_gesture_study_voices(self, params: dict[str, Any]) -> tuple[LayerGroup, list[CanvasLayer]]:
        """Keep a voices study as a group with one layer per voice (one undo
        step). `params` are the bench's params (any `voice` is ignored: the
        whole chorus is kept). Measurements the study draws beside its
        drawing get their own layers too."""
        with self.render_work.mutation():          # obsolete preview readers stop first
            return self._keep_group(params, need="voices")

    def keep_gesture_study_measured(self, params: dict[str, Any]) -> tuple[LayerGroup, list[CanvasLayer]]:
        """Keep a study with measuring devices as a group: the drawing (one
        layer, or one per voice on its own pen), a layer per measurement the
        study draws itself, and a named layer per device with ink — one undo step."""
        with self.render_work.mutation():
            return self._keep_group(params, need="devices")

    def keep_gesture_study_group(self, params: dict[str, Any]) -> tuple[LayerGroup, list[CanvasLayer]]:
        """Keep any study that keeps as a group — a voices study, one with
        measuring devices on, or one that draws its own measurement beside its
        drawing (each kind on its own layer) — one undo step. A study that
        keeps as one layer is refused (keep it through the normal path)."""
        with self.render_work.mutation():
            return self._keep_group(params)

    def _keep_group(self, params: dict[str, Any], need: str | None = None) -> tuple[LayerGroup, list[CanvasLayer]]:
        from . import gencache  # noqa: PLC0415
        from .groups import validate_hierarchy  # noqa: PLC0415
        from .registry import get_source  # noqa: PLC0415
        from .sources._gesture_studies import engine as EN  # noqa: PLC0415
        from .sources._gesture_studies import studies as ST  # noqa: PLC0415
        from .sources._gesture_studies.devices import CATALOGUE  # noqa: PLC0415
        from .sources.gesture_studies import MEASURE_NAME, _engine  # noqa: PLC0415

        src = get_source(SOURCE)
        base = {k: v for k, v in params.items() if k not in _SELECTORS}
        base = self._completed(src, base)                     # pin once: every member, the same sheet
        p = src.Params(**base)
        label = p.study.label
        voices = ST.voices_of(p.study, p.run_recipe)
        roles = EN.split_roles(EN.sheet_roles(_engine(p), p.run_recipe, p.frozen_library()))
        if need == "devices" and not p.devices:
            raise ValueError("no measuring devices are on: keep the study as usual")
        if need == "voices" and not voices:
            raise ValueError(f"{label} is not a voices study; keep it as one layer")
        if not (voices or p.devices or roles):
            raise ValueError(f"{label} keeps as one layer")

        def drew(mp: dict) -> tuple[Any, list]:
            doc = gencache.generate_cached(src, mp)
            return doc, [q for layer in doc.layers for q in layer.paths]

        own = {"show": "drawing"} if p.devices else {}        # the study's own ink, not the devices'
        if roles:
            own = {**own, "measure_role": EN.DRAWING}
        wanted = ([(f"{label} · {v['ink']}", {**base, "voice": v["index"], **own}, v) for v in voices]
                  if voices else [(label, {**base, **own}, None)])
        drawn = []
        for name, mp, v in wanted:
            doc, paths = drew(mp)
            if paths:                       # an ink this drawing does not use is no layer (e.g. no tint cover)
                drawn.append((name, mp, v, doc, paths))
        roled = []
        for role in roles:
            mp = {**base, **own, "measure_role": role}
            doc, paths = drew(mp)
            if paths:
                roled.append((f"{MEASURE_NAME} · {EN.ROLE_LABELS[role]}", mp, doc, paths))
        measured, mpaths = [], []
        if p.devices:
            mparams = {**base, "show": "measure"}
            _, mpaths = drew(mparams)
            if not mpaths:
                raise ValueError(f"the measuring devices found nothing to read in {label}; turn on another one")
            for device in p.devices:
                mp = {**mparams, "measure_device": device["id"]}
                doc, paths = drew(mp)
                if paths:
                    measured.append((device, mp, doc, paths))
        if not drawn and not roled:
            raise ValueError(f"{label} drew nothing to keep")
        all_paths = [q for *_, paths in drawn for q in paths] + [q for *_, paths in roled for q in paths] + mpaths
        first = (drawn[0][1], drawn[0][3]) if drawn else (roled[0][1], roled[0][2])
        transform = self._placement_transform(SOURCE, *first, all_paths)
        pens = voice_pens([v for _, _, v, _, _ in drawn]) if voices else [None] * len(drawn)
        used = {x for x in pens if x}
        rpens = [measure_pen(doc.layers[0].color, used) for _, _, doc, _ in roled]
        mpens = [measure_pen(doc.layers[0].color, used) for _, _, doc, _ in measured]

        def member(name: str, mp: dict, pen_id: str | None, group_id: str) -> CanvasLayer:
            return CanvasLayer(name=name, group_id=group_id, pen_id=pen_id,
                               source=LayerSource(type="generator", generator=SOURCE, params=mp),
                               transform=transform.model_copy())

        with self._lock:
            candidate = self._hierarchy_candidate()
            group = LayerGroup(name=label)
            candidate.groups.append(group)
            members = [(member(name, mp, pen_id, group.id), paths)
                       for (name, mp, _v, _doc, paths), pen_id in zip(drawn, pens)]
            members += [(member(name, mp, pen_id, group.id), paths)
                        for (name, mp, _doc, paths), pen_id in zip(roled, rpens)]
            below, above = [], []
            for (device, mp, _doc, paths), pen_id in zip(measured, mpens):
                layer = member(f"{MEASURE_NAME} · {CATALOGUE[device['id']]['label']}", mp, pen_id, group.id)
                (below if device["place"] == "under" else above).append((layer, paths))
            members = [*below, *members, *above]
            candidate.layers.extend(layer for layer, _ in members)
            validate_hierarchy(candidate)
            for pen_id in [*pens, *rpens, *mpens]:
                pen = pen_library.get(pen_id) if pen_id else None
                if pen:
                    candidate.pens_used[pen.id] = pen
            self._checkpoint()
            self.project = candidate
            for layer, paths in members:
                self.source_geometry[layer.id] = paths
        return group, [layer for layer, _ in members]
