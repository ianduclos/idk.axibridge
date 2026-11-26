//! The pen tools on the canvas: the Pen (Bézier anchors into a `pen` layer) and Draw (freehand strokes into a
//! `drawing` layer).
//!
//! The gestures are the Craft libraries' own, not a port of the web app's JavaScript:
//!
//! - The path being drawn is `craft::draw`'s [`PenTool`]: a click adds a corner anchor, a drag pulls out symmetric
//!   handles (⌥ during the drag breaks the pair, ⇧ snaps to 45°, Space moves the anchor), a press on the last anchor
//!   retracts its out handle, a press on the first anchor closes the path, a press on an open end of the selected pen
//!   layer continues that line. Enter ends the path open; Backspace or Delete, and Undo, take back the last anchor.
//! - The selected pen layer's anchors are shown and edited by `craft::draw`'s [`BezierOverlay`], with the tool each
//!   pass's keys select ([`PathMode::resolve`] for the Pen, Photoshop's table): with nothing held a click on a line
//!   adds an anchor (Auto Add); ⌘ is Direct Selection (drag anchors, handles and lines, a curved line bends, a straight
//!   one moves; marquee; Delete removes the selected anchors); ⌥ is Convert Point.
//! - Over that, this app's own handling (`pen_hand.rs`, Ian's decisions of 2026-11-23): a click on an inner anchor
//!   selects it (Delete or Backspace removes it), a double click flips it between corner and smooth, ⌃ drags one arm
//!   alone, ⇧ snaps to 15°, and a rubber band runs from the last anchor to the pointer.
//!
//! The document owns the layer. Every stored change is one of the document's existing operations, exactly the web
//! pen's requests: a finished path is appended to the selected pen layer with one `regenerate` (no coalesce: one undo
//! step), or makes a new pen layer (`add_generator_layer`); an edit of the layer's anchors is one coalesced run of
//! `regenerate`s with a token of its own (`coalesce: "<token>"`), live while the pointer moves and one undo step for
//! the gesture. The draft itself (the anchors placed before the path is finished) is the window's, never history.
//!
//! The anchors are edited where the ink shows, on the bed: a layer's subpaths are read and written through its
//! placement (its group's world transform times its own), as the web app's `pen_space.js` does. Subpaths an edit
//! leaves alone are written back verbatim.

use crate::Scene;
use crate::server::{Change, Pick, ProjectLayer};
use craft::behavior::{CancelReason, EditEvent, PointerButton};
use craft::draw::ui::pen::{
    AnchorDelete, BezierOverlay, EditPath, EditSubpath, HandleSide, HandlesShown, Knot, KnotRef, PathMode, PathOptionsSettings, PathSelection,
    PenDraft, PenEnd, PenEvent, PenStyle, PenTool,
};
use craft::ui::canvas::{CanvasTool, ToolAction, ToolContext, ToolHost, ToolPass, ToolPath, ToolPointer};
use craft::ui::contract::{Bind, Show as _};
use craft::ui::primitives::{Draw, PaintShape, StrokeWidth};
use craft_behavior::kurbo::{Affine, Point};
use craft_behavior::{Cursor, CursorIcon};
use egui::{Pos2, Ui};
use serde_json::{Map, Value, json};

/// The Pen's Sketch mode (`pen_sketch.rs`), a child module so it shares the pen's private state.
#[path = "pen_sketch.rs"]
pub(crate) mod sketch;

/// The Pen's own handling over the Craft pen (`pen_hand.rs`): a click selects a point, double click flips it, ⌃ drags
/// one arm, ⇧ snaps to 15°, the rubber band.
#[path = "pen_hand.rs"]
pub(crate) mod hand;

/// The canvas tool the window runs.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Tool {
    /// Select and place layers (`canvas.rs`'s picker).
    #[default]
    Select,
    /// Bézier anchors into a pen layer.
    Pen,
    /// Freehand strokes into a drawing layer.
    Draw,
    /// A rectangle, an ellipse or a line from a drag.
    Shape(ShapeKind),
    /// A straight cut across the selected pen layer.
    Knife,
    /// A click fills the face under it (`fill.rs`).
    Fill,
}

impl Tool {
    pub fn word(self) -> &'static str {
        match self {
            Tool::Select => "select",
            Tool::Pen => "pen",
            Tool::Draw => "draw",
            Tool::Shape(_) => "shape",
            Tool::Knife => "knife",
            Tool::Fill => "fill",
        }
    }
}

/// The overlay's key for the selected pen layer, and for the draft when the overlay edits it (⌘ while drawing).
const LAYER_KEY: u64 = 1;
const DRAFT_KEY: u64 = 2;
/// The default bed, in millimetres. A freehand point is kept on the DOCUMENT's bed (`scene.plot.bed`;
/// `drawing.py` clamps the same way).
const BED: (f64, f64) = (300.0, 218.0);

/// What the pen keeps between passes.
pub struct PenState {
    pub tool: PenTool,
    /// The draft as the pen last reported it; `None` between drafts.
    draft: Option<EditSubpath>,
    /// The draft continues this subpath of the target layer (a press on one of its open ends).
    resumed: Option<Resumed>,
    /// The target layer's subpaths on the bed, as the overlay edits them.
    paths: Vec<EditPath>,
    /// The target layer's subpaths on the bed as its params hold them, and the params' subpath objects.
    base: Vec<EditSubpath>,
    base_json: Vec<Value>,
    /// The pen layer edited: its id and its placement (bed = placement · params).
    target: Option<(String, Affine)>,
    selection: PathSelection,
    /// An overlay gesture is running; its coalesce token, and whether a change of it was sent.
    overlay_live: bool,
    token: u64,
    sent: bool,
    /// The newest coalesced change not yet sent (one at a time, as the web pen's queue): layer, params, token.
    outbox: Option<(String, Map<String, Value>, String)>,
    /// A finished path shown until the document's drawing has it.
    landing: Option<EditSubpath>,
    /// Commits made by the draft that just finished, for going back to Select.
    committed: bool,
    /// A press inside the close ring, moved onto the first anchor by this much (`PenHost`).
    snap: Option<egui::Vec2>,
    /// The paths stored by the pen in this session, for `ui.inspect`.
    pub stored: u32,
    /// A finished draft the document was not given (`Scene::reseed_refused`).
    refused: Option<EditSubpath>,
    /// The click slop the pen last saw, for the pass's own hit tests before the tools run (`hand`).
    reach: f32,
    /// The press the pen's host holds across passes, and a ⌃ arm drag (`hand`).
    hold: hand::Hold,
    arm: Option<hand::ArmRun>,
    /// The point the last click selected: a second click on it in a double click flips it (a click that added the
    /// point and a click on it are no double click on a point).
    last_pick: Option<KnotRef>,
    /// Points flipped by a double click and arms dragged with ⌃ in this session, for `ui.inspect`.
    flips: u32,
    arms: u32,
}

/// Where [`Scene::commit_subpath`] stored a subpath.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Committed {
    /// A new pen layer (its id comes with the document's answer: it is the layer selected then).
    NewLayer,
    /// One more subpath of this pen layer, at this index.
    Appended(String, usize),
    /// An add or subtract op on this layer (now a shape layer).
    ShapeOp(String),
}

#[derive(Clone)]
struct Resumed {
    layer: String,
    subpath: usize,
    /// The knot of the subpath (as the layer holds it) that was continued.
    end: usize,
    /// The subpath as it was, in drawing order (the continued end last).
    before: EditSubpath,
}

impl Default for PenState {
    fn default() -> Self {
        PenState {
            tool: PenTool::new(),
            draft: None,
            resumed: None,
            paths: Vec::new(),
            base: Vec::new(),
            base_json: Vec::new(),
            target: None,
            selection: PathSelection::default(),
            overlay_live: false,
            token: 0,
            sent: false,
            outbox: None,
            landing: None,
            committed: false,
            snap: None,
            stored: 0,
            refused: None,
            reach: 6.0,
            hold: hand::Hold::None,
            arm: None,
            last_pick: None,
            flips: 0,
            arms: 0,
        }
    }
}

impl PenState {
    /// The draft's anchors, for `ui.inspect`.
    pub fn draft_len(&self) -> usize {
        self.draft.as_ref().map_or(0, |d| d.knots.len())
    }

    /// Whether a pen gesture or a change of one is still going: live sync waits for it.
    pub fn busy(&self) -> bool {
        self.overlay_live || self.outbox.is_some()
    }

    pub fn target(&self) -> Option<&str> {
        self.target.as_ref().map(|(id, _)| id.as_str())
    }

    /// The target's subpaths on the bed, for `ui.inspect`: per subpath its anchors `[x, y]` and whether it is closed.
    pub fn report(&self) -> Value {
        let subs: Vec<Value> = self
            .paths
            .iter()
            .flat_map(|p| p.subpaths.iter())
            .map(|s| json!({ "closed": s.closed, "anchors": s.knots.iter().map(|k| [k.anchor.x, k.anchor.y]).collect::<Vec<_>>() }))
            .collect();
        let draft = self.draft.as_ref().map(|d| d.knots.iter().map(|k| [k.anchor.x, k.anchor.y]).collect::<Vec<_>>());
        let selected: Vec<[usize; 2]> =
            if self.selection.path == Some(LAYER_KEY) { self.selection.anchors.iter().map(|k| [k.subpath, k.knot]).collect() } else { Vec::new() };
        let joins: Vec<Vec<bool>> = self.paths.iter().flat_map(|p| p.subpaths.iter()).map(|s| s.knots.iter().map(|k| k.smooth).collect()).collect();
        json!({ "target": self.target(), "subpaths": subs, "draft": draft, "live": self.overlay_live, "stored": self.stored, "selected": selected,
                "smooth": joins, "flips": self.flips, "arms": self.arms, "hold": format!("{:?}", self.hold) })
    }
}

/// What the freehand tool keeps between passes.
#[derive(Default)]
pub struct Freehand {
    /// The stroke being drawn, on the bed: `[x, y, t]`, `t` seconds since the press.
    stroke: Vec<[f64; 3]>,
    start: f64,
    pressing: bool,
    /// A finished stroke the pass hands to the document.
    done: Option<Vec<[f64; 3]>>,
    /// A stored stroke shown until the document's drawing has it.
    landing: Option<Vec<[f64; 3]>>,
    /// Escape with no stroke running: the pass leaves the tool.
    escaped: bool,
    pub stored: u32,
}

// -- the subpaths' two frames ---------------------------------------------------------------------------------------

fn pair(v: Option<&Value>) -> Option<(f64, f64)> {
    let a = v?.as_array()?;
    Some((a.first()?.as_f64()?, a.get(1)?.as_f64()?))
}

/// A subpath of a pen layer's params (`PenSubpath`: anchors with handle deltas) as knots on the bed through `m`.
fn subpath_of(v: &Value, m: &Affine) -> EditSubpath {
    let closed = v.get("closed").and_then(Value::as_bool).unwrap_or(false);
    let mut knots = Vec::new();
    for a in v.get("anchors").and_then(Value::as_array).into_iter().flatten() {
        let (Some(x), Some(y)) = (a.get("x").and_then(Value::as_f64), a.get("y").and_then(Value::as_f64)) else { continue };
        let inh = pair(a.get("in_handle"));
        let outh = pair(a.get("out_handle"));
        let p = Point::new(x, y);
        let in_ctrl = inh.map_or(p, |(dx, dy)| Point::new(x + dx, y + dy));
        let out_ctrl = outh.map_or(p, |(dx, dy)| Point::new(x + dx, y + dy));
        let smooth = match a.get("join").and_then(Value::as_str) {
            Some("corner") => false,
            Some(_) => true,
            // No join written (an old path): smooth when both arms lie on one line through the anchor, as `classifyJoin`.
            None => match (inh, outh) {
                (Some(i), Some(o)) => {
                    let cross = i.0 * o.1 - i.1 * o.0;
                    let dot = i.0 * o.0 + i.1 * o.1;
                    let scale = (i.0.hypot(i.1) * o.0.hypot(o.1)).max(1e-12);
                    dot < 0.0 && (cross / scale).abs() < 1e-3
                }
                _ => false,
            },
        };
        knots.push(Knot::new(*m * p, *m * in_ctrl, *m * out_ctrl, smooth));
    }
    EditSubpath::new(knots, closed)
}

/// The subpath `s` on the bed as params in the layer's frame (`inverse` is the placement's inverse), keeping the keys
/// of `like` that are not anchors. A subpath edited here is a plain Bézier line (`kind` "bezier").
fn subpath_json(s: &EditSubpath, inverse: &Affine, like: Option<&Value>) -> Value {
    let anchors: Vec<Value> = s
        .knots
        .iter()
        .map(|k| {
            let p = *inverse * k.anchor;
            let arm = |side: HandleSide| -> Value {
                if k.retracted(side) {
                    return Value::Null;
                }
                let h = *inverse * k.handle(side);
                json!([h.x - p.x, h.y - p.y])
            };
            let (inh, outh) = (arm(HandleSide::In), arm(HandleSide::Out));
            let join = if !k.smooth {
                "corner"
            } else {
                let (li, lo) = (k.in_ctrl.distance(k.anchor), k.out_ctrl.distance(k.anchor));
                if (li - lo).abs() < 1e-9 { "symmetric" } else { "smooth" }
            };
            json!({ "x": p.x, "y": p.y, "in_handle": inh, "out_handle": outh, "join": join })
        })
        .collect();
    let mut out = like.and_then(Value::as_object).cloned().unwrap_or_default();
    out.insert("anchors".into(), Value::Array(anchors));
    out.insert("closed".into(), json!(s.closed));
    if out.get("kind").and_then(Value::as_str) == Some("curvature") {
        out.insert("kind".into(), json!("bezier"));
    }
    Value::Object(out)
}

/// A subpath with its knots in the other order: each knot's handles swap sides.
fn reversed(s: &EditSubpath) -> EditSubpath {
    let knots = s.knots.iter().rev().map(|k| Knot::new(k.anchor, k.out_ctrl, k.in_ctrl, k.smooth)).collect();
    EditSubpath::new(knots, s.closed)
}

fn placement(t: &crate::server::Affine) -> Affine {
    Affine::new([t.a, t.b, t.c, t.d, t.e, t.f])
}

// -- the scene's side -----------------------------------------------------------------------------------------------

impl Scene {
    /// The lead selected layer when it is a layer of `module` the pen can edit: its id and its placement on the bed.
    fn tool_target(&self, module: &str) -> Option<(String, Affine)> {
        if self.group_lead {
            return None;
        }
        let at = *self.selected.last()?;
        let layer = self.layers.get(at)?;
        if !is_module(layer, module) {
            return None;
        }
        let m = self.world_of(layer.group_id.as_deref()) * placement(&layer.transform);
        // A placement that squashes the layer flat cannot be edited through (the web pen draws a new layer then).
        (m.determinant().abs() > 1e-9).then(|| (layer.id.clone(), m))
    }

    /// Switches the canvas tool. Leaving the Pen with a path of two anchors or more stores it (the anchors are the
    /// user's work, as the Craft pen and the web pen both keep them); a shorter one is dropped.
    pub fn set_tool(&mut self, tool: Tool) {
        if tool == self.tool {
            return;
        }
        if self.tool == Tool::Pen {
            if let Some(draft) = self.pen.draft.take() {
                if draft.knots.len() >= 2 {
                    self.store_draft(draft);
                }
            }
            self.pen.resumed = None;
            let _ = self.pen.tool.draft(None);
            self.pen.selection = PathSelection::default();
            self.pen.hold = hand::Hold::None;
            self.pen.arm = None;
            self.modes.sketch.end_refit();
        }
        if self.tool == Tool::Draw {
            self.draw.stroke.clear();
            self.draw.pressing = false;
        }
        self.shape.start = None;
        self.knife.start = None;
        if self.tool == Tool::Fill {
            self.fill.reset();
        }
        self.tool = tool;
        self.status = format!("{} tool", tool.word());
    }

    /// Close Path (C, or Shift+Enter while drawing): the draft closes, whatever the pointer is over, and is stored as
    /// Enter stores it (one undo step); then back to Select unless Repeat is on. False with no draft of two anchors.
    pub fn close_draft(&mut self) -> bool {
        if self.tool != Tool::Pen {
            return false;
        }
        let Some(mut draft) = self.pen.draft.take().filter(|d| d.knots.len() >= 2) else {
            self.status = "Close Path: place at least two points first".into();
            return false;
        };
        draft.closed = true;
        // The host ends the draft itself: the Craft pen drops its run with no event.
        let _ = self.pen.tool.draft(None);
        self.store_draft(draft);
        if self.pen.refused.is_some() {
            self.reseed_refused();
            return false;
        }
        self.pen.committed = false;
        if !self.repeat {
            self.set_tool(Tool::Select);
        }
        self.status = "path closed".into();
        true
    }

    /// Edit › Undo while a tool holds work of its own: the Pen takes back the last anchor of its draft. Returns
    /// whether the tool used it (else the document undoes).
    pub fn tool_undo(&mut self) -> bool {
        self.tool == Tool::Pen && self.pen.draft.is_some() && self.pen.tool.remove_last()
    }

    /// Edit › Redo while the pen draws a path does nothing (the web pen's rule); else the document redoes.
    pub fn tool_redo_blocked(&self) -> bool {
        self.tool == Tool::Pen && self.pen.draft.is_some()
    }

    /// Edit › Delete under the Pen: the anchors selected on the pen layer go (one undo step); the layers stay.
    pub fn tool_delete(&mut self) -> bool {
        if matches!(self.tool, Tool::Select | Tool::Shape(_) | Tool::Knife | Tool::Fill) {
            return false;
        }
        if self.tool == Tool::Pen && self.pen.selection.path == Some(LAYER_KEY) && !self.pen.selection.anchors.is_empty() {
            let delete = AnchorDelete::new(LAYER_KEY, self.pen.selection.anchors.clone(), true);
            self.delete_anchors(&delete);
        }
        true
    }

    /// Sends the waiting coalesced pen change once the document has answered the last one (one at a time, so a
    /// fast drag never queues a backlog; the last frame of a gesture is always sent).
    pub fn pen_flush(&mut self, ctx: &egui::Context) {
        if self.pen.outbox.is_none() {
            return;
        }
        if self.worker.pending() > 0 {
            ctx.request_repaint_after(std::time::Duration::from_millis(15));
            return;
        }
        if let Some((layer, params, token)) = self.pen.outbox.take() {
            self.pen.sent = true;
            let body = json!({ "params": params, "coalesce": token });
            self.call("POST", format!("/api/layers/{layer}/regenerate"), body, "pen edit", Pick::Keep);
        }
    }

    /// The params of the target layer with its subpaths replaced by `subs` (on the bed). Subpaths equal to what the
    /// params held are kept as they were written.
    fn pen_params(&self, layer: &ProjectLayer, m: &Affine, subs: &[EditSubpath]) -> Map<String, Value> {
        let inverse = m.inverse();
        let mut params = layer.source.params.clone().unwrap_or_default();
        let list: Vec<Value> = subs
            .iter()
            .enumerate()
            .filter(|(_, s)| !s.knots.is_empty())
            .map(|(i, s)| match (self.pen.base.get(i), self.pen.base_json.get(i)) {
                (Some(old), Some(json)) if old == s => json.clone(),
                (_, like) => subpath_json(s, &inverse, like),
            })
            .collect();
        params.insert("subpaths".into(), Value::Array(list));
        params
    }

    /// A finished draft: the subpath it continued is replaced, or it is appended to the selected pen layer, or it
    /// makes a new pen layer, which is selected. One undo step.
    fn store_draft(&mut self, draft: EditSubpath) {
        if let Some(resumed) = self.pen.resumed.take() {
            if draft == resumed.before {
                return;
            }
            let Some(at) = self.layer_at(&resumed.layer) else { return };
            let layer = self.layers[at].clone();
            let m = self.world_of(layer.group_id.as_deref()) * placement(&layer.transform);
            let mut subs = self.pen.base.clone();
            if resumed.subpath < subs.len() {
                subs[resumed.subpath] = draft.clone();
            }
            let params = self.pen_params(&layer, &m, &subs);
            self.call("POST", format!("/api/layers/{}/regenerate", layer.id), json!({ "params": params }), "path continued", Pick::Keep);
        } else if draft.knots.len() < 2 {
            return;
        } else if self.commit_subpath(&draft, &|inverse| subpath_json(&draft, inverse, None)).is_none() {
            // Subtract with nothing to bite into: the draft stays the user's (`reseed_refused`).
            self.pen.refused = Some(draft);
            return;
        }
        self.pen.stored += 1;
        self.pen.committed = true;
        self.pen.landing = Some(draft);
    }

    /// A finished subpath on the bed (`bed`), stored as the web pen's `commitPenSubpath` stores it. With Subtract on:
    /// a `subtract` shape op on the selected pen, shape or brush layer (a pen or brush layer converts to a shape layer
    /// in the same undo step), or nothing at all when no such layer is selected (the status says so). Else: an `add`
    /// shape op on a selected shape or brush layer, one more subpath of the selected pen layer (Subtract off, the pen
    /// layer keeps its subpaths), or a new pen layer, which is selected. One undo step. `local` writes the subpath in a
    /// layer's frame given the inverse of its placement (the identity for a new layer).
    pub(crate) fn commit_subpath(&mut self, bed: &EditSubpath, local: &dyn Fn(&Affine) -> Value) -> Option<Committed> {
        let target = self.tool_target_of(&["pen", "shape", "brush"]);
        let done = match target {
            None if self.subtract => {
                self.status = "subtract: nothing to bite into, select a pen, brush or shape layer".to_owned();
                return None;
            }
            None => {
                let sub = local(&Affine::IDENTITY);
                self.call("POST", "/api/layers/generate", json!({ "module": "pen", "params": { "subpaths": [sub] } }), "pen layer", Pick::Layer);
                Committed::NewLayer
            }
            Some((id, m, module)) if module == "pen" && !self.subtract => {
                let at = self.layer_at(&id).expect("the target is a layer");
                let layer = self.layers[at].clone();
                let mut subs = self.pen.base.clone();
                let index = subs.len();
                subs.push(bed.clone());
                let mut params = self.pen_params(&layer, &m, &subs);
                // The new subpath as `local` writes it (`pen_params` would write the bed's knots back).
                if let Some(list) = params.get_mut("subpaths").and_then(Value::as_array_mut)
                    && let Some(last) = list.last_mut()
                {
                    *last = local(&m.inverse());
                }
                self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "path added", Pick::Keep);
                Committed::Appended(id, index)
            }
            Some((id, m, _)) => {
                let sub = local(&m.inverse());
                let mode = if self.subtract { "subtract" } else { "add" };
                let op = json!({ "kind": "pen", "mode": mode, "anchors": sub["anchors"], "closed": sub["closed"] });
                self.call("POST", format!("/api/layers/{id}/shape_op"), json!({ "op": op }), if self.subtract { "pen subtract" } else { "pen add" }, Pick::Keep);
                Committed::ShapeOp(id)
            }
        };
        Some(done)
    }

    /// A draft the document was not given (Subtract with no layer to bite into) goes back to the pen, open, so the
    /// anchors placed are not lost: select a layer and finish it again, or press E to add it instead.
    pub(crate) fn reseed_refused(&mut self) {
        let Some(mut draft) = self.pen.refused.take() else { return };
        draft.closed = false;
        let kept = draft.knots.len();
        let _ = self.pen.tool.draft(Some(PenDraft::Own(&draft))).kept(kept);
        self.pen.draft = Some(draft);
    }

    /// The overlay's edit of the target layer's subpaths, as one change of the coalesced run (sent when the document
    /// is ready, `pen_flush`), or, `alone`, as one change of its own.
    fn send_layer_edit(&mut self, paths: &[EditPath], alone: bool) {
        let Some((id, m)) = self.pen.target.clone() else { return };
        let Some(at) = self.layer_at(&id) else { return };
        let Some(path) = paths.iter().find(|p| p.key == LAYER_KEY) else { return };
        let layer = self.layers[at].clone();
        let params = self.pen_params(&layer, &m, &path.subpaths);
        if alone {
            self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "pen edit", Pick::Keep);
        } else {
            self.pen.outbox = Some((id, params, format!("pen-{}", self.pen.token)));
        }
    }

    /// Delete Anchor Point on the layer or the draft: the anchors go, the line closes over them; a subpath left with
    /// fewer than two anchors goes too.
    fn delete_anchors(&mut self, delete: &AnchorDelete) {
        let mut anchors = delete.anchors.clone();
        anchors.sort_by(|a, b| (b.subpath, b.knot).cmp(&(a.subpath, a.knot)));
        if delete.path == DRAFT_KEY {
            if let Some(mut draft) = self.pen.draft.clone() {
                for r in &anchors {
                    draft.remove_knot(r.knot);
                }
                let _ = self.pen.tool.replace(&draft);
            }
            return;
        }
        let mut paths = self.pen.paths.clone();
        let Some(path) = paths.iter_mut().find(|p| p.key == LAYER_KEY) else { return };
        for r in &anchors {
            if let Some(sub) = path.subpaths.get_mut(r.subpath) {
                sub.remove_knot(r.knot);
            }
        }
        for sub in &mut path.subpaths {
            if sub.knots.len() < 2 {
                sub.knots.clear();
            }
        }
        self.pen.selection = PathSelection::default();
        self.pen.paths = paths.clone();
        self.send_layer_edit(&paths, true);
    }

    /// Reads the target layer's subpaths again, unless an edit of them is on its way to the document.
    fn refresh_pen_paths(&mut self) {
        let target = self.tool_target("pen");
        if target.as_ref().map(|t| &t.0) != self.pen.target.as_ref().map(|t| &t.0) {
            self.pen.selection = PathSelection::default();
        }
        let waiting = self.pen.busy() || self.worker.pending() > 0;
        if waiting && target.as_ref().map(|t| &t.0) == self.pen.target.as_ref().map(|t| &t.0) {
            return;
        }
        self.pen.target = target.clone();
        self.pen.base.clear();
        self.pen.base_json.clear();
        if let Some((id, m)) = &target {
            let layer = &self.layers[self.layer_at(id).expect("the target is a layer")];
            let subs = layer.source.params.as_ref().and_then(|p| p.get("subpaths")).and_then(Value::as_array).cloned().unwrap_or_default();
            self.pen.base = subs.iter().map(|s| subpath_of(s, m)).collect();
            self.pen.base_json = subs;
        }
        // While a draft continues a subpath, the overlay leaves that subpath to the draft.
        let mut shown = self.pen.base.clone();
        if let Some(r) = &self.pen.resumed
            && let Some(s) = shown.get_mut(r.subpath)
        {
            *s = EditSubpath::default();
        }
        self.pen.paths = if target.is_some() { vec![EditPath::new(LAYER_KEY, shown).copies(false)] } else { Vec::new() };
        if self.worker.pending() == 0 {
            self.pen.landing = None;
            self.draw.landing = None;
        }
    }

    /// A finished freehand stroke: appended to the selected drawing layer (one undo step), or a new drawing layer.
    fn store_stroke(&mut self, stroke: Vec<[f64; 3]>) {
        let bed = (self.plot.bed.width, self.plot.bed.height);
        let clamp = |p: [f64; 3]| [p[0].clamp(0.0, bed.0), p[1].clamp(0.0, bed.1), p[2].max(0.0)];
        match self.tool_target("drawing") {
            Some((id, m)) => {
                let inverse = m.inverse();
                let local: Vec<Value> = stroke
                    .iter()
                    .map(|p| {
                        let q = inverse * Point::new(p[0], p[1]);
                        json!(clamp([q.x, q.y, p[2]]))
                    })
                    .collect();
                let at = self.layer_at(&id).expect("the target is a layer");
                let mut params = self.layers[at].source.params.clone().unwrap_or_default();
                let mut strokes = params.get("strokes").and_then(Value::as_array).cloned().unwrap_or_default();
                strokes.push(Value::Array(local));
                params.insert("strokes".into(), Value::Array(strokes));
                self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "stroke added", Pick::Keep);
            }
            None => {
                let points: Vec<Value> = stroke.iter().map(|p| json!(clamp(*p))).collect();
                let params = self.brush_params(json!({ "strokes": [points] }));
                self.call("POST", "/api/layers/generate", json!({ "module": "drawing", "params": params }), "drawing layer", Pick::Layer);
            }
        }
        self.draw.stored += 1;
        self.draw.landing = Some(stroke);
    }

    /// The pen's events of a pass: the draft the window holds, a continued line, a finished path stored.
    /// `events` are those the pass's [`PenHost`] already drained from the tool (to paint the draft as it is); any the
    /// tool raised since follow them.
    fn take_pen_events(&mut self, mut events: Vec<PenEvent>, escaped: bool) {
        let mut back_to_select = false;
        events.extend(self.pen.tool.take_events());
        for event in events {
            match event {
                PenEvent::Edit(EditEvent::Update { value, .. }) => self.pen.draft = Some(value),
                PenEvent::Edit(EditEvent::Commit { after, .. }) => {
                    self.pen.draft = Some(after.clone());
                    // Escape during a press interrupts the draft, which the Craft pen keeps: here Escape cancels.
                    if !escaped {
                        self.store_draft(after);
                    }
                }
                PenEvent::Edit(EditEvent::Cancel { .. }) => {}
                PenEvent::Edit(_) => {}
                PenEvent::Finished(end) => {
                    self.pen.draft = None;
                    self.pen.resumed = None;
                    if std::mem::take(&mut self.pen.committed) && matches!(end, PenEnd::Submit | PenEnd::Closed) && !self.repeat {
                        back_to_select = true;
                    }
                }
                PenEvent::Resumed(path, knot) => {
                    if path != LAYER_KEY {
                        continue;
                    }
                    let Some((id, _)) = self.pen.target.clone() else { continue };
                    let Some(sub) = self.pen.base.get(knot.subpath).cloned() else { continue };
                    // The end pressed goes last: the draft carries on from it.
                    let draft = if knot.knot == 0 && sub.knots.len() > 1 { reversed(&sub) } else { sub };
                    self.pen.resumed = Some(Resumed { layer: id, subpath: knot.subpath, end: knot.knot, before: draft.clone() });
                    let kept = draft.knots.len();
                    let _ = self.pen.tool.draft(Some(PenDraft::Own(&draft))).kept(kept);
                    self.pen.draft = Some(draft);
                    self.status = "continuing the line".to_owned();
                }
                _ => {}
            }
        }
        if back_to_select {
            self.set_tool(Tool::Select);
        }
        self.reseed_refused();
    }

    /// The overlay's report: edits of the layer's subpaths (live, one coalesced run per gesture), of the draft, the
    /// anchors it asks to delete or insert, and its selection.
    fn take_overlay(&mut self, out: craft::draw::ui::pen::BezierOutput, before: &[EditPath]) {
        if let Some(select) = out.select {
            self.pen.selection = select;
        }
        if let Some(delete) = out.delete.as_ref() {
            self.delete_anchors(delete);
        }
        if let Some((key, knot, t)) = out.insert {
            let mut paths = self.pen.paths.clone();
            if let Some(path) = paths.iter_mut().find(|p| p.key == key)
                && let Some(sub) = path.subpaths.get_mut(knot.subpath)
                && sub.insert_at(knot.knot, t).is_some()
            {
                if key == DRAFT_KEY {
                    let draft = sub.clone();
                    let _ = self.pen.tool.replace(&draft);
                } else {
                    self.pen.paths = paths.clone();
                    self.send_layer_edit(&paths, true);
                }
            }
        }
        for event in out.edit.events.iter() {
            let (value, ends) = match event {
                EditEvent::Begin { .. } => {
                    self.pen.overlay_live = true;
                    self.pen.token += 1;
                    self.pen.sent = false;
                    continue;
                }
                EditEvent::Update { value, .. } => (value.clone(), false),
                EditEvent::Commit { after, .. } | EditEvent::Set { after, .. } => (after.clone(), true),
                EditEvent::Cancel { .. } => {
                    self.pen.overlay_live = false;
                    self.pen.outbox = None;
                    if std::mem::take(&mut self.pen.sent) {
                        // The run's changes are one undo step: taking it back puts the layer as it was.
                        self.worker.change(Change::Undo);
                    }
                    self.pen.paths = before.to_vec();
                    continue;
                }
                _ => continue,
            };
            let single = matches!(event, EditEvent::Set { .. });
            if single {
                self.pen.token += 1;
            }
            // The draft's share of the edit goes back to the pen; the layer's to the document.
            if let Some(draft) = value.iter().find(|p| p.key == DRAFT_KEY).and_then(|p| p.subpaths.first()) {
                let _ = self.pen.tool.replace(draft);
            }
            let layer_changed = value.iter().find(|p| p.key == LAYER_KEY) != before.iter().find(|p| p.key == LAYER_KEY);
            self.pen.paths = value.iter().filter(|p| p.key == LAYER_KEY).cloned().collect();
            if layer_changed {
                self.send_layer_edit(&value, single);
            }
            if ends {
                self.pen.overlay_live = false;
            }
        }
    }
}

fn is_module(layer: &ProjectLayer, module: &str) -> bool {
    layer.source.kind == "generator" && layer.source.generator.as_deref() == Some(module)
}

// -- the passes -----------------------------------------------------------------------------------------------------

/// The Craft pen as the canvas runs it, with one change: Escape cancels the draft (the Craft pen ends it and keeps it,
/// as Enter does). Escape with no draft, or during a press, is noted for the pass, which then leaves the tool.
///
/// It also repaints the draft's direction handles: the Craft pen draws those arms in the theme's handle fill, which is
/// white (`overlay.handle_fill`), and white vanishes on the paper. Here they take the pen's line colour, the theme's
/// accent, as the path and the anchor overlay's arms do. To paint the draft as it is this pass (not as the last pass
/// left it), the host drains the tool's events after each input and keeps the newest draft; the pass hands those
/// events on to [`Scene::take_pen_events`].
///
/// And it carries the handling Ian decided on 2026-11-23 (`hand`): a click on a point selects it, double click flips
/// it, ⌃ drags one arm, ⇧ snaps to 15°, the rubber band.
struct PenHost<'a> {
    tool: &'a mut PenTool,
    escaped: &'a mut bool,
    /// A press that landed inside the close ring: how far it was moved onto the first anchor, kept for its drag and
    /// release (the press is the Craft pen's own close, so a small slip is no drag).
    snap: &'a mut Option<egui::Vec2>,
    /// Shift+Enter: close the draft and store it.
    close_now: &'a mut bool,
    /// The draft as the tool shows it now.
    shown: Option<EditSubpath>,
    /// The tool's events, drained after each input.
    events: Vec<PenEvent>,
    /// Subtract is on (the draft is shown dashed over), and E asked to flip it.
    subtract: bool,
    flip_subtract: &'a mut bool,
    /// What lay under the pointer before the press, the press held across passes, and what the input asks for.
    under: hand::Under,
    hold: &'a mut hand::Hold,
    out: hand::HandOut,
    /// The Bézier mode (not Curvature): ⇧ and the rubber band are this host's there.
    bezier: bool,
    /// The Craft pen's Auto Add/Delete as the pass set it.
    auto: bool,
    /// The draft continues an end of the layer and is still that subpath as it was: its end (base indices).
    resumed_end: Option<KnotRef>,
    /// The click slop, for the pass after.
    reach: &'a mut f32,
}

/// The close ring's radius around a draft's first anchor, in screen points: a press inside it closes the path. Craft's
/// own reach is the click slop, a few points.
pub const CLOSE_RING: f32 = 14.0;

impl PenHost<'_> {
    /// The draft's first anchor on screen while a press there would close it: three anchors or more, open.
    fn close_target(&self, cx: &ToolContext<'_>) -> Option<Pos2> {
        let draft = self.shown.as_ref().filter(|d| d.knots.len() >= 3 && !d.closed)?;
        Some(cx.space()?.view.to_screen(draft.knots[0].anchor))
    }

    fn snapped(&self, pointer: &ToolPointer) -> ToolPointer {
        let mut p = *pointer;
        if let Some(by) = *self.snap {
            p.pos += by;
        }
        p
    }

    fn sync(&mut self) {
        for event in self.tool.take_events() {
            match &event {
                PenEvent::Edit(EditEvent::Update { value, .. }) => self.shown = Some(value.clone()),
                PenEvent::Edit(EditEvent::Commit { after, .. }) => self.shown = Some(after.clone()),
                PenEvent::Finished(_) => self.shown = None,
                _ => {}
            }
            self.events.push(event);
        }
    }

    /// A press taken here, not given to the Craft pen.
    fn swallow(&mut self) -> ToolAction {
        *self.hold = hand::Hold::Swallowed;
        ToolAction::Claimed
    }
}

impl CanvasTool for PenHost<'_> {
    fn each_pass(&mut self, cx: &mut ToolContext<'_>) {
        *self.reach = cx.slop;
        self.tool.each_pass(cx);
        self.sync();
    }

    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        *self.snap = None;
        *self.hold = hand::Hold::None;
        let Some(view) = cx.space().map(|s| s.view) else { return self.tool.press(pointer, cx) };
        let reach = cx.slop;
        // ⌃ on an arm: that arm alone (a ⌃-click is the secondary button on macOS; on an arm it is the arm's).
        if let Some(arm) = self.under.arm
            && pointer.mods.ctrl
        {
            self.out.arm.push(hand::ArmStep::Press(arm, pointer.pos));
            *self.hold = hand::Hold::Arm;
            return ToolAction::Claimed;
        }
        if pointer.button != PointerButton::Primary {
            return self.tool.press(pointer, cx);
        }
        // A point of the layer: selected (⇧ adds it or takes it out), never removed; double click flips it.
        if let Some(knot) = self.under.anchor
            && self.shown.is_none()
        {
            self.out.select = Some((knot, pointer.mods.shift, pointer.clicks));
            return self.swallow();
        }
        // Double click on the end a click just continued: that end flips, the continuation is dropped.
        if pointer.clicks >= 2
            && let (Some(end), Some(last)) = (self.resumed_end, self.shown.as_ref().and_then(|d| d.knots.last()))
            && view.to_screen(last.anchor).distance(pointer.pos) <= reach
            && !pointer.mods.cmd
            && !pointer.mods.alt
        {
            self.out.flip = Some(end);
            self.out.discard = true;
            return self.swallow();
        }
        // A plain click on an inner point of the path being drawn removes nothing.
        if self.under.draft_inner && !pointer.mods.cmd && !pointer.mods.alt && !pointer.mods.shift {
            self.out.draft_inner = true;
            return self.swallow();
        }
        // A press inside the close ring lands on the first anchor, where the Craft pen closes the path.
        if !pointer.mods.cmd
            && !pointer.mods.alt
            && let Some(first) = self.close_target(cx)
            && pointer.pos.distance(first) <= CLOSE_RING
        {
            *self.snap = Some(first - pointer.pos);
        }
        let mut at = self.snapped(pointer);
        // ⇧: a new point on a 15° ray from the last one (Craft's own 45° is kept out by letting ⇧ go).
        if self.bezier
            && self.snap.is_none()
            && let Some(shifted) = hand::shifted_press(self.shown.as_ref(), &at, &view, reach)
        {
            at = shifted;
            let _ = self.tool.auto_add_delete(false);
        }
        let closing = self.snap.is_some()
            || self.shown.as_ref().is_some_and(|d| d.knots.len() >= 2 && view.to_screen(d.knots[0].anchor).distance(at.pos) <= reach);
        let action = self.tool.press(&at, cx);
        let _ = self.tool.auto_add_delete(self.auto);
        self.sync();
        // The point whose arm a drag pulls: the first while closing, else the last.
        let pivot = self.shown.as_ref().and_then(|d| if closing { d.knots.first() } else { d.knots.last() }).map(|k| k.anchor);
        *self.hold = hand::Hold::Craft { pivot };
        action
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        match *self.hold {
            hand::Hold::Swallowed => return,
            hand::Hold::Arm => {
                self.out.arm.push(hand::ArmStep::Move(pointer.pos, pointer.mods.shift));
                return;
            }
            _ => {}
        }
        let at = self.snapped(pointer);
        let at = match (*self.hold, cx.space().map(|s| s.view)) {
            (hand::Hold::Craft { pivot }, Some(view)) if self.bezier => hand::shaped_drag(&at, pivot, &view, cx.held(craft::keymap::Key::Space)),
            _ => at,
        };
        self.tool.drag(&at, cx);
        self.sync();
    }

    fn release(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let hold = std::mem::take(self.hold);
        match hold {
            hand::Hold::Swallowed => return,
            hand::Hold::Arm => {
                self.out.arm.push(hand::ArmStep::Release(pointer.pos, pointer.mods.shift));
                return;
            }
            _ => {}
        }
        let at = self.snapped(pointer);
        let at = match (hold, cx.space().map(|s| s.view)) {
            (hand::Hold::Craft { pivot }, Some(view)) if self.bezier => hand::shaped_drag(&at, pivot, &view, cx.held(craft::keymap::Key::Space)),
            _ => at,
        };
        self.tool.release(&at, cx);
        *self.snap = None;
        self.sync();
    }

    fn hover(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.tool.hover(pointer, cx);
        self.sync();
    }

    /// Escape during a press: the Craft pen keeps the draft (its commit follows); the pass drops that commit.
    fn cancel(&mut self, reason: CancelReason, cx: &mut ToolContext<'_>) {
        if matches!(reason, CancelReason::Escape) {
            *self.escaped = true;
        }
        match std::mem::take(self.hold) {
            hand::Hold::Arm => {
                self.out.arm.push(hand::ArmStep::Cancel);
                return;
            }
            hand::Hold::Swallowed => return,
            _ => {}
        }
        self.tool.cancel(reason, cx);
        self.sync();
    }

    fn claims(&self) -> craft::ui::canvas::ToolClaims {
        self.tool.claims().keys(&SHAPE_KEYS)
    }

    fn key(&mut self, key: &craft::ui::canvas::ToolKey, cx: &mut ToolContext<'_>) -> bool {
        // E flips Subtract, as the web pen's E (the Shape tool's key too).
        if matches!(key, craft::ui::canvas::ToolKey::Kept(chord) if *chord == SHAPE_KEYS[0]) {
            *self.flip_subtract = true;
            return true;
        }
        if matches!(key, craft::ui::canvas::ToolKey::Cancel) {
            *self.escaped = true;
            let _ = self.tool.discard();
            self.sync();
            return true;
        }
        // Shift+Enter closes the draft and stores it (the pass does it, `Scene::close_draft`); plain Enter stores it open.
        if matches!(key, craft::ui::canvas::ToolKey::Submit) && cx.mods.shift && self.shown.as_ref().is_some_and(|d| d.knots.len() >= 2) {
            *self.close_now = true;
            return true;
        }
        let taken = self.tool.key(key, cx);
        self.sync();
        taken
    }

    fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        self.tool.paint(draw, cx);
        let (Some(space), Some(style)) = (cx.space(), cx.style()) else { return };
        let look = line_look(style);
        // The rubber band from the last point to where the next click puts one (Q4).
        let band = hand::Band {
            draft: self.shown.as_ref(),
            bezier: self.bezier,
            holding: !matches!(*self.hold, hand::Hold::None),
            close: self.close_target(cx),
            ring: CLOSE_RING,
        };
        band.paint(draw, cx);
        // The close ring: a thin ring around the first anchor while the path can be closed; under the pointer it
        // lights up (filled, a heavier edge), and a press there closes the path.
        if let Some(first) = self.close_target(cx) {
            let near = cx.pointer.is_some_and(|p| p.pos.distance(first) <= CLOSE_RING);
            let ring = PaintShape::Circle(first, CLOSE_RING);
            if near {
                draw.fill(&ring, style.color(style.tokens.color.overlay.trail));
                draw.stroke(&ring, StrokeWidth::Medium, look.line);
            } else {
                draw.stroke(&ring, StrokeWidth::Thin, look.line);
            }
        }
        // Subtracting: the draft is dashed over in the guide colour, as the web pen turns a subtracting path rust.
        if self.subtract
            && let Some(d) = self.shown.as_ref().filter(|d| d.knots.len() >= 2)
        {
            let points: Vec<Pos2> = d.bez_path_points().into_iter().map(|p| space.view.to_screen(p)).collect();
            let guide = style.color(style.tokens.color.overlay.guide);
            draw.dashed(&points, craft::ui::primitives::Dashes::new(look.dash, look.gap), StrokeWidth::Medium, guide);
        }
        let Some(last) = self.shown.as_ref().and_then(|d| d.knots.last()) else { return };
        // Over the white arms, between the anchor's square and the handle's circle (which stay as Craft draws them).
        let at = space.view.to_screen(last.anchor);
        for side in [HandleSide::In, HandleSide::Out] {
            if last.retracted(side) {
                continue;
            }
            let end = space.view.to_screen(last.handle(side));
            let (along, length) = ((end - at).normalized(), (end - at).length());
            let (from, to) = (look.handle.side * 0.75, length - look.handle.side * 0.5);
            if to > from {
                draw.stroke(&PaintShape::Path(vec![at + along * from, at + along * to]), StrokeWidth::Thin, look.line);
            }
        }
    }

    fn cursor(&self, cx: &ToolContext<'_>) -> Cursor {
        self.tool.cursor(cx)
    }

    fn takes(&self, button: PointerButton, mods: craft::keymap::Mods) -> bool {
        // ⌃ on an arm takes the press whichever button macOS made of it; a plain press on a point selects it.
        if self.under.arm.is_some() && mods.ctrl && matches!(button, PointerButton::Primary | PointerButton::Secondary) {
            return true;
        }
        if self.under.anchor.is_some() && button == PointerButton::Primary && !mods.cmd {
            return true;
        }
        self.tool.takes(button, mods)
    }

    fn access(&self, cx: &ToolContext<'_>) -> Option<craft::ui::canvas::ToolAccess> {
        self.tool.access(cx)
    }

    fn command_form(&self) -> ToolPath {
        self.tool.command_form()
    }
}

/// The Pen's pass on the canvas: the selected pen layer's anchors under the overlay, then the draft tool.
pub fn pen_pass(ui: &mut Ui, rect: egui::Rect, scene: &mut Scene, pass: Option<&ToolPass>) {
    if scene.modes.sketch.on {
        return sketch::sketch_pass(ui, rect, scene, pass);
    }
    scene.refresh_pen_paths();
    let mods = craft::keymap::Mods::from_egui(&ui.input(|i| i.modifiers), craft::keymap::Platform::current());
    let drawing = scene.pen.draft.is_some();
    let mut mode = PathMode::resolve(scene.pen_path_tool(), mods, drawing, true);
    // The overlay edits the draft too when it does not sense (⌘ while drawing): one more path, last.
    let mut paths = scene.pen.paths.clone();
    if drawing && !mode.draft_senses
        && let Some(draft) = &scene.pen.draft
    {
        paths.push(EditPath::new(DRAFT_KEY, vec![draft.clone()]).copies(false));
    }
    // What lies under the pointer decides who takes a press: ⌃ on an arm and a plain press on a point of the layer
    // are this app's (`hand`), so the overlay only draws there; an arm drag of this app's keeps the overlay drawing.
    let pointer = ui.input(|i| i.pointer.latest_pos());
    // A click taken here (a point selected) may end without its release reaching the host; it holds nothing then.
    let under = if matches!(scene.pen.hold, hand::Hold::None | hand::Hold::Swallowed) { scene.pen_under(&paths, pointer, mods, drawing) } else { hand::Under::default() };
    if under.arm.is_some() || under.anchor.is_some() || scene.pen.arm.is_some() {
        mode.bezier = craft::draw::ui::pen::BezierTool::Anchors;
    }
    let before = paths.clone();
    let selection = scene.pen.selection.clone();
    let mut out = BezierOverlay::new("Pen layer", Bind::bound(&mut paths), &selection).tool(mode.bezier).handles(HandlesShown::Selected).show_at(ui, rect);
    // Auto Add/Delete reports a delete only for a click on a point (its keys go on to the pen): a click selects (Q1).
    if mode.bezier == craft::draw::ui::pen::BezierTool::AutoAddDelete
        && let Some(clicked) = out.delete.take()
        && pass.is_some()
        && clicked.path == LAYER_KEY
        && let Some(&knot) = clicked.anchors.first()
    {
        scene.select_point(knot, mods.shift);
        scene.pen.last_pick = Some(knot);
    }
    if pass.is_some() {
        scene.take_overlay(out, &before);
    }
    let Some(pass) = pass else { return };
    let ends: Vec<(u64, KnotRef, Point)> = if drawing {
        Vec::new()
    } else {
        scene
            .pen
            .paths
            .iter()
            .flat_map(|p| p.subpaths.iter().enumerate().map(move |(si, s)| (p.key, si, s)))
            .filter(|(_, _, s)| !s.closed && !s.knots.is_empty())
            .flat_map(|(key, si, s)| {
                let last = s.knots.len() - 1;
                let mut out = vec![(key, KnotRef::new(si, last), s.knots[last].anchor)];
                if last > 0 {
                    out.push((key, KnotRef::new(si, 0), s.knots[0].anchor));
                }
                out
            })
            .collect()
    };
    let draft = scene.pen.draft.clone();
    // Over an inner point of the draft a click removes nothing (Q1), so Craft's Auto Add/Delete shows no delete mark.
    let auto = !under.draft_inner;
    let bezier = !scene.modes.curvature;
    let resumed_end = scene
        .pen
        .resumed
        .as_ref()
        .filter(|r| draft.as_ref() == Some(&r.before))
        .map(|r| KnotRef::new(r.subpath, r.end));
    let tool = &mut scene.pen.tool;
    let _ = tool.draft(draft.as_ref().map(PenDraft::Own)).ends(&ends).sensing(mode.draft_senses).auto_add_delete(auto);
    let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
    // Escape cancels the path being drawn and leaves the tool in one press, as the web pen.
    let mut escaped = false;
    let mut close_now = false;
    let mut flip = false;
    let mut host = PenHost {
        tool: &mut scene.pen.tool,
        escaped: &mut escaped,
        snap: &mut scene.pen.snap,
        close_now: &mut close_now,
        shown: draft,
        events: Vec::new(),
        subtract: scene.subtract,
        flip_subtract: &mut flip,
        under,
        hold: &mut scene.pen.hold,
        out: hand::HandOut::default(),
        bezier,
        auto,
        resumed_end,
        reach: &mut scene.pen.reach,
    };
    let reported = ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut host).view;
    let events = host.events;
    let out = host.out;
    scene.momentary = momentary;
    if flip {
        scene.flip_subtract();
    }
    if let Some(view) = reported {
        scene.view = view;
    }
    let flip_point = out.flip.or_else(|| out.select.filter(|&(knot, _, clicks)| clicks >= 2 && scene.pen.last_pick == Some(knot)).map(|s| s.0));
    if out.select.is_some() || out.flip.is_some() {
        scene.pen.last_pick = out.select.map(|s| s.0);
    }
    scene.take_hand(out);
    scene.take_pen_events(events, escaped);
    if let Some(knot) = flip_point {
        scene.flip_point(knot);
    }
    if close_now {
        scene.close_draft();
    }
    if escaped && scene.pen.draft.is_none() {
        scene.set_tool(Tool::Select);
    }
    if let Some(landing) = scene.pen.landing.clone() {
        paint_landing(ui, scene, &landing.bez_path_points());
    }
}

/// Draw's pass on the canvas: the freehand tool, and the stroke it finished stored.
pub fn draw_pass(ui: &mut Ui, scene: &mut Scene, pass: Option<&ToolPass>) {
    scene.refresh_pen_paths();
    let Some(pass) = pass else { return };
    let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
    let reported = ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut scene.draw).view;
    scene.momentary = momentary;
    if let Some(view) = reported {
        scene.view = view;
    }
    if let Some(stroke) = scene.draw.done.take() {
        scene.store_stroke(stroke);
    }
    if std::mem::take(&mut scene.draw.escaped) {
        scene.set_tool(Tool::Select);
    }
    if let Some(landing) = scene.draw.landing.clone() {
        let points: Vec<Point> = landing.iter().map(|p| Point::new(p[0], p[1])).collect();
        paint_landing(ui, scene, &points);
    }
}

/// A stored path or stroke drawn thin until the document's drawing has it, so nothing blinks out in between.
fn paint_landing(ui: &Ui, scene: &Scene, points: &[Point]) {
    let Some(view) = scene.edit.shown else { return };
    if points.len() < 2 {
        return;
    }
    let screen: Vec<Pos2> = points.iter().map(|p| view.to_screen(*p)).collect();
    ui.painter().add(egui::Shape::line(screen, egui::Stroke::new(1.0, overlay_line())));
}

/// The theme's overlay line colour (its accent), as the tools' last paint read it: the landing line is painted
/// outside a tool, where no style context reaches. Before any tool has painted, the suite theme's dark accent.
static OVERLAY_LINE: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0x378e_f0ff);

fn overlay_line() -> egui::Color32 {
    let [r, g, b, a] = OVERLAY_LINE.load(std::sync::atomic::Ordering::Relaxed).to_be_bytes();
    egui::Color32::from_rgba_premultiplied(r, g, b, a)
}

/// The pen tools' look, from the theme: every line they draw over the paper (the pen draft and its arms, the freehand
/// stroke, the shape and knife previews, the landing line) is `line`, the accent the selection box and the anchor
/// overlay use, which reads on the paper and on the dark surround alike.
pub(crate) fn line_look(style: &craft::ui::style::StyleCx<'_>) -> PenStyle {
    let look = PenStyle::of(style, &PathOptionsSettings::default());
    OVERLAY_LINE.store(u32::from_be_bytes(look.line.egui().to_array()), std::sync::atomic::Ordering::Relaxed);
    look
}

trait Flatten {
    fn bez_path_points(&self) -> Vec<Point>;
}

impl Flatten for EditSubpath {
    /// The subpath as a polyline (0.05 mm), for the landing line.
    fn bez_path_points(&self) -> Vec<Point> {
        let mut out = Vec::new();
        craft_behavior::kurbo::flatten(self.bez_path(), 0.05, |el| match el {
            craft_behavior::kurbo::PathEl::MoveTo(p) | craft_behavior::kurbo::PathEl::LineTo(p) => out.push(p),
            craft_behavior::kurbo::PathEl::ClosePath => {
                if let Some(first) = out.first().copied() {
                    out.push(first);
                }
            }
            _ => {}
        });
        out
    }
}

// -- the freehand tool ----------------------------------------------------------------------------------------------

impl CanvasTool for Freehand {
    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        let Some(space) = cx.space() else { return ToolAction::Ignored };
        let p = space.view.to_doc(pointer.pos);
        self.stroke = vec![[p.x, p.y, 0.0]];
        self.start = pointer.time;
        self.pressing = true;
        ToolAction::Claimed
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let Some(space) = cx.space() else { return };
        let p = space.view.to_doc(pointer.pos);
        let t = (pointer.time - self.start).max(0.0);
        // A pass that repeats the last position adds nothing.
        if self.stroke.last().is_some_and(|q| (q[0] - p.x).abs() < 1e-9 && (q[1] - p.y).abs() < 1e-9) {
            return;
        }
        self.stroke.push([p.x, p.y, t]);
    }

    fn release(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.drag(pointer, cx);
        self.pressing = false;
        let stroke = std::mem::take(&mut self.stroke);
        // A click with no drag leaves no stroke (`drawing.py` keeps a lone point, which draws nothing).
        if stroke.len() >= 2 {
            self.done = Some(stroke);
        }
    }

    fn cancel(&mut self, _: CancelReason, _: &mut ToolContext<'_>) {
        self.stroke.clear();
        self.pressing = false;
    }

    fn key(&mut self, key: &craft::ui::canvas::ToolKey, _: &mut ToolContext<'_>) -> bool {
        if matches!(key, craft::ui::canvas::ToolKey::Cancel) {
            self.escaped = true;
            return true;
        }
        false
    }

    fn takes(&self, button: PointerButton, mods: craft::keymap::Mods) -> bool {
        button == PointerButton::Primary && !mods.cmd
    }

    fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        let (Some(space), Some(style)) = (cx.space(), cx.style()) else { return };
        if self.stroke.len() < 2 {
            return;
        }
        let look = line_look(style);
        let points: Vec<Pos2> = self.stroke.iter().map(|p| space.view.to_screen(Point::new(p[0], p[1]))).collect();
        draw.stroke(&PaintShape::Path(points), StrokeWidth::Medium, look.line);
    }

    fn cursor(&self, _: &ToolContext<'_>) -> Cursor {
        Cursor::System(CursorIcon::Crosshair)
    }

    fn command_form(&self) -> ToolPath {
        ToolPath::Freehand("drag on the paper to draw a stroke into the selected drawing layer, or a new one")
    }
}

// -- the shape tool -------------------------------------------------------------------------------------------------

/// What the Shape tool drags out.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum ShapeKind {
    #[default]
    Rect,
    Ellipse,
    Line,
}

impl ShapeKind {
    pub fn word(self) -> &'static str {
        match self {
            ShapeKind::Rect => "rect",
            ShapeKind::Ellipse => "ellipse",
            ShapeKind::Line => "line",
        }
    }
}

/// The circle constant: arms this fraction of the radius put a cubic within about 0.02 % of a quarter circle
/// (`shapes.js`'s `KAPPA`).
const KAPPA: f64 = 0.552_284_749_830_793_6;
/// Below this a drag was a click, not a shape (`shapes.js`'s `MIN_SIZE`).
const MIN_SIZE: f64 = 0.5;
/// E flips Subtract while the Shape tool is the tool (`shapes.js`'s key).
static SHAPE_KEYS: [craft::keymap::Chord; 1] = [craft::keymap::Chord::plain(craft::keymap::Key::E)];

/// A shape dragged out and let go: a closed subpath on the bed (rectangle, ellipse), or a line's two ends and the
/// seconds it took.
pub enum Dragged {
    Closed(EditSubpath),
    Line(Point, Point, f64),
}

/// The Shape tool: a rectangle, an ellipse or a straight line from a drag. ⇧ makes a square or circle, or keeps a
/// line on 45° steps; ⌥ draws a rectangle or ellipse from its centre (`shapes.js`).
#[derive(Default)]
pub struct ShapeTool {
    pub kind: ShapeKind,
    start: Option<(Point, f64)>,
    end: Point,
    mods: craft::keymap::Mods,
    time: f64,
    done: Option<Dragged>,
    escaped: bool,
    flip_subtract: bool,
    /// Subtract is on: the preview is dashed.
    pub subtract: bool,
    pub stored: u32,
    /// The document's bed (mm) the shape is kept on; `None` = the default bed.
    pub bed: Option<(f64, f64)>,
}

fn clamp_bed(p: Point, bed: Option<(f64, f64)>) -> Point {
    let (w, h) = bed.unwrap_or(BED);
    Point::new(p.x.clamp(0.0, w), p.y.clamp(0.0, h))
}

impl ShapeTool {
    /// What the drag makes now: a box (x0, y0, x1, y1) for a rectangle or an ellipse, the two ends for a line.
    fn shaped(&self) -> Option<Dragged> {
        let (start, t0) = self.start?;
        let (mut dx, mut dy) = (self.end.x - start.x, self.end.y - start.y);
        if self.kind == ShapeKind::Line {
            if self.mods.shift {
                let a = (dy.atan2(dx) / std::f64::consts::FRAC_PI_4).round() * std::f64::consts::FRAC_PI_4;
                let r = dx.hypot(dy);
                (dx, dy) = (r * a.cos(), r * a.sin());
            }
            let end = clamp_bed(Point::new(start.x + dx, start.y + dy), self.bed);
            return Some(Dragged::Line(start, end, (self.time - t0).max(0.0)));
        }
        if self.mods.shift {
            let m = dx.abs().max(dy.abs());
            dx = if dx == 0.0 { m } else { m * dx.signum() };
            dy = if dy == 0.0 { m } else { m * dy.signum() };
        }
        let a = if self.mods.alt { Point::new(start.x - dx, start.y - dy) } else { start };
        let b = Point::new(start.x + dx, start.y + dy);
        let (p, q) = (clamp_bed(Point::new(a.x.min(b.x), a.y.min(b.y)), self.bed), clamp_bed(Point::new(a.x.max(b.x), a.y.max(b.y)), self.bed));
        Some(Dragged::Closed(if self.kind == ShapeKind::Ellipse { ellipse(p, q) } else { rectangle(p, q) }))
    }
}

fn rectangle(p: Point, q: Point) -> EditSubpath {
    let corners = [p, Point::new(q.x, p.y), q, Point::new(p.x, q.y)];
    EditSubpath::new(corners.iter().map(|c| Knot::corner(*c)).collect(), true)
}

/// Four anchors with arms KAPPA of the radius, clockwise from the top on screen (y down), as `ellipseAnchors`.
fn ellipse(p: Point, q: Point) -> EditSubpath {
    let (cx, cy, rx, ry) = ((p.x + q.x) / 2.0, (p.y + q.y) / 2.0, (q.x - p.x) / 2.0, (q.y - p.y) / 2.0);
    let (hx, hy) = (KAPPA * rx, KAPPA * ry);
    let knot = |x: f64, y: f64, ix: f64, iy: f64| Knot::new(Point::new(x, y), Point::new(x + ix, y + iy), Point::new(x - ix, y - iy), true);
    EditSubpath::new(vec![knot(cx, cy - ry, -hx, 0.0), knot(cx + rx, cy, 0.0, -hy), knot(cx, cy + ry, hx, 0.0), knot(cx - rx, cy, 0.0, hy)], true)
}

impl CanvasTool for ShapeTool {
    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        let Some(space) = cx.space() else { return ToolAction::Ignored };
        let p = clamp_bed(space.view.to_doc(pointer.pos), self.bed);
        self.start = Some((p, pointer.time));
        self.end = p;
        self.mods = pointer.mods;
        self.time = pointer.time;
        ToolAction::Claimed
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let Some(space) = cx.space() else { return };
        self.end = space.view.to_doc(pointer.pos);
        self.mods = pointer.mods;
        self.time = pointer.time;
    }

    fn release(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.drag(pointer, cx);
        let shaped = self.shaped();
        self.start = None;
        // A drag smaller than half a millimetre is a click: nothing.
        self.done = shaped.filter(|s| match s {
            Dragged::Line(a, b, _) => a.distance(*b) >= MIN_SIZE,
            Dragged::Closed(sp) => {
                let xs = sp.knots.iter().map(|k| k.anchor.x);
                let ys = sp.knots.iter().map(|k| k.anchor.y);
                let span = |v: Vec<f64>| v.iter().cloned().fold(f64::MIN, f64::max) - v.iter().cloned().fold(f64::MAX, f64::min);
                span(xs.collect()) >= MIN_SIZE && span(ys.collect()) >= MIN_SIZE
            }
        });
    }

    fn cancel(&mut self, reason: CancelReason, _: &mut ToolContext<'_>) {
        self.start = None;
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
        let Some(shaped) = self.shaped() else { return };
        let look = line_look(style);
        let points: Vec<Pos2> = match &shaped {
            Dragged::Line(a, b, _) => vec![space.view.to_screen(*a), space.view.to_screen(*b)],
            Dragged::Closed(sp) => sp.bez_path_points().into_iter().map(|p| space.view.to_screen(p)).collect(),
        };
        if self.subtract && !matches!(shaped, Dragged::Line(..)) {
            draw.dashed(&points, craft::ui::primitives::Dashes::new(look.dash, look.gap), StrokeWidth::Medium, look.line);
        } else {
            draw.stroke(&PaintShape::Path(points), StrokeWidth::Medium, look.line);
        }
    }

    fn cursor(&self, _: &ToolContext<'_>) -> Cursor {
        Cursor::System(CursorIcon::Crosshair)
    }

    fn command_form(&self) -> ToolPath {
        ToolPath::Freehand("drag out a rectangle, an ellipse or a line; Shift constrains, Alt draws from the centre")
    }
}

// -- the knife ------------------------------------------------------------------------------------------------------

/// The knife: a straight cut dragged across a pen layer; on release every subpath it crosses is cut there (an open
/// line splits, a closed one opens), one undo step. ⇧ snaps the cut's direction to 15° steps (`pen_knife.js`).
///
/// It shows what it does (Ian, 2026-11-23, Q12: "a bit confusing as it is. like not intuitive what it does"):
/// - the layer it works on: the selected pen layer, else the topmost pen layer under the pointer, else (once a cut is
///   dragged from empty paper) the topmost pen layer the cut crosses. Its lines are traced in the accent and its
///   points drawn as the Pen draws them;
/// - while dragging, the cut as a dashed line, a dot where it will cut, and the pieces the release will leave, each
///   traced in turn in the accent and the guide colour, so they read as separate pieces before anything is stored.
#[derive(Default)]
pub struct KnifeTool {
    start: Option<(Point, Pos2)>,
    to: Point,
    shift: bool,
    moved: bool,
    /// The pen layers it can cut, on the bed, bottom first, and the one selected.
    pub layers: Vec<(String, Vec<EditSubpath>)>,
    pub selected: Option<String>,
    /// The layer it works on now, and whether the press fixed it.
    target: Option<String>,
    locked: bool,
    /// The pieces the release would leave, per subpath it crosses, and where it crosses.
    preview: Vec<Vec<EditSubpath>>,
    marks: Vec<Point>,
    done: Option<(Point, Point, String)>,
    /// A cut was dragged that crossed no pen layer.
    missed: bool,
    escaped: bool,
    pub cuts: u32,
}

impl KnifeTool {
    fn end(&self) -> Option<(Point, Point)> {
        let (a, _) = self.start?;
        let mut d = self.to - a;
        if self.shift {
            let step = 15f64.to_radians();
            let ang = (d.y.atan2(d.x) / step).round() * step;
            let r = d.hypot();
            d = craft_behavior::kurbo::Vec2::new(r * ang.cos(), r * ang.sin());
        }
        Some((a, a + d))
    }

    fn subs_of(&self, id: &str) -> Option<&[EditSubpath]> {
        self.layers.iter().find(|(l, _)| l == id).map(|(_, s)| s.as_slice())
    }

    /// The topmost layer with a line within `reach` of the screen point `at`.
    fn under(&self, view: &craft_behavior::CanvasView, at: Pos2, reach: f32) -> Option<String> {
        self.layers
            .iter()
            .rev()
            .find(|(_, subs)| BezierOverlay::hit_test(&[EditPath::new(0, subs.clone())], &PathSelection::default(), HandlesShown::Selected, view, at, reach).is_some())
            .map(|(id, _)| id.clone())
    }

    /// The pieces and crossings of the cut a–b on the target (or, with none fixed, on the topmost layer it crosses).
    fn reshape(&mut self) {
        self.preview.clear();
        self.marks.clear();
        let Some((a, b)) = self.end().filter(|_| self.moved) else { return };
        if !self.locked {
            self.target = self.layers.iter().rev().find(|(_, subs)| subs.iter().any(|s| !crossings(s, a, b).is_empty())).map(|(id, _)| id.clone());
        }
        let Some(subs) = self.target.as_deref().and_then(|id| self.subs_of(id)).map(<[EditSubpath]>::to_vec) else { return };
        for sp in &subs {
            for (k, t, straight) in crossings(sp, a, b) {
                if let Some(p) = crossing_point(sp, k, t, straight) {
                    self.marks.push(p);
                }
            }
            if let Some(pieces) = knife(sp, a, b) {
                self.preview.push(pieces);
            }
        }
    }

    /// For `ui.inspect`: the layer it works on, how many points it shows, and the cut's pieces before release.
    pub fn report(&self) -> Value {
        let anchors = self.target.as_deref().and_then(|id| self.subs_of(id)).map_or(0, |s| s.iter().map(|s| s.knots.len()).sum::<usize>());
        json!({ "target": self.target, "anchors": anchors, "pieces": self.preview.iter().map(Vec::len).sum::<usize>(),
                "crossings": self.marks.len(), "dragging": self.start.is_some() && self.moved })
    }
}

impl CanvasTool for KnifeTool {
    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        let Some(space) = cx.space() else { return ToolAction::Ignored };
        let p = space.view.to_doc(pointer.pos);
        self.start = Some((p, pointer.pos));
        self.to = p;
        self.shift = pointer.mods.shift;
        self.moved = false;
        self.target = self.selected.clone().or_else(|| self.under(&space.view, pointer.pos, cx.slop));
        self.locked = self.target.is_some();
        ToolAction::Claimed
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let Some(space) = cx.space() else { return };
        self.to = space.view.to_doc(pointer.pos);
        self.shift = pointer.mods.shift;
        if let Some((_, at)) = self.start {
            self.moved |= at.distance(pointer.pos) > cx.slop;
        }
        self.reshape();
    }

    fn release(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.drag(pointer, cx);
        if self.moved
            && let (Some((a, b)), Some(id)) = (self.end(), self.target.clone())
        {
            self.done = Some((a, b, id));
        } else if self.moved {
            self.missed = true;
        }
        self.start = None;
        self.preview.clear();
        self.marks.clear();
    }

    fn hover(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        if self.start.is_none()
            && let Some(space) = cx.space()
        {
            self.target = self.selected.clone().or_else(|| self.under(&space.view, pointer.pos, cx.slop));
        }
    }

    fn cancel(&mut self, reason: CancelReason, _: &mut ToolContext<'_>) {
        self.start = None;
        self.preview.clear();
        self.marks.clear();
        if matches!(reason, CancelReason::Escape) {
            self.escaped = true;
        }
    }

    fn key(&mut self, key: &craft::ui::canvas::ToolKey, _: &mut ToolContext<'_>) -> bool {
        if matches!(key, craft::ui::canvas::ToolKey::Cancel) {
            self.escaped = true;
            return true;
        }
        false
    }

    fn takes(&self, button: PointerButton, mods: craft::keymap::Mods) -> bool {
        button == PointerButton::Primary && !mods.cmd
    }

    fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        let (Some(space), Some(style)) = (cx.space(), cx.style()) else { return };
        let look = line_look(style);
        let view = &space.view;
        let screen = |sp: &EditSubpath| -> Vec<Pos2> { sp.bez_path_points().into_iter().map(|p| view.to_screen(p)).collect() };
        // The layer it works on: its lines traced, and its points as the Pen draws them.
        if let Some(subs) = self.target.as_deref().and_then(|id| self.subs_of(id)) {
            if self.preview.is_empty() {
                for sp in subs {
                    draw.stroke(&PaintShape::Path(screen(sp)), StrokeWidth::Thin, look.line);
                }
            }
            for sp in subs {
                for k in &sp.knots {
                    let square = PaintShape::Rect(egui::Rect::from_center_size(view.to_screen(k.anchor), egui::Vec2::splat(look.handle.side)), egui::CornerRadius::ZERO);
                    draw.fill(&square, look.handle.fill.off.rest);
                    draw.stroke(&square, StrokeWidth::Thin, look.handle.stroke);
                }
            }
        }
        let Some((a, b)) = self.end().filter(|_| self.moved) else { return };
        // The pieces the release leaves, each in turn in the accent and the guide colour.
        let guide = style.color(style.tokens.color.overlay.guide);
        let mut turn = false;
        for pieces in &self.preview {
            for piece in pieces {
                draw.stroke(&PaintShape::Path(screen(piece)), StrokeWidth::Thick, if turn { guide } else { look.line });
                turn = !turn;
            }
        }
        draw.dashed(&[view.to_screen(a), view.to_screen(b)], craft::ui::primitives::Dashes::new(look.dash, look.gap), StrokeWidth::Medium, look.line);
        // Where the release will cut.
        for p in &self.marks {
            let dot = PaintShape::Circle(view.to_screen(*p), look.handle.side / 2.0 + 1.0);
            draw.fill(&dot, look.selected);
            draw.stroke(&dot, StrokeWidth::Thin, look.handle.fill.off.rest);
        }
    }

    fn cursor(&self, _: &ToolContext<'_>) -> Cursor {
        Cursor::System(CursorIcon::Crosshair)
    }

    fn command_form(&self) -> ToolPath {
        ToolPath::Freehand("drag a straight cut across a pen layer's lines; Shift snaps it to 15° steps")
    }
}

/// The point of a crossing (`crossings`' parameter: along the line for a straight segment, the cubic's otherwise).
fn crossing_point(sp: &EditSubpath, k: usize, t: f64, straight: bool) -> Option<Point> {
    use craft_behavior::kurbo::ParamCurve as _;
    let c = sp.segment(k)?;
    Some(if straight { c.p0.lerp(c.p3, t) } else { c.eval(t) })
}

/// A cubic's crossing of the line a–b made exact: kurbo's closed-form root can be off by 1e-4 in `t` where the curve
/// is steep, a few hundredths of a millimetre on the paper; Newton's steps on the signed distance to the line take
/// it to the floating-point limit.
fn polish(c: &craft_behavior::kurbo::CubicBez, t: f64, a: Point, b: Point) -> f64 {
    use craft_behavior::kurbo::{ParamCurve as _, ParamCurveDeriv as _};
    let d = b - a;
    let deriv = c.deriv();
    let mut t = t;
    for _ in 0..8 {
        let f = (c.eval(t) - a).cross(d);
        let df = deriv.eval(t).to_vec2().cross(d);
        if df.abs() < 1e-12 {
            break;
        }
        let next = (t - f / df).clamp(0.0, 1.0);
        if (next - t).abs() < 1e-15 {
            break;
        }
        t = next;
    }
    t
}

/// A crossing this close to a segment's end is the anchor itself.
const T_EPS: f64 = 1e-6;

/// Where the cut a–b crosses the subpath: (segment, parameter, straight). A straight segment's parameter is the
/// distance along the line; a curved one's is the cubic's. The very ends of an open subpath are not crossings.
fn crossings(sp: &EditSubpath, a: Point, b: Point) -> Vec<(usize, f64, bool)> {
    use craft_behavior::kurbo::{Line, ParamCurve as _, PathSeg};
    let mut out: Vec<(usize, f64, bool)> = Vec::new();
    if a.distance(b) < 1e-12 {
        return out;
    }
    let n = sp.segment_count();
    for k in 0..n {
        let Some(c) = sp.segment(k) else { continue };
        let straight = sp.is_straight(k);
        let seg = if straight { PathSeg::Line(Line::new(c.p0, c.p3)) } else { PathSeg::Cubic(c) };
        for hit in seg.intersect_line(Line::new(a, b)) {
            let t = hit.segment_t.clamp(0.0, 1.0);
            let t = if straight { t } else { polish(&c, t, a, b) };
            if !sp.closed && ((k == 0 && t < T_EPS) || (k + 1 == n && t > 1.0 - T_EPS)) {
                continue;
            }
            // A crossing through an anchor is found on both of its segments: once is enough.
            let p = seg.eval(t);
            let seen = out.iter().any(|&(k2, t2, s2)| crossing_point(sp, k2, t2, s2).is_some_and(|q| q.distance(p) < 1e-7));
            if !seen {
                out.push((k, t, straight));
            }
        }
    }
    out
}

/// `pen_ops.js`'s `knife`: the subpath cut at every crossing of a–b. Each crossing becomes a shared end point (curves
/// split by de Casteljau, so the drawn shape is unchanged); the pieces are open; a closed subpath crossed once opens
/// there. Pieces of fewer than two anchors are dropped. `None` when nothing is crossed.
fn knife(sp: &EditSubpath, a: Point, b: Point) -> Option<Vec<EditSubpath>> {
    let found = crossings(sp, a, b);
    if found.is_empty() {
        return None;
    }
    let n0 = sp.knots.len();
    let mut cuts: Vec<usize> = Vec::new();
    let mut splits: Vec<(usize, f64, bool)> = Vec::new();
    for (k, t, straight) in found {
        if t > 1.0 - T_EPS {
            cuts.push((k + 1) % n0);
        } else if t < T_EPS {
            cuts.push(k);
        } else {
            splits.push((k, t, straight));
        }
    }
    // Split last-first so earlier indices hold; a second split of the same segment rescales onto its left piece.
    splits.sort_by(|p, q| q.0.cmp(&p.0).then(q.1.total_cmp(&p.1)));
    let mut cur = sp.clone();
    let (mut last_k, mut last_t) = (usize::MAX, 1.0);
    for (k, at, straight) in splits {
        // The left piece of the last split on this segment covers 0..last_t of it: rescale onto that piece.
        let t = if k == last_k { at / last_t } else { at };
        let ins = k + 1;
        let inserted = if straight {
            let (a0, b0) = cur.segment_ends(k)?;
            let p = cur.knots[a0].anchor.lerp(cur.knots[b0].anchor, t);
            cur.knots.insert(ins, Knot::corner(p));
            Some(ins)
        } else {
            cur.insert_at(k, t)
        };
        if inserted.is_none() {
            continue;
        }
        for c in &mut cuts {
            if *c >= ins {
                *c += 1;
            }
        }
        cuts.push(ins);
        // The segment's own parameter, not the rescaled one (`pen_ops.js` keeps `s.t`): a third split on the segment
        // is rescaled by the second's place on the whole segment.
        (last_k, last_t) = (k, at);
    }
    cuts.sort_unstable();
    cuts.dedup();
    if cuts.is_empty() {
        return None;
    }
    let n = cur.knots.len();
    let (seq, bounds): (Vec<usize>, Vec<usize>) = if cur.closed {
        let c0 = cuts[0];
        let seq = (0..=n).map(|k| (c0 + k) % n).collect();
        let mut bounds: Vec<usize> = std::iter::once(0).chain(cuts.iter().map(|c| (c + n - c0) % n)).chain(std::iter::once(n)).collect();
        bounds.sort_unstable();
        bounds.dedup();
        (seq, bounds)
    } else {
        let mut bounds: Vec<usize> = std::iter::once(0).chain(cuts.iter().copied()).chain(std::iter::once(n - 1)).collect();
        bounds.sort_unstable();
        bounds.dedup();
        ((0..n).collect(), bounds)
    };
    let is_cut = |pos: usize| cur.closed || cuts.contains(&seq[pos]);
    let mut pieces = Vec::new();
    for w in bounds.windows(2) {
        let (s, e) = (w[0], w[1]);
        if e <= s {
            continue;
        }
        let mut knots: Vec<Knot> = seq[s..=e].iter().map(|&i| cur.knots[i]).collect();
        if is_cut(s) {
            let k = &mut knots[0];
            *k = Knot::new(k.anchor, k.anchor, k.out_ctrl, false);
        }
        if is_cut(e) {
            let last = knots.len() - 1;
            let k = &mut knots[last];
            *k = Knot::new(k.anchor, k.in_ctrl, k.anchor, false);
        }
        if knots.len() >= 2 {
            pieces.push(EditSubpath::new(knots, false));
        }
    }
    Some(pieces)
}

/// A pen layer's subpaths (params, in the layer's frame) cut by a–b on the bed, where `m` places the layer: the
/// subpaths the cut crosses are replaced by their pieces (`kind` "bezier"), the others kept verbatim. `None` when
/// the cut crosses nothing.
fn cut_subpaths(subs: &[Value], m: &Affine, a: Point, b: Point) -> Option<Vec<Value>> {
    let inverse = m.inverse();
    let mut cut = false;
    let mut out = Vec::new();
    for json in subs {
        match knife(&subpath_of(json, m), a, b) {
            Some(pieces) => {
                cut = true;
                out.extend(pieces.iter().map(|p| {
                    let mut v = subpath_json(p, &inverse, Some(json));
                    v["kind"] = json!("bezier");
                    v
                }));
            }
            None => out.push(json.clone()),
        }
    }
    cut.then_some(out)
}

// -- the shape and knife passes and what they store -----------------------------------------------------------------

impl Scene {
    /// E, the rail's minus button or Tools › Subtract: the Pen and the Shape tool bite instead of adding.
    pub fn flip_subtract(&mut self) {
        self.subtract = !self.subtract;
        self.status = if self.subtract { "subtract: the next path or shape bites into the selected layer".to_owned() } else { "add".to_owned() };
    }

    /// The lead selected layer when it is a layer of one of `modules` the tools can edit (`tool_target`).
    fn tool_target_of(&self, modules: &[&str]) -> Option<(String, Affine, String)> {
        modules.iter().find_map(|m| self.tool_target(m).map(|(id, a)| (id, a, (*m).to_owned())))
    }

    /// A closed subpath on the bed appended to the selected pen layer as one more subpath (one undo step).
    fn append_subpath(&mut self, id: &str, m: &Affine, sub: &EditSubpath) {
        let Some(at) = self.layer_at(id) else { return };
        let mut params = self.layers[at].source.params.clone().unwrap_or_default();
        let mut list = params.get("subpaths").and_then(Value::as_array).cloned().unwrap_or_default();
        list.push(subpath_json(sub, &m.inverse(), None));
        params.insert("subpaths".into(), Value::Array(list));
        self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "shape added", Pick::Keep);
    }

    /// A dragged shape stored as the web's Shape tool stores it: a line is a stroke (a drawing layer); a rectangle
    /// or an ellipse is a pen subpath appended to the selected pen layer, an add or subtract op on a selected shape
    /// or brush layer (a pen layer converts to a shape layer for a subtract), or a new pen layer. One undo step.
    fn store_shape(&mut self, shape: Dragged) -> bool {
        let sub = match shape {
            Dragged::Line(a, b, seconds) => {
                self.store_stroke(vec![[a.x, a.y, 0.0], [b.x, b.y, seconds]]);
                self.shape.stored += 1;
                return true;
            }
            Dragged::Closed(sub) => sub,
        };
        let target = self.tool_target_of(&["pen", "shape", "brush"]);
        match target {
            None if self.subtract => {
                self.status = "subtract: select a pen, brush or shape layer to bite into".to_owned();
                return false;
            }
            None => {
                let json = subpath_json(&sub, &Affine::IDENTITY, None);
                self.call("POST", "/api/layers/generate", json!({ "module": "pen", "params": { "subpaths": [json] } }), "pen layer", Pick::Layer);
            }
            Some((id, m, module)) if module == "pen" && !self.subtract => self.append_subpath(&id, &m, &sub),
            Some((id, m, _)) => {
                let local = subpath_json(&sub, &m.inverse(), None);
                let mode = if self.subtract { "subtract" } else { "add" };
                let op = json!({ "kind": "pen", "mode": mode, "anchors": local["anchors"], "closed": true });
                self.call("POST", format!("/api/layers/{id}/shape_op"), json!({ "op": op }), "shape op", Pick::Keep);
            }
        }
        self.shape.stored += 1;
        self.pen.landing = Some(sub);
        true
    }

    /// The pen layers the knife can cut, on the bed, bottom first (visible, placed so they can be edited through), and
    /// the selected one among them.
    fn knife_layers(&self) -> (Vec<(String, Vec<EditSubpath>)>, Option<String>) {
        let layers = self
            .layers
            .iter()
            .filter(|l| l.visible && is_module(l, "pen"))
            .filter_map(|l| {
                let m = self.knife_placement(l)?;
                let subs = l.source.params.as_ref().and_then(|p| p.get("subpaths")).and_then(Value::as_array).cloned().unwrap_or_default();
                Some((l.id.clone(), subs.iter().map(|s| subpath_of(s, &m)).collect()))
            })
            .collect();
        (layers, self.tool_target("pen").map(|(id, _)| id))
    }

    /// A pen layer's placement on the bed, unless it squashes the layer flat.
    fn knife_placement(&self, layer: &ProjectLayer) -> Option<Affine> {
        let m = self.world_of(layer.group_id.as_deref()) * placement(&layer.transform);
        (m.determinant().abs() > 1e-9).then_some(m)
    }

    /// A knife cut across the pen layer `id`: every subpath it crosses is replaced by its pieces, one undo step.
    fn store_cut(&mut self, a: Point, b: Point, id: &str) {
        let Some(at) = self.layer_at(id) else { return };
        let Some(m) = self.knife_placement(&self.layers[at].clone()) else {
            self.status = "this pen layer is placed flat and cannot be cut".to_owned();
            return;
        };
        let id = id.to_owned();
        let mut params = self.layers[at].source.params.clone().unwrap_or_default();
        let subs = params.get("subpaths").and_then(Value::as_array).cloned().unwrap_or_default();
        let Some(out) = cut_subpaths(&subs, &m, a, b) else {
            self.status = "the cut crosses no line of the pen layer".to_owned();
            return;
        };
        params.insert("subpaths".into(), Value::Array(out));
        self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "cut", Pick::Keep);
        self.knife.cuts += 1;
    }
}

/// The Shape tool's pass and the Knife's: the tool, then what it finished stored.
pub fn other_pass(ui: &mut Ui, scene: &mut Scene, pass: Option<&ToolPass>) {
    scene.refresh_pen_paths();
    let Some(pass) = pass else { return };
    let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
    let reported = match scene.tool {
        Tool::Shape(kind) => {
            scene.shape.kind = kind;
            scene.shape.subtract = scene.subtract;
            scene.shape.bed = Some((scene.plot.bed.width, scene.plot.bed.height));
            ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut scene.shape).view
        }
        Tool::Knife => {
            (scene.knife.layers, scene.knife.selected) = scene.knife_layers();
            ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut scene.knife).view
        }
        _ => None,
    };
    scene.momentary = momentary;
    if let Some(view) = reported {
        scene.view = view;
    }
    if std::mem::take(&mut scene.shape.flip_subtract) {
        scene.flip_subtract();
    }
    if let Some(shape) = scene.shape.done.take()
        && scene.store_shape(shape)
        && !scene.repeat
    {
        scene.set_tool(Tool::Select);
    }
    if let Some((a, b, id)) = scene.knife.done.take() {
        scene.store_cut(a, b, &id);
    }
    if std::mem::take(&mut scene.knife.missed) {
        scene.status = "the cut crosses no pen layer: drag across a pen layer's lines".to_owned();
    }
    if std::mem::take(&mut scene.shape.escaped) | std::mem::take(&mut scene.knife.escaped) {
        scene.set_tool(Tool::Select);
    }
    if let Some(landing) = scene.pen.landing.clone() {
        paint_landing(ui, scene, &landing.bez_path_points());
    }
}

/// The knife's cutting function (`knife`, `cut_subpaths`): the pieces together trace the shape that was cut, within
/// 0.001 mm, and every cut end lies on the cut line.
#[cfg(test)]
mod knife_tests {
    use super::*;
    use craft_behavior::kurbo::Line;

    const SHAPE_TOL: f64 = 0.001;
    const ON_LINE: f64 = 1e-6;

    fn p(x: f64, y: f64) -> Point {
        Point::new(x, y)
    }

    /// The subpath as a fine polyline (0.00001 mm).
    fn trace(sp: &EditSubpath) -> Vec<Point> {
        let mut out = Vec::new();
        craft_behavior::kurbo::flatten(sp.bez_path(), 1e-5, |el| match el {
            craft_behavior::kurbo::PathEl::MoveTo(q) | craft_behavior::kurbo::PathEl::LineTo(q) => out.push(q),
            craft_behavior::kurbo::PathEl::ClosePath => {
                if let Some(first) = out.first().copied() {
                    out.push(first);
                }
            }
            _ => {}
        });
        out
    }

    fn to_polyline(q: Point, line: &[Point]) -> f64 {
        line.windows(2)
            .map(|w| {
                let (a, b) = (w[0], w[1]);
                let ab = b - a;
                let len = ab.hypot2();
                let t = if len > 0.0 { ((q - a).dot(ab) / len).clamp(0.0, 1.0) } else { 0.0 };
                (q - (a + ab * t)).hypot()
            })
            .fold(f64::INFINITY, f64::min)
    }

    /// Every point of `whole` lies on some piece and every point of every piece on `whole`, within SHAPE_TOL.
    fn same_shape(whole: &EditSubpath, pieces: &[EditSubpath]) {
        let w = trace(whole);
        let ps: Vec<Vec<Point>> = pieces.iter().map(trace).collect();
        for q in &w {
            let d = ps.iter().map(|l| to_polyline(*q, l)).fold(f64::INFINITY, f64::min);
            assert!(d < SHAPE_TOL, "the whole's point {q:?} is {d} mm from every piece");
        }
        for l in &ps {
            for q in l {
                let d = to_polyline(*q, &w);
                assert!(d < SHAPE_TOL, "a piece's point {q:?} is {d} mm from the whole");
            }
        }
    }

    /// The ends of the pieces made by the cut (all of them for a closed subpath; for an open one all but its own two
    /// ends) lie on the cut line a–b; returns how many there are.
    fn ends_on_line(whole: &EditSubpath, pieces: &[EditSubpath], a: Point, b: Point) -> usize {
        let own: Vec<Point> = if whole.closed { Vec::new() } else { vec![whole.knots[0].anchor, whole.knots.last().unwrap().anchor] };
        let line = Line::new(a, b);
        let mut n = 0;
        for piece in pieces {
            assert!(!piece.closed, "a piece is closed");
            assert!(piece.knots.len() >= 2, "a piece of fewer than two anchors");
            for end in [piece.knots[0].anchor, piece.knots.last().unwrap().anchor] {
                if own.iter().any(|o| o.distance(end) < 1e-9) {
                    continue;
                }
                let d = to_polyline(end, &[line.p0, line.p1]);
                assert!(d < ON_LINE, "a cut end {end:?} is {d} mm off the cut line");
                n += 1;
            }
        }
        n
    }

    #[test]
    fn a_curved_open_path_is_cut_where_the_line_crosses_it() {
        // An S of two smooth segments.
        let s = EditSubpath::new(
            vec![
                Knot::new(p(0.0, 0.0), p(0.0, 0.0), p(30.0, -40.0), false),
                Knot::smooth(p(50.0, 0.0), p(70.0, 40.0)),
                Knot::new(p(100.0, 0.0), p(80.0, -40.0), p(100.0, 0.0), false),
            ],
            false,
        );
        let (a, b) = (p(-10.0, 3.0), p(110.0, -2.0));
        assert_eq!(crossings(&s, a, b).iter().filter(|c| c.0 == 1).count(), 3, "the second segment is crossed three times");
        let pieces = knife(&s, a, b).expect("the line crosses the S");
        same_shape(&s, &pieces);
        let ends = ends_on_line(&s, &pieces, a, b);
        assert_eq!(ends, 2 * (pieces.len() - 1), "every inner end is a cut end");
        assert!(pieces.len() >= 2);
    }

    #[test]
    fn a_closed_curve_opens_into_two_pieces() {
        let e = ellipse(p(20.0, 10.0), p(80.0, 50.0));
        let (a, b) = (p(0.0, 33.0), p(100.0, 27.0));
        let pieces = knife(&e, a, b).expect("the line crosses the ellipse");
        assert_eq!(pieces.len(), 2, "two crossings make two pieces");
        same_shape(&e, &pieces);
        assert_eq!(ends_on_line(&e, &pieces, a, b), 4);
        // Crossed once only (a line from inside), it opens into one piece starting and ending at the cut.
        let (a, b) = (p(50.0, 30.0), p(100.0, 30.0));
        let pieces = knife(&e, a, b).expect("the half line crosses once");
        assert_eq!(pieces.len(), 1);
        same_shape(&e, &pieces);
        assert_eq!(ends_on_line(&e, &pieces, a, b), 2);
    }

    #[test]
    fn two_crossings_on_one_segment() {
        // One arch: a single cubic the level line crosses twice.
        let arch = EditSubpath::new(
            vec![Knot::new(p(0.0, 0.0), p(0.0, 0.0), p(0.0, 100.0), false), Knot::new(p(100.0, 0.0), p(100.0, 100.0), p(100.0, 0.0), false)],
            false,
        );
        let (a, b) = (p(-5.0, 30.0), p(105.0, 30.0));
        assert_eq!(crossings(&arch, a, b).len(), 2);
        let pieces = knife(&arch, a, b).expect("two crossings");
        assert_eq!(pieces.len(), 3);
        same_shape(&arch, &pieces);
        assert_eq!(ends_on_line(&arch, &pieces, a, b), 4);
        // The same on a straight segment crossed by a line along it is no crossing; a straight one crossed twice
        // cannot be, so a polyline zigzag stands in: three crossings, four pieces.
        let zig = EditSubpath::new([p(0.0, 0.0), p(20.0, 40.0), p(40.0, 0.0), p(60.0, 40.0)].map(Knot::corner).to_vec(), false);
        let (a, b) = (p(-1.0, 20.0), p(61.0, 20.0));
        let pieces = knife(&zig, a, b).expect("three crossings");
        assert_eq!(pieces.len(), 4);
        same_shape(&zig, &pieces);
        assert_eq!(ends_on_line(&zig, &pieces, a, b), 6);
    }

    #[test]
    fn a_cut_through_an_anchor_splits_there_once() {
        // Through a corner anchor of a polyline.
        let v = EditSubpath::new([p(0.0, 0.0), p(50.0, 50.0), p(100.0, 0.0)].map(Knot::corner).to_vec(), false);
        let (a, b) = (p(50.0, 80.0), p(50.0, 20.0));
        assert_eq!(crossings(&v, a, b).len(), 1, "the anchor is one crossing, not one per segment");
        let pieces = knife(&v, a, b).expect("the line passes the middle anchor");
        assert_eq!(pieces.len(), 2);
        assert_eq!(pieces[0].knots.last().unwrap().anchor, p(50.0, 50.0));
        assert_eq!(pieces[1].knots[0].anchor, p(50.0, 50.0));
        same_shape(&v, &pieces);
        assert_eq!(ends_on_line(&v, &pieces, a, b), 2);
        // Through a smooth anchor of a closed curve (the ellipse's top and bottom).
        let e = ellipse(p(20.0, 10.0), p(80.0, 50.0));
        let (a, b) = (p(50.0, 0.0), p(50.0, 60.0));
        let pieces = knife(&e, a, b).expect("through two anchors");
        assert_eq!(pieces.len(), 2);
        assert!(pieces.iter().all(|piece| piece.knots.len() == 3), "each half keeps its own anchors, no new ones");
        same_shape(&e, &pieces);
        assert_eq!(ends_on_line(&e, &pieces, a, b), 4);
        // The very ends of an open line are not cuts.
        assert!(knife(&v, p(0.0, -10.0), p(0.0, 10.0)).is_none());
    }

    #[test]
    fn a_placed_layer_is_cut_where_its_ink_is_and_written_back_in_its_own_frame() {
        // A layer turned 30°, scaled 1.5 and moved; its params hold an open curve and a closed one, and a third
        // subpath the cut misses, which must come back verbatim.
        let m = Affine::translate((120.0, 40.0)) * Affine::rotate(30f64.to_radians()) * Affine::scale(1.5);
        let open = json!({"anchors": [
            {"x": 0.0, "y": 0.0, "in_handle": null, "out_handle": [10.0, 25.0], "join": "corner"},
            {"x": 40.0, "y": 10.0, "in_handle": [-12.0, -6.0], "out_handle": [12.0, 6.0], "join": "symmetric"},
            {"x": 70.0, "y": 0.0, "in_handle": [5.0, 20.0], "out_handle": null, "join": "corner"}], "closed": false, "kind": "bezier"});
        let closed = subpath_json(&ellipse(p(0.0, 30.0), p(60.0, 60.0)), &Affine::IDENTITY, None);
        let far = json!({"anchors": [{"x": 400.0, "y": 400.0}, {"x": 410.0, "y": 400.0}], "closed": false, "extra": 7});
        let subs = vec![open.clone(), closed.clone(), far.clone()];
        // A cut across the placed ink: from beside the layer's origin, through both curves on the bed.
        let (a, b) = (m * p(35.0, -20.0), m * p(25.0, 80.0));
        let out = cut_subpaths(&subs, &m, a, b).expect("the cut crosses the placed curves");
        assert_eq!(out.last(), Some(&far), "the subpath the cut misses is written back verbatim");
        assert!(out[..out.len() - 1].iter().all(|v| v["kind"] == json!("bezier") && v["closed"] == json!(false)));
        // The open curve's pieces come first, then the closed curve's, as their wholes were listed.
        let (whole_open, whole_closed) = (subpath_of(&open, &m), subpath_of(&closed, &m));
        let n_open = knife(&whole_open, a, b).expect("the cut crosses the open curve").len();
        let pieces: Vec<EditSubpath> = out[..out.len() - 1].iter().map(|v| subpath_of(v, &m)).collect();
        let (from_open, from_closed) = pieces.split_at(n_open);
        assert!(!from_closed.is_empty(), "the cut crosses the closed curve");
        same_shape(&whole_open, from_open);
        same_shape(&whole_closed, from_closed);
        assert_eq!(ends_on_line(&whole_open, from_open, a, b), 2 * (from_open.len() - 1));
        assert_eq!(ends_on_line(&whole_closed, from_closed, a, b), 2 * from_closed.len());
        // Written in the layer's own frame: the cut ends lie on the cut line taken back through the placement.
        let local = (m.inverse() * a, m.inverse() * b);
        let cut_ends = out[..out.len() - 1]
            .iter()
            .flat_map(|v| {
                let an = v["anchors"].as_array().unwrap();
                [an[0].clone(), an[an.len() - 1].clone()]
            })
            .map(|an| p(an["x"].as_f64().unwrap(), an["y"].as_f64().unwrap()))
            .filter(|q| to_polyline(*q, &[local.0, local.1]) < ON_LINE)
            .count();
        assert_eq!(cut_ends, 2 * (from_open.len() - 1) + 2 * from_closed.len(), "a cut end in the layer's frame is off the cut line");
    }
}
