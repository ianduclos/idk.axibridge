//! The canvas: the engine's resolved drawing, and selecting and placing layers on it.
//!
//! The geometry is the engine's; this module only finds what is under the pointer (a grid over the line segments,
//! built once when a drawing arrives) and shows a change while it is being made. The gestures follow the web app's
//! canvas (`axibridge/static/js/canvas.js`):
//!
//! - A press on a line takes that line's layer, the topmost within reach; a layer in a group stands for its outermost
//!   group, as `targetsForLayerIds` makes it at the top level. A plain click selects it; Shift, Cmd or Ctrl adds or
//!   removes it at the press. A drag moves the current selection, whatever lies under the pointer (an unselected line
//!   pressed with nothing selected is selected first, so one gesture selects and moves). A double click on a line
//!   selects the layer itself, inside its group (the web app's "enter group"); on empty paper it fits the view.
//! - A press on empty paper clears the selection (not with Shift) and drags a marquee: the layers whose lines cross
//!   it are selected. A press inside the selection box off the lines drags the selection; a click there clears.
//! - The selection box is the framework's transform box (`craft::draw`): corners and edges scale (Shift keeps the
//!   proportions at a corner, Alt scales about the centre), the band just outside a corner rotates, the arrow keys
//!   move by 1 mm (Shift 10 mm). Escape during any drag puts it back.
//!
//! While a gesture runs its change is shown here: the moved layers' lines drawn through the delta transform, which is
//! display, not geometry. On release one stored change goes to the engine (`/api/compose/selection/transform` with
//! the delta, one undo step for the whole selection; a lone animation keyframe through its own layer's placement,
//! as the web app does), and the engine's resolve replaces what was shown. Layers with effects that depend on where
//! they sit (paper-space effects) change shape at that moment.

use crate::Scene;
use crate::server::{Affine as Placement, ProjectLayer, Resolved};
use craft::behavior::{EditEvent, Mixed};
use craft::draw::ui::transform::{RotateZone, TransformBox};
use craft::layers::ui::panel::Groups;
use craft::ui::canvas::{Canvas, CanvasTool, RulerText, ToolAction, ToolContext, ToolHost, ToolKey, ToolPath, ToolPointer, canvas_space, tool_pass};
use craft::ui::canvas_controls::{HoverOutline, HoverShape, Marquee, MarqueeLook};
use craft::ui::contract::{Bind, Show as _, ShowContainer as _};
use craft_behavior::canvas::zoom::fit_up_to;
use craft_behavior::geometry::quad::{BoxAllow, BoxRules, BoxState, ScaleRule};
use craft_behavior::kurbo::{Affine, BezPath, Point, Rect as DocRect, Size, Vec2 as DocVec};
use craft::ui::runtime::env::UnitKind;
use craft_behavior::{CancelReason, CanvasView, Cursor, CursorIcon, RulerUnits, Ticks};
use egui::{Color32, Pos2, Shape, Stroke, Ui};
use serde_json::json;
use crate::lines::{self, Geometry};
use std::collections::{HashSet, VecDeque};
use std::sync::Arc;

/// One polyline in millimetres with its bounding box, colour, pen width and the layer it is on.
pub struct Line {
    pub layer: usize,
    pub points: Vec<Point>,
    pub bounds: DocRect,
    pub color: Color32,
    pub width_mm: f64,
}

/// The resolved drawing: the bed, the lines, the grid that finds them, and each layer's bounds and vertex count.
pub struct Plot {
    pub bed: Size,
    pub lines: Vec<Line>,
    pub index: Index,
    /// The bounds of each layer's lines, by position in the project's layers; `None` for a layer with none.
    pub layer_bounds: Vec<Option<DocRect>>,
    pub layer_vertices: Vec<usize>,
    /// Whether each layer's drawing holds a closed, filled path (what a fill effect fills), by position.
    pub layer_filled: Vec<bool>,
    /// The lines as the GPU draws them (`lines.rs`), built here, off the UI thread.
    pub geometry: Arc<Geometry>,
}

/// The paper the drawing is shown on.
pub const PAPER: Color32 = Color32::from_rgb(0xf2, 0xf0, 0xe5);

/// A pen's ink as the canvas shows it: lightened toward the paper by the pen's opacity, opaque. The web app's ink
/// view strokes each path with `stroke-opacity`; the GPU lines here are drawn segment by segment, where a
/// translucent colour would darken every joint, so the opacity is taken as a tint instead (overlapping lines do not
/// darken each other).
pub fn inked(color: Color32, opacity: f64) -> Color32 {
    let o = opacity.clamp(0.0, 1.0) as f32;
    let mix = |c: u8, p: u8| (f32::from(p) + (f32::from(c) - f32::from(p)) * o).round() as u8;
    Color32::from_rgb(mix(color.r(), PAPER.r()), mix(color.g(), PAPER.g()), mix(color.b(), PAPER.b()))
}

fn hex(color: Option<&str>) -> Color32 {
    let parsed = color.and_then(|c| c.strip_prefix('#')).filter(|c| c.len() == 6).and_then(|c| u32::from_str_radix(c, 16).ok());
    match parsed {
        Some(rgb) => Color32::from_rgb((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8),
        None => Color32::from_rgb(0x26, 0x24, 0x1f),
    }
}

pub fn line(layer: usize, points: Vec<Point>, color: Color32, width_mm: f64) -> Line {
    let bounds = points.iter().fold(DocRect::from_points(points[0], points[0]), |acc, p| acc.union_pt(*p));
    Line { layer, points, bounds, color, width_mm }
}

/// The resolved geometry as lines, each tagged with its layer's position in `layers`, the grid over them, and the pen
/// (colour, width in mm) of each layer. Built off the UI thread when a drawing arrives.
pub fn plot_of(resolved: &Resolved, layers: &[ProjectLayer]) -> (Plot, Vec<(Color32, f64)>) {
    let mut lines = Vec::new();
    let mut pens = vec![(Color32::GRAY, 0.2); layers.len()];
    let mut layer_filled = vec![false; layers.len()];
    for layer in &resolved.layers {
        let Some(at) = layers.iter().position(|known| known.id == layer.id) else { continue };
        layer_filled[at] = layer.paths.iter().any(closed_filled);
        let pen = (inked(hex(layer.color.as_deref()), layer.opacity.unwrap_or(1.0)), layer.line_diameter_mm.unwrap_or(0.2));
        pens[at] = pen;
        for path in layer.paths.iter().filter(|path| path.points.len() > 1) {
            lines.push(line(at, path.points.iter().map(|p| Point::new(p[0], p[1])).collect(), pen.0, pen.1));
        }
    }
    let mut layer_bounds: Vec<Option<DocRect>> = vec![None; layers.len()];
    let mut layer_vertices = vec![0; layers.len()];
    for line in &lines {
        let held = &mut layer_bounds[line.layer];
        *held = Some(held.map_or(line.bounds, |bounds| bounds.union(line.bounds)));
        layer_vertices[line.layer] += line.points.len();
    }
    let index = Index::build(&lines);
    let geometry = Geometry::build(&lines);
    (Plot { bed: Size::new(resolved.bed.width, resolved.bed.height), lines, index, layer_bounds, layer_vertices, layer_filled, geometry }, pens)
}

/// A closed, filled path: the input the fill effects (offset, hatch, eigen fill) act on; anything else passes them
/// unchanged. Closed as the modules test it: at least four points, the last on the first.
pub fn closed_filled(path: &crate::server::ResolvedPath) -> bool {
    let (Some(first), Some(last)) = (path.points.first(), path.points.last()) else { return false };
    path.filled && path.points.len() >= 4 && (first[0] - last[0]).abs() < 1e-6 && (first[1] - last[1]).abs() < 1e-6
}

// -- the grid -------------------------------------------------------------------------------------------------------

/// A uniform grid over the drawing's extent; each cell lists the segments that cross it (line, index of the
/// segment's first point), in one flat array. About four segments a cell, at most a million cells.
pub struct Index {
    origin: Point,
    cell: f64,
    cols: usize,
    rows: usize,
    starts: Vec<u32>,
    items: Vec<(u32, u32)>,
}

impl Index {
    fn empty() -> Index {
        Index { origin: Point::ORIGIN, cell: 1.0, cols: 0, rows: 0, starts: vec![0], items: Vec::new() }
    }

    fn build(lines: &[Line]) -> Index {
        let Some(extent) = lines.iter().map(|line| line.bounds).reduce(|a, b| a.union(b)) else { return Index::empty() };
        let segments: usize = lines.iter().map(|line| line.points.len() - 1).sum();
        let cells = (segments / 4).clamp(1024, 1 << 20) as f64;
        let (width, height) = (extent.width().max(1e-3), extent.height().max(1e-3));
        let cell = (width * height / cells).sqrt().max(0.05).max(width.max(height) / 2048.0);
        let cols = (width / cell).floor() as usize + 1;
        let rows = (height / cell).floor() as usize + 1;
        let mut index = Index { origin: extent.origin(), cell, cols, rows, starts: vec![0; cols * rows + 1], items: Vec::new() };
        // Two passes: count each cell's segments, then fill them in at their offsets.
        let mut counts = vec![0u32; cols * rows];
        for line in lines {
            for pair in line.points.windows(2) {
                index.cells_of(pair[0], pair[1], |at| counts[at] += 1);
            }
        }
        let mut total = 0u32;
        for (at, count) in counts.iter().enumerate() {
            index.starts[at] = total;
            total += count;
        }
        index.starts[cols * rows] = total;
        let mut fill: Vec<u32> = index.starts[..cols * rows].to_vec();
        let mut items = vec![(0u32, 0u32); total as usize];
        for (number, line) in lines.iter().enumerate() {
            for (at, pair) in line.points.windows(2).enumerate() {
                index.cells_of(pair[0], pair[1], |cell| {
                    items[fill[cell] as usize] = (number as u32, at as u32);
                    fill[cell] += 1;
                });
            }
        }
        index.items = items;
        index
    }

    /// The cell column and row of `p`, clamped to the grid.
    fn cell_at(&self, p: Point) -> (usize, usize) {
        let x = ((p.x - self.origin.x) / self.cell).floor().clamp(0.0, (self.cols - 1) as f64) as usize;
        let y = ((p.y - self.origin.y) / self.cell).floor().clamp(0.0, (self.rows - 1) as f64) as usize;
        (x, y)
    }

    /// Every cell the segment from `a` to `b` crosses (a grid walk), each once, the end cell always.
    fn cells_of(&self, a: Point, b: Point, mut visit: impl FnMut(usize)) {
        let (mut cx, mut cy) = self.cell_at(a);
        let (ex, ey) = self.cell_at(b);
        visit(cy * self.cols + cx);
        let steps = cx.abs_diff(ex) + cy.abs_diff(ey);
        if steps == 0 {
            return;
        }
        let (ax, ay) = ((a.x - self.origin.x) / self.cell, (a.y - self.origin.y) / self.cell);
        let (dx, dy) = ((b.x - a.x) / self.cell, (b.y - a.y) / self.cell);
        let first = |c: usize, start: f64, d: f64| {
            if d > 0.0 {
                (c as f64 + 1.0 - start) / d
            } else if d < 0.0 {
                (start - c as f64) / -d
            } else {
                f64::INFINITY
            }
        };
        let (mut tx, mut ty) = (first(cx, ax, dx), first(cy, ay, dy));
        let (step_x, step_y) = (if dx.abs() > 0.0 { 1.0 / dx.abs() } else { f64::INFINITY }, if dy.abs() > 0.0 { 1.0 / dy.abs() } else { f64::INFINITY });
        for _ in 0..steps {
            // Whichever axis is still short of the end cell moves; the nearer crossing goes first.
            let x_left = cx != ex;
            let y_left = cy != ey;
            if x_left && (!y_left || tx <= ty) {
                cx = if ex > cx { cx + 1 } else { cx - 1 };
                tx += step_x;
            } else if y_left {
                cy = if ey > cy { cy + 1 } else { cy - 1 };
                ty += step_y;
            }
            visit(cy * self.cols + cx);
        }
    }

    /// The segments listed in the cells that `area` overlaps, with repeats.
    fn near(&self, area: DocRect, mut visit: impl FnMut(u32, u32)) {
        if self.cols == 0 {
            return;
        }
        let (x0, y0) = self.cell_at(Point::new(area.x0, area.y0));
        let (x1, y1) = self.cell_at(Point::new(area.x1, area.y1));
        for row in y0..=y1 {
            for col in x0..=x1 {
                let at = row * self.cols + col;
                for &(line, segment) in &self.items[self.starts[at] as usize..self.starts[at + 1] as usize] {
                    visit(line, segment);
                }
            }
        }
    }
}

fn distance_to_segment(p: Point, a: Point, b: Point) -> f64 {
    let ab = b - a;
    let length = ab.hypot2();
    let t = if length > 0.0 { ((p - a).dot(ab) / length).clamp(0.0, 1.0) } else { 0.0 };
    (p - (a + ab * t)).hypot()
}

/// Whether the segment from `a` to `b` touches `rect` (Liang-Barsky clipping).
fn segment_meets(a: Point, b: Point, rect: DocRect) -> bool {
    let d = b - a;
    let (mut t0, mut t1) = (0.0f64, 1.0f64);
    for (p, q) in [(-d.x, a.x - rect.x0), (d.x, rect.x1 - a.x), (-d.y, a.y - rect.y0), (d.y, rect.y1 - a.y)] {
        if p == 0.0 {
            if q < 0.0 {
                return false;
            }
        } else {
            let r = q / p;
            if p < 0.0 {
                t0 = t0.max(r);
            } else {
                t1 = t1.min(r);
            }
            if t0 > t1 {
                return false;
            }
        }
    }
    true
}

impl Plot {
    /// The topmost drawn layer with a line within `reach` of `at` (millimetres); `drawn` says which layers show.
    pub fn hit(&self, at: Point, reach: f64, drawn: &dyn Fn(usize) -> bool) -> Option<usize> {
        let area = DocRect::new(at.x - reach, at.y - reach, at.x + reach, at.y + reach);
        let mut best: Option<usize> = None;
        self.index.near(area, |line, segment| {
            let line = &self.lines[line as usize];
            if best.is_some_and(|top| top >= line.layer) || !drawn(line.layer) {
                return;
            }
            let (a, b) = (line.points[segment as usize], line.points[segment as usize + 1]);
            if distance_to_segment(at, a, b) <= reach {
                best = Some(line.layer);
            }
        });
        best
    }

    /// The drawn layers with a line crossing `rect`, bottom first.
    pub fn crossing(&self, rect: DocRect, drawn: &dyn Fn(usize) -> bool) -> Vec<usize> {
        let mut found = vec![false; self.layer_bounds.len()];
        self.index.near(rect, |line, segment| {
            let line = &self.lines[line as usize];
            if found[line.layer] || !drawn(line.layer) {
                return;
            }
            let (a, b) = (line.points[segment as usize], line.points[segment as usize + 1]);
            if segment_meets(a, b, rect) {
                found[line.layer] = true;
            }
        });
        found.iter().enumerate().filter(|(_, hit)| **hit).map(|(at, _)| at).collect()
    }
}

// -- the edit state -------------------------------------------------------------------------------------------------

/// What the canvas keeps between passes for selecting and placing.
pub struct CanvasEdit {
    gesture: Option<Gesture>,
    /// The change the running gesture shows: the layers it moves and the delta.
    live: Option<(HashSet<String>, Affine)>,
    /// Stored changes the engine has not answered yet, oldest first: still shown here.
    in_flight: VecDeque<(HashSet<String>, Affine)>,
    /// The layer under the pointer.
    hover: Option<usize>,
    /// The selection box, as the transform box edits it, and the box at the start of its gesture.
    frame: BoxState,
    frame_before: Option<BoxState>,
    /// The lead layer's placement before the running gesture, shown live in the inspector.
    original: Option<(String, Placement)>,
    /// The row the Layers panel scrolls to on its next pass.
    pub reveal: Option<(String, Groups)>,
    /// The view the canvas showed last, for `ui.inspect`.
    pub shown: Option<CanvasView>,
    /// How long the last hit test took, in microseconds, for `ui.inspect`.
    pub hit_micros: f64,
}

impl Default for CanvasEdit {
    fn default() -> Self {
        CanvasEdit {
            gesture: None,
            live: None,
            in_flight: VecDeque::new(),
            hover: None,
            frame: BoxState::from_rect(DocRect::ZERO),
            frame_before: None,
            original: None,
            reveal: None,
            shown: None,
            hit_micros: 0.0,
        }
    }
}

/// The tool's gesture from press to release.
enum Gesture {
    /// A press on a line or inside the selection box; a drag moves the selection. `click` is what a release without a
    /// drag does.
    Move { start: Point, click: Click, delta: Option<DocVec> },
    /// A press on empty paper: a drag draws the selection rectangle.
    Marquee { start: Point, rect: Option<DocRect> },
}

#[derive(Clone)]
enum Click {
    /// Select only this row (a layer or a group).
    Select(String),
    /// Empty the selection.
    Clear,
    Nothing,
}

impl CanvasEdit {
    /// Whether a canvas gesture or a stored change of one is still going: live sync waits for it.
    pub fn busy(&self) -> bool {
        self.gesture.is_some() || self.live.is_some() || self.frame_before.is_some()
    }

    /// The engine answered a change: the oldest stored placement is now in its geometry.
    pub fn answered(&mut self, what: &str) {
        if PLACEMENT_WORDS.contains(&what) {
            self.in_flight.pop_front();
        }
    }

    /// The engine refused something: what is shown here may be ahead of it. Returns whether placements were waiting.
    pub fn refused(&mut self) -> bool {
        let waiting = !self.in_flight.is_empty();
        self.in_flight.clear();
        waiting
    }

    /// The selection box for `ui.inspect`: its four corners in millimetres, while one shows.
    pub fn frame_corners(&self) -> [Point; 4] {
        self.frame.quad
    }

    pub fn hovered(&self) -> Option<usize> {
        self.hover
    }

    /// Whether a drag is being shown.
    pub fn moving(&self) -> bool {
        self.live.is_some()
    }
}

/// The status words of a stored placement; each answer with one of them is one stored change answered.
const PLACEMENT_WORDS: [&str; 4] = ["moved", "scaled", "rotated", "nudged"];

/// The screen points within which a press takes a line: the theme's hit reach, kept to a few points.
const LINE_REACH: (f32, f32) = (3.0, 6.0);
/// View > Fit on Screen's ceiling (the canvas's `fit_ceiling`) and margin in points, for a double click on empty paper.
const FIT_CEILING: f64 = 64.0;
const FIT_MARGIN: f64 = 20.0;
/// The least size of the selection box, in millimetres: a straight line still has a box to scale.
const LEAST_SIDE: f64 = 0.5;

/// The affine that takes the box `before` to `after` (three corners decide it).
fn delta_of(before: &BoxState, after: &BoxState) -> Affine {
    let (p0, u, v) = (before.quad[0], before.quad[1] - before.quad[0], before.quad[3] - before.quad[0]);
    let (q0, u2, v2) = (after.quad[0], after.quad[1] - after.quad[0], after.quad[3] - after.quad[0]);
    let det = u.x * v.y - u.y * v.x;
    if det.abs() < 1e-12 {
        return Affine::IDENTITY;
    }
    // L = [u2 v2] · [u v]⁻¹
    let (i00, i01, i10, i11) = (v.y / det, -v.x / det, -u.y / det, u.x / det);
    let a = u2.x * i00 + v2.x * i10;
    let c = u2.x * i01 + v2.x * i11;
    let b = u2.y * i00 + v2.y * i10;
    let d = u2.y * i01 + v2.y * i11;
    // A move stays a pure translation, not one with rounding noise in its linear part.
    if (a - 1.0).abs() < 1e-9 && b.abs() < 1e-9 && c.abs() < 1e-9 && (d - 1.0).abs() < 1e-9 {
        return Affine::translate(q0 - p0);
    }
    let e = q0.x - (a * p0.x + c * p0.y);
    let f = q0.y - (b * p0.x + d * p0.y);
    Affine::new([a, b, c, d, e, f])
}

fn identity(m: &Affine) -> bool {
    m.as_coeffs().iter().zip(Affine::IDENTITY.as_coeffs()).all(|(a, b)| (a - b).abs() < 1e-9)
}

/// What a delta does, in a word for the status bar.
fn word_of(m: &Affine) -> &'static str {
    let [a, b, c, d, _, _] = m.as_coeffs();
    let linear_identity = (a - 1.0).abs() < 1e-9 && b.abs() < 1e-9 && c.abs() < 1e-9 && (d - 1.0).abs() < 1e-9;
    if linear_identity {
        "moved"
    } else if (a - d).abs() < 1e-6 && (b + c).abs() < 1e-6 && ((a * a + b * b) - 1.0).abs() < 1e-6 {
        "rotated"
    } else {
        "scaled"
    }
}

fn of_placement(t: &Placement) -> Affine {
    Affine::new([t.a, t.b, t.c, t.d, t.e, t.f])
}

fn to_placement(m: &Affine) -> Placement {
    let [a, b, c, d, e, f] = m.as_coeffs();
    Placement { a, b, c, d, e, f }
}

// -- the scene's side -----------------------------------------------------------------------------------------------

impl Scene {
    /// Whether the layer at `at` is drawn.
    fn drawn(&self, at: usize) -> bool {
        self.layers.get(at).is_some_and(|layer| layer.visible)
    }

    /// The row a press on the layer at `at` selects: its outermost group, else the layer (a keyframe's master).
    fn target_of(&self, at: usize) -> String {
        let layer = &self.layers[at];
        crate::ops::chain(&self.groups, layer.group_id.as_deref()).into_iter().next().unwrap_or_else(|| self.owner(&layer.id))
    }

    /// The layers the selection moves, by id.
    fn moved_ids(&self) -> HashSet<String> {
        self.members(&self.selection_ids())
    }

    /// Each layer's display transform: the stored changes not yet answered, then the running gesture's.
    fn shown_transforms(&self) -> Vec<Option<Affine>> {
        let edit = &self.edit;
        if edit.in_flight.is_empty() && edit.live.is_none() {
            return vec![None; self.layers.len()];
        }
        self.layers
            .iter()
            .map(|layer| {
                let mut m: Option<Affine> = None;
                for (ids, delta) in edit.in_flight.iter().chain(edit.live.as_ref()) {
                    if ids.contains(&layer.id) {
                        m = Some(*delta * m.unwrap_or(Affine::IDENTITY));
                    }
                }
                m
            })
            .collect()
    }

    /// The bounds of the selection as shown, padded to a least side; `None` with nothing drawn selected.
    fn selection_rect(&self, transforms: &[Option<Affine>]) -> Option<DocRect> {
        let ids = self.moved_ids();
        let mut rect: Option<DocRect> = None;
        for (at, layer) in self.layers.iter().enumerate() {
            if !ids.contains(&layer.id) || !self.drawn(at) {
                continue;
            }
            let Some(bounds) = self.plot.layer_bounds.get(at).copied().flatten() else { continue };
            let bounds = transforms.get(at).copied().flatten().map_or(bounds, |m| m.transform_rect_bbox(bounds));
            rect = Some(rect.map_or(bounds, |held| held.union(bounds)));
        }
        rect.map(|r| {
            let grow = |lo: f64, hi: f64| if hi - lo < LEAST_SIDE { ((lo + hi) / 2.0 - LEAST_SIDE / 2.0, (lo + hi) / 2.0 + LEAST_SIDE / 2.0) } else { (lo, hi) };
            let (x0, x1) = grow(r.x0, r.x1);
            let (y0, y1) = grow(r.y0, r.y1);
            DocRect::new(x0, y0, x1, y1)
        })
    }

    /// Selects what a canvas press picked, and has the Layers panel show its row.
    fn pick_rows(&mut self, ids: Vec<String>, groups: Groups) {
        if let Some(last) = ids.last() {
            self.edit.reveal = Some((last.clone(), groups));
        }
        self.select_ids(&ids);
    }

    /// Shows `delta` on the selection while a gesture runs: the moved lines, the lead layer's placement in the
    /// inspector, and the change in the status bar.
    fn show_live(&mut self, delta: Affine) {
        let ids = self.moved_ids();
        let lead = self.selected.last().copied().filter(|_| !self.group_lead);
        if let Some(at) = lead.filter(|at| ids.contains(&self.layers[*at].id) && self.layers[*at].source.kind != "tween") {
            let layer = &self.layers[at];
            let original = match &self.edit.original {
                Some((id, held)) if *id == layer.id => *held,
                _ => layer.transform,
            };
            self.edit.original = Some((layer.id.clone(), original));
            // The engine composes in the layer's group: inverse(world) · delta · world · placement.
            let world = self.world_of(layer.group_id.as_deref());
            let local = world.inverse() * delta * world * of_placement(&original);
            self.layers[at].transform = to_placement(&local);
            self.inspector.invalidate();
        }
        let [a, b, c, d, e, f] = delta.as_coeffs();
        self.edit.live = Some((ids, delta));
        self.status = match word_of(&delta) {
            "moved" => {
                let rect = self.selection_rect(&self.shown_transforms());
                let at = rect.map(|r| format!("x {:.2}, y {:.2} mm; ", r.x0, r.y0)).unwrap_or_default();
                format!("moving: {at}by {e:.2}, {f:.2} mm")
            }
            "rotated" => format!("rotating: {:.1}°", b.atan2(a).to_degrees()),
            _ => format!("scaling: {:.3} x {:.3}", a.hypot(b), c.hypot(d)),
        };
    }

    /// Ends the running gesture's change: stores it as one change (`true`), or puts everything back.
    fn end_live(&mut self, store: bool) {
        let Some((ids, delta)) = self.edit.live.take() else { return };
        // The lead's placement goes back to what the engine holds before anything reads it for the stored change.
        let mut shown = None;
        if let Some((id, held)) = self.edit.original.take()
            && let Some(at) = self.layer_at(&id)
        {
            shown = Some((at, self.layers[at].transform));
            self.layers[at].transform = held;
            self.inspector.invalidate();
        }
        let singular = delta.determinant().abs() < 1e-9;
        if store && !identity(&delta) && !singular {
            let what = word_of(&delta);
            self.transform_selection(delta, what);
            self.edit.in_flight.push_back((ids, delta));
            // The inspector keeps the new placement until the engine's answer replaces it.
            if let Some((at, live)) = shown {
                self.layers[at].transform = live;
            }
            self.status = format!("{what}…");
        } else if !store {
            self.status = "cancelled".to_owned();
        }
    }

    /// One stored change of the selection's placement: the web app's `transformSelection`.
    fn transform_selection(&mut self, delta: Affine, what: &'static str) {
        let [a, b, c, d, e, f] = delta.as_coeffs();
        let ids = self.selection_ids();
        let body = json!({ "a": a, "b": b, "c": c, "d": d, "e": e, "f": f });
        self.place_ids(&ids, &delta, body, what);
    }

    /// The world transform of a group: its chain's placements, outermost first.
    pub(crate) fn world_of(&self, group: Option<&str>) -> Affine {
        crate::ops::chain(&self.groups, group).iter().filter_map(|id| self.group(id)).fold(Affine::IDENTITY, |world, g| world * of_placement(&g.transform))
    }
}

// -- the tool -------------------------------------------------------------------------------------------------------

/// The canvas's tool: picks, moves and marquees, over the scene.
struct Picker<'a> {
    scene: &'a mut Scene,
}

impl Picker<'_> {
    fn at(&self, cx: &ToolContext<'_>, pos: Pos2) -> Option<(Point, f64)> {
        let space = cx.space()?;
        let reach = cx.reach().clamp(LINE_REACH.0, LINE_REACH.1);
        Some((space.view.to_doc(pos), space.view.doc_len(reach)))
    }

    /// The topmost drawn layer with a line under `pos`, as shown (a layer being moved is found where it shows).
    fn hit(&self, cx: &ToolContext<'_>, pos: Pos2) -> Option<usize> {
        let (at, reach) = self.at(cx, pos)?;
        let scene = &*self.scene;
        let transforms = scene.shown_transforms();
        let drawn = |layer: usize| scene.drawn(layer);
        // Layers shown through a transform are looked up where they were, one by one.
        let moved: Vec<(usize, Affine)> = transforms.iter().enumerate().filter_map(|(layer, m)| m.map(|m| (layer, m))).collect();
        let still = |layer: usize| drawn(layer) && transforms.get(layer).is_none_or(Option::is_none);
        let mut best = scene.plot.hit(at, reach, &still);
        for (layer, m) in moved {
            if best.is_some_and(|top| top >= layer) || !drawn(layer) {
                continue;
            }
            let back = m.inverse() * at;
            // A scale changes the reach in the layer's own frame; the larger of the two axes keeps it generous.
            let [a, b, c, d, _, _] = m.as_coeffs();
            let least = a.hypot(b).min(c.hypot(d)).max(1e-6);
            if scene.plot.hit(back, reach / least, &|other| other == layer).is_some() {
                best = Some(layer);
            }
        }
        best
    }

    fn inside_frame(&self, cx: &ToolContext<'_>, pos: Pos2) -> bool {
        let Some((at, _)) = self.at(cx, pos) else { return false };
        let scene = &*self.scene;
        scene.selection_rect(&scene.shown_transforms()).is_some_and(|rect| rect.contains(at))
    }
}

impl CanvasTool for Picker<'_> {
    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        let Some((at, _)) = self.at(cx, pointer.pos) else { return ToolAction::Ignored };
        let started = std::time::Instant::now();
        let hit = self.hit(cx, pointer.pos);
        self.scene.edit.hit_micros = started.elapsed().as_secs_f64() * 1e6;
        let inside = self.inside_frame(cx, pointer.pos);
        let scene = &mut *self.scene;
        scene.edit.hover = None;
        if pointer.clicks >= 2 {
            match hit {
                // The web app's double click enters the group; here the layer itself is selected, its group opened.
                // The second press still drags, as the web app's does.
                Some(layer) => {
                    let id = scene.owner(&scene.layers[layer].id);
                    scene.pick_rows(vec![id], Groups::Open);
                    scene.edit.gesture = Some(Gesture::Move { start: at, click: Click::Nothing, delta: None });
                    return ToolAction::Claimed;
                }
                // On empty paper it fits the view, as View > Fit on Screen does.
                None => {
                    if let Some(space) = cx.space() {
                        let mut view = space.view;
                        fit_up_to(&mut view, scene.plot.bed, space.pixels_per_point, FIT_CEILING, FIT_MARGIN);
                        cx.set_view(view);
                    }
                    return ToolAction::Done;
                }
            }
        }
        let toggles = pointer.mods.shift || pointer.mods.cmd || pointer.mods.ctrl;
        let gesture = match hit {
            Some(layer) => {
                let target = scene.target_of(layer);
                if toggles {
                    scene.toggle_selected(&target);
                    scene.edit.reveal = Some((target, Groups::Keep));
                    Gesture::Move { start: at, click: Click::Nothing, delta: None }
                } else {
                    if scene.selection_ids().is_empty() {
                        scene.pick_rows(vec![target.clone()], Groups::Keep);
                    }
                    Gesture::Move { start: at, click: Click::Select(target), delta: None }
                }
            }
            None if !toggles && inside => Gesture::Move { start: at, click: Click::Clear, delta: None },
            None => {
                if !pointer.mods.shift {
                    scene.clear_selection();
                }
                Gesture::Marquee { start: at, rect: None }
            }
        };
        scene.edit.gesture = Some(gesture);
        ToolAction::Claimed
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let Some((at, _)) = self.at(cx, pointer.pos) else { return };
        let scene = &mut *self.scene;
        match scene.edit.gesture.as_mut() {
            Some(Gesture::Move { start, delta, .. }) => {
                let by = at - *start;
                *delta = Some(by);
                if !scene.selection_ids().is_empty() {
                    scene.show_live(Affine::translate(by));
                }
            }
            Some(Gesture::Marquee { start, rect }) => *rect = Some(DocRect::from_points(*start, at)),
            None => {}
        }
    }

    fn release(&mut self, _: &ToolPointer, _: &mut ToolContext<'_>) {
        let scene = &mut *self.scene;
        match scene.edit.gesture.take() {
            Some(Gesture::Move { delta: Some(_), .. }) => scene.end_live(true),
            Some(Gesture::Move { click: Click::Select(id), delta: None, .. }) => scene.pick_rows(vec![id], Groups::Keep),
            Some(Gesture::Move { click: Click::Clear, delta: None, .. }) => scene.clear_selection(),
            Some(Gesture::Marquee { rect: Some(rect), .. }) if rect.width() > 1.0 || rect.height() > 1.0 => {
                // As the web app does: the layers crossing it replace the selection.
                let drawn = |layer: usize| scene.drawn(layer);
                let mut ids: Vec<String> = Vec::new();
                for layer in scene.plot.crossing(rect, &drawn) {
                    let target = scene.target_of(layer);
                    if !ids.contains(&target) {
                        ids.push(target);
                    }
                }
                scene.pick_rows(ids, Groups::Keep);
            }
            _ => {}
        }
    }

    fn hover(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let started = std::time::Instant::now();
        let hit = self.hit(cx, pointer.pos);
        self.scene.edit.hit_micros = started.elapsed().as_secs_f64() * 1e6;
        self.scene.edit.hover = hit;
    }

    fn cancel(&mut self, _: CancelReason, _: &mut ToolContext<'_>) {
        let scene = &mut *self.scene;
        scene.edit.gesture = None;
        scene.end_live(false);
    }

    /// Escape with nothing running leaves the selection as it is (the web app's leaves a group's context); the arrows
    /// are the selection box's.
    fn key(&mut self, _: &ToolKey, _: &mut ToolContext<'_>) -> bool {
        false
    }

    fn paint(&self, _: &craft::ui::primitives::Draw<'_>, _: &ToolContext<'_>) {}

    fn cursor(&self, cx: &ToolContext<'_>) -> Cursor {
        let over = cx.pointer.is_some_and(|pointer| self.scene.edit.hover.is_some() || self.inside_frame(cx, pointer.pos));
        let moving = matches!(self.scene.edit.gesture, Some(Gesture::Move { delta: Some(_), .. }));
        Cursor::System(if moving || over { CursorIcon::Move } else { CursorIcon::Default })
    }

    fn command_form(&self) -> ToolPath {
        ToolPath::Command("the Layers panel selects; the inspector's Placement row places")
    }
}

// -- the canvas -----------------------------------------------------------------------------------------------------

/// The rules of the selection box: scale and rotate only, corners stretching freely with Shift keeping the
/// proportions (the web app's corners), no skew, distort or warp.
fn box_rules() -> BoxRules {
    BoxRules::default().with_scale(ScaleRule::Free).with_allow(BoxAllow::new(true, false, false).with_warp(false))
}

pub fn show(ui: &mut Ui, scene: &mut Scene) {
    // Print Size at the screen's real size (`real_size.rs`); otherwise as before.
    let target = crate::real_size::target(scene.plot.bed, ui.ctx().pixels_per_point());
    let view = scene.view;
    let mut reported = None;
    // The document is millimetres: the selection box's readout (W, H, the move) says so.
    let mm = RulerText::new(RulerUnits::new(1.0, Ticks::decimal(false)), UnitKind::Millimetres);
    let _ = Canvas::new("Plot").view(Bind::given(view)).document(target).rulers(mm, mm, Point::ORIGIN).show(ui, |ui, body| {
        let Some(space) = canvas_space(&body.env) else { return };
        scene.edit.shown = Some(space.view);
        let pointer_down = ui.ctx().input(|input| input.pointer.any_down());
        // The pen tools run their own controls and tool over the same picture (`pen.rs`).
        match scene.tool {
            crate::pen::Tool::Pen => {
                crate::pen::pen_pass(ui, body.rect, scene, tool_pass(&body.env).as_ref());
                paint(ui, scene, space);
                crate::tool_options::overlay(ui, scene, body.rect);
                return;
            }
            crate::pen::Tool::Draw => {
                crate::pen::draw_pass(ui, scene, tool_pass(&body.env).as_ref());
                paint(ui, scene, space);
                crate::tool_options::overlay(ui, scene, body.rect);
                return;
            }
            crate::pen::Tool::Shape(_) | crate::pen::Tool::Knife => {
                crate::pen::other_pass(ui, scene, tool_pass(&body.env).as_ref());
                paint(ui, scene, space);
                return;
            }
            crate::pen::Tool::Fill => {
                crate::fill::fill_pass(ui, scene, tool_pass(&body.env).as_ref());
                paint(ui, scene, space);
                crate::tool_options::overlay(ui, scene, body.rect);
                return;
            }
            crate::pen::Tool::Select => {}
        }
        // The canvas controls: the hover outline, the marquee and the selection box, then the tool, then the picture.
        let transforms = scene.shown_transforms();
        let hover = scene.edit.hover.filter(|_| !pointer_down && scene.edit.gesture.is_none() && scene.edit.frame_before.is_none());
        let shape = hover.and_then(|layer| hover_shape(scene, layer, transforms.get(layer).copied().flatten()));
        let _ = HoverOutline::new("Layer under the pointer", shape).show_at(ui, body.rect);
        if let Some(Gesture::Marquee { rect: Some(rect), .. }) = &scene.edit.gesture {
            let _ = Marquee::rect("Selection rectangle", *rect).look(MarqueeLook::Band).show_at(ui, body.rect);
        }
        selection_box(ui, body.rect, scene, &transforms);
        // What the selected layer occludes, or what occludes it (`occlusion.rs`).
        crate::occlusion::paint(ui, scene, body.rect);
        if let Some(pass) = tool_pass(&body.env) {
            let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
            let mut picker = Picker { scene: &mut *scene };
            reported = ToolHost::new().momentary(&mut momentary).run(ui, &pass, &mut picker).view;
            scene.momentary = momentary;
        }
        paint(ui, scene, space);
    });
    if let Some(next) = reported {
        scene.view = next;
    }
}

/// The selection box: the framework's transform box over the selection's bounds, its events turned into the shown
/// change and, on release, one stored change.
fn selection_box(ui: &mut Ui, rect: egui::Rect, scene: &mut Scene, transforms: &[Option<Affine>]) {
    let Some(bounds) = scene.selection_rect(transforms) else {
        scene.edit.frame_before = None;
        return;
    };
    // At rest the box is the selection's bounds; during its own drag it is what the drag made.
    if scene.edit.frame_before.is_none() {
        scene.edit.frame = BoxState::from_rect(bounds);
    }
    let start = scene.edit.frame_before.map_or(bounds, |before| DocRect::from_points(before.quad[0], before.quad[2]));
    let shown = TransformBox::new("Selection", Bind::bound(&mut scene.edit.frame), start, 0.0)
        .rules(box_rules())
        .rotate_zone(RotateZone::Band)
        .inside_moves(false)
        .reference_point(false)
        .show_at(ui, rect);
    for event in shown.edit.events.iter() {
        match event {
            EditEvent::Begin { before, .. } => scene.edit.frame_before = Some(*before.or(&BoxState::from_rect(bounds))),
            EditEvent::Update { value, .. } => {
                let before = scene.edit.frame_before.unwrap_or(BoxState::from_rect(bounds));
                scene.show_live(delta_of(&before, value));
            }
            EditEvent::Commit { before, after, .. } | EditEvent::Set { before, after, .. } => {
                let before = match before {
                    Mixed::Same(before) => *before,
                    Mixed::Mixed => scene.edit.frame_before.unwrap_or(BoxState::from_rect(bounds)),
                };
                scene.show_live(delta_of(&before, after));
                scene.end_live(true);
                scene.edit.frame_before = None;
            }
            EditEvent::Cancel { .. } => {
                scene.end_live(false);
                scene.edit.frame_before = None;
            }
            _ => {}
        }
    }
}

/// What the hover outline traces: the layer's lines when they are few, else its bounds.
fn hover_shape(scene: &Scene, layer: usize, m: Option<Affine>) -> Option<HoverShape> {
    const TRACED: usize = 20_000;
    let bounds = scene.plot.layer_bounds.get(layer).copied().flatten()?;
    let m = m.unwrap_or(Affine::IDENTITY);
    if scene.plot.layer_vertices.get(layer).copied().unwrap_or(0) > TRACED {
        return Some(HoverShape::Rect(m.transform_rect_bbox(bounds)));
    }
    let mut path = BezPath::new();
    for line in scene.plot.lines.iter().filter(|line| line.layer == layer) {
        path.move_to(m * line.points[0]);
        for p in &line.points[1..] {
            path.line_to(m * *p);
        }
    }
    Some(HoverShape::Path(path))
}

/// The paper and the lines; a layer being moved or waiting for the engine is drawn through its transform.
fn paint(ui: &Ui, scene: &Scene, space: craft::ui::canvas::CanvasSpace) {
    let plot = &scene.plot;
    let corners = space.view.quad(DocRect::from_origin_size(Point::ORIGIN, plot.bed));
    let paper = Shape::convex_polygon(corners.to_vec(), PAPER, Stroke::NONE);
    if lines::available() {
        let mut shapes = vec![paper];
        let frame = gpu_lines(scene, &space);
        if !frame.is_empty() {
            shapes.push(frame.callback(space.view.rect));
        }
        shapes.extend(crate::gallery::overlay_shapes(scene, &|x, y| space.view.to_screen(Point::new(x, y))));
        space.paint_picture(ui.ctx(), shapes);
    } else {
        let mut shapes = shape_lines(scene, &space, paper);
        shapes.extend(crate::gallery::overlay_shapes(scene, &|x, y| space.view.to_screen(Point::new(x, y))));
        space.paint_picture(ui.ctx(), shapes);
    }
}

/// The lines for the GPU renderer: each drawn layer's run through the view and its display transform, its chunks
/// culled to the view. A layer being dragged in the inspector shows its preview in place of its resolved lines.
fn gpu_lines(scene: &Scene, space: &craft::ui::canvas::CanvasSpace) -> lines::Frame {
    let plot = &scene.plot;
    let shown = space.view.visible();
    let transforms = scene.shown_transforms();
    let ppp = f64::from(space.pixels_per_point);
    let to_px = Affine::scale(ppp) * space.view.affine();
    // The pen's width on screen, at least one device pixel, as the egui shapes drew it.
    let width_px = |width_mm: f64| (width_mm * space.view.zoom * ppp).max(1.0);
    let mut frame = lines::Frame::new();
    let mut add = |geometry: &Arc<Geometry>, run: &lines::Run| {
        if !scene.drawn(run.layer) {
            return;
        }
        let m = transforms.get(run.layer).copied().flatten();
        frame.add(geometry, run, m.map_or(to_px, |m| to_px * m), width_px(run.width_mm()), m, shown);
    };
    let preview = scene.preview.as_ref();
    let mut previewed = false;
    for run in &plot.geometry.runs {
        match preview {
            Some((layer, _, geometry)) if *layer == run.layer => {
                previewed = true;
                for run in &geometry.runs {
                    add(geometry, run);
                }
            }
            _ => add(&plot.geometry, run),
        }
    }
    // A layer that had no lines before its preview: on top, as the egui shapes drew previews.
    if let Some((_, _, geometry)) = preview.filter(|_| !previewed) {
        for run in &geometry.runs {
            add(geometry, run);
        }
    }
    frame
}

/// The lines as egui shapes, tessellated on the CPU each frame: the fallback without the GPU renderer.
fn shape_lines(scene: &Scene, space: &craft::ui::canvas::CanvasSpace, paper: Shape) -> Vec<Shape> {
    let plot = &scene.plot;
    let shown = space.view.visible();
    let transforms = scene.shown_transforms();
    let mut shapes = Vec::with_capacity(plot.lines.len() + 1);
    shapes.push(paper);
    // A layer being dragged in the inspector shows its preview in place of its resolved lines.
    let (previewed, candidate) = match &scene.preview {
        Some((layer, lines, _)) => (Some(*layer), lines.as_slice()),
        None => (None, [].as_slice()),
    };
    let stored = plot.lines.iter().filter(|line| Some(line.layer) != previewed);
    for line in stored.chain(candidate) {
        // Hidden layers and lines outside the view are not drawn.
        if !scene.layers.get(line.layer).is_some_and(|layer| layer.visible) {
            continue;
        }
        let m = transforms.get(line.layer).copied().flatten();
        let bounds = m.map_or(line.bounds, |m| m.transform_rect_bbox(line.bounds));
        if !bounds.overlaps(shown) {
            continue;
        }
        let points: Vec<Pos2> = match m {
            Some(m) => line.points.iter().map(|p| space.view.to_screen(m * *p)).collect(),
            None => line.points.iter().map(|p| space.view.to_screen(*p)).collect(),
        };
        let width = ((line.width_mm * space.view.zoom) as f32).max(1.0 / space.pixels_per_point);
        shapes.push(Shape::line(points, Stroke::new(width, line.color)));
    }
    shapes
}
