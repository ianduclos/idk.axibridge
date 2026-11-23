//! The Pen's own handling around the Craft pen, Ian's decisions of 2026-11-23 (`docs/design/2026-11-23-native-ui-ideas.md`,
//! Q1 to Q6). The Craft pen and its anchor overlay are pinned and follow Photoshop; these are built over them, as the
//! close ring is ([`super::PenHost`]):
//!
//! - **A click on a point selects it** (Q1). With no key held and no path being drawn, a press on an inner point of the
//!   selected pen layer selects that point (⇧ adds it to the selection or takes it out) instead of removing it, as
//!   Craft's Auto Add/Delete would; Delete or Backspace then removes the selected points. A click on a line still adds
//!   a point, and a click on an open end still continues the line. While a path is being drawn, a plain click on one
//!   of its inner points removes nothing either.
//! - **Double click flips a point between corner and smooth** (Q6 C), as the web pen's `flipCornerSmooth`: a corner
//!   gets the curvature rule's arms (tangent along next − previous, a third of each side's chord; an open end one arm
//!   along its chord), a smooth point becomes a corner with its arms kept, so the drawn shape does not change. One undo
//!   step. ⌥-click and ⌥-drag (Craft's Convert Point) still work.
//! - **⌃ drags one arm alone** (Ian's suggestion beside ⌥, which already does it through Craft): ⌃ or ⌘⌃ on a shown arm
//!   of the layer, or of the last point while drawing, moves that arm alone and makes the point a corner. On macOS a
//!   ⌃-click is a secondary click; the press is taken as the arm's when it lands on an arm, so no menu opens there.
//! - **⇧ snaps to 15°** (Q3), where Craft snaps to 45°: a new point on 15° rays from the last one, a pulled arm on 15°
//!   rays from its point, and the rubber band with them.
//! - **The rubber band** (Q4): a dashed line from the last point to where a click would put the next one, to the first
//!   point while a press would close the path; hidden where a press edits the path instead.

use super::{DRAFT_KEY, LAYER_KEY, line_look};
use crate::Scene;
use crate::server::Change;
use craft::draw::ui::pen::{BezierHit, BezierOverlay, EditPath, EditSubpath, HandleSide, HandlesShown, KnotRef, PathSelection};
use craft::ui::canvas::{ToolContext, ToolPointer};
use craft::ui::primitives::{Dashes, Draw, StrokeWidth};
use craft_behavior::CanvasView;
use craft_behavior::kurbo::{Point, Vec2};
use egui::Pos2;

/// The angle ⇧ snaps the pen to (the web pen's and the knife's step).
pub(crate) const SNAP_DEG: f64 = 15.0;

/// `to` turned about `from` onto the nearest ray of [`SNAP_DEG`] steps, at the same distance.
pub(crate) fn turn_to_15(from: Point, to: Point) -> Point {
    let d = to - from;
    let r = d.hypot();
    if r < 1e-12 {
        return to;
    }
    let step = SNAP_DEG.to_radians();
    let a = (d.y.atan2(d.x) / step).round() * step;
    from + Vec2::new(r * a.cos(), r * a.sin())
}

/// An arm ⌃ can grab: a shown arm of a path in the overlay (the layer's, or the draft's while ⌘ shows it there), or
/// one of the draft's last point while the Craft pen draws it.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum ArmAt {
    Path(u64, KnotRef, HandleSide),
    Draft(HandleSide),
}

/// What lies under the pointer before the overlay and the pen see a press, for the pass to route it.
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct Under {
    /// ⌃ is held over an arm: the press is the arm's alone.
    pub arm: Option<ArmAt>,
    /// No key held, no path being drawn, over an inner point of the layer: a click selects it.
    pub anchor: Option<KnotRef>,
    /// No key held, drawing, over an inner point of the draft: a click removes nothing.
    pub draft_inner: bool,
}

/// The press the pen's host holds across passes.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub(crate) enum Hold {
    #[default]
    None,
    /// The Craft pen has it; a ⇧ drag turns about `pivot`, the point whose arm is pulled.
    Craft { pivot: Option<Point> },
    /// Taken here and finished on the press (a point selected or flipped, an inner draft point left alone).
    Swallowed,
    /// ⌃ on an arm ([`ArmRun`]).
    Arm,
}

/// What the host's input asked for this pass; the pass applies it once the tools have run.
#[derive(Debug, Default)]
pub(crate) struct HandOut {
    /// A point of the layer clicked: select it (⇧: add or take it out), and the click's count (2 in a double click).
    pub select: Option<(KnotRef, bool, u32)>,
    /// A point of the layer double-clicked: flip it between corner and smooth (base subpath indices).
    pub flip: Option<KnotRef>,
    /// The draft a click just started by continuing an end is thrown away (its end was double-clicked).
    pub discard: bool,
    /// ⌃ on an arm, in order.
    pub arm: Vec<ArmStep>,
    /// A plain click landed on an inner point of the draft.
    pub draft_inner: bool,
}

#[derive(Clone, Copy, Debug)]
pub(crate) enum ArmStep {
    Press(ArmAt, Pos2),
    Move(Pos2, bool),
    Release(Pos2, bool),
    Cancel,
}

/// A ⌃ arm drag: what it grabbed, the paths or draft as they were at the press, and whether it moved past the slop.
#[derive(Clone, Debug)]
pub(crate) struct ArmRun {
    at: ArmAt,
    origin: Pos2,
    began: bool,
    paths: Vec<EditPath>,
    draft: Option<EditSubpath>,
}

fn interior(sub: &EditSubpath, k: usize) -> bool {
    sub.closed || (k != 0 && k + 1 != sub.knots.len())
}

/// The point flipped between corner and smooth, as the web pen's `flipCornerSmooth`.
pub(crate) fn flip_join(sub: &mut EditSubpath, k: usize) -> bool {
    let n = sub.knots.len();
    if n < 2 || k >= n {
        return false;
    }
    if sub.knots[k].smooth {
        // The arms stay: the drawn shape does not change.
        sub.knots[k].smooth = false;
        return true;
    }
    let a = sub.knots[k].anchor;
    let prev = if k > 0 { Some(sub.knots[k - 1].anchor) } else if sub.closed { Some(sub.knots[n - 1].anchor) } else { None };
    let next = if k + 1 < n { Some(sub.knots[k + 1].anchor) } else if sub.closed { Some(sub.knots[0].anchor) } else { None };
    let (in_ctrl, out_ctrl) = match (prev, next) {
        (Some(p), Some(q)) => {
            let t = q - p;
            let len = t.hypot();
            if len < 1e-9 {
                return false;
            }
            let t = t / len;
            (a - t * (a.distance(p) / 3.0), a + t * (a.distance(q) / 3.0))
        }
        (None, Some(q)) => (a, a + (q - a) / 3.0),
        (Some(p), None) => (a + (p - a) / 3.0, a),
        (None, None) => return false,
    };
    let knot = &mut sub.knots[k];
    knot.in_ctrl = in_ctrl;
    knot.out_ctrl = out_ctrl;
    knot.smooth = true;
    true
}

/// `side`'s arm of `sub`'s knot `k` put at `to` alone; the point becomes a corner.
fn set_arm(sub: &mut EditSubpath, k: usize, side: HandleSide, to: Point) {
    if let Some(knot) = sub.knots.get_mut(k) {
        if side == HandleSide::In {
            knot.in_ctrl = to;
        } else {
            knot.out_ctrl = to;
        }
        knot.smooth = false;
    }
}

impl Scene {
    /// What lies under `pointer` for this pass's press: `paths` are the overlay's (the layer, and the draft while ⌘
    /// shows it there).
    pub(crate) fn pen_under(&self, paths: &[EditPath], pointer: Option<Pos2>, mods: craft::keymap::Mods, drawing: bool) -> Under {
        let (Some(p), Some(view)) = (pointer, self.edit.shown) else { return Under::default() };
        let reach = self.pen.reach;
        let hit = BezierOverlay::hit_test(paths, &self.pen.selection, HandlesShown::Selected, &view, p, reach);
        let draft = self.pen.draft.as_ref().filter(|d| !d.knots.is_empty());
        let mut under = Under::default();
        if mods.ctrl {
            if drawing
                && !mods.cmd
                && let Some(last) = draft.and_then(|d| d.knots.last())
            {
                under.arm = [HandleSide::Out, HandleSide::In]
                    .into_iter()
                    .find(|&side| !last.retracted(side) && view.to_screen(last.handle(side)).distance(p) <= reach)
                    .map(ArmAt::Draft);
            }
            if under.arm.is_none()
                && let Some(BezierHit::Handle { path, knot, side, .. }) = hit
            {
                under.arm = Some(ArmAt::Path(path, knot, side));
            }
        }
        let plain = !mods.cmd && !mods.alt && !mods.ctrl;
        if !drawing
            && plain
            && let Some(BezierHit::Anchor { path, knot, .. }) = hit
            && path == LAYER_KEY
            && paths.iter().find(|q| q.key == LAYER_KEY).and_then(|q| q.subpaths.get(knot.subpath)).is_some_and(|s| interior(s, knot.knot))
        {
            under.anchor = Some(knot);
        }
        if drawing
            && plain
            && !mods.shift
            && let Some(d) = draft
        {
            let n = d.knots.len();
            under.draft_inner = (1..n.saturating_sub(1)).any(|k| view.to_screen(d.knots[k].anchor).distance(p) <= reach);
        }
        under
    }

    /// The selection a click on a point of the layer makes (⇧ adds the point or takes it out).
    pub(crate) fn select_point(&mut self, knot: KnotRef, extend: bool) {
        let mut anchors = if extend && self.pen.selection.path == Some(LAYER_KEY) { self.pen.selection.anchors.clone() } else { Vec::new() };
        if extend && let Some(at) = anchors.iter().position(|k| *k == knot) {
            anchors.remove(at);
        } else if !anchors.contains(&knot) {
            anchors.push(knot);
        }
        let n = anchors.len();
        self.pen.selection = PathSelection::new(Some(LAYER_KEY), anchors, None);
        self.status = match n {
            0 => "no point selected".to_owned(),
            1 => "point selected: Delete removes it, Cmd-drag moves it, double click makes it corner or smooth".to_owned(),
            n => format!("{n} points selected: Delete removes them, Cmd-drag moves them"),
        };
    }

    /// A double click on a point of the layer: corner or smooth, one undo step.
    pub(crate) fn flip_point(&mut self, knot: KnotRef) {
        let mut subs = self.pen.base.clone();
        let Some(sub) = subs.get_mut(knot.subpath) else { return };
        let was_smooth = sub.knots.get(knot.knot).is_some_and(|k| k.smooth);
        if !flip_join(sub, knot.knot) {
            return;
        }
        let paths = vec![EditPath::new(LAYER_KEY, subs).copies(false)];
        self.pen.paths = paths.clone();
        self.pen.selection = PathSelection::new(Some(LAYER_KEY), vec![knot], None);
        self.send_layer_edit(&paths, true);
        self.pen.flips += 1;
        self.status = if was_smooth { "corner point".to_owned() } else { "smooth point".to_owned() };
    }

    /// One step of a ⌃ arm drag. The layer's arm is a coalesced run of edits, one undo step, as the overlay's drags
    /// are; the draft's goes back to the pen.
    pub(crate) fn arm_step(&mut self, step: ArmStep) {
        let Some(view) = self.edit.shown else { return };
        match step {
            ArmStep::Press(at, origin) => {
                let draft = self.pen.draft.clone();
                // The overlay's paths as the press found them: the layer, and the draft while ⌘ shows it there.
                let mut paths = self.pen.paths.clone();
                if let (ArmAt::Path(DRAFT_KEY, ..), Some(d)) = (at, &draft) {
                    paths.push(EditPath::new(DRAFT_KEY, vec![d.clone()]).copies(false));
                }
                self.pen.arm = Some(ArmRun { at, origin, began: false, paths, draft });
            }
            ArmStep::Move(pos, shift) | ArmStep::Release(pos, shift) => {
                let release = matches!(step, ArmStep::Release(..));
                let Some(mut run) = self.pen.arm.take() else { return };
                if !run.began && run.origin.distance(pos) > self.pen.reach.min(4.0) {
                    run.began = true;
                    if !matches!(run.at, ArmAt::Draft(_) | ArmAt::Path(DRAFT_KEY, ..)) {
                        self.pen.overlay_live = true;
                        self.pen.token += 1;
                        self.pen.sent = false;
                    }
                }
                if run.began {
                    self.arm_to(&run, view.to_doc(pos), shift);
                }
                if release {
                    if run.began && !matches!(run.at, ArmAt::Draft(_) | ArmAt::Path(DRAFT_KEY, ..)) {
                        self.pen.overlay_live = false;
                    }
                    self.pen.arms += u32::from(run.began);
                } else {
                    self.pen.arm = Some(run);
                }
            }
            ArmStep::Cancel => {
                let Some(run) = self.pen.arm.take() else { return };
                match run.at {
                    ArmAt::Draft(_) | ArmAt::Path(DRAFT_KEY, ..) => {
                        if let Some(d) = &run.draft {
                            let _ = self.pen.tool.replace(d);
                        }
                    }
                    ArmAt::Path(..) => {
                        self.pen.overlay_live = false;
                        self.pen.outbox = None;
                        if std::mem::take(&mut self.pen.sent) {
                            self.worker.change(Change::Undo);
                        }
                        self.pen.paths = run.paths.clone();
                    }
                }
            }
        }
    }

    /// The arm of `run` put at `to` (⇧ on 15° rays from its point).
    fn arm_to(&mut self, run: &ArmRun, to: Point, shift: bool) {
        let turn = |anchor: Point| if shift { turn_to_15(anchor, to) } else { to };
        match run.at {
            ArmAt::Draft(side) => {
                let Some(mut d) = run.draft.clone() else { return };
                let Some(k) = d.knots.len().checked_sub(1) else { return };
                let to = turn(d.knots[k].anchor);
                set_arm(&mut d, k, side, to);
                let _ = self.pen.tool.replace(&d);
            }
            ArmAt::Path(key, knot, side) => {
                let mut paths = run.paths.clone();
                let Some(sub) = paths.iter_mut().find(|p| p.key == key).and_then(|p| p.subpaths.get_mut(knot.subpath)) else { return };
                let Some(anchor) = sub.knots.get(knot.knot).map(|k| k.anchor) else { return };
                set_arm(sub, knot.knot, side, turn(anchor));
                if key == DRAFT_KEY {
                    if let Some(d) = paths.iter().find(|p| p.key == DRAFT_KEY).and_then(|p| p.subpaths.first()) {
                        let _ = self.pen.tool.replace(d);
                    }
                    return;
                }
                self.pen.paths = paths.iter().filter(|p| p.key == LAYER_KEY).cloned().collect();
                self.send_layer_edit(&paths, false);
            }
        }
    }

    /// Applies what the host's input asked for, after the tools ran.
    pub(crate) fn take_hand(&mut self, out: HandOut) {
        for step in out.arm {
            self.arm_step(step);
        }
        if let Some((knot, extend, _)) = out.select {
            self.select_point(knot, extend);
        }
        if out.draft_inner {
            self.status = "Cmd-drag a point of the path to move it; Backspace takes back the last one".to_owned();
        }
        if out.discard {
            let _ = self.pen.tool.discard();
        }
    }
}

/// The host's side: the rubber band (Q4).
pub(crate) struct Band<'a> {
    pub draft: Option<&'a EditSubpath>,
    pub bezier: bool,
    pub holding: bool,
    pub close: Option<Pos2>,
    pub ring: f32,
}

impl Band<'_> {
    pub(crate) fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        let (Some(space), Some(style), Some(pointer)) = (cx.space(), cx.style(), cx.pointer) else { return };
        let Some(d) = self.draft.filter(|d| !d.knots.is_empty()) else { return };
        if !self.bezier || self.holding || cx.mods.cmd {
            return;
        }
        let view = &space.view;
        let last = d.knots[d.knots.len() - 1].anchor;
        let end = match self.close.filter(|c| c.distance(pointer.pos) <= self.ring) {
            Some(first) => view.to_doc(first),
            None => {
                // Where a press edits the draft (Auto Add on a segment, the last point's own arms), Craft marks that
                // edit and no band runs.
                if !cx.mods.shift && hits_draft(d, view, pointer.pos, cx.slop) {
                    return;
                }
                let to = view.to_doc(pointer.pos);
                if cx.mods.shift { turn_to_15(last, to) } else { to }
            }
        };
        let look = line_look(style);
        draw.dashed(&[view.to_screen(last), view.to_screen(end)], Dashes::new(look.dash, look.gap), StrokeWidth::Thin, look.line);
    }
}

/// Whether `at` is on the draft's line or one of its points, or on the last point's arms.
fn hits_draft(d: &EditSubpath, view: &CanvasView, at: Pos2, reach: f32) -> bool {
    let path = [EditPath::new(DRAFT_KEY, vec![d.clone()])];
    let last = KnotRef::new(0, d.knots.len() - 1);
    let selection = PathSelection::new(Some(DRAFT_KEY), vec![last], None);
    BezierOverlay::hit_test(&path, &selection, HandlesShown::Selected, view, at, reach).is_some()
}

/// The host's side of a press: the pointer the Craft pen gets for a ⇧ press (on a 15° ray from the last point, ⇧ let
/// go so Craft's 45° stays out), or `None` for a press it should get as it is.
pub(crate) fn shifted_press(draft: Option<&EditSubpath>, pointer: &ToolPointer, view: &CanvasView, reach: f32) -> Option<ToolPointer> {
    if !pointer.mods.shift || pointer.mods.cmd {
        return None;
    }
    let mut at = *pointer;
    at.mods.shift = false;
    let Some(d) = draft.filter(|d| !d.knots.is_empty()) else { return Some(at) };
    let n = d.knots.len();
    let last = d.knots[n - 1];
    let near = |p: Point| view.to_screen(p).distance(pointer.pos) <= reach;
    // Craft snaps only a new point: a press on the first point closes, on the last retracts, ⌥ on its arm grabs it.
    let on_arm = pointer.mods.alt && [HandleSide::In, HandleSide::Out].into_iter().any(|s| !last.retracted(s) && near(last.handle(s)));
    if (n >= 2 && near(d.knots[0].anchor)) || near(last.anchor) || on_arm {
        return Some(at);
    }
    at.pos = view.to_screen(turn_to_15(last.anchor, view.to_doc(pointer.pos)));
    Some(at)
}

/// A drag sample for the Craft pen: ⇧ on a 15° ray about `pivot` (⇧ let go), ⌃ as ⌥ (Craft's own "this arm alone").
pub(crate) fn shaped_drag(pointer: &ToolPointer, pivot: Option<Point>, view: &CanvasView, space_held: bool) -> ToolPointer {
    let mut at = *pointer;
    if at.mods.ctrl {
        at.mods.alt = true;
        at.mods.ctrl = false;
    }
    if at.mods.shift && !at.mods.cmd && !space_held && let Some(pivot) = pivot {
        at.pos = view.to_screen(turn_to_15(pivot, view.to_doc(pointer.pos)));
        at.mods.shift = false;
    }
    at
}

#[cfg(test)]
mod tests {
    use super::*;
    use craft::draw::ui::pen::Knot;

    #[test]
    fn shift_turns_onto_fifteen_degree_rays() {
        let from = Point::new(10.0, 10.0);
        let to = turn_to_15(from, Point::new(20.0, 12.0));
        let a = (to.y - from.y).atan2(to.x - from.x).to_degrees();
        assert!((a - 15.0).abs() < 1e-9 || a.abs() < 1e-9, "{a}");
        assert!((to.distance(from) - Point::new(20.0, 12.0).distance(from)).abs() < 1e-9);
        let to = turn_to_15(from, Point::new(20.0, 14.0));
        assert!(((to.y - from.y).atan2(to.x - from.x).to_degrees() - 15.0).abs() < 1e-9);
    }

    #[test]
    fn a_corner_gets_curvature_arms_and_a_smooth_point_keeps_its_arms() {
        let p = |x, y| Point::new(x, y);
        let mut s = EditSubpath::new(vec![Knot::corner(p(0.0, 0.0)), Knot::corner(p(30.0, 0.0)), Knot::corner(p(30.0, 40.0))], false);
        assert!(flip_join(&mut s, 1));
        let k = s.knots[1];
        assert!(k.smooth);
        // Tangent along next - previous (30, 40) / 50; a third of each chord (30 and 40).
        let t = Vec2::new(0.6, 0.8);
        assert!((k.in_ctrl - (p(30.0, 0.0) - t * 10.0)).hypot() < 1e-9);
        assert!((k.out_ctrl - (p(30.0, 0.0) + t * (40.0 / 3.0))).hypot() < 1e-9);
        // Back to a corner: the arms stay.
        assert!(flip_join(&mut s, 1));
        assert!(!s.knots[1].smooth && s.knots[1].in_ctrl == k.in_ctrl && s.knots[1].out_ctrl == k.out_ctrl);
        // An open end gets one arm along its chord.
        assert!(flip_join(&mut s, 0));
        assert!(s.knots[0].retracted(HandleSide::In) && (s.knots[0].out_ctrl - p(10.0, 0.0)).hypot() < 1e-9);
    }
}
