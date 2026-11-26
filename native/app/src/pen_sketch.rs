//! The Pen's Sketch mode ("sketch, then fit", the web pen's `pen_sketch.js`): a freehand drag is sampled on the bed
//! and, on release, fitted by the engine's fitter (`axibridge_engine::curvefit::fit_bezier`, the port of
//! `axibridge/curvefit.py`) into an ordinary editable pen subpath, stored exactly as a drawn path is
//! ([`Scene::commit_subpath`]: appended, a new pen layer, or with Subtract on a bite). The Detail slider in the tool
//! strip refits the most recent sketch in place, live; every refit of one sketch carries the sketch's own coalesce
//! token, so the whole run of refits is one undo step (the sketch itself is the step before it). The raw samples live
//! here only, never in the project.
//!
//! The refit ends when anything else changed that subpath (an anchor edit, an undo, an agent), when another layer is
//! selected, at the next sketch, or when the mode or the tool changes. A child module of `pen.rs`, so it shares the
//! pen's private state without widening it.

use super::*;
use axibridge_engine::curvefit::{self, Anchor};
use craft::draw::ui::pen::BezierTool;
use std::collections::HashSet;

/// A sample closer than this to the last kept one is dropped (mm).
const MIN_STEP_MM: f64 = 0.2;
/// A shorter drag (a click, a wobble) stores nothing (mm).
const MIN_LENGTH_MM: f64 = 1.0;
/// Ends this close make a closed stroke...
const CLOSE_MM: f64 = 2.0;
/// ...once the stroke is long enough to be a loop at all.
const CLOSE_MIN_MM: f64 = 8.0;
/// What the fitter takes at most (the web's `/api/geometry/fit` limit); a longer stroke is evenly thinned.
const MAX_POINTS: usize = 20_000;

/// The freehand capture: one drag of bed points.
#[derive(Default)]
pub struct SketchTool {
    points: Vec<Point>,
    length: f64,
    /// A released stroke for the pass: its samples and its length.
    done: Option<(Vec<Point>, f64)>,
    escaped: bool,
    flip_subtract: bool,
    /// The document's bed (mm) the samples are kept on; `None` = the default bed.
    bed: Option<(f64, f64)>,
}

/// The most recent sketch while it can still be refitted.
struct LastFit {
    layer: String,
    subpath: usize,
    points: Vec<(f64, f64)>,
    closed: bool,
    token: String,
    /// The subpath as this window last wrote it, on the bed (anchor, in and out control points), to tell an edit from
    /// elsewhere from our own.
    written: Vec<[f64; 6]>,
    /// The Detail it was last fitted at.
    detail: f64,
}

/// Sketch mode's state, kept in the Pen's modes (`pen_modes.rs`).
pub struct Sketch {
    pub on: bool,
    /// 0 (fewest anchors, 2 mm) to 1 (closest, 0.05 mm); the web's default is 0.5.
    pub detail: f64,
    pub tool: SketchTool,
    last: Option<LastFit>,
    /// A sketch that made a new pen layer, waiting for that layer's id: the layer ids before it and the fit's inputs.
    adopting: Option<(HashSet<String>, Vec<(f64, f64)>, bool, f64)>,
    serial: u64,
    /// Stored sketches and refits sent, for `ui.inspect`.
    pub sketches: u32,
    pub refits: u32,
    /// The anchors of the last fit, for `ui.inspect`.
    pub anchors: usize,
}

impl Default for Sketch {
    fn default() -> Self {
        Sketch { on: false, detail: 0.5, tool: SketchTool::default(), last: None, adopting: None, serial: 0, sketches: 0, refits: 0, anchors: 0 }
    }
}

impl Sketch {
    /// For `ui.inspect`: the mode, Detail, counts, and whether the last sketch is still refittable.
    pub fn report(&self) -> Value {
        json!({"on": self.on, "detail": self.detail, "sketches": self.sketches, "refits": self.refits, "anchors": self.anchors,
               "refittable": self.last.as_ref().map(|l| json!({"layer": l.layer, "subpath": l.subpath, "token": l.token})),
               "drawing": self.tool.points.len()})
    }

    /// Leaving the Pen ends the refit of the last sketch.
    pub fn end_refit(&mut self) {
        self.last = None;
        self.adopting = None;
        self.tool = SketchTool::default();
    }

    fn token(&mut self) -> String {
        self.serial += 1;
        format!("pen-sketch-{}-{}", std::process::id(), self.serial)
    }
}

/// At most [`MAX_POINTS`] samples, evenly thinned, the last always kept (`capped`).
fn capped(points: &[Point]) -> Vec<(f64, f64)> {
    let all: Vec<(f64, f64)> = points.iter().map(|p| (p.x, p.y)).collect();
    if all.len() <= MAX_POINTS {
        return all;
    }
    let k = all.len().div_ceil(MAX_POINTS - 1);
    let mut out: Vec<(f64, f64)> = all.iter().step_by(k).copied().collect();
    if out.last() != all.last() {
        out.push(*all.last().unwrap_or(&(0.0, 0.0)));
    }
    out
}

/// The fitted anchors as a pen subpath in a layer's frame (`inverse`: the inverse of its placement): positions mapped,
/// handles by the linear part, the fitter's joins kept, `kind` "bezier".
fn fit_json(anchors: &[Anchor], closed: bool, inverse: &Affine) -> Value {
    let c = inverse.as_coeffs();
    let linear = |(dx, dy): (f64, f64)| json!([c[0] * dx + c[2] * dy, c[1] * dx + c[3] * dy]);
    let list: Vec<Value> = anchors
        .iter()
        .map(|a| {
            let p = *inverse * Point::new(a.x, a.y);
            json!({"x": p.x, "y": p.y, "in_handle": a.in_handle.map_or(Value::Null, linear),
                   "out_handle": a.out_handle.map_or(Value::Null, linear), "join": a.join})
        })
        .collect();
    json!({"anchors": list, "closed": closed, "kind": "bezier"})
}

/// A subpath's knots on the bed as numbers to compare.
fn signature(s: &EditSubpath) -> Vec<[f64; 6]> {
    s.knots.iter().map(|k| [k.anchor.x, k.anchor.y, k.in_ctrl.x, k.in_ctrl.y, k.out_ctrl.x, k.out_ctrl.y]).collect()
}

fn same(a: &[[f64; 6]], b: &[[f64; 6]]) -> bool {
    a.len() == b.len() && a.iter().zip(b).all(|(p, q)| p.iter().zip(q).all(|(x, y)| (x - y).abs() < 1e-6))
}

impl Scene {
    /// The Pen's mode segment picked Sketch (or left it). Entering Sketch with a path being drawn stores that path
    /// first, as a tool switch does (pen v2 ruling 14).
    pub fn set_sketch(&mut self, on: bool) {
        if on == self.modes.sketch.on {
            return;
        }
        if on && let Some(draft) = self.pen.draft.take() {
            if draft.knots.len() >= 2 {
                self.store_draft(draft);
            }
            self.pen.resumed = None;
            let _ = self.pen.tool.draft(None);
        }
        self.modes.sketch.on = on;
        self.modes.sketch.last = None;
        self.modes.sketch.adopting = None;
        self.modes.sketch.tool = SketchTool::default();
        if on {
            self.status = "pen: sketch (drag freehand; it is fitted on release, Detail refits it)".into();
        }
    }

    /// A released sketch: fitted at the current Detail and stored as one pen subpath (one undo step).
    fn store_sketch(&mut self, points: Vec<Point>, length: f64) {
        if points.len() < 2 || length < MIN_LENGTH_MM {
            return;
        }
        let pts = capped(&points);
        let (f, l) = (pts[0], pts[pts.len() - 1]);
        let closed = length >= CLOSE_MIN_MM && (l.0 - f.0).hypot(l.1 - f.1) <= CLOSE_MM;
        if self.subtract && !closed {
            self.status = "sketch: only a closed stroke can be subtracted, end it where it began".into();
            return;
        }
        let detail = self.modes.sketch.detail;
        let anchors = match curvefit::fit_bezier(&pts, closed, detail) {
            Ok(a) => a,
            Err(e) => {
                self.status = format!("sketch: {e}");
                return;
            }
        };
        let bed = subpath_of(&fit_json(&anchors, closed, &Affine::IDENTITY), &Affine::IDENTITY);
        let ids: HashSet<String> = self.layers.iter().map(|l| l.id.clone()).collect();
        let Some(done) = self.commit_subpath(&bed, &|inverse| fit_json(&anchors, closed, inverse)) else { return };
        self.modes.sketch.last = None;
        self.modes.sketch.adopting = None;
        match done {
            Committed::Appended(layer, subpath) => {
                let token = self.modes.sketch.token();
                self.modes.sketch.last = Some(LastFit { layer, subpath, points: pts, closed, token, written: signature(&bed), detail });
            }
            Committed::NewLayer => self.modes.sketch.adopting = Some((ids, pts, closed, detail)),
            // A bite or a union is a shape op, not a subpath: not refittable (as on the web).
            Committed::ShapeOp(_) => {}
        }
        self.modes.sketch.sketches += 1;
        self.modes.sketch.anchors = anchors.len();
        self.status = format!("sketch fitted: {} anchors{}", anchors.len(), if closed { ", closed" } else { "" });
        self.pen.stored += 1;
        self.pen.landing = Some(bed);
    }

    /// Each pass in Sketch mode: adopt a new layer's id, end a refit something else overtook, refit at a new Detail.
    fn sketch_tick(&mut self) {
        let lead = self.selected.last().and_then(|&i| self.layers.get(i)).cloned();
        if let Some((before, ..)) = &self.modes.sketch.adopting
            && let Some(layer) = lead.as_ref().filter(|l| !before.contains(&l.id) && is_module(l, "pen"))
        {
            let (_, points, closed, detail) = self.modes.sketch.adopting.take().unwrap_or_else(|| unreachable!());
            let m = self.world_of(layer.group_id.as_deref()) * placement(&layer.transform);
            let sub = layer.source.params.as_ref().and_then(|p| p.get("subpaths")).and_then(Value::as_array).and_then(|s| s.first()).cloned();
            if let Some(sub) = sub {
                let token = self.modes.sketch.token();
                let written = signature(&subpath_of(&sub, &m));
                self.modes.sketch.last = Some(LastFit { layer: layer.id.clone(), subpath: 0, points, closed, token, written, detail });
            }
        }
        // Our own change still on its way: the layer shows the line before it.
        if self.pen.outbox.is_some() || self.worker.pending() > 0 {
            return;
        }
        let Some(last) = &self.modes.sketch.last else { return };
        let Some(layer) = lead.filter(|l| l.id == last.layer && is_module(l, "pen")) else {
            self.modes.sketch.last = None;
            return;
        };
        let m = self.world_of(layer.group_id.as_deref()) * placement(&layer.transform);
        let subs = layer.source.params.as_ref().and_then(|p| p.get("subpaths")).and_then(Value::as_array).cloned().unwrap_or_default();
        let now = subs.get(last.subpath).map(|s| signature(&subpath_of(s, &m)));
        if !now.is_some_and(|n| same(&n, &last.written)) || m.determinant().abs() <= 1e-9 {
            // Edited elsewhere (an anchor drag, an undo, an agent): the refit ends rather than overwrite it.
            self.modes.sketch.last = None;
            return;
        }
        let detail = self.modes.sketch.detail;
        if (detail - last.detail).abs() < 1e-12 {
            return;
        }
        let anchors = match curvefit::fit_bezier(&last.points, last.closed, detail) {
            Ok(a) => a,
            Err(e) => {
                self.status = format!("sketch: {e}");
                self.modes.sketch.last = None;
                return;
            }
        };
        let closed = last.closed;
        let (id, at, token) = (last.layer.clone(), last.subpath, last.token.clone());
        let mut list = subs;
        let like = list[at].as_object().cloned().unwrap_or_default();
        let mut fitted = fit_json(&anchors, closed, &m.inverse());
        if let Some(obj) = fitted.as_object_mut() {
            for (k, v) in like {
                obj.entry(k).or_insert(v);
            }
        }
        list[at] = fitted;
        let mut params = layer.source.params.clone().unwrap_or_default();
        params.insert("subpaths".into(), Value::Array(list));
        let bed = subpath_of(&fit_json(&anchors, closed, &Affine::IDENTITY), &Affine::IDENTITY);
        if let Some(last) = self.modes.sketch.last.as_mut() {
            last.written = signature(&bed);
            last.detail = detail;
        }
        // One at a time, the newest waiting (`pen_flush`), every refit under the sketch's token: one undo step.
        self.pen.outbox = Some((id, params, token));
        self.modes.sketch.refits += 1;
        self.modes.sketch.anchors = anchors.len();
        self.status = format!("sketch refitted at Detail {detail:.2}: {} anchors", anchors.len());
    }
}

impl CanvasTool for SketchTool {
    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        let Some(space) = cx.space() else { return ToolAction::Ignored };
        let p = clamp_bed(space.view.to_doc(pointer.pos), self.bed);
        self.points = vec![p];
        self.length = 0.0;
        ToolAction::Claimed
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let Some(space) = cx.space() else { return };
        let Some(&last) = self.points.last() else { return };
        let p = clamp_bed(space.view.to_doc(pointer.pos), self.bed);
        let d = p.distance(last);
        if d < MIN_STEP_MM {
            return;
        }
        self.points.push(p);
        self.length += d;
    }

    fn release(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.drag(pointer, cx);
        let points = std::mem::take(&mut self.points);
        self.done = Some((points, self.length));
    }

    fn cancel(&mut self, reason: CancelReason, _: &mut ToolContext<'_>) {
        self.points.clear();
        if matches!(reason, CancelReason::Escape) {
            self.escaped = true;
        }
    }

    fn claims(&self) -> craft::ui::canvas::ToolClaims {
        craft::ui::canvas::ToolClaims::NONE.keys(&SHAPE_KEYS)
    }

    fn key(&mut self, key: &craft::ui::canvas::ToolKey, _: &mut ToolContext<'_>) -> bool {
        match key {
            craft::ui::canvas::ToolKey::Cancel => {
                self.escaped = true;
                true
            }
            craft::ui::canvas::ToolKey::Kept(chord) if *chord == SHAPE_KEYS[0] => {
                self.flip_subtract = true;
                true
            }
            _ => false,
        }
    }

    fn takes(&self, button: PointerButton, mods: craft::keymap::Mods) -> bool {
        button == PointerButton::Primary && !mods.cmd
    }

    fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        let (Some(space), Some(style)) = (cx.space(), cx.style()) else { return };
        if self.points.len() < 2 {
            return;
        }
        let look = line_look(style);
        let points: Vec<Pos2> = self.points.iter().map(|p| space.view.to_screen(*p)).collect();
        draw.stroke(&PaintShape::Path(points), StrokeWidth::Thin, look.line);
    }

    fn cursor(&self, _: &ToolContext<'_>) -> Cursor {
        Cursor::System(CursorIcon::Crosshair)
    }

    fn command_form(&self) -> ToolPath {
        ToolPath::Freehand("drag freehand; on release the stroke is fitted into an editable pen path, and Detail refits it")
    }
}

/// The Pen's pass in Sketch mode: the selected pen layer's anchors (drawn; ⌘ edits them, Direct Selection), the
/// freehand capture, and what a released sketch or a new Detail stores.
pub fn sketch_pass(ui: &mut Ui, rect: egui::Rect, scene: &mut Scene, pass: Option<&ToolPass>) {
    scene.refresh_pen_paths();
    let mods = craft::keymap::Mods::from_egui(&ui.input(|i| i.modifiers), craft::keymap::Platform::current());
    let tool = if mods.cmd { BezierTool::Direct } else { BezierTool::Anchors };
    let mut paths = scene.pen.paths.clone();
    let before = paths.clone();
    let selection = scene.pen.selection.clone();
    let out = BezierOverlay::new("Pen layer", Bind::bound(&mut paths), &selection).tool(tool).handles(HandlesShown::Selected).show_at(ui, rect);
    if pass.is_some() {
        scene.take_overlay(out, &before);
    }
    scene.sketch_tick();
    let Some(pass) = pass else { return };
    let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
    scene.modes.sketch.tool.bed = Some((scene.plot.bed.width, scene.plot.bed.height));
    let reported = ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut scene.modes.sketch.tool).view;
    scene.momentary = momentary;
    if let Some(view) = reported {
        scene.view = view;
    }
    if let Some((points, length)) = scene.modes.sketch.tool.done.take() {
        scene.store_sketch(points, length);
    }
    if std::mem::take(&mut scene.modes.sketch.tool.flip_subtract) {
        scene.flip_subtract();
    }
    if std::mem::take(&mut scene.modes.sketch.tool.escaped) {
        scene.set_tool(Tool::Select);
    }
    if let Some(landing) = scene.pen.landing.clone() {
        paint_landing(ui, scene, &landing.bez_path_points());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_fit_maps_into_the_layer_frame_and_keeps_its_joins() {
        let pts: Vec<(f64, f64)> = (0..=200).map(|i| {
            let a = i as f64 / 200.0 * std::f64::consts::TAU;
            (100.0 + 30.0 * a.cos(), 100.0 + 20.0 * a.sin())
        }).collect();
        let anchors = curvefit::fit_bezier(&pts, true, 0.5).expect("a fit");
        let m = Affine::translate((10.0, -5.0)) * Affine::rotate(0.4) * Affine::scale(1.5);
        let local = fit_json(&anchors, true, &m.inverse());
        let back = signature(&subpath_of(&local, &m));
        let bed = signature(&subpath_of(&fit_json(&anchors, true, &Affine::IDENTITY), &Affine::IDENTITY));
        assert!(same(&back, &bed), "the placement round trip moves the line");
        assert_eq!(local["kind"], "bezier");
        for (a, j) in anchors.iter().zip(local["anchors"].as_array().expect("anchors")) {
            assert_eq!(j["join"].as_str(), a.join);
        }
    }

    #[test]
    fn a_long_stroke_is_capped_and_fits_quickly() {
        let points: Vec<Point> = (0..50_000).map(|i| {
            let t = i as f64 / 50_000.0;
            Point::new(10.0 + 280.0 * t, 100.0 + 40.0 * (t * 60.0).sin())
        }).collect();
        let pts = capped(&points);
        assert!(pts.len() <= MAX_POINTS && pts.last() == Some(&(points[49_999].x, points[49_999].y)));
        let start = std::time::Instant::now();
        let anchors = curvefit::fit_bezier(&pts, false, 1.0).expect("a fit");
        let took = start.elapsed().as_secs_f64();
        assert!(anchors.len() <= curvefit::MAX_ANCHORS);
        eprintln!("fit of {} samples: {} anchors in {:.1} ms", pts.len(), anchors.len(), took * 1000.0);
    }
}
